"""The size ratchet, driven through its command line over small trees made for each case."""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "size_ratchet.py"
HEAD = "# A comment that explains the list.\nexclude vendor/*\n"


def function(length, name="work", indent=""):
    """A Python function of exactly `length` code lines."""
    return f"{indent}def {name}():\n" + f"{indent}    x = 1\n" * (length - 1)


def shell_function(length, name="work"):
    """A shell function of exactly `length` code lines."""
    return f"{name}() {{\n" + "  echo x\n" * (length - 2) + "}\n"


class SizeRatchetCase(unittest.TestCase):
    """A tree with one source file inside its limits and a baseline that lists nothing."""

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name) / "tree"
        self.baseline = Path(scratch.name) / "size-baseline.txt"
        self.put("small.py", "x = 1\n")
        self.list_items()

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def list_items(self, *rows):
        self.baseline.write_text(HEAD + "".join(f"{row}\n" for row in rows), encoding="utf-8")

    def listed(self):
        text = self.baseline.read_text(encoding="utf-8")
        self.assertTrue(text.startswith(HEAD), text)
        return text[len(HEAD):].splitlines()

    def run_ratchet(self, *options):
        command = [sys.executable, str(SCRIPT), "--root", str(self.root), "--baseline", str(self.baseline), *options]
        done = subprocess.run(command, check=False, capture_output=True, text=True)
        self.assertNotIn("Traceback", done.stderr)
        return done.returncode, done.stdout + done.stderr

    def assert_run(self, status, *options, says=()):
        found, output = self.run_ratchet(*options)
        self.assertEqual(found, status, output)
        for words in says:
            self.assertIn(words, output)
        return output

    def assert_update_refused(self, *says):
        before = self.baseline.read_bytes()
        self.assert_run(1, "--update", says=[*says, "baseline not written"])
        self.assertEqual(self.baseline.read_bytes(), before)


