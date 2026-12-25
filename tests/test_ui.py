"""
Tests for the frame step: input routing plus the game clock.

The curses screen and the renderer are replaced with stand-ins, so these
run without a terminal.
"""

import curses

import pytest

import falliant.ui as ui_module
from falliant.constants import (
    BOARD_HEIGHT,
    GAME_OVER_HOLD,
    LINE_CLEAR_DURATION,
    MODE_CLASSIC,
    MODE_MODERN,
)
from falliant.scores import HighScores
from falliant.ui import (
    MENU_LEVEL,
    MENU_MODE,
    MENU_QUIT,
    STATE_CONFIRM_QUIT,
    STATE_ENTER_INITIALS,
    STATE_GAME,
    STATE_HIGH_SCORES,
    STATE_MENU,
    GameUI,
)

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


class FakeRenderer:
    small = False

    def __init__(self, stdscr):
        pass

    def too_small(self):
        return self.small


@pytest.fixture
def ui(tmp_path, monkeypatch):
    monkeypatch.setattr(ui_module.curses, "curs_set", lambda visibility: None)
    monkeypatch.setattr(ui_module, "GameRenderer", FakeRenderer)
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

    ui._step([], GAME_OVER_HOLD)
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

    ui._step([], GAME_OVER_HOLD)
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


@pytest.mark.parametrize(
    ("text", "keys"), [("\x1b[A", [curses.KEY_UP]), ("\x1b[15;2~", [])]
)
def test_a_burst_of_keys_does_not_split_a_raw_key(ui, text, keys):
    limit = ui_module.MAX_KEYS_PER_FRAME
    ui.stdscr.type("s" * (limit - 1) + text + "a")
    assert ui._read_keys() == [ord("s")] * (limit - 1) + keys
    assert ui._read_keys() == [ord("a")]


@pytest.mark.parametrize("text", ["\x1b", "\x1bA", "[A", "OA", "\x1b\n"])
def test_other_keys_are_not_taken_for_raw_keys(ui, text):
    ui.stdscr.type(text)
    assert ui._read_keys() == [ord(char) for char in text]


UNKNOWN_KEYS = {
    "Shift+Left": "\x1b[1;2D",
    "Ctrl+Right": "\x1b[1;5C",
    "Shift+Delete": "\x1b[3;2~",
    "Home": "\x1b[H",
    "number pad 4": "\x1bOt",
    "mouse click": "\x1b[<0;10;5M",
    "answer of the terminal": "\x1b[?2026;2$y",
}


@pytest.mark.parametrize("text", [*UNKNOWN_KEYS.values(), "\x1b[1;", "\x1bO"])
def test_a_key_that_curses_does_not_know_does_nothing(ui, text):
    ui.stdscr.type("a" + text)
    assert ui._read_keys() == [ord("a")]
    ui.stdscr.type(text + "\n")
    assert ui._read_keys() == [ord("\n")]


def test_a_new_terminal_size_is_not_a_key(ui):
    sizes = []
    ui.renderer.resize = lambda: sizes.append("new")
    ui.stdscr.type("a\x1b[")
    ui.stdscr.typed.append(curses.KEY_RESIZE)
    ui.stdscr.type("Bs")
    assert ui._read_keys() == [ord("a"), curses.KEY_DOWN, ord("s")]
    assert sizes == ["new"]


@pytest.mark.parametrize("text", UNKNOWN_KEYS.values(), ids=UNKNOWN_KEYS)
def test_an_unknown_key_does_not_discard_a_high_score(ui, text):
    start_game(ui).score = 500
    ui._begin_initials()
    ui.stdscr.type("hn" + text + "k")
    ui._step(ui._read_keys(), FRAME)
    assert ui.state == STATE_ENTER_INITIALS
    assert ui.initials == ["H", "N", "K"]


def test_enter_on_the_number_pad_saves_a_high_score(ui):
    start_game(ui).score = 500
    ui._begin_initials()
    ui.stdscr.type("hnk\x1bOM")
    ui._step(ui._read_keys(), FRAME)
    assert ui.state == STATE_HIGH_SCORES
    assert [e["initials"] for e in ui.scores.get(MODE_MODERN)] == ["HNK"]


def test_a_raw_arrow_key_does_not_discard_a_high_score(ui):
    start_game(ui).score = 500
    ui._begin_initials()

    ui.stdscr.type("\x1b[A")
    ui._step(ui._read_keys(), FRAME)
    assert ui.state == STATE_ENTER_INITIALS
    assert ui.initials == ["B", "A", "A"]


def test_a_held_key_does_not_skip_the_final_score(ui):
    game = start_game(ui)
    stack_to_the_spawn_rows(game)
    ui._step([], 60.0)  # the time before the end does not count
    ui._step([ord(" ")], FRAME)
    assert game.game_over

    for _ in range(30):  # half a second of key repeat
        ui._step([ord("s")], FRAME)
    assert ui.state == STATE_GAME
    for _ in range(40):
        ui._step([ord("s")], FRAME)
    assert ui.state == STATE_MENU


