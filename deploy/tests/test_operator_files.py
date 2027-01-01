"""The operator-only files of a build: refused on the public listener, served on the private one.

deploy/served-files.txt classifies every file a build writes at its top level and directly in
products/. The refusal goes by name, so these tests hold the three places that carry the names
together: the list, the rule of the :8081 listener, and what engine/extract/build_portal.py writes.

The runtime tests run a real Caddy over the shipped :8080 and :8081 blocks. Without caddy on PATH they
skip, and the text tests still run.
"""
from __future__ import annotations

import http.client
import re
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_frontdoor_bridge import _brace_match, _free_port, _run_caddy, _stop, _wait_port  # noqa: E402

_REPO = Path(__file__).resolve().parents[2]
_CADDYFILE = _REPO / "deploy" / "docker" / "caddy" / "Caddyfile"
_LIST = _REPO / "deploy" / "served-files.txt"
_BUILDER = _REPO / "engine" / "extract" / "build_portal.py"

# Written out rather than read from the list, so that a name dropped from the list reds a test.
_OPERATOR = ("base_ids.json", "build_report.json", "qc_report.json", "products/qc_report.json",
             "products/survey_digests.json")
_NEIGHBOURS = ("build.json", "build_provenance.json", "manifest.json", "mtcat.json", "catalogue.json",
               "surveys.json", "coord_policy.json", "ts_access.json", "products/manifest.json",
               "products/catalogue.json", "products/demo/survey-metadata.json")


def _classes() -> dict[str, str]:
    """{path: class} from the list. A line that is neither a comment nor "<class> <path>" is an error,
    because the doctor matches whole lines and would read past it."""
    found: dict[str, str] = {}
    for line in _LIST.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        m = re.fullmatch(r"(operator|public) (\S+)", line)
        assert m, f"malformed line in {_LIST.name}: {line!r}"
        assert m[2] not in found, f"{m[2]} is listed twice"
        found[m[2]] = m[1]
    return found


def _listener(text: str, port: int) -> str:
    """The inner body of the `:<port> {` site block of the shipped Caddyfile."""
    m = re.search(rf"^:{port} \{{", text, re.MULTILINE)
    assert m, f"the Caddyfile must declare the :{port} listener"
    return _brace_match(text, m.start())[1:-1]


def _ask(port: int, path: str, method: str = "GET") -> tuple[int, list, bytes]:
    """Status, headers less the Date, and body. http.client sends the path as written, where urllib
    would tidy the spelling variants away."""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        c.request(method, path)
        r = c.getresponse()
        body = r.read()
        return r.status, sorted((k, v) for k, v in r.getheaders() if k != "Date"), body
    finally:
        c.close()


@pytest.fixture(scope="module")
def listeners(tmp_path_factory):
    """(public port, private port): both shipped listeners over one build that holds every file."""
    if shutil.which("caddy") is None:
        pytest.skip("caddy not on PATH to run the shipped listeners")
    td = tmp_path_factory.mktemp("listeners")
    portal, data = td / "portal", td / "data"
    portal.mkdir()
    (portal / "index.html").write_text("reader", encoding="utf-8")
    (portal / "404.html").write_text("the page for a missing file", encoding="utf-8")
    for name in (*_OPERATOR, *_NEIGHBOURS):
        (data / name).parent.mkdir(parents=True, exist_ok=True)
        (data / name).write_text(f'{{"file":"{name}"}}', encoding="utf-8")
    text = _CADDYFILE.read_text(encoding="utf-8")
    ports = {8081: _free_port(), 8080: _free_port()}
    cfg = "{\n\tadmin off\n\tauto_https off\n}\n"
    for shipped, port in ports.items():
        body = _listener(text, shipped).replace("/srv/portal", portal.as_posix())
        body = body.replace("/srv/data/current", data.as_posix()).replace("gateway:8000", "127.0.0.1:9")
        body = re.sub(r"output file \S+", f"output file {(td / 'access.json').as_posix()}", body)
        cfg += f":{port} {{\n{body}\n}}\n"
    proc = _run_caddy(cfg, td, "both")
    try:
        for port in ports.values():
            _wait_port(port)
        yield ports[8081], ports[8080]
    finally:
        _stop(proc)


