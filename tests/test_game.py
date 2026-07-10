"""
Tests for the Falliant rules engine (both classic and modern modes).
"""

import random

import pytest

from falliant.constants import (
    BOARD_HEIGHT,
    BOARD_WIDTH,
    LINE_CLEAR_DURATION,
    LOCK_DELAY,
    MODE_CLASSIC,
    MODE_MODERN,
    PIECE_I,
    PIECE_J,
    PIECE_O,
    PIECE_S,
    PIECE_T,
)
from falliant.game import GameState
from falliant.piece import Piece


def make_game(mode=MODE_MODERN, level=None, seed=1):
    return GameState(mode, level, random.Random(seed))


def set_piece(game, kind, rotation=0, x=3, y=0):
    game.current = Piece(kind, rotation, x, y)
    game._grounded = False
    game._update_grounded()
    game._lock_timer = 0.0
    game._lock_resets = 0


def fill_row(game, y, skip_columns=()):
    for x in range(BOARD_WIDTH):
        if x not in skip_columns:
            game.board[y][x] = 1


def finish_clear_animation(game):
    game.update(LINE_CLEAR_DURATION + 0.01)


# ----------------------------------------------------------------------
# Piece supply


def test_modern_bag_randomizer_cycles_all_seven():
    game = make_game(MODE_MODERN)
    kinds = [game.current.kind] + list(game.next_queue)
    while len(kinds) < 14:
        kinds.append(game._next_kind())
    assert sorted(kinds[:7]) == list(range(7))
    assert sorted(kinds[7:14]) == list(range(7))


def test_classic_randomizer_stays_in_range():
    game = make_game(MODE_CLASSIC)
    for _ in range(200):
        assert 0 <= game._next_kind() <= 6


def test_preview_counts():
    assert len(make_game(MODE_MODERN).next_queue) == 3
    assert len(make_game(MODE_CLASSIC).next_queue) == 1


# ----------------------------------------------------------------------
# Rotation


def test_rotation_cycles_through_four_states():
    game = make_game(MODE_MODERN)
    set_piece(game, PIECE_T, 0, x=4, y=5)
    for expected in (1, 2, 3, 0):
        assert game.rotate(clockwise=True)
        assert game.current.rotation == expected


def test_counterclockwise_rotation():
    game = make_game(MODE_MODERN)
    set_piece(game, PIECE_T, 0, x=4, y=5)
    assert game.rotate(clockwise=False)
    assert game.current.rotation == 3


def test_o_piece_never_rotates():
    game = make_game(MODE_MODERN)
    set_piece(game, PIECE_O, 0, x=4, y=5)
    assert not game.rotate()
    assert game.current.rotation == 0


def test_modern_wall_kick_shifts_piece():
    game = make_game(MODE_MODERN)
    # T against the left wall in state 1; state 2 needs column -1,
    # so SRS must kick it right
    set_piece(game, PIECE_T, 1, x=-1, y=5)
    assert game.rotate(clockwise=True)
    assert game.current.rotation == 2
    assert game.current.x > -1


def test_classic_has_no_wall_kicks():
    game = make_game(MODE_CLASSIC)
    set_piece(game, PIECE_T, 1, x=-1, y=5)
    assert not game.rotate(clockwise=True)
    assert game.current.rotation == 1
    assert game.current.x == -1


def test_classic_szi_toggle_between_two_states():
    game = make_game(MODE_CLASSIC)
    set_piece(game, PIECE_S, 0, x=4, y=5)
    assert game.rotate()
    assert game.current.rotation == 1
    assert game.rotate()
    assert game.current.rotation == 0


# ----------------------------------------------------------------------
# Line clears and scoring


def test_single_line_clear_modern():
    game = make_game(MODE_MODERN, level=1)
    fill_row(game, 19, skip_columns=(4, 5))
    set_piece(game, PIECE_O, 0, x=4, y=17)
    game.hard_drop()
    assert game.clearing_lines == [19]
    finish_clear_animation(game)
    assert game.lines_cleared == 1
    # Row 19 now holds what was row 18: just the two O cells
    assert game.board[19][4] != 0
    assert game.board[19][0] == 0
    assert all(game.board[0][x] == 0 for x in range(BOARD_WIDTH))


def test_classic_single_scores_nes_style():
    game = make_game(MODE_CLASSIC, level=0)
    fill_row(game, 19, skip_columns=(4, 5))
    set_piece(game, PIECE_O, 0, x=4, y=18)
    game.soft_drop()  # against the floor: locks in classic
    finish_clear_animation(game)
    assert game.score == 40  # 40 x (level 0 + 1)


def test_falliant_four_line_clear():
    game = make_game(MODE_CLASSIC, level=0)
    for y in range(16, 20):
        fill_row(game, y, skip_columns=(0,))
    set_piece(game, PIECE_I, 1, x=-2, y=16)  # vertical I in column 0
    game.soft_drop()
    assert game.event == "FALLIANT!"
    assert game.score == 1200  # 1200 x (level 0 + 1)
    finish_clear_animation(game)
    assert game.lines_cleared == 4


