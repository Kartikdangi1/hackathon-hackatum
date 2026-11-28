"""Runs the consultation-tree model test (web/case-tree.js) when node is available."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_case_tree_model():
    r = subprocess.run(["node", str(ROOT / "tests" / "case_tree.test.mjs")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
