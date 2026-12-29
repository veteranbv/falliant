"""
Tests for high score persistence.
"""

import json
import multiprocessing
import os

import pytest

from falliant.constants import MODE_CLASSIC, MODE_MODERN
from falliant.scores import MAX_SCORES, HighScores, default_scores_path


def make_scores(tmp_path):
    return HighScores(path=str(tmp_path / "scores.json"))


def test_empty_scores_qualify_any_positive_score(tmp_path):
    scores = make_scores(tmp_path)
    assert scores.qualifies(MODE_MODERN, 1)
    assert not scores.qualifies(MODE_MODERN, 0)


def test_add_and_reload_round_trip(tmp_path):
    scores = make_scores(tmp_path)
    scores.add(MODE_MODERN, "HNK", 5000, 3, 22)
    reloaded = HighScores(path=scores.path)
    entries = reloaded.get(MODE_MODERN)
    assert len(entries) == 1
    assert entries[0]["initials"] == "HNK"
    assert entries[0]["score"] == 5000
    assert reloaded.get(MODE_CLASSIC) == []


def test_scores_sorted_and_trimmed_to_top_ten(tmp_path):
    scores = make_scores(tmp_path)
    for i in range(12):
        scores.add(MODE_CLASSIC, "AAA", i * 100, 1, i)
    entries = scores.get(MODE_CLASSIC)
    assert len(entries) == MAX_SCORES
    assert entries[0]["score"] == 1100
    assert entries[-1]["score"] == 200
    assert not scores.qualifies(MODE_CLASSIC, 200)
    assert scores.qualifies(MODE_CLASSIC, 201)


def test_modes_keep_separate_leaderboards(tmp_path):
    scores = make_scores(tmp_path)
    scores.add(MODE_CLASSIC, "NES", 100, 0, 2)
    scores.add(MODE_MODERN, "SRS", 900, 1, 4)
    assert scores.best(MODE_CLASSIC) == 100
    assert scores.best(MODE_MODERN) == 900


def test_legacy_single_list_migrates_to_classic(tmp_path):
    path = tmp_path / "scores.json"
    legacy = [
        {
            "initials": "OLD",
            "score": 4300,
            "level": 4,
            "lines": 31,
            "date": "2025-01-01",
        },
        {"initials": "ODR", "score": 100, "level": 1, "lines": 2, "date": "2025-01-02"},
    ]
    path.write_text(json.dumps(legacy), encoding="utf-8")
    scores = HighScores(path=str(path))
    assert scores.best(MODE_CLASSIC) == 4300
    assert len(scores.get(MODE_CLASSIC)) == 2
    assert scores.get(MODE_MODERN) == []


def test_corrupt_file_starts_fresh(tmp_path):
    path = tmp_path / "scores.json"
    path.write_text("{not json", encoding="utf-8")
    scores = HighScores(path=str(path))
    assert scores.get(MODE_CLASSIC) == []
    assert scores.get(MODE_MODERN) == []


def test_missing_directory_created_on_save(tmp_path):
    path = tmp_path / "deep" / "nested" / "scores.json"
    scores = HighScores(path=str(path))
    scores.add(MODE_MODERN, "DIR", 300, 1, 3)
    assert HighScores(path=str(path)).best(MODE_MODERN) == 300


def test_invalid_utf8_file_starts_fresh_and_keeps_a_backup(tmp_path):
    path = tmp_path / "scores.json"
    raw = b'{"modern": [{"initials": "\xff\xfe", "score": 10}]}'
    path.write_bytes(raw)
    scores = HighScores(path=str(path))
    assert scores.get(MODE_CLASSIC) == []
    assert scores.get(MODE_MODERN) == []
    assert (tmp_path / "scores.json.bak").read_bytes() == raw


def test_truncated_file_is_backed_up_before_a_save_replaces_it(tmp_path):
    path = tmp_path / "scores.json"
    truncated = '{"modern": [{"initials": "HNK", "score": 9000, "lev'
    path.write_text(truncated, encoding="utf-8")
    scores = HighScores(path=str(path))
    scores.add(MODE_MODERN, "NEW", 100, 1, 1)
    assert (tmp_path / "scores.json.bak").read_text(encoding="utf-8") == truncated
    assert HighScores(path=str(path)).best(MODE_MODERN) == 100


def test_wrong_top_level_type_is_backed_up(tmp_path):
    path = tmp_path / "scores.json"
    path.write_text('"just a string"', encoding="utf-8")
    scores = HighScores(path=str(path))
    assert scores.get(MODE_MODERN) == []
    assert (tmp_path / "scores.json.bak").exists()


