"""
Falliant - a terminal-based block stacking game
"""

import os
import sys
from pathlib import Path

from .constants import GAME_NAME


def _version_in_project_table(text: str) -> str:
    section = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            continue
        if section != "project" or "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        if key != "version":
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            return value[1:-1]
        raise RuntimeError(
            "project.version in pyproject.toml must be a quoted string. "
            "That table is the only copy of the version."
        )
    raise RuntimeError(
        "pyproject.toml has no project.version. "
        "That table is the only copy of the version."
    )


def _is_falliant_project(text: str) -> bool:
    section = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            continue
        if section != "project" or "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        if key == "name":
            return value.strip("\"'") == "falliant"
    return False


def _package_version() -> str:
    # In a checkout the file beside the package is this project's own. Once
    # installed, that spot is site-packages, where a pyproject.toml would
    # belong to something else, so only a file that names this project counts.
    pyproject = Path(__file__).resolve().parent.parent / "pyproject.toml"
    try:
        text = pyproject.read_text(encoding="utf-8")
    except (OSError, ValueError):
        text = ""
    if _is_falliant_project(text):
        return _version_in_project_table(text)
    from importlib.metadata import version

    return version("falliant")


__version__ = _package_version()


def main():
    """Main entry point for the game."""
    # Must be set before curses initializes: gives ESC an instant response
    # instead of the default ~1 second escape-sequence wait
    os.environ.setdefault("ESCDELAY", "25")

    import curses

    from .ui import GameUI

    try:
        curses.wrapper(lambda stdscr: GameUI(stdscr).run())
        return 0
    except KeyboardInterrupt:
        return 130
    except curses.error as e:
        print(f"Terminal error: {e}")
        print(f"{GAME_NAME} needs a color terminal of at least 60x24.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