class TheRule(SizeRatchetCase):

    def test_an_unchanged_tree_passes(self):
        self.put("a.py", function(120))
        self.list_items("func 120 a.py::work")
        self.assert_run(0, says=["0 files and 1 functions held"])
        self.assert_run(0, "--update")
        self.assertEqual(self.listed(), ["func 120 a.py::work"])

    def test_growth_fails_and_update_refuses_it(self):
        self.put("a.py", function(121))
        self.list_items("func 120 a.py::work")
        self.assert_run(1, says=["a.py::work", "recorded 120, measured 121", "it grew"])
        self.assert_update_refused("recorded 120, measured 121")

    def test_an_update_writes_nothing_when_one_item_grew_and_another_shrank(self):
        self.put("a.py", function(121))
        self.put("b.py", function(110))
        self.list_items("func 120 a.py::work", "func 120 b.py::work")
        self.assert_update_refused("a.py::work")

    def test_a_shrink_fails_until_the_update(self):
        self.put("a.py", function(115))
        self.list_items("func 120 a.py::work")
        self.assert_run(1, says=["recorded 120, measured 115", "run --update"])
        self.assert_run(0, "--update")
        self.assertEqual(self.listed(), ["func 115 a.py::work"])
        self.assert_run(0)

    def test_an_item_now_within_its_limit_fails_until_the_update_removes_it(self):
        self.put("a.py", function(100))
        self.list_items("func 120 a.py::work")
        self.assert_run(1, says=["a.py::work", "recorded 120", "run --update"])
        self.assert_run(0, "--update")
        self.assertEqual(self.listed(), [])
        self.assert_run(0)

    def test_a_number_raised_by_hand_passes(self):
        self.put("a.py", function(130))
        self.list_items("func 120 a.py::work")
        self.assert_run(1)
        self.list_items("func 130 a.py::work")
        self.assert_run(0)

    def test_a_renamed_function_passes_after_the_update(self):
        self.put("a.py", function(120, "new_name"))
        self.list_items("func 120 a.py::old_name")
        self.assert_run(1, says=["a.py::new_name", "takes the place", "run --update"])
        self.assert_run(0, "--update")
        self.assertEqual(self.listed(), ["func 120 a.py::new_name"])
        self.assert_run(0)

    def test_a_moved_file_passes_after_the_update(self):
        self.put("new/a.js", "x();\n" * 1600)
        self.list_items("file 1600 old/a.js")
        self.assert_run(1, says=["new/a.js", "run --update"])
        self.assert_run(0, "--update")
        self.assertEqual(self.listed(), ["file 1600 new/a.js"])
        self.assert_run(0)

    def test_a_move_that_grew_and_a_second_arrival_are_refused(self):
        self.list_items("func 120 a.py::old_name")
        self.put("a.py", function(121, "new_name"))
        self.assert_update_refused("a.py::new_name")
        self.put("a.py", function(120, "one") + function(101, "two"))
        self.assert_update_refused("a.py::two", "measured 101")

    def test_a_listed_item_still_in_the_tree_makes_no_room_for_a_new_one(self):
        self.put("a.py", function(120, "old") + function(101, "new"))
        self.list_items("func 120 a.py::old")
        self.assert_update_refused("a.py::new", "measured 101")

    def test_a_listed_function_cut_to_within_its_limit_makes_no_room_for_a_new_one(self):
        self.put("a.py", function(80, "old") + function(150, "new"))
        self.list_items("func 160 a.py::old")
        self.assert_run(1, says=["a.py::new: not recorded, measured 150: over the limit", "a.py::old: recorded 160"])
        self.assert_update_refused("a.py::new", "measured 150")
        self.put("a.py", function(80, "old"))
        self.assert_run(0, "--update")
        self.assertEqual(self.listed(), [])

    def test_a_listed_shell_function_cut_to_one_line_makes_no_room_for_a_new_one(self):
        self.put("a.sh", "old() { echo x; }\n" + shell_function(150, "new"))
        self.list_items("func 160 a.sh::old")
        self.assert_update_refused("a.sh::new", "measured 150")

    def test_a_listed_file_cut_to_within_its_limit_makes_no_room_for_a_new_one(self):
        self.put("old.js", "x();\n" * 1400)
        self.put("new.js", "x();\n" * 1550)
        self.list_items("file 1600 old.js")
        self.assert_update_refused("new.js", "measured 1550")

    def test_a_listed_item_in_an_excluded_file_makes_no_room_for_a_new_one(self):
        self.put("vendor/a.py", function(120, "old"))
        self.put("b.py", function(110, "new"))
        self.list_items("func 120 vendor/a.py::old")
        self.assert_update_refused("b.py::new", "measured 110")

    def test_a_file_that_has_gone_does_not_make_room_for_a_function(self):
        self.put("a.py", function(101))
        self.list_items("file 1600 old.js")
        self.assert_update_refused("a.py::work")

    def test_a_name_defined_twice_is_told_apart(self):
        self.put("a.py", function(101) + function(102))
        self.list_items("func 101 a.py::work", "func 102 a.py::work#2")
        self.assert_run(0)