def test_modern_back_to_back_tetris():
    game = make_game(MODE_MODERN, level=1)
    game.board[10][9] = 1  # stray cell prevents a perfect clear
    for y in range(16, 20):
        fill_row(game, y, skip_columns=(0,))
    set_piece(game, PIECE_I, 1, x=-2, y=16)
    game.hard_drop()
    first = game.score
    assert game.event == "FALLIANT!"
    finish_clear_animation(game)

    for y in range(16, 20):
        fill_row(game, y, skip_columns=(0,))
    set_piece(game, PIECE_I, 1, x=-2, y=16)
    drop_start = game.score
    game.hard_drop()
    # 800 x 1.5 = 1200, plus combo 50 x 1, plus hard drop cells
    gained = game.score - drop_start
    assert gained == 1200 + 50 + 0
    assert game.event == "B2B FALLIANT!"
    assert first >= 800


def test_modern_combo_bonus():
    game = make_game(MODE_MODERN, level=1)
    game.board[10][9] = 1  # stray cell prevents a perfect clear
    fill_row(game, 19, skip_columns=(4, 5))
    fill_row(game, 18, skip_columns=(4, 5))
    set_piece(game, PIECE_O, 0, x=4, y=18)  # already grounded: no drop points
    game.hard_drop()
    finish_clear_animation(game)
    assert game.lines_cleared == 2
    assert game.combo == 0

    fill_row(game, 19, skip_columns=(4, 5))
    set_piece(game, PIECE_O, 0, x=4, y=18)
    before = game.score
    game.hard_drop()
    assert game.combo == 1
    assert game.score - before == 100 + 50  # single + combo x1, level 1


def test_perfect_clear_bonus():
    game = make_game(MODE_MODERN, level=1)
    fill_row(game, 19, skip_columns=(4, 5))
    fill_row(game, 18, skip_columns=(4, 5))
    set_piece(game, PIECE_O, 0, x=4, y=17)
    game.hard_drop()
    finish_clear_animation(game)
    assert all(cell == 0 for row in game.board for cell in row)
    assert game.event == "PERFECT CLEAR!"
    assert game.score >= 300 + 800  # double + perfect clear at level 1


def test_soft_drop_scores_one_per_cell():
    game = make_game(MODE_MODERN, level=1)
    set_piece(game, PIECE_T, 0, x=3, y=0)
    before = game.score
    assert game.soft_drop()
    assert game.score - before == 1


def test_hard_drop_scores_two_per_cell_and_locks():
    game = make_game(MODE_MODERN, level=1)
    set_piece(game, PIECE_T, 0, x=3, y=0)
    game.hard_drop()
    # T spawn occupies rows 0-1, floor is row 19: falls 18 rows
    assert game.score == 36
    assert game.current is not None  # next piece spawned
    assert game.board[19][4] != 0


def test_classic_has_no_hard_drop():
    game = make_game(MODE_CLASSIC)
    set_piece(game, PIECE_T, 0, x=3, y=0)
    assert not game.hard_drop()
    assert game.board[19][4] == 0


# ----------------------------------------------------------------------
# T-spins


def make_tspin_corners(game, piece_x, piece_y, front_too=True):
    """Occupy corners around a T bounding box at (piece_x, piece_y)."""
    corners = [(0, 0), (2, 0), (0, 2)] + ([(2, 2)] if front_too else [])
    for cx, cy in corners:
        x, y = piece_x + cx, piece_y + cy
        if 0 <= x < BOARD_WIDTH and 0 <= y < BOARD_HEIGHT:
            game.board[y][x] = 1


def test_tspin_no_lines_scores():
    game = make_game(MODE_MODERN, level=1)
    set_piece(game, PIECE_T, 2, x=4, y=10)
    make_tspin_corners(game, 4, 10)
    game._last_action_rotation = True
    before = game.score
    game._lock_piece()
    assert game.score - before == 400  # T-spin, no lines, level 1
    assert game.event == "T-SPIN!"


def test_tspin_requires_rotation_as_last_action():
    game = make_game(MODE_MODERN, level=1)
    set_piece(game, PIECE_T, 2, x=4, y=10)
    make_tspin_corners(game, 4, 10)
    game._last_action_rotation = False
    before = game.score
    game._lock_piece()
    assert game.score == before
    assert game.event is None


def test_tspin_needs_three_corners():
    game = make_game(MODE_MODERN, level=1)
    set_piece(game, PIECE_T, 2, x=4, y=10)
    game.board[10][4] = 1  # only one corner
    game._last_action_rotation = True
    before = game.score
    game._lock_piece()
    assert game.score == before