@pytest.mark.parametrize("name", _OPERATOR)
def test_the_public_listener_answers_an_operator_file_as_a_missing_file(listeners, name):
    """Status, headers and body equal those of a file that does not exist beside it, for every method
    and for the spellings the file server resolves to the same file. FAILS IF any of them serves the
    file or answers in a way that tells it from a missing one."""
    public, _ = listeners
    missing = re.sub(r"[^/]+$", "no-such-file.json", name)
    for method in ("GET", "HEAD", "POST", "OPTIONS"):
        want = _ask(public, f"/data/{missing}", method)
        assert want[0] == 404
        for path in (f"/data/{name}", f"/data/{name}?x=1", f"/data/{name}/", f"/data/{name}/x",
                     f"/data//{name}", f"/data/./{name}", f"/data/products/../{name}",
                     f"/data/{name.replace('_', '%5F')}", f"/data/{name.upper()}"):
            assert _ask(public, path, method) == want, (method, path)


@pytest.mark.parametrize("name", _OPERATOR)
def test_the_private_listener_serves_an_operator_file(listeners, name):
    """The curator workbench reads the build report and the base ids over HTTP here. FAILS IF the
    refusal reaches :8080."""
    _, private = listeners
    status, _headers, body = _ask(private, f"/data/{name}")
    assert (status, body) == (200, f'{{"file":"{name}"}}'.encode())


@pytest.mark.parametrize("name", _NEIGHBOURS)
def test_both_listeners_serve_the_public_neighbours(listeners, name):
    for port in listeners:
        status, _headers, body = _ask(port, f"/data/{name}")
        assert (status, body) == (200, f'{{"file":"{name}"}}'.encode()), port


def test_the_rule_and_the_list_name_the_same_files():
    """The Caddyfile cannot read the list, so the names are written in both. FAILS IF a name is in one
    and not the other, if the rule leaves the :8081 /data block, or if :8080 gains it."""
    listed = {name for name, cls in _classes().items() if cls == "operator"}
    assert listed == set(_OPERATOR)
    text = _CADDYFILE.read_text(encoding="utf-8")
    body = _listener(text, 8081)
    block = _brace_match(body, body.index("\thandle_path /data/* {"))
    rule = re.search(r"^\t\t@operatorOnly path (.+)$", block, re.MULTILINE)
    assert rule, "the :8081 /data block must carry the @operatorOnly rule"
    assert sorted(rule[1].split()) == sorted(p for n in listed for p in (f"/{n}", f"/{n}/*"))
    assert re.search(r"^\t\terror @operatorOnly 404$", block, re.MULTILINE)
    assert "operatorOnly" not in _listener(text, 8080)


def test_the_list_holds_exactly_the_files_the_build_writes():
    """Reads the source for every quoted name joined to one of the folder variables `out`, `prod` and
    `_pdir`, by `/` or by `joinpath`, in either kind of quote. A dotted name counts whatever is done with
    the path, and a name without a dot counts when it is written directly. FAILS IF one is not classified,
    or the list names one the build does not write. A computed name, a folder held in another variable and
    a write in another module are not seen: the box doctor catches those."""
    src = _BUILDER.read_text(encoding="utf-8")
    joined = re.finditer(r"""\b(out|prod|_pdir)(?:\s*/\s*|\.joinpath\(\s*)(["'])([^"'/]+)\2(\)\.write_)?""", src)
    named = {("" if m[1] == "out" else "products/") + m[3] for m in joined if "." in m[3] or m[4]}
    assert set(_classes()) == named
