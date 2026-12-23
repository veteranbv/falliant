"""The published version has one source: pyproject.toml."""

import re
from pathlib import Path

import falliant

ROOT = Path(__file__).resolve().parents[1]


def version_declared_in_pyproject(text: str) -> str:
    section = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line
            continue
        if section != "[project]":
            continue
        matched = re.fullmatch(r'version\s*=\s*["\']([^"\']+)["\']', line)
        if matched:
            return matched.group(1)
    raise AssertionError("pyproject.toml has no [project] version")


def test_package_version_matches_pyproject():
    declared = version_declared_in_pyproject(
        (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )
    assert falliant.__version__ == declared


def test_version_is_not_a_second_literal():
    source = (ROOT / "falliant" / "__init__.py").read_text(encoding="utf-8")
    assert not re.search(r"__version__\s*=\s*[\"']", source), (
        "Do not assign __version__ a string literal. "
        "pyproject.toml [project].version is the only copy, and "
        "falliant.__version__ reads that file. "
        "Commit 2bed76f bumped pyproject.toml to 1.0.2 and left "
        "__version__ at 0.1.0 until 65c7fda synced them by hand."
    )


def test_foreign_pyproject_beside_the_package_is_ignored(tmp_path, monkeypatch):
    # Installed, the package sits in site-packages. A pyproject.toml left
    # there by something else must not decide (or break) the version.
    package_dir = tmp_path / "falliant"
    package_dir.mkdir()
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "something-else"\n', encoding="utf-8"
    )
    monkeypatch.setattr(falliant, "__file__", str(package_dir / "__init__.py"))
    monkeypatch.setattr("importlib.metadata.version", lambda name: "9.9.9")
    assert falliant._package_version() == "9.9.9"


def test_unreadable_pyproject_beside_the_package_is_ignored(tmp_path, monkeypatch):
    package_dir = tmp_path / "falliant"
    package_dir.mkdir()
    (tmp_path / "pyproject.toml").write_bytes(b"\xff\xfe not utf-8")
    monkeypatch.setattr(falliant, "__file__", str(package_dir / "__init__.py"))
    monkeypatch.setattr("importlib.metadata.version", lambda name: "9.9.9")
    assert falliant._package_version() == "9.9.9"
