"""Runs the add-survey.html pure-logic node test (parseEdi DMS-sign-bug detection, the
station-locations confirmation gate, and buildSurveyYaml coordinate_resolution + region).
Skips if Node is unavailable; CI installs Node (see .github/workflows/portal-ci.yml)."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TEST_JS = Path(__file__).resolve().parent / "add_survey_logic.test.js"
VALIDATOR = ROOT.parent / "gateway" / "tests" / "fixtures" / "vendored_validation" / "validate_survey.py"

# Runs the page's own slugValid over the slugs on stdin and prints its answers.
_PAGE_SLUG_VALID = r"""
const fs = require("fs"), os = require("os"), path = require("path");
const html = fs.readFileSync("add-survey.html", "utf8");
global.window = { AusmtDoiHarvest: require(path.resolve("src", "doi_harvest.js")) };
const block = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1])
  .find(b => b.includes("function buildSurveyYaml"));
const file = path.join(fs.mkdtempSync(path.join(os.tmpdir(), "ausmt-slug-")), "page.js");
fs.writeFileSync(file, block);
const page = require(file);
fs.rmSync(path.dirname(file), { recursive: true });
console.log(JSON.stringify(JSON.parse(fs.readFileSync(0, "utf8")).map(s => page.slugValid(s))));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not available")
def test_add_survey_logic():
    assert TEST_JS.exists(), "add_survey_logic.test.js missing"
    r = subprocess.run(["node", str(TEST_JS)], capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
    out = r.stdout + r.stderr
    assert r.returncode == 0, out
    assert "ALL PASSED" in out, out


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not available")
def test_the_page_and_the_validator_give_one_answer_on_a_slug(tmp_path):
    """FAILS IF the page admits a slug the validator refuses, or refuses one it admits."""
    slugs = ["alpha", "alpha-2", "a" * 40, "a" * 41, "Alpha", "alpha_2", "alpha.2", "-alpha", "alpha-", "alpha--2",
             "processing", "alpha-processing", "processing-alpha", "alpha-processing-2", "alpha-Processing",
             "reprocessing", "alpha-reprocessing", "processings", "processing2-alpha"]
    r = subprocess.run(["node", "-e", _PAGE_SLUG_VALID], input=json.dumps(slugs), capture_output=True, text=True,
                       encoding="utf-8", cwd=str(ROOT))
    assert r.returncode == 0, r.stderr
    page = dict(zip(slugs, json.loads(r.stdout), strict=True))

    # A folder per slug, numbered, because a disk that folds case cannot hold both spellings of a name.
    validator = {}
    for i, slug in enumerate(slugs):
        package = tmp_path / str(i) / slug
        package.mkdir(parents=True)
        (package / "survey.yaml").write_text(f"slug: {slug}\n", encoding="utf-8")
        report = tmp_path / f"{i}.json"
        subprocess.run([sys.executable, str(VALIDATOR), str(package), "--json", str(report)], capture_output=True,
                       check=False)
        items = json.loads(report.read_text(encoding="utf-8"))["items"]
        about = [it for it in items if it["message"].startswith(f"slug '{slug}'")]
        assert about, f"{slug}: the validator said nothing about the slug: {items}"
        # The length rule is a WARNING there and a block here, on the same slugs.
        validator[slug] = all(it["level"] == "PASS" for it in about)
    assert page == validator
