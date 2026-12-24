"""
Tests for the frame step: input routing plus the game clock.

The curses screen and the renderer are replaced with stand-ins, so these
run without a terminal.
"""

import curses

import pytest

import falliant.ui as ui_module
from falliant.constants import BOARD_HEIGHT, MODE_MODERN
from falliant.scores import HighScores
from falliant.ui import STATE_ENTER_INITIALS, STATE_GAME, STATE_MENU, GameUI

FRAME = 1.0 / 60


class FakeScreen:
    def __init__(self):
        self.typed = []

    def type(self, text):
        self.typed += [ord(char) for char in text]

    def getch(self):
        return self.typed.pop(0) if self.typed else -1

    def nodelay(self, flag):
        pass

    def keypad(self, flag):
        pass


@pytest.fixture
def ui(tmp_path, monkeypatch):
    monkeypatch.setattr(ui_module.curses, "curs_set", lambda visibility: None)
    monkeypatch.setattr(ui_module, "GameRenderer", lambda stdscr: None)
    monkeypatch.setattr(
        ui_module, "HighScores", lambda: HighScores(path=str(tmp_path / "scores.json"))
    )
    return GameUI(FakeScreen())


def start_game(ui):
    ui.mode = MODE_MODERN
    ui._start_game()
    assert ui.state == STATE_GAME
    return ui.game


def stack_to_the_spawn_rows(game):
    """Fill the middle columns to the top, spawn rows included.

    Every piece spawns inside these columns, so whichever piece the
    randomizer deals next cannot enter and the game ends on the next lock.
    No row is complete, so nothing clears.
    """
    for y in range(BOARD_HEIGHT):
        for x in range(3, 7):
            game.board[y][x] = 1


def test_hard_drop_top_out_still_offers_initials_entry(ui):
    game = start_game(ui)
    stack_to_the_spawn_rows(game)
    game.score = 500

    ui._step([ord(" ")], FRAME)
    assert game.game_over, "the hard drop should lock and block the next spawn"
    assert ui.game_over_qualifies

    ui._step([ord("x")], FRAME)
    assert ui.state == STATE_ENTER_INITIALS
    assert ui.pending["score"] == game.score


def test_clock_top_out_offers_initials_entry(ui):
    game = start_game(ui)
    stack_to_the_spawn_rows(game)
    game.score = 500

    for _ in range(600):
        ui._step([], FRAME)
        if game.game_over:
            break
    assert game.game_over
    assert ui.game_over_qualifies


def test_zero_score_game_over_returns_to_menu(ui):
    game = start_game(ui)
    stack_to_the_spawn_rows(game)

    ui._step([ord(" ")], FRAME)
    assert game.game_over
    # a hard drop of zero rows scores nothing
    assert game.score == 0
    assert not ui.game_over_qualifies

    ui._step([ord("x")], FRAME)
    assert ui.state == STATE_MENU


def test_new_game_after_a_qualifying_game_starts_clean(ui):
    game = start_game(ui)
    stack_to_the_spawn_rows(game)
    game.score = 500
    ui._step([ord(" ")], FRAME)
    assert ui.game_over_qualifies

    second = start_game(ui)
    assert second is not game
    ui._step([], FRAME)
    assert not second.game_over
    assert not ui.game_over_qualifies


def test_first_hard_drop_is_not_swallowed_by_the_cooldown(ui, monkeypatch):
    # Some platforms start the monotonic clock near zero for each process.
    monkeypatch.setattr(ui_module.time, "monotonic", lambda: 0.01)
    game = start_game(ui)
    stack_to_the_spawn_rows(game)

    ui._step([ord(" ")], FRAME)
    assert game.game_over


def test_a_quit_key_right_after_the_last_drop_keeps_the_high_score(ui):
    game = start_game(ui)
    stack_to_the_spawn_rows(game)
    game.score = 500

    ui._step([ord(" "), ord("q")], FRAME)
    assert game.game_over
    assert ui.state == STATE_GAME, "q asked to quit a game that was already over"
    assert ui.game_over_qualifies


@pytest.mark.parametrize("start", ["\x1b[", "\x1bO"])
def test_raw_arrow_keys_are_arrow_keys(ui, start):
    ui.stdscr.type("".join(start + letter for letter in "ABCD"))
    assert ui._read_keys() == [
        curses.KEY_UP,
        curses.KEY_DOWN,
        curses.KEY_RIGHT,
        curses.KEY_LEFT,
    ]


def test_a_burst_of_keys_does_not_split_a_raw_arrow_key(ui):
    limit = ui_module.MAX_KEYS_PER_FRAME
    ui.stdscr.type("s" * (limit - 1) + "\x1b[A")
    assert ui._read_keys() == [ord("s")] * (limit - 1) + [curses.KEY_UP]


@pytest.mark.parametrize("text", ["\x1b", "\x1bA", "[A", "OA", "\x1b[Z"])
def test_other_keys_are_not_taken_for_raw_arrow_keys(ui, text):
    ui.stdscr.type(text)
    assert ui._read_keys() == [ord(char) for char in text]


def test_a_raw_arrow_key_does_not_discard_a_high_score(ui):
    start_game(ui).score = 500
    ui._begin_initials()

    ui.stdscr.type("\x1b[A")
    ui._step(ui._read_keys(), FRAME)
    assert ui.state == STATE_ENTER_INITIALS
    assert ui.initials == ["B", "A", "A"]
