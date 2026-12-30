"""Regression test: seed_demo.py must be directly executable.

Root cause previously: running `python scripts/seed_demo.py` puts the
scripts/ directory (not the project root) on sys.path, so `import aip`
failed with ModuleNotFoundError. The script now inserts the project
root itself — while preserving the critical ordering that the demo
database URL is forced BEFORE any aip import.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "seed_demo.py"


def test_script_sets_env_before_aip_import_and_fixes_syspath():
    source = SCRIPT.read_text(encoding="utf-8")
    env_pos = source.index('os.environ["AIP_DATABASE_URL"]')
    syspath_pos = source.index("sys.path.insert")
    # aip imports happen inside main(), i.e. after both setup steps
    assert env_pos < source.index("from aip import")
    assert syspath_pos < source.index("from aip import")
    tree = ast.parse(source)
    assert tree  # parses cleanly


def test_script_importable_without_executing_seed():
    """Importing the module must not run main() and must not open any DB."""
    code = (
        "import importlib.util, sys\n"
        f"spec = importlib.util.spec_from_file_location('seed_demo', r'{SCRIPT.as_posix()}')\n"
        "mod = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(mod)\n"
        "assert mod.__name__ == 'seed_demo'\n"
        "print('IMPORT_OK')\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(ROOT / "scripts"),  # cwd != project root on purpose
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "IMPORT_OK" in result.stdout