class NamesakesInOneFile(SizeRatchetCase):
    """Functions of one name in one file, numbered from the second on by their place."""

    def test_the_first_of_two_long_namesakes_removed(self):
        self.put("a.py", function(102))
        self.list_items("func 101 a.py::work", "func 102 a.py::work#2")
        output = self.assert_run(1, says=[
            "a.py::work#2: recorded 102, measured 102: an earlier function of that name has gone or moved",
            "so it is now a.py::work; run --update",
            "a.py::work: recorded 101, another function of this name has this number now; run --update"])
        self.assertNotIn("grew", output)
        self.assertNotIn("no longer in the tree", output)
        self.assert_run(0, "--update")
        self.assertEqual(self.listed(), ["func 102 a.py::work"])
        self.assert_run(0)

    def test_the_second_of_two_long_namesakes_removed(self):
        self.put("a.py", function(101))
        self.list_items("func 101 a.py::work", "func 102 a.py::work#2")
        self.assert_run(1, says=["a.py::work#2: recorded 102, fewer functions have this name now; run --update"])
        self.assert_run(0, "--update")
        self.assertEqual(self.listed(), ["func 101 a.py::work"])
        self.assert_run(0)

    def test_a_third_long_namesake_is_refused_wherever_it_is_added(self):
        for lengths, arrival in (((101, 102, 103), "work#3"), ((103, 101, 102), "work"), ((101, 103, 102), "work#2")):
            with self.subTest(lengths=lengths):
                self.put("a.py", "".join(function(length) for length in lengths))
                self.list_items("func 101 a.py::work", "func 102 a.py::work#2")
                self.assert_update_refused(f"a.py::{arrival}: not recorded, measured 103: over the limit")

    def test_a_short_namesake_added_first_renumbers_the_others(self):
        self.put("a.py", function(5) + function(101) + function(102))
        self.list_items("func 101 a.py::work", "func 102 a.py::work#2")
        self.assert_run(1, says=["a.py::work: recorded 101, measured 101: another function of that name now comes "
                                 "before it, so it is now a.py::work#2; run --update"])
        self.assert_run(0, "--update")
        self.assertEqual(self.listed(), ["func 101 a.py::work#2", "func 102 a.py::work#3"])
        self.assert_run(0)

    def test_a_listed_namesake_that_moves_up_makes_no_room_for_an_unrelated_item(self):
        self.list_items("func 160 a.py::work#2")
        for length in (160, 80):
            with self.subTest(length=length):
                self.put("a.py", function(length) + function(150, "new"))
                self.assert_run(1, says=["a.py::new: not recorded, measured 150: over the limit"])
                self.assert_update_refused("a.py::new")
        self.put("a.py", function(160))
        self.assert_run(0, "--update")
        self.assertEqual(self.listed(), ["func 160 a.py::work"])

    def test_one_of_two_listed_namesakes_removed_makes_no_room_for_an_unrelated_item(self):
        self.list_items("func 160 a.py::work", "func 160 a.py::work#2")
        self.put("a.py", function(160) + function(150, "new"))
        self.assert_update_refused("a.py::new")

    def test_a_namesake_that_moves_up_may_shrink_and_may_not_grow(self):
        self.list_items("func 110 a.py::work", "func 130 a.py::work#2")
        self.put("a.py", function(131))
        self.assert_update_refused("a.py::work: recorded 110, measured 131: it grew")
        self.put("a.py", function(120))
        self.assert_run(1, says=["a.py::work#2: recorded 130, measured 120: an earlier function"])
        self.assert_run(0, "--update")
        self.assertEqual(self.listed(), ["func 120 a.py::work"])

    def test_a_short_namesake_may_not_grow_on_the_record_of_one_that_was_cut(self):
        self.list_items("func 160 a.py::work#2")
        self.put("a.py", function(150) + function(80))
        self.assert_update_refused("a.py::work: not recorded, measured 150")

    def test_two_namesakes_that_swap_places_are_not_said_to_be_fewer(self):
        self.list_items("func 120 a.py::work", "func 110 a.py::work#2")
        self.put("a.py", function(110) + function(80))
        self.assertNotIn("fewer", self.assert_run(1, says=["a.py::work#2: recorded 110, measured 110"]))

    def test_numbers_of_two_digits_are_taken_in_order(self):
        self.list_items("func 120 a.py::work#10", "func 110 a.py::work#9")
        self.put("a.py", function(5) * 7 + function(108) + function(108))
        self.assert_run(0, "--update")
        self.assertEqual(self.listed(), ["func 108 a.py::work#8", "func 108 a.py::work#9"])

    def test_namesakes_in_a_file_that_has_gone_still_make_room_for_the_move(self):
        self.list_items("func 101 a.py::work", "func 102 a.py::work#2")
        self.put("b.py", function(101) + function(102))
        self.assert_run(0, "--update")
        self.assertEqual(self.listed(), ["func 101 b.py::work", "func 102 b.py::work#2"])

    def test_shell_namesakes_are_renumbered_too(self):
        self.list_items("func 160 a.sh::work#2")
        self.put("a.sh", shell_function(160))
        self.assert_run(0, "--update")
        self.assertEqual(self.listed(), ["func 160 a.sh::work"])