# ----------------------------------------------------------------------
# Hold


def test_hold_stores_and_swaps():
    game = make_game(MODE_MODERN)
    first = game.current.kind
    upcoming = game.next_queue[0]
    assert game.hold()
    assert game.hold_kind == first
    assert game.current.kind == upcoming
    assert not game.hold()  # only once per piece
    game.hard_drop()  # lock to re-enable hold
    if game.clearing_lines:
        finish_clear_animation(game)
    swapped_out = game.current.kind
    assert game.hold()
    assert game.current.kind == first
    assert game.hold_kind == swapped_out


def test_classic_has_no_hold():
    game = make_game(MODE_CLASSIC)
    assert not game.hold()
    assert game.hold_kind is None


def test_hold_swap_into_full_board_is_game_over():
    game = make_game(MODE_MODERN)
    game.hold()
    for y in range(4):
        fill_row(game, y)
    assert game.hold_kind is not None
    game.can_hold = True
    game.hold()
    assert game.game_over


# ----------------------------------------------------------------------
# Lock delay and gravity


def test_modern_lock_delay_gives_grace_period():
    game = make_game(MODE_MODERN, level=1)
    set_piece(game, PIECE_T, 0, x=3, y=18)  # resting on the floor
    game.update(LOCK_DELAY / 2)
    assert game.current is not None
    game.update(LOCK_DELAY)
    assert game.board[19][4] != 0  # locked


def test_modern_move_resets_lock_delay():
    game = make_game(MODE_MODERN, level=1)
    set_piece(game, PIECE_T, 0, x=3, y=18)
    game.update(0.4)
    assert game.move_left()  # resets the timer
    game.update(0.4)
    assert all(cell == 0 for cell in game.board[19])  # still not locked
    game.update(0.2)
    assert any(game.board[19])  # 0.6s without a reset: locked


def test_classic_locks_on_gravity_tick_at_floor():
    game = make_game(MODE_CLASSIC, level=0)
    set_piece(game, PIECE_T, 0, x=3, y=18)
    game.update(1.0)  # level 0 gravity is 0.8s per row
    assert any(game.board[19])


def test_gravity_moves_piece_down():
    game = make_game(MODE_MODERN, level=1)
    set_piece(game, PIECE_T, 0, x=3, y=0)
    game.update(1.1)  # level 1 modern gravity is 1s per row
    assert game.current.y == 1


def test_paused_game_does_not_advance():
    game = make_game(MODE_MODERN, level=1)
    set_piece(game, PIECE_T, 0, x=3, y=0)
    game.toggle_pause()
    game.update(5.0)
    assert game.current.y == 0
    assert not game.move_left()


# ----------------------------------------------------------------------
# Game over and levels


def test_spawn_collision_is_game_over():
    game = make_game(MODE_MODERN)
    for y in range(3):
        fill_row(game, y)
    game._spawn_from_queue()
    assert game.game_over


def test_classic_level_progression():
    game = make_game(MODE_CLASSIC, level=0)
    game.lines_cleared = 9
    game._update_level()
    assert game.level == 0
    game.lines_cleared = 10
    game._update_level()
    assert game.level == 1

    game = make_game(MODE_CLASSIC, level=19)
    # First level-up: min(19*10+10, max(100, 19*10-50)) = min(200, 140) = 140
    game.lines_cleared = 139
    game._update_level()
    assert game.level == 19
    game.lines_cleared = 140
    game._update_level()
    assert game.level == 20


def test_modern_level_progression():
    game = make_game(MODE_MODERN, level=3)
    game.lines_cleared = 25
    game._update_level()
    assert game.level == 5


def test_starting_level_clamped_to_mode_range():
    assert make_game(MODE_CLASSIC, level=25).level == 19
    assert make_game(MODE_MODERN, level=0).level == 1
    assert make_game(MODE_MODERN, level=99).level == 15


def test_gravity_speeds_up_with_level():
    for mode in (MODE_CLASSIC, MODE_MODERN):
        game = make_game(mode)
        low, high = 0 if mode == MODE_CLASSIC else 1, 15
        speeds = []
        for level in range(low, high + 1):
            game.level = level
            speeds.append(game._seconds_per_row())
        assert speeds == sorted(speeds, reverse=True)
        assert speeds[-1] < speeds[0]


def test_invalid_mode_rejected():
    with pytest.raises(ValueError):
        GameState("turbo")


# ----------------------------------------------------------------------
# Ghost piece


def test_ghost_projects_to_floor():
    game = make_game(MODE_MODERN)
    set_piece(game, PIECE_J, 0, x=3, y=0)
    ghost = game.ghost_cells()
    assert max(y for _, y in ghost) == BOARD_HEIGHT - 1
    assert game.current.y == 0  # piece itself untouched


def test_classic_has_no_ghost():
    game = make_game(MODE_CLASSIC)
    assert game.ghost_cells() == []
