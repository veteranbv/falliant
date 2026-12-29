"""
High score persistence for Falliant.

Scores live in a per-user data directory so every launch shares one
leaderboard, regardless of the working directory the game started from.
Each mode keeps its own top-10 list.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from contextlib import contextmanager

from .constants import MODE_CLASSIC, MODE_MODERN

MAX_SCORES = 10


@contextmanager
def _open_score_lock(lock_path: str):
    if os.name == "nt":
        with open(lock_path, "a+b") as lock:
            yield lock
        return
    try:
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_APPEND, 0o666)
    except PermissionError:
        # An elevated run can leave a root-owned lock file behind. POSIX flock
        # works on a read-only descriptor without replacing the lock inode.
        fd = os.open(lock_path, os.O_RDONLY)
        mode = "rb"
    else:
        mode = "a+b"
        try:
            if hasattr(os, "geteuid") and os.geteuid() == 0:
                dir_stat = os.stat(os.path.dirname(lock_path) or ".")
                if dir_stat.st_uid != 0:
                    os.fchown(fd, dir_stat.st_uid, dir_stat.st_gid)
        except OSError:
            pass
    with os.fdopen(fd, mode) as lock:
        yield lock


@contextmanager
def _score_lock(path):
    # Keep the sibling in place. Replacing or removing it would let new
    # writers bypass waiters that already opened the old file.
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with _open_score_lock(path + ".lock") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)


def default_scores_path() -> str:
    home = os.path.expanduser("~")
    if sys.platform == "darwin":
        base = os.path.join(home, "Library", "Application Support")
    elif os.name == "nt":
        base = os.environ.get("APPDATA", home)
    else:
        # The XDG spec says to ignore a value that is empty or not absolute
        base = os.environ.get("XDG_DATA_HOME", "")
        if not os.path.isabs(base):
            base = os.path.join(home, ".local", "share")
    return os.path.join(base, "falliant", "high_scores.json")


class HighScores:
    """Loads, ranks, and saves per-mode high score lists."""

    def __init__(self, path: str | None = None):
        self.path = path or default_scores_path()
        self.scores: dict[str, list[dict]] = {MODE_CLASSIC: [], MODE_MODERN: []}
        self._unreadable = False
        self.save_error = ""  # why the last save failed
        self._load()

    def _load(self):
        self._unreadable = False
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except OSError:
            # Missing, or there but not readable, for example owned by root
            # after a run with sudo. Start empty. A save moves such a file aside.
            self._unreadable = os.path.isfile(self.path)
            return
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
    def _clean_entry(cls, entry) -> dict | None:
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
    def _sanitize(cls, entries: list) -> tuple[list[dict], bool]:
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
        return cls._top(valid), lost

    @staticmethod
    def _top(entries: list[dict]) -> list[dict]:
        return sorted(entries, key=lambda e: e["score"], reverse=True)[:MAX_SCORES]

    def _reload(self):
        """Take in the scores that another running game has saved meanwhile."""
        known = self.scores
        self.scores = {MODE_CLASSIC: [], MODE_MODERN: []}
        self._load()
        for mode, entries in known.items():
            # Keep what the file does not have: an earlier save may have failed.
            # Two games can end with the same result, so match one for one.
            saved = self.scores[mode]
            unmatched = list(saved)
            for entry in entries:
                if entry in unmatched:
                    unmatched.remove(entry)
                else:
                    saved.append(entry)
            self.scores[mode] = self._top(saved)

    def save(self, *, addition: tuple[str, dict] | None = None):
        """Merge disk scores before inserting a new result, even on a tie."""
        path = os.path.realpath(self.path)
        try:
            with _score_lock(path):
                self._reload()
                if addition is not None:
                    self._insert(*addition)
                    addition = None
                self._write(path)
        except OSError as error:
            # A failed lock must leave the score available for the next save.
            if addition is not None:
                self._insert(*addition)
            self.save_error = error.strerror or str(error)

    def _insert(self, mode, entry):
        self.scores[mode] = self._top(self.scores[mode] + [entry])

    def _write(self, path):
        # Write a temp file beside the target and swap it in, so a crash or a
        # full disk mid-write leaves the previous scores intact. If the path is
        # a link, swap the file it points to and leave the link alone.
        directory = os.path.dirname(path)
        tmp_path = None
        try:
            fd, tmp_path = tempfile.mkstemp(
                dir=directory, prefix=".high_scores-", suffix=".tmp"
            )
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.scores, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            if self._unreadable:
                # It cannot be copied, but the folder's owner can rename it
                os.replace(path, path + ".bak")
                self._unreadable = False
            os.replace(tmp_path, path)
            tmp_path = None
            self.save_error = ""
        finally:
            if tmp_path is not None:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

    def get(self, mode: str) -> list[dict]:
        return self.scores[mode]

    def best(self, mode: str) -> int | None:
        entries = self.scores[mode]
        return entries[0]["score"] if entries else None

    def qualifies(self, mode: str, score: int) -> bool:
        if score <= 0:
            return False
        entries = self.scores[mode]
        return len(entries) < MAX_SCORES or score > entries[-1]["score"]

    def add(self, mode: str, initials: str, score: int, level: int, lines: int):
        entry = {
            "initials": initials,
            "score": score,
            "level": level,
            "lines": lines,
            "date": time.strftime("%Y-%m-%d"),
        }
        self.save(addition=(mode, entry))