class WhatIsCounted(SizeRatchetCase):

    def test_a_function_of_100_lines_passes_and_one_of_101_fails(self):
        self.put("a.py", function(100))
        self.assert_run(0)
        self.put("a.py", function(101))
        self.assert_run(1, says=["a.py::work", "not recorded, measured 101", "limit of 100"])
        self.assert_update_refused("a.py::work")

    def test_docstrings_comments_and_blank_lines_do_not_count(self):
        quiet = '    """Summary.\n\n    More.\n    """\n' + "    # reason\n\n" * 200
        self.put("a.py", '"""Module.\n' + "words\n" * 1600 + '"""\n'
                 + function(1) + quiet + "    x = 1  # code with a comment\n" * 99)
        self.assert_run(0)
        self.put("a.py", function(1) + quiet + "    x = 1  # code with a comment\n" * 100)
        self.assert_run(1, says=["measured 101"])

    def test_a_string_that_is_not_a_docstring_counts_and_its_hash_lines_are_code(self):
        self.put("a.py", function(2) + '    y = """\n' + "# text\n\n" * 97 + '"""\n')
        self.assert_run(1, says=["measured 101"])

    def test_a_line_shared_by_code_and_a_docstring_counts(self):
        body = "".join(f'def f{n}(): "Summary."\n' for n in range(1501))
        self.put("a.py", body)
        self.assert_run(1, says=["file a.py", "measured 1501"])

    def test_nested_functions_and_methods_count_in_their_parent_and_in_their_own_right(self):
        self.put("a.py", "class Box:\n    def outer(self):\n" + function(101, "inner", "        "))
        output = self.assert_run(1, says=["a.py::Box.outer: ", "measured 102", "a.py::Box.outer.inner: "])
        self.assertIn("measured 101", output)

    def test_a_decorator_is_outside_the_function(self):
        self.put("a.py", "@wrap\n" + function(100))
        self.assert_run(0)

    def test_a_python_file_is_held_to_1500_code_lines(self):
        self.put("a.py", "# reason\n\n" + "x = 1\n" * 1500)
        self.assert_run(0)
        self.put("a.py", "x = 1\n" * 1501)
        self.assert_run(1, says=["file a.py", "measured 1501", "limit of 1500"])

    def test_test_code_is_held_to_the_function_limit_only(self):
        long = "x = 1\n" * 1501
        for name in ("tests/a.py", "test/a.py", "deep/tests/more/a.py", "test_a.py", "a_test.py", "conftest.py"):
            self.put(name, long)
        self.put("a_test.js", "x();\n" * 1501)
        self.put("a.test.js", "x();\n" * 1501)
        self.assert_run(0)
        self.put("tests/a.py", function(101))
        self.assert_run(1, says=["tests/a.py::work"])

    def test_other_source_files_are_held_by_their_filled_lines(self):
        for name in ("a.js", "a.mjs", "a.css", "a.html", "a.sh"):
            with self.subTest(name=name):
                self.put(name, "\n# x\n" * 1500)
                self.assert_run(0)
                self.put(name, "\n# x\n" * 1501)
                self.assert_run(1, says=[f"file {name}", "measured 1501"])
                (self.root / name).unlink()

    def test_files_of_other_kinds_are_not_read(self):
        self.put("data.json", "1\n" * 1600)
        self.assert_run(0)


