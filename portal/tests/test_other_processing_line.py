"""The survey drawer's one "Other processing" line.

The survey drawer links a survey that offers sets of other processing to the section of its survey
page that lists them, from the manifest's other_processing rows the drawer already loads. This boots
the REAL portal modules in jsdom (tools/other_processing_line_test.js) against a synthetic MANIFEST
and drives surveyOtherProcessingLine() and openSurvey(). It FAILS if:
- a survey with rows does not render exactly one line to /surveys/<slug>#other-processing;
- a survey with no row, a manifest without the list, or a manifest still in flight renders a line;
- opening the survey drawer requests anything beyond the manifest;
- a hostile slug is not HTML-escaped in the emitted markup.

Skips when Node or the jsdom dev-dependency is absent (CI runs `npm ci` in portal/ first)."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent                 # portal/
DRIVER = ROOT / "tools" / "other_processing_line_test.js"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not available")
def test_portal_other_processing_line():
    r = subprocess.run(["node", str(DRIVER)], cwd=str(ROOT), capture_output=True, text=True,
                       encoding="utf-8")
    if "Cannot find module 'jsdom'" in (r.stderr or ""):
        pytest.skip("jsdom not installed (run `npm ci` in portal/)")
    assert r.returncode == 0, f"driver failed:\nSTDOUT:\n{r.stdout}\nSTDERR:\n{r.stderr}"
    assert "OTHER PROCESSING LINE OK" in r.stdout, r.stdout
