"""
High score persistence for Falliant.

Scores live in a per-user data directory so every launch shares one
leaderboard, regardless of the working directory the game started from.
Each mode keeps its own top-10 list.
"""

import json
import os
import shutil
import sys
import tempfile
import time
from typing import Dict, List, Optional, Tuple

from .constants import MODE_CLASSIC, MODE_MODERN

MAX_SCORES = 10


def default_scores_path() -> str:
    home = os.path.expanduser("~")
    if sys.platform == "darwin":
        base = os.path.join(home, "Library", "Application Support")
    elif os.name == "nt":
        base = os.environ.get("APPDATA", home)
    else:
        base = os.environ.get(
            "XDG_DATA_HOME", os.path.join(home, ".local", "share")
        )
    return os.path.join(base, "falliant", "high_scores.json")


class HighScores:
    """Loads, ranks, and saves per-mode high score lists."""

    def __init__(self, path: Optional[str] = None):
        self.path = path or default_scores_path()
        self.scores: Dict[str, List[dict]] = {MODE_CLASSIC: [], MODE_MODERN: []}
        self._load()

    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except OSError:
            return  # missing or unreadable: start empty, leave the file alone
        except ValueError:
            # Not JSON or not UTF-8 (JSONDecodeError and UnicodeDecodeError
            # are both ValueError). Keep a copy before a save replaces it.
            self._backup()
            return
        if isinstance(data, list):
            # Pre-2.0 format: a single list, from the classic-style rules
            data = {MODE_CLASSIC: data}
        if not isinstance(data, dict):
            self._backup()
            return
        damaged = False
        for mode in (MODE_CLASSIC, MODE_MODERN):
            entries = data.get(mode, [])
            if not isinstance(entries, list):
                damaged = True
                continue
            self.scores[mode], lost = self._sanitize(entries)
            damaged = damaged or lost
        if damaged:
            self._backup()

    def _backup(self):
        """Copy a damaged score file aside so the next save cannot erase it."""
        try:
            shutil.copyfile(self.path, self.path + ".bak")
        except OSError:
            pass

    @staticmethod
    def _is_int(value) -> bool:
        return isinstance(value, int) and not isinstance(value, bool)

    @classmethod
    def _clean_entry(cls, entry) -> Optional[dict]:
        """Return a well-typed copy of one entry, or None if it has no score."""
        if not isinstance(entry, dict) or not cls._is_int(entry.get("score")):
            return None
        if entry["score"] < 0:
            return None
        initials = entry.get("initials")
        if not isinstance(initials, str) or not initials.isprintable():
            initials = "---"
        level = entry.get("level")
        lines = entry.get("lines")
        date = entry.get("date")
        return {
            "initials": initials[:3] or "---",
            "score": entry["score"],
            "level": level if cls._is_int(level) else 0,
            "lines": lines if cls._is_int(lines) else 0,
            "date": date[:10] if isinstance(date, str) and date.isprintable() else "",
        }

    @classmethod
    def _sanitize(cls, entries: list) -> Tuple[List[dict], bool]:
        """Return the valid top entries and whether any stored value was lost.

        A value counts as lost when its entry is dropped or when a field the
        file did carry is replaced. A field the file never had (an older
        entry with no date) is filled in without counting.
        """
        valid = []
        lost = False
        for entry in entries:
            clean = cls._clean_entry(entry)
            if clean is None:
                lost = True
                continue
            if any(k in entry and entry[k] != v for k, v in clean.items()):
                lost = True
            valid.append(clean)
        valid.sort(key=lambda e: e["score"], reverse=True)
        return valid[:MAX_SCORES], lost

    def save(self):
        # Write a temp file beside the target and swap it in, so a crash or a
        # full disk mid-write leaves the previous scores intact.
        directory = os.path.dirname(self.path) or "."
        tmp_path = None
        try:
            os.makedirs(directory, exist_ok=True)
            fd, tmp_path = tempfile.mkstemp(
                dir=directory, prefix=".high_scores-", suffix=".tmp"
            )
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.scores, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, self.path)
        except OSError:
            # scores are a nicety; never crash the game over disk issues
            if tmp_path is not None:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

    def get(self, mode: str) -> List[dict]:
        return self.scores[mode]

    def best(self, mode: str) -> Optional[int]:
        entries = self.scores[mode]
        return entries[0]["score"] if entries else None

    def qualifies(self, mode: str, score: int) -> bool:
        if score <= 0:
            return False
        entries = self.scores[mode]
        return len(entries) < MAX_SCORES or score > entries[-1]["score"]

    def add(self, mode: str, initials: str, score: int, level: int, lines: int):
        self.scores[mode].append(
            {
                "initials": initials,
                "score": score,
                "level": level,
                "lines": lines,
                "date": time.strftime("%Y-%m-%d"),
            }
        )
        self.scores[mode].sort(key=lambda e: e["score"], reverse=True)
        del self.scores[mode][MAX_SCORES:]
        self.save()