class ShellFunctions(SizeRatchetCase):

    def test_a_shell_function_is_held_to_100_lines(self):
        self.put("a.sh", "#!/bin/sh\n" + shell_function(100))
        self.assert_run(0)
        self.put("a.sh", "#!/bin/sh\n" + shell_function(101))
        self.assert_run(1, says=["func a.sh::work", "measured 101"])

    def test_blank_and_comment_lines_do_not_count_and_a_here_document_does(self):
        self.put("a.sh", "work() {\n" + "  # reason\n\n" * 200 + "  cat <<'EOF'\n"
                 + "# text\n}\n" * 48 + "EOF\n}\n")
        self.assert_run(0)
        self.put("a.sh", "work() {\n  cat <<'EOF'\n" + "# text\n}\n" * 48 + "EOF\n  :\n}\n")
        self.assert_run(1, says=["measured 101"])

    def test_a_one_line_function_does_not_hide_the_next(self):
        self.put("a.sh", 'log() { echo "$*"; }\n' + shell_function(101))
        self.assert_run(1, says=["a.sh::work"])

    def test_a_body_that_opens_on_the_header_line_is_not_taken_for_one_line(self):
        self.put("a.sh", "work() { x=${y}\n" + "  echo x\n" * 200 + "}\n")
        self.assert_run(2, says=["a.sh", "function header not understood"])

    def test_a_function_that_never_closes_exits_2(self):
        self.put("a.sh", "work() {\n  echo x\n")
        self.assert_run(2, says=["a.sh", "never closed"])


    def test_a_function_whose_end_cannot_be_told_exits_2(self):
        body = "  echo x\n" * 200
        awk = "  awk '\n/x/ {\n  n++\n}\n' file\n"
        shapes = {
            "a brace that ends a quoted program": "work() {\n" + awk + body + "}\n",
            "the same, and a last line that ends the function": "work() {\n" + awk + body + "  echo x; }\n",
            "a brace that ends an inner group": "work() {\n{\n  :\n}\n" + body + "}\n",
            "an inner group on the header line": "work() { { :; }\n" + body + "}\n",
            "a parenthesis that ends an inner subshell": "work() (\n(\n  :\n)\n" + body + ")\n",
            "a header after other text": "true; work() {\n" + body + "}\n",
            "a header after other text, its brace below": "true; work()\n{\n" + body + "}\n",
            "a keyword header after other text": "true; function work {\n" + body + "}\n",
            "a here-document opened inside quotes": 'echo "cat <<EOF"\n' + shell_function(200) + "cat <<EOF\nEOF\n",
            "a here-document opened inside a comment": ": # see <<EOF\n" + shell_function(200) + "cat <<EOF\nEOF\n",
        }
        for shape, text in shapes.items():
            with self.subTest(shape=shape):
                self.put("a.sh", text)
                self.assert_run(2, says=["a.sh: cannot be measured: line "])

    def test_an_indented_header_after_other_text_exits_2_and_names_its_line(self):
        body = "    echo x\n" * 200
        shapes = {
            "after a command": "  true; work() {\n" + body + "  }\n",
            "after a tab and a command": "\ttrue; work() {\n" + body + "\t}\n",
            "its brace below": "  true; work()\n  {\n" + body + "  }\n",
            "a subshell body": "  true; work() (\n" + body + "  )\n",
            "a keyword header": "  true; function work {\n" + body + "  }\n",
            "a keyword header with parentheses": "  true; function work() {\n" + body + "  }\n",
            "a keyword header with parentheses, its brace below": "  true; function work()\n  {\n" + body + "  }\n",
            "after a one-line function": "  log() { :; }; work() {\n" + body + "  }\n",
            "after a one-line keyword function": "  function log() { :; }; work() { :; }\n",
        }
        for shape, text in shapes.items():
            for place, script in (("indented", text), ("unindented", text.lstrip())):
                with self.subTest(shape=shape, place=place):
                    self.put("a.sh", "if true; then\n" + script + "fi\n")
                    self.assert_run(2, says=["a.sh: cannot be measured: line 2: "])

    def test_an_indented_line_that_only_looks_like_a_header_is_accepted(self):
        program = "    state = read()\n    if state: state = state.strip()\n"
        shapes = {
            "a here-document": "  python3 - <<'EOF'\n" + program + "    state = (state or 1).lower()\n    true; work() {\nEOF\n",
            "a here-document that strips tabs": "\tpython3 - <<-EOF\n" + program + "\tEOF\n",
            "a quoted program": '  python3 -c "\n' + program + '"\n',
            "a one-line function": "  log() { echo x; }\n",
            "a one-line keyword function": "  function log() { echo x; }\n",
            "quoted text": "  echo 'true; work() {'\n",
            "a comment": "  true  # then work() {\n",
        }
        for shape, text in shapes.items():
            with self.subTest(shape=shape):
                self.put("a.sh", "if true; then\n" + text + "fi\n" + shell_function(101))
                self.assert_run(1, says=["a.sh::work", "measured 101"])

    def test_every_here_document_opened_on_a_line_is_read(self):
        self.put("a.sh", "work() {\n  paste <<A - <<'B'\n}\nA\n}\nB\n" + "  echo x\n" * 200 + "}\n")
        self.assert_run(1, says=["a.sh::work", "measured 207"])

    def test_a_here_document_inside_a_quoted_substitution_is_read(self):
        self.put("a.sh", "work() {\n  x=\"$(a='$1' \"$2\" - \"$(b \"c\")\" <<'EOF'\n}\nEOF\n)\"\n" + "  echo x\n" * 200 + "}\n")
        self.assert_run(1, says=["a.sh::work", "measured 206"])

    def test_braces_that_belong_to_no_function_are_accepted(self):
        self.put("a.sh", "{\n  :\n} | sort\ntrue || {\n  echo ${x:-${y}}\n}\nawk '\n/x/ {\n  n++\n}\n' file\n"
                         "x=$(\n  :\n)\necho '}' \"{\"\ncat <<EOF\n}\nEOF\n" + shell_function(101))
        self.assert_run(1, says=["a.sh::work", "measured 101"])


