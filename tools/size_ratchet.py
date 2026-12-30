#!/usr/bin/env python3
"""Size ratchet: no oversized function or file may grow, and nothing new may become oversized."""
from __future__ import annotations

import argparse
import ast
import fnmatch
import io
import os
import re
import subprocess
import sys
import tokenize
from pathlib import Path

RULES = """\
Lengths are lines of code. In Python, blank lines, comment lines and docstrings do not count. In a
shell function, blank lines and comment lines do not count, and a here-document counts as code. In
a shell, JavaScript, CSS or HTML file, only blank lines do not count.

  function   100 lines, Python and shell, test code included
  file     1,500 lines, test code excepted

The baseline lists every item over its limit with its length. It holds one item a line:
"file LENGTH PATH", "func LENGTH PATH::NAME" or "exclude GLOB". A listed item may only shrink, and
when it does, --update records the shorter length.

--update never raises a number and never adds an item, except one that takes the place of a listed
item at least as long that is no longer in the tree (a rename or a move). A listed item that is
still in the tree makes no room, however short it is now. To let an item grow, raise its number in
the baseline by hand: the change then shows in the diff of the pull request, where it is a decision
to review.

Functions of one name in one file are numbered in file order: NAME, NAME#2, NAME#3. A listed
function is in the tree while any function of its name is measured in its file, whatever its number.
When the numbers shift, --update records each listed function under its new number.

What the check does not hold: a long lambda, a class body and module-level code are not functions
and are held only by the file limit, so in test code by nothing. Shell functions are read by their
header line and closing brace, and a script whose function ends cannot be told is refused, not
skipped.

Exit status: 0 clean, 1 a rule is broken, 2 a usage error or a file that cannot be measured.
"""

LIMITS = {"file": 1500, "func": 100}
SUFFIXES = {".py", ".sh", ".js", ".mjs", ".css", ".html"}
UNTRACKED_DIRS = {".git", "node_modules", "__pycache__"}
TEST_DIRS = {"tests", "test"}
TEST_NAMES = ("test_*.py", "*_test.py", "conftest.py", "*_test.js", "*.test.js")
HERE = Path(__file__).resolve().parent

LAYOUT = {tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENCODING, tokenize.ENDMARKER}

SH_NAME = re.compile(r"\s*(?:function\s+)?([\w:.-]+)")
SH_START = re.compile(r"^\s*(?:function\s+[\w:.-]+|[\w:.-]+\s*\(\s*\))")
SH_HEADER = re.compile(
    r"^(\s*)(?:function\s+([\w:.-]+)\s*(?:\(\s*\))?|([\w:.-]+)\s*\(\s*\))\s*([{(])?\s*(?:#.*)?$")
# The brace that closes a one-line body follows a separator. Without one, "f() { x=${y}" would read
# as a whole function and its real body would go unmeasured.
SH_ONE_LINE = re.compile(SH_START.pattern + r"\s*(?:\(\s*\)\s*)?\{.*[;&]\s*\}\s*(?:#.*)?$")
# A header that other text comes before on its line. A name after "= " is a call in a quoted program,
# which no shell reads as a header, and a name after "function " belongs to the keyword form.
SH_INNER_START = re.compile(
    r"\s*\S.*?(?:\bfunction\s+[\w:.-]+\s*(?:\(\s*\)\s*(?:[{(]|$)|[{(])"
    r"|(?<![\w$:.-])(?<!= )(?<!\bfunction )[\w:.-]+\s*\(\s*\)\s*(?:[{(]|$))")
SH_COMMENT = re.compile(r"\s#.*")
# Quoted text and expansions that end on their own line, whose braces are not the script's.
SH_QUOTED = re.compile(r"\\.|'[^']*'|\"(?:\\.|[^\"\\])*\"|\$\{[^{}]*\}")
ARITHMETIC = re.compile(r"\$?\(\(.*?\)\)")
NUMBERED = re.compile(r"(.*?)(?:#([0-9]+))?", re.DOTALL)
HEREDOC = re.compile(r"(?<!<)<<(-?)\s*(?:'([^']+)'|\"([^\"]+)\"|\\?(\w+))")


class Unmeasurable(Exception):
    """An input this script cannot read. It is reported, and never skipped."""


def _docstrings(tree) -> list:
    """The (first, last) line of every docstring."""
    spans = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) or not node.body:
            continue
        value = getattr(node.body[0], "value", None)
        if isinstance(node.body[0], ast.Expr) and isinstance(value, ast.Constant) and isinstance(value.value, str):
            spans.append((value.lineno, value.end_lineno))
    return spans


