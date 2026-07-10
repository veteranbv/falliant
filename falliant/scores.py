"""
High score persistence for Falliant.

Scores live in a per-user data directory so every launch shares one
leaderboard, regardless of the working directory the game started from.
Each mode keeps its own top-10 list.
"""

import json
import os
import sys
import time
from typing import Dict, List, Optional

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
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(data, list):
            # Pre-2.0 format: a single list, from the classic-style rules
            data = {MODE_CLASSIC: data}
        if not isinstance(data, dict):
            return
        for mode in (MODE_CLASSIC, MODE_MODERN):
            entries = data.get(mode, [])
            if isinstance(entries, list):
                self.scores[mode] = self._sanitize(entries)

    @staticmethod
    def _sanitize(entries: List[dict]) -> List[dict]:
        valid = [
            e
            for e in entries
            if isinstance(e, dict) and isinstance(e.get("score"), int)
        ]
        valid.sort(key=lambda e: e["score"], reverse=True)
        return valid[:MAX_SCORES]

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.scores, f, indent=2)
        except OSError:
            pass  # scores are a nicety; never crash the game over disk issues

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