class WhatIsRead(SizeRatchetCase):

    def test_a_syntax_error_exits_2_and_the_update_writes_nothing(self):
        self.put("a.py", "def (:\n")
        self.list_items("func 120 a.py::work")
        self.assert_run(2, says=["a.py", "line 1"])
        self.assert_run(2, "--update")
        self.assertEqual(self.listed(), ["func 120 a.py::work"])

    def test_an_expression_too_deep_to_read_exits_2(self):
        self.put("a.py", "x = 1" + "+1" * 1100 + "\n")
        self.assert_run(2, says=["a.py: cannot be measured"])

    def test_a_file_that_is_not_text_exits_2(self):
        self.put("a.js", "")
        (self.root / "a.js").write_bytes(b"\xff\xfe\x00")
        self.assert_run(2, says=["a.js", "cannot be measured"])

    def test_an_excluded_path_is_not_read(self):
        self.put("vendor/deep/a.py", "def (:\n")
        self.assert_run(0, says=["1 files read"])

    def test_an_empty_tree_exits_2(self):
        (self.root / "small.py").unlink()
        self.assert_run(2, says=["no source file found"])

    def test_a_usage_error_or_a_bad_baseline_exits_2(self):
        self.assert_run(2, "--no-such-option")
        for rows in (["func many a.py::work"], ["func 120"], ["exclude"], ["func 120 a.py::f", "func 121 a.py::f"]):
            with self.subTest(rows=rows):
                self.list_items(*rows)
                self.assert_run(2, says=["size-baseline.txt:"])
        self.baseline.unlink()
        self.assert_run(2, says=["size-baseline.txt"])

    def test_a_checkout_reads_tracked_and_new_files_and_not_ignored_ones(self):
        def git(*command):
            subprocess.run(["git", "-C", str(self.root), *command], check=True, capture_output=True)

        git("init", "-q")
        self.put(".gitignore", "ignored/\n")
        self.put("ignored/a.py", function(101))
        self.put("tracked.py", function(101))
        self.put("deleted.py", function(101))
        git("add", "tracked.py", "deleted.py", ".gitignore")
        (self.root / "deleted.py").unlink()
        self.put("new.py", function(101))
        output = self.assert_run(1)
        self.assertEqual(re.findall(r"func (\S+)::work", output), ["new.py", "tracked.py"])


class TheHelpText(SizeRatchetCase):

    def test_it_says_a_number_is_raised_by_hand(self):
        output = " ".join(self.assert_run(0, "--help").split())
        self.assertIn("To let an item grow, raise its number in the baseline by hand", output)

    def test_it_states_what_the_check_does_not_hold(self):
        output = " ".join(self.assert_run(0, "--help").split())
        for words in ("a long lambda, a class body and module-level code are not functions",
                      "held only by the file limit",
                      "read by their header line and closing brace",
                      "a script whose function ends cannot be told is refused, not skipped"):
            self.assertIn(words, output)

    def test_it_states_how_namesakes_are_numbered(self):
        output = " ".join(self.assert_run(0, "--help").split())
        self.assertIn("A listed function is in the tree while any function of its name is measured in its file", output)


if __name__ == "__main__":
    unittest.main()