def test_a_game_waits_while_the_terminal_is_too_small(ui):
    game = start_game(ui)
    piece = game.current
    before = (piece.x, piece.y, piece.rotation)

    ui.renderer.small = True
    for _ in range(4):
        ui._step([curses.KEY_LEFT, curses.KEY_UP, ord("p")], 60.0)
    assert (piece.x, piece.y, piece.rotation) == before

    ui.renderer.small = False
    ui._step([], 60.0)
    assert game.paused, "the player decides when to go on"
    ui._step([ord("p")], FRAME)
    assert not game.paused


def test_a_terminal_that_cannot_hide_its_cursor_can_play(ui, monkeypatch):
    def fail(visibility):
        raise curses.error("curs_set() returned ERR")

    monkeypatch.setattr(ui_module.curses, "curs_set", fail)
    assert GameUI(FakeScreen()).running


@pytest.mark.parametrize("later", ["\n", "n", "q", "\x1b"])
def test_a_confirmed_quit_is_not_undone_by_a_later_key_of_the_frame(ui, later):
    start_game(ui).score = 500
    ui.state = STATE_CONFIRM_QUIT
    ui.stdscr.type("y" + later)
    ui._step(ui._read_keys(), FRAME)
    assert ui.state == STATE_ENTER_INITIALS
    assert ui.pending["score"] == 500


@pytest.mark.parametrize("first", ["n", "q", "\n", "\x1b"])
def test_a_canceled_quit_is_not_confirmed_by_a_later_key_of_the_frame(ui, first):
    game = start_game(ui)
    ui.state = STATE_CONFIRM_QUIT
    ui.stdscr.type(first + "y")
    ui._step(ui._read_keys(), FRAME)
    assert ui.state == STATE_GAME
    assert ui.game is game


def test_a_key_after_start_does_not_act_on_the_menu(ui):
    ui.stdscr.type("\nq")
    ui._step(ui._read_keys(), FRAME)
    assert ui.state == STATE_GAME
    assert ui.running


def test_enter_on_the_mode_line_stays_in_the_menu(ui):
    ui.menu_index = MENU_MODE
    ui.stdscr.type("\ns")
    ui._step(ui._read_keys(), FRAME)
    assert ui.state == STATE_MENU
    assert ui.mode == MODE_CLASSIC
    assert ui.menu_index == MENU_LEVEL


def test_a_key_after_quit_does_not_start_a_game(ui):
    ui.stdscr.type("q\n")
    ui._step(ui._read_keys(), FRAME)
    assert not ui.running
    assert ui.game is None


def test_a_key_after_quit_on_the_quit_line_is_ignored(ui):
    ui.menu_index = MENU_QUIT
    ui.stdscr.type("\ns\n")
    ui._step(ui._read_keys(), FRAME)
    assert not ui.running
    assert ui.game is None


def test_closing_the_high_scores_ignores_later_keys_of_the_frame(ui):
    ui.state = STATE_HIGH_SCORES
    ui.stdscr.type("q\t")
    ui._step(ui._read_keys(), FRAME)
    assert ui.state == STATE_MENU
    assert ui.scores_mode == MODE_MODERN


