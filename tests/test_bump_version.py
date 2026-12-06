"""The version bump edits one line. Commit 2bed76f rewrote the file."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "bump_version.py"


def _current_version(text: str) -> str:
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    assert match is not None
    return match.group(1)


def _run(tmp_path, monkeypatch, *args):
    original = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    target = tmp_path / "pyproject.toml"
    target.write_text(original, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return original, target.read_text(encoding="utf-8"), result


def test_print_reads_the_project_version(tmp_path, monkeypatch):
    original, _updated, result = _run(tmp_path, monkeypatch, "--print")
    assert result.stdout.strip() == _current_version(original)


def test_bump_changes_only_the_version_line(tmp_path, monkeypatch):
    original, updated, _result = _run(tmp_path, monkeypatch, "9.9.9")
    current = _current_version(original)
    old_lines = original.splitlines()
    new_lines = updated.splitlines()
    changed = [i for i, (a, b) in enumerate(zip(old_lines, new_lines)) if a != b]
    assert len(old_lines) == len(new_lines)
    assert changed == [old_lines.index(f'version = "{current}"')]
    assert new_lines[changed[0]] == 'version = "9.9.9"'


def test_rewriting_the_current_version_is_a_noop(tmp_path, monkeypatch):
    original = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    current = _current_version(original)
    original, updated, _result = _run(tmp_path, monkeypatch, current)
    assert updated == original