def test_wrong_typed_fields_are_repaired(tmp_path):
    path = tmp_path / "scores.json"
    data = {
        MODE_MODERN: [
            {"initials": 123, "score": 500, "level": None, "lines": "9", "date": 7},
            {"initials": "TOOLONG", "score": 400, "level": 2, "lines": 8},
            {"initials": "OK\x1b", "score": 300, "level": True, "lines": 1},
        ]
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    entries = HighScores(path=str(path)).get(MODE_MODERN)
    assert entries == [
        {"initials": "---", "score": 500, "level": 0, "lines": 0, "date": ""},
        {"initials": "TOO", "score": 400, "level": 2, "lines": 8, "date": ""},
        {"initials": "---", "score": 300, "level": 0, "lines": 1, "date": ""},
    ]
    for entry in entries:
        # the shapes renderer.draw_high_scores formats
        rendered = f"{entry['score']:>8}{entry['level']:>5}{entry['lines']:>5}"
        assert len(rendered) == 18
        assert isinstance(entry["initials"] + entry["date"], str)
    # the repaired values replace what the file held, so it is kept aside
    assert (
        json.loads((tmp_path / "scores.json.bak").read_text(encoding="utf-8")) == data
    )


def test_entries_missing_optional_fields_load_without_a_backup(tmp_path):
    path = tmp_path / "scores.json"
    data = {MODE_CLASSIC: [{"initials": "OLD", "score": 4300}]}
    path.write_text(json.dumps(data), encoding="utf-8")
    entries = HighScores(path=str(path)).get(MODE_CLASSIC)
    assert entries == [
        {"initials": "OLD", "score": 4300, "level": 0, "lines": 0, "date": ""}
    ]
    assert not (tmp_path / "scores.json.bak").exists()


def test_entries_without_a_usable_score_are_dropped_and_backed_up(tmp_path):
    path = tmp_path / "scores.json"
    data = {
        MODE_CLASSIC: [
            {
                "initials": "AAA",
                "score": 100,
                "level": 1,
                "lines": 2,
                "date": "2026-01-01",
            },
            {"initials": "BBB", "score": "900"},
            {"initials": "CCC", "score": True},
            {"initials": "DDD", "score": -5},
            "not an entry",
        ],
        MODE_MODERN: {"oops": 1},
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    scores = HighScores(path=str(path))
    assert [e["initials"] for e in scores.get(MODE_CLASSIC)] == ["AAA"]
    assert scores.get(MODE_MODERN) == []
    assert (
        json.loads((tmp_path / "scores.json.bak").read_text(encoding="utf-8")) == data
    )


def test_clean_file_gets_no_backup(tmp_path):
    scores = make_scores(tmp_path)
    scores.add(MODE_MODERN, "HNK", 5000, 3, 22)
    HighScores(path=scores.path)
    assert not (tmp_path / "scores.json.bak").exists()


def test_failed_save_keeps_the_previous_file(tmp_path, monkeypatch):
    scores = make_scores(tmp_path)
    scores.add(MODE_MODERN, "HNK", 5000, 3, 22)
    before = (tmp_path / "scores.json").read_bytes()

    def fail(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr("falliant.scores.json.dump", fail)
    scores.add(MODE_MODERN, "NEW", 9000, 5, 40)  # must not raise
    assert scores.save_error == "disk full"
    assert (tmp_path / "scores.json").read_bytes() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "scores.json",
        "scores.json.lock",
    ]


def test_a_failed_save_leaves_its_reason_until_one_works(tmp_path):
    in_the_way = tmp_path / "falliant"
    in_the_way.write_text("a file where the folder should be")
    scores = HighScores(path=str(in_the_way / "scores.json"))
    assert scores.save_error == ""
    scores.add(MODE_MODERN, "AAA", 100, 1, 0)
    with pytest.raises(OSError) as failure:
        os.makedirs(in_the_way, exist_ok=True)
    assert scores.save_error == failure.value.strerror

    in_the_way.unlink()
    scores.add(MODE_MODERN, "BBB", 200, 1, 0)
    assert scores.save_error == ""
    saved = HighScores(path=scores.path).get(MODE_MODERN)
    assert [entry["initials"] for entry in saved] == ["BBB", "AAA"]


def test_save_leaves_no_temp_files(tmp_path):
    scores = make_scores(tmp_path)
    for i in range(3):
        scores.add(MODE_CLASSIC, "AAA", 100 + i, 1, 1)
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "scores.json",
        "scores.json.lock",
    ]


def _second_writer(path, ready):
    scores = HighScores(path)
    ready.set()
    scores.add(MODE_MODERN, "TWO", 200, 1, 2)
    assert not scores.save_error


def test_overlapping_adds_preserve_both_scores(tmp_path, monkeypatch):
    first = make_scores(tmp_path)
    ctx = multiprocessing.get_context("spawn")
    ready = ctx.Event()
    second = ctx.Process(target=_second_writer, args=(first.path, ready))
    replace = os.replace
    blocked = False

    def paused_replace(src, dst):
        # Let the other game try to commit while the first still has stale JSON.
        nonlocal blocked
        second.start()
        assert ready.wait(10)
        second.join(0.5)
        blocked = second.is_alive()
        replace(src, dst)

    monkeypatch.setattr(os, "replace", paused_replace)
    try:
        first.add(MODE_MODERN, "ONE", 100, 1, 1)
        assert not first.save_error
        second.join(10)
        assert second.exitcode == 0
    finally:
        if second.is_alive():
            second.terminate()
            second.join(5)

    saved = make_scores(tmp_path).get(MODE_MODERN)
    assert [e["score"] for e in saved] == [200, 100]
    assert blocked


def test_save_exception_releases_lock(tmp_path, monkeypatch):
    scores = make_scores(tmp_path)

    def fail(*args, **kwargs):
        raise RuntimeError("unexpected write failure")

    with monkeypatch.context() as patch:
        patch.setattr("falliant.scores.json.dump", fail)
        with pytest.raises(RuntimeError, match="unexpected write failure"):
            scores.add(MODE_MODERN, "ONE", 100, 1, 1)

    # Probe without waiting so a leaked lock fails instead of hanging pytest.
    with (tmp_path / "scores.json.lock").open("r+b") as lock:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(lock, fcntl.LOCK_UN)


def test_direct_save_merges_another_games_score(tmp_path):
    stale = make_scores(tmp_path)
    make_scores(tmp_path).add(MODE_MODERN, "TWO", 200, 1, 2)
    stale.save()
    assert not stale.save_error
    assert make_scores(tmp_path).best(MODE_MODERN) == 200


@pytest.mark.skipif(os.name == "nt", reason="POSIX read-only flock fallback")
def test_readonly_lock_file_allows_save_and_preserves_inode(tmp_path):
    scores_path = tmp_path / "scores.json"
    lock_path = tmp_path / "scores.json.lock"
    lock_path.write_bytes(b"")
    lock_path.chmod(0o444)
    inode_before = lock_path.stat().st_ino
    try:
        scores = HighScores(path=str(scores_path))
        scores.add(MODE_MODERN, "ONE", 300, 1, 3)
        assert not scores.save_error
        assert lock_path.stat().st_ino == inode_before
        assert HighScores(path=str(scores_path)).best(MODE_MODERN) == 300
    finally:
        lock_path.chmod(0o644)


@pytest.mark.skipif(os.name == "nt", reason="POSIX fchown ownership handoff")
def test_elevated_lock_creation_transfers_ownership_to_dir_owner(tmp_path, monkeypatch):
    scores_path = tmp_path / "scores.json"
    fchown_calls = []
    real_stat = os.stat

    real_dir_stat = real_stat(tmp_path)

    class FakeDirStat:
        st_mode = real_dir_stat.st_mode
        st_uid = 1000
        st_gid = 1000

    def fake_stat(p, *args, **kwargs):
        if os.path.abspath(str(p)) == os.path.abspath(str(tmp_path)):
            return FakeDirStat()
        return real_stat(p, *args, **kwargs)

    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(os, "stat", fake_stat)
    monkeypatch.setattr(
        os, "fchown", lambda fd, uid, gid: fchown_calls.append((uid, gid))
    )

    scores = HighScores(path=str(scores_path))
    scores.add(MODE_MODERN, "ROOT", 400, 1, 4)
    assert not scores.save_error
    assert fchown_calls == [(1000, 1000)]


def test_two_running_games_keep_each_others_scores(tmp_path):
    first, second = make_scores(tmp_path), make_scores(tmp_path)
    second.add(MODE_MODERN, "TWO", 900, 2, 12)
    first.add(MODE_CLASSIC, "NES", 100, 0, 1)
    first.add(MODE_MODERN, "ONE", 500, 1, 4)
    saved = HighScores(path=first.path)
    assert [e["initials"] for e in saved.get(MODE_MODERN)] == ["TWO", "ONE"]
    assert [e["initials"] for e in saved.get(MODE_CLASSIC)] == ["NES"]


def test_a_score_whose_save_failed_is_in_the_next_save(tmp_path, monkeypatch):
    scores = make_scores(tmp_path)
    scores.add(MODE_MODERN, "ONE", 900, 2, 12)

    def fail(*args, **kwargs):
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr("falliant.scores.json.dump", fail)
        scores.add(MODE_CLASSIC, "NES", 100, 0, 1)
        scores.add(MODE_MODERN, "ONE", 900, 2, 12)  # the same result again
    scores.add(MODE_MODERN, "TWO", 500, 1, 4)
    saved = HighScores(path=scores.path)
    assert [e["initials"] for e in saved.get(MODE_MODERN)] == ["ONE", "ONE", "TWO"]
    assert [e["initials"] for e in saved.get(MODE_CLASSIC)] == ["NES"]


@pytest.fixture
def unreadable(tmp_path):
    """A score file that the player owns no read right on, in their own folder."""
    path = tmp_path / "scores.json"
    HighScores(path=str(path)).add(MODE_MODERN, "OLD", 9000, 5, 40)
    path.chmod(0)
    if os.name == "nt" or os.geteuid() == 0:
        pytest.skip("this account can read every file")
    return path


def test_an_unreadable_file_is_kept_before_a_save_replaces_it(unreadable):
    backup = unreadable.with_name("scores.json.bak")
    scores = HighScores(path=str(unreadable))
    assert scores.get(MODE_MODERN) == []
    assert not backup.exists(), "starting the game must leave the file alone"
    scores.add(MODE_MODERN, "NEW", 100, 1, 1)
    assert HighScores(path=str(unreadable)).best(MODE_MODERN) == 100
    backup.chmod(0o600)
    assert HighScores(path=str(backup)).best(MODE_MODERN) == 9000


def test_the_file_that_replaced_an_unreadable_one_is_not_moved(unreadable):
    scores = HighScores(path=str(unreadable))
    scores.add(MODE_MODERN, "NEW", 100, 1, 1)
    scores.save()
    scores.add(MODE_MODERN, "NEW", 200, 1, 2)
    backup = unreadable.with_name("scores.json.bak")
    backup.chmod(0o600)
    assert HighScores(path=str(backup)).best(MODE_MODERN) == 9000
    assert HighScores(path=str(unreadable)).best(MODE_MODERN) == 200


def test_a_file_that_became_readable_again_is_not_moved(unreadable):
    scores = HighScores(path=str(unreadable))
    unreadable.chmod(0o600)
    scores.add(MODE_MODERN, "NEW", 100, 1, 1)
    saved = HighScores(path=str(unreadable))
    assert [e["initials"] for e in saved.get(MODE_MODERN)] == ["OLD", "NEW"]
    assert not unreadable.with_name("scores.json.bak").exists()


def test_an_unreadable_file_that_cannot_be_moved_stays(unreadable, monkeypatch):
    def fail(*args):
        raise PermissionError("not allowed")

    scores = HighScores(path=str(unreadable))
    with monkeypatch.context() as patch:
        patch.setattr("falliant.scores.os.replace", fail)
        scores.add(MODE_MODERN, "NEW", 100, 1, 1)
    assert sorted(p.name for p in unreadable.parent.iterdir()) == [
        "scores.json",
        "scores.json.lock",
    ]
    unreadable.chmod(0o600)
    assert HighScores(path=str(unreadable)).best(MODE_MODERN) == 9000


def test_a_linked_score_file_stays_a_link(tmp_path):
    synced = tmp_path / "synced" / "scores.json"
    link = tmp_path / "scores.json"
    link.symlink_to(synced)
    HighScores(path=str(link)).add(MODE_MODERN, "HNK", 5000, 3, 22)
    assert link.is_symlink()
    assert HighScores(path=str(synced)).best(MODE_MODERN) == 5000


@pytest.mark.parametrize(
    ("value", "base"),
    [
        (None, "/home/player/.local/share"),
        ("", "/home/player/.local/share"),
        ("relative", "/home/player/.local/share"),
        ("/data", "/data"),
    ],
)
def test_only_an_absolute_xdg_data_home_is_used(monkeypatch, value, base):
    monkeypatch.setattr("falliant.scores.sys.platform", "linux")
    monkeypatch.setenv("HOME", "/home/player")
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    if value is not None:
        monkeypatch.setenv("XDG_DATA_HOME", value)
    assert default_scores_path() == f"{base}/falliant/high_scores.json"


def test_score_folder_on_windows_and_macos(monkeypatch):
    monkeypatch.setenv("HOME", "/home/player")
    monkeypatch.setenv("APPDATA", "/appdata")
    with monkeypatch.context() as patch:
        patch.setattr("falliant.scores.sys.platform", "win32")
        patch.setattr("falliant.scores.os.name", "nt")
        windows = default_scores_path()
    monkeypatch.setattr("falliant.scores.sys.platform", "darwin")
    macos = default_scores_path()
    assert windows == "/appdata/falliant/high_scores.json"
    assert macos == (
        "/home/player/Library/Application Support/falliant/high_scores.json"
    )