def test_a_held_space_bar_drops_one_piece(ui, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(ui_module.time, "monotonic", lambda: clock[0])
    game = start_game(ui)

    ui._step([ord(" ")], FRAME)
    second = game.current
    clock[0] += 0.1
    ui._step([ord(" ")], FRAME)
    assert game.current is second
    clock[0] += 0.2
    ui._step([ord(" ")], FRAME)
    assert game.current is not second


def hold_down(ui, clock, seconds, repeat):
    """Send Down every `repeat` seconds, as a terminal does for a held key."""
    for _ in range(round(seconds / repeat)):
        clock[0] += repeat
        ui._step([curses.KEY_DOWN], 0)


def hold_down_until_the_piece_locks(ui, clock, repeat):
    piece = ui.game.current
    for _ in range(50):
        if ui.game.current is not piece:
            return
        hold_down(ui, clock, repeat, repeat)
    pytest.fail("the piece did not lock")


def lower_to_the_ground(game):
    while game.soft_drop() and not game._grounded:
        pass


@pytest.mark.parametrize("repeat", [0.015, 0.033, 0.092])  # 0.092: Linux console
def test_classic_needs_a_new_press_of_down_for_each_piece(ui, monkeypatch, repeat):
    clock = [100.0]
    monkeypatch.setattr(ui_module.time, "monotonic", lambda: clock[0])
    ui.mode = MODE_CLASSIC
    ui._start_game()
    game = ui.game
    hold_down_until_the_piece_locks(ui, clock, repeat)
    second = game.current
    top = second.y
    hold_down(ui, clock, 2, repeat)
    assert (game.current, second.y) == (second, top)

    clock[0] += 0.13  # let go, and press again
    ui._step([curses.KEY_DOWN], 0)
    assert second.y == top + 1


def test_down_pressed_before_a_classic_piece_appears_does_not_drop_it(ui, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(ui_module.time, "monotonic", lambda: clock[0])
    ui.mode = MODE_CLASSIC
    ui._start_game()
    game = ui.game
    game.current = None  # a line is being cleared, so the next piece has to wait
    game.clearing_lines = [BOARD_HEIGHT - 1]
    game.clear_timer = LINE_CLEAR_DURATION
    hold_down(ui, clock, 0.3, 0.03)
    ui._step([], LINE_CLEAR_DURATION)
    top = game.current.y
    hold_down(ui, clock, 0.3, 0.03)
    assert game.current.y == top

    clock[0] += 0.13
    ui._step([curses.KEY_DOWN], 0)
    assert game.current.y == top + 1


@pytest.mark.parametrize("repeat", [0.015, 0.033, 0.092])
@pytest.mark.parametrize("wait", [0.2, 0.5])
def test_down_that_repeats_only_after_the_lock_moves_the_next_piece_one_row(
    ui, monkeypatch, wait, repeat
):
    # A held key waits before its first repeat, which looks like a new press.
    # The second repeat comes too soon for that.
    clock = [100.0]
    monkeypatch.setattr(ui_module.time, "monotonic", lambda: clock[0])
    ui.mode = MODE_CLASSIC
    ui._start_game()
    game = ui.game
    lower_to_the_ground(game)
    ui._step([curses.KEY_DOWN], 0)  # locks
    piece, top = game.current, game.current.y
    clock[0] += wait - repeat
    hold_down(ui, clock, 1, repeat)
    assert (game.current, piece.y) == (piece, top + 1)

    clock[0] += 0.13  # let go, press again and hold
    ui._step([curses.KEY_DOWN], 0)
    clock[0] += wait - repeat
    hold_down(ui, clock, 5 * repeat, repeat)
    assert piece.y == top + 1 + 1 + 5


@pytest.mark.parametrize("wait", [0.1, 0.2, 0.5])
def test_down_held_for_the_next_classic_piece_drops_it(ui, monkeypatch, wait):
    clock = [100.0]
    monkeypatch.setattr(ui_module.time, "monotonic", lambda: clock[0])
    ui.mode = MODE_CLASSIC
    ui._start_game()
    game = ui.game
    hold_down_until_the_piece_locks(ui, clock, 0.03)
    piece, top = game.current, game.current.y
    clock[0] += 0.3
    ui._step([curses.KEY_DOWN], 0)
    clock[0] += wait - 0.03
    hold_down(ui, clock, 0.3, 0.03)
    assert piece.y == top + 1 + 10


def test_taps_and_then_a_held_down_all_move_a_classic_piece(ui, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(ui_module.time, "monotonic", lambda: clock[0])
    ui.mode = MODE_CLASSIC
    ui._start_game()
    game = ui.game
    lower_to_the_ground(game)
    ui._step([curses.KEY_DOWN], 0)  # locks
    piece, top = game.current, game.current.y
    for _ in range(3):
        clock[0] += 0.2
        ui._step([curses.KEY_DOWN], 0)
    hold_down(ui, clock, 0.3, 0.03)
    assert piece.y == top + 3 + 10


def test_the_first_down_of_a_classic_game_counts(ui, monkeypatch):
    # Some platforms start the monotonic clock near zero for each process.
    monkeypatch.setattr(ui_module.time, "monotonic", lambda: 0.01)
    ui.mode = MODE_CLASSIC
    ui._start_game()
    top = ui.game.current.y
    ui._step([curses.KEY_DOWN], 0)
    assert ui.game.current.y == top + 1


def test_a_held_down_key_goes_on_with_the_next_modern_piece(ui, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(ui_module.time, "monotonic", lambda: clock[0])
    game = start_game(ui)
    hold_down(ui, clock, 1, 0.03)
    ui._step([ord(" ")], 0)
    top = game.current.y
    hold_down(ui, clock, 0.09, 0.03)
    assert game.current.y == top + 3


def test_quitting_saves_a_high_score_under_the_mode_of_the_game(ui):
    ui.mode = MODE_CLASSIC
    ui._start_game()
    ui.game.score = 500
    ui._step([ord("q")], FRAME)
    ui._step([ord("y")], FRAME)
    assert ui.state == STATE_ENTER_INITIALS

    ui._step([ord("h"), ord("n"), ord("k"), ui_module.ENTER_KEYS[0]], FRAME)
    assert ui.state == STATE_HIGH_SCORES
    assert [e["initials"] for e in ui.scores.get(MODE_CLASSIC)] == ["HNK"]
    assert ui.scores.get(MODE_MODERN) == []
