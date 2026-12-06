"""Exercise the supplemental checker as an independently invoked command."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "tools" / "check_annotations.py"
FIXTURES = ROOT / "annotation_fixtures"


def run_checker(*paths: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECKER), *(str(path) for path in paths)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_valid_fixtures_skip_direct_signature_any() -> None:
    result = run_checker(FIXTURES / "valid")
    assert result.returncode == 0, result.stderr + result.stdout
    assert not result.stdout
    assert not result.stderr


def test_invalid_fixtures_report_every_forbidden_annotation() -> None:
    result = run_checker(FIXTURES / "invalid")
    assert result.returncode == 1
    assert not result.stderr
    lines = result.stdout.splitlines()
    assert len(lines) == 10
    assert sum("type object" in line for line in lines) == 5
    assert sum("type Any" in line for line in lines) == 5
    assert all("forbidden.py:" in line for line in lines)


def test_default_paths_exclude_fixtures(tmp_path: Path) -> None:
    for name in ("src", "tools", "tests", "annotation_fixtures/invalid"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "annotation_fixtures/invalid/bad.py").write_text(
        "value: object\n", encoding="utf-8"
    )
    result = subprocess.run(
        [sys.executable, str(CHECKER)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    (tmp_path / "src/bad.py").write_text("value: object\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(CHECKER)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "src/bad.py:1:" in result.stdout
    assert "annotation_fixtures" not in result.stdout


def test_missing_file_is_an_error(tmp_path: Path) -> None:
    result = run_checker(tmp_path / "missing.py")
    assert result.returncode == 2
    assert "not a Python file or directory" in result.stderr


def test_invalid_syntax_is_an_error(tmp_path: Path) -> None:
    bad = tmp_path / "bad.py"
    bad.write_text("def broken(\n", encoding="utf-8")
    result = run_checker(bad)
    assert result.returncode == 1
    assert str(bad) in result.stderr