def _python_code_lines(text, tree) -> set:
    """The numbers of the lines that hold code.

    A line that carries both code and a comment, or code and one end of a docstring, is code.
    """
    docs = _docstrings(tree)
    quiet, loud = set(), set()
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        first, last = token.start[0], token.end[0]
        if token.type in LAYOUT:
            continue
        documented = token.type == tokenize.STRING and any(a <= first and last <= b for a, b in docs)
        if token.type == tokenize.COMMENT or documented:
            quiet.update(range(first, last + 1))
        else:
            loud.update((first, last))
    filled = {number for number, line in enumerate(text.split("\n"), 1) if line.strip()}
    return filled - (quiet - loud)


def measure_python(text) -> tuple:
    """The code lines of a Python file, and (qualified name, code lines) for each function."""
    try:
        tree = ast.parse(text)
        code = _python_code_lines(text, tree)
    except SyntaxError as err:
        raise Unmeasurable(f"line {err.lineno}: {err.msg}") from err
    except (ValueError, RecursionError, tokenize.TokenError) as err:
        raise Unmeasurable(str(err)) from err
    functions = []

    def visit(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + child.name
                if not isinstance(child, ast.ClassDef):
                    functions.append((name, len(code.intersection(range(child.lineno, child.end_lineno + 1)))))
                visit(child, name + ".")
            else:
                visit(child, prefix)

    try:
        visit(tree, "")
    except RecursionError as err:
        raise Unmeasurable(str(err)) from err
    return len(code), functions


def _unquoted(line) -> str:
    """A shell line without its quoted text, its expansions and its comment."""
    count = 1
    while count:
        line, count = SH_QUOTED.subn("", line)
    return SH_COMMENT.sub("", line)


def _open_braces(line) -> int:
    """How many more braces a shell line opens than it closes."""
    bare = _unquoted(line)
    return bare.count("{") - bare.count("}")


def _ends_in_quotes(text) -> bool:
    """Whether shell text stops inside quotes. A substitution inside quotes starts afresh."""
    stack = [""]
    for token in re.findall(r"\\.|\$\(|[\"'()]", text):
        if token == {"(": ")"}.get(stack[-1], stack[-1]):
            stack.pop()
        elif stack[-1] == "'" or token == ")":
            continue
        elif token in ('"', "$(") or (token in "'(" and stack[-1] != '"'):
            stack.append(token[-1])
    return stack[-1] in ("'", '"')


def _here_documents(line, number) -> list:
    """(strips tabs, end word) for each here-document a shell line opens."""
    line = ARITHMETIC.sub("", line)
    opened = list(HEREDOC.finditer(line))
    for match in opened:
        before = line[:match.start()]
        if _ends_in_quotes(before) or re.search(r"\s#", SH_QUOTED.sub("", before)):
            raise Unmeasurable(f"line {number}: cannot tell whether << opens a here-document or is text")
    return [(match[1] == "-", match[2] or match[3] or match[4]) for match in opened]


def measure_shell(text) -> tuple:
    """The filled lines of a shell script, and (name, code lines) for each function.

    A function closes at the first line that opens with its bracket at the indent of its header.
    A quoted program or an inner group can hold such a line too, and then the bracket that ends the
    function is left over. A bracket that closes nothing is refused, because a function before it
    may be measured short.

    Raises:
        Unmeasurable: The end of a function or of a here-document cannot be told.
    """
    functions, current, heredocs, depth, subshells = [], None, [], 0, []
    for number, line in enumerate(text.split("\n"), 1):
        if heredocs:
            strip_tabs, word = heredocs[0]
            if current and line.strip():
                current["lines"] += 1
            if (line.lstrip("\t") if strip_tabs else line) == word:
                heredocs.pop(0)
            continue
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if current:
            current["lines"] += 1
            if current["closes"].match(line):
                functions.append((current["name"], current["lines"]))
                if current["subshell"]:
                    subshells.append(current["closes"])
                current = None
        elif SH_ONE_LINE.match(line) and _open_braces(line) == 0:
            functions.append((SH_NAME.match(line)[1], 1))
        elif SH_START.match(line):
            header = SH_HEADER.match(line)
            if not header:
                raise Unmeasurable(f"line {number}: function header not understood")
            subshell = header[4] == "("
            closer = re.escape(header[1] + (")" if subshell else "}"))
            current = {"name": header[2] or header[3], "lines": 1, "subshell": subshell,
                       "closes": re.compile(closer + r"([\s;|&]|$)")}
        else:
            depth += _open_braces(line)
            if depth < 0 or any(closes.match(line) for closes in subshells):
                raise Unmeasurable(f"line {number}: a bracket closes nothing, so a function above may be measured short")
        if not current and SH_INNER_START.match(_unquoted(line)):
            raise Unmeasurable(f"line {number}: a function header follows other text on its line")
        heredocs = _here_documents(line, number)
    if current or heredocs or depth:
        raise Unmeasurable("a function, a brace or a here-document is never closed")
    return measure_other(text)[0], functions


def measure_other(text) -> tuple:
    """The filled lines of any other source file, whose functions are not measured."""
    return sum(1 for line in text.split("\n") if line.strip()), []


def is_test_code(name) -> bool:
    """Whether a path is test code, which grows with every case and has no file limit."""
    *folders, base = name.split("/")
    return bool(TEST_DIRS.intersection(folders)) or any(fnmatch.fnmatchcase(base, p) for p in TEST_NAMES)


def source_names(root) -> list:
    """The source files under root: tracked and new ones in a git checkout, all of them elsewhere."""
    if (root / ".git").exists():
        command = ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
        try:
            done = subprocess.run(command, check=False, capture_output=True)
        except OSError as err:
            raise Unmeasurable(f"git cannot be run: {err}") from err
        if done.returncode:
            raise Unmeasurable(f"git ls-files failed: {os.fsdecode(done.stderr).strip()}")
        # A tracked file that is deleted but not yet staged is still in the index.
        names = {n for n in os.fsdecode(done.stdout).split("\0") if n and os.path.lexists(root / n)}
    else:
        names = set()
        for folder, folders, files in os.walk(root):
            folders[:] = [d for d in folders if d not in UNTRACKED_DIRS]
            names.update((Path(folder) / f).relative_to(root).as_posix() for f in files)
    return sorted(n for n in names if Path(n).suffix in SUFFIXES)


def measure_tree(root, excludes, listed) -> tuple:
    """Every item over its limit, the items present at any length, the number of files read, and the faults.

    The oversized items are {(kind, key): length}. A listed item in an excluded file counts as
    present, because the file is not read.
    """
    oversized, present, faults, read = {}, set(), [], 0
    for name in source_names(root):
        present.add(("file", name))
        if any(fnmatch.fnmatchcase(name, pattern) for pattern in excludes):
            present.update(item for item in listed if item[1].startswith(f"{name}::"))
            continue
        read += 1
        measure = {".py": measure_python, ".sh": measure_shell}.get(Path(name).suffix, measure_other)
        try:
            length, functions = measure((root / name).read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError, Unmeasurable) as err:
            faults.append(f"{name}: cannot be measured: {err}")
            continue
        if length > LIMITS["file"] and not is_test_code(name):
            oversized["file", name] = length
        seen = {}
        for function, lines in functions:
            seen[function] = seen.get(function, 0) + 1
            repeat = f"#{seen[function]}" if seen[function] > 1 else ""
            item = "func", f"{name}::{function}{repeat}"
            present.add(item)
            if lines > LIMITS["func"]:
                oversized[item] = lines
    if not read:
        faults.append(f"{root}: no source file found")
    return oversized, present, read, faults


def read_baseline(path) -> tuple:
    """The baseline's comment and exclude lines, its exclude patterns, and its items."""
    notes, excludes, items = [], [], {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        kind, _, rest = line.strip().partition(" ")
        length, _, key = rest.strip().partition(" ")
        if not kind or kind.startswith("#"):
            notes += [line] if kind else []
        elif kind == "exclude" and rest.strip():
            notes.append(line)
            excludes.append(rest.strip())
        elif kind in LIMITS and re.fullmatch("[0-9]+", length) and key and (kind, key) not in items:
            items[kind, key] = int(length)
        else:
            raise Unmeasurable(f"{path.name}:{number}: not understood, or listed twice: {line}")
    return notes, excludes, items


def _numbered(item) -> tuple:
    """An item as ((kind, key without its number), number)."""
    key, number = NUMBERED.fullmatch(item[1]).groups()
    return (item[0], key), int(number or 1)


def match_items(listed, actual, present) -> dict:
    """The listed item that each oversized item is, as {oversized item: listed item}.

    A number is a place among functions of one name, so it changes when an earlier one comes or
    goes. An equal length is the best evidence of which is which. Failing that a function keeps its
    number, or takes the record of a number that no function holds now.
    """
    found = {}
    passes = (
        lambda same, new, old, free: same and new == old,
        lambda same, new, old, free: new == old,
        lambda same, new, old, free: same and new < old,
        lambda same, new, old, free: free and new < old,
        lambda same, new, old, free: same,
    )
    for fits in passes:
        for item in sorted(set(actual) - set(found), key=_numbered):
            for record in sorted(set(listed) - set(found.values()), key=_numbered):
                if (_numbered(record)[0] == _numbered(item)[0]
                        and fits(record == item, actual[item], listed[record], record not in present)):
                    found[item] = record
                    break
    return found


def _compare_matched(record, recorded, item, length) -> tuple:
    """Whether --update must refuse a listed item that is still over its limit, and the message if it changed."""
    text = f"{record[0]} {record[1]}: recorded {recorded}, measured {length}"
    if length > recorded:
        return True, f"{text}: it grew; shorten it or raise its number by hand"
    if item != record:
        moved = ("an earlier function of that name has gone or moved" if _numbered(item) < _numbered(record)
                 else "another function of that name now comes before it")
        return False, f"{text}: {moved}, so it is now {item[1]}; run --update"
    return False, f"{text}: it shrank; run --update" if length < recorded else ""


def compare(listed, actual, present) -> tuple:
    """What --update must refuse, and what it settles, as one message an item.

    A new item is a move when a listed item of its kind is gone from the tree and was at least as
    long. Longest is matched with longest, so each departure accounts for one arrival at most.
    """
    refused, settled = [], []
    found = match_items(listed, actual, present)
    for item, record in found.items():
        refuse, message = _compare_matched(record, listed[record], item, actual[item])
        if message:
            (refused if refuse else settled).append(message)
    names = {_numbered(item)[0] for item in present}
    gone = {item for item in listed if _numbered(item)[0] not in names}
    for kind, limit in LIMITS.items():
        room = sorted((listed[item] for item in gone if item[0] == kind), reverse=True)
        new = sorted(((n, item[1]) for item, n in actual.items() if item[0] == kind and item not in found),
                     reverse=True)
        for length, key in new:
            text = f"{kind} {key}: not recorded, measured {length}"
            if room and room[0] >= length:
                room.pop(0)
                settled.append(f"{text}: it takes the place of an item that has gone; run --update")
            else:
                refused.append(f"{text}: over the limit of {limit}; shorten it or list it by hand")
    for item in set(listed) - set(found.values()):
        if item in gone:
            state = "no longer in the tree"
        elif item not in present:
            state = "fewer functions have this name now"
        elif item in actual:
            state = "another function of this name has this number now"
        else:
            state = f"now within the limit of {LIMITS[item[0]]} or excluded"
        settled.append(f"{item[0]} {item[1]}: recorded {listed[item]}, {state}; run --update")
    return sorted(refused), sorted(settled)


def write_baseline(path, notes, items) -> None:
    """Write the notes as they stand, then the items sorted by kind and key."""
    rows = [f"{kind} {length} {key}" for (kind, key), length in sorted(items.items())]
    with open(path, "w", encoding="utf-8", newline="\n") as out:
        out.write("\n".join(notes + rows) + "\n")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, epilog=RULES, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=HERE.parent, help="the tree to measure (default: this repository)")
    parser.add_argument("--baseline", type=Path, default=HERE / "size-baseline.txt", help="the baseline file")
    parser.add_argument("--update", action="store_true", help="record what shrank, moved or went; never raises a number")
    args = parser.parse_args(argv)

    try:
        notes, excludes, listed = read_baseline(args.baseline)
        actual, present, read, faults = measure_tree(args.root, excludes, listed)
    except (OSError, UnicodeDecodeError, Unmeasurable) as err:
        faults = [str(err)]
    if faults:
        print("\n".join(f"size ratchet: {fault}" for fault in faults), file=sys.stderr)
        return 2

    refused, settled = compare(listed, actual, present)
    problems = refused if args.update else refused + settled
    if problems:
        print("\n".join(f"size ratchet: {problem}" for problem in problems), file=sys.stderr)
        if args.update:
            print("size ratchet: baseline not written", file=sys.stderr)
        return 1
    if args.update:
        write_baseline(args.baseline, notes, actual)
    held = sum(1 for kind, _key in actual if kind == "file")
    print(f"size ratchet: {'baseline written' if args.update else 'ok'}, {read} files read, "
          f"{held} files and {len(actual) - held} functions held at their recorded length")
    return 0


if __name__ == "__main__":
    sys.exit(main())
