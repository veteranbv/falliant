"""
Tests for high score persistence.
"""

import json

from falliant.constants import MODE_CLASSIC, MODE_MODERN
from falliant.scores import MAX_SCORES, HighScores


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
        {"initials": "OLD", "score": 4300, "level": 4, "lines": 31, "date": "2025-01-01"},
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
