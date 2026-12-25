"""
Tests for the Falliant rules engine (both classic and modern modes).
"""

import random

import pytest

from falliant.constants import (
    BOARD_HEIGHT,
    BOARD_WIDTH,
    KICKS_I,
    KICKS_JLSTZ,
    LINE_CLEAR_DURATION,
    LOCK_DELAY,
    MODE_CLASSIC,
    MODE_MODERN,
    PIECE_BOX_SIZE,
    PIECE_CELLS,
    PIECE_I,
    PIECE_J,
    PIECE_L,
    PIECE_O,
    PIECE_S,
    PIECE_T,
    PIECE_Z,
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


class Rolls:
    """Stands in for the random source and hands out these numbers."""

    def __init__(self, *numbers):
        self.numbers = list(numbers)

    def randrange(self, sides):
        number = self.numbers.pop(0)
        assert number < sides
        return number


@pytest.mark.parametrize(
    ("numbers", "kinds"),
    [
        ((3, 5), [3, 5]),  # a new kind is taken as it is
        ((3, 3, 5), [3, 5]),  # a repeat is rolled again
        ((3, 3, 3), [3, 3]),  # but only once, so repeats stay possible
        ((3, 7, 5), [3, 5]),  # 7 is not a piece and is rolled again
    ],
)
def test_classic_randomizer_rolls_again_once(numbers, kinds):
    rolls = Rolls(*numbers)
    game = GameState(MODE_CLASSIC, 0, rolls)
    assert [game.current.kind, *game.next_queue] == kinds
    assert rolls.numbers == []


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


# How each piece spawns. Its other states follow by turning it clockwise.
SPAWN_SHAPES = {
    PIECE_I: ("....", "####"),
    PIECE_O: ("##", "##"),
    PIECE_T: (".#.", "###"),
    PIECE_J: ("#..", "###"),
    PIECE_L: ("..#", "###"),
    PIECE_S: (".##", "##."),
    PIECE_Z: ("##.", ".##"),
}


@pytest.mark.parametrize("kind", SPAWN_SHAPES)
def test_piece_shapes_and_spawn_column(kind):
    rows = SPAWN_SHAPES[kind]
    cells = {(x, y) for y, row in enumerate(rows) for x in range(4) if row[x : x + 1] == "#"}
    for state in PIECE_CELLS[kind]:
        assert set(state) == cells
        cells = {(PIECE_BOX_SIZE[kind] - 1 - y, x) for x, y in cells}

    game = make_game()
    game._spawn(kind)
    assert min(x for x, _ in game.current.cells()) == (4 if kind == PIECE_O else 3)


# SRS is published as five offsets per rotation state, with y pointing up.
# A kick is the offset of the old state minus the offset of the new one,
# counted from the first of the five.
SRS_OFFSETS_JLSTZ = (
    ((0, 0), (0, 0), (0, 0), (0, 0), (0, 0)),
    ((0, 0), (1, 0), (1, -1), (0, 2), (1, 2)),
    ((0, 0), (0, 0), (0, 0), (0, 0), (0, 0)),
    ((0, 0), (-1, 0), (-1, -1), (0, 2), (-1, 2)),
)
SRS_OFFSETS_I = (
    ((0, 0), (-1, 0), (2, 0), (-1, 0), (2, 0)),
    ((-1, 0), (0, 0), (0, 0), (0, 1), (0, -2)),
    ((-1, 1), (1, 1), (-2, 1), (1, 0), (-2, 0)),
    ((0, 1), (0, 1), (0, 1), (0, -1), (0, 2)),
)


@pytest.mark.parametrize(
    ("kicks", "offsets"),
    [(KICKS_JLSTZ, SRS_OFFSETS_JLSTZ), (KICKS_I, SRS_OFFSETS_I)],
)
def test_wall_kicks_follow_from_the_srs_offsets(kicks, offsets):
    assert len(kicks) == 8
    for (old, new), tries in kicks.items():
        steps = [(a[0] - b[0], b[1] - a[1]) for a, b in zip(offsets[old], offsets[new])]
        x, y = steps[0]
        assert tries == tuple((dx - x, dy - y) for dx, dy in steps), (old, new)


def test_i_piece_uses_its_own_kicks():
    game = make_game(MODE_MODERN)
    set_piece(game, PIECE_I, 1, x=-2, y=10)  # upright in column 0
    assert game.rotate()
    assert (game.current.x, game.current.y) == (0, 10)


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


# Where the NES puts a new S, Z or I, and the same piece turned, as (column,
# row). Row 0 is the top one, and a turned piece sticks out above it.
NES_TURNS = {
    PIECE_S: ({(5, 0), (6, 0), (4, 1), (5, 1)}, {(5, -1), (5, 0), (6, 0), (6, 1)}),
    PIECE_Z: ({(4, 0), (5, 0), (5, 1), (6, 1)}, {(6, -1), (5, 0), (6, 0), (5, 1)}),
    PIECE_I: ({(3, 0), (4, 0), (5, 0), (6, 0)}, {(5, -2), (5, -1), (5, 0), (5, 1)}),
}


@pytest.mark.parametrize("clockwise", [True, False])
@pytest.mark.parametrize("kind", NES_TURNS)
def test_classic_szi_turn_between_two_states_like_on_the_nes(kind, clockwise):
    game = make_game(MODE_CLASSIC)
    game._spawn(kind)
    lying, upright = NES_TURNS[kind]
    assert set(game.current.cells()) == lying
    assert game.rotate(clockwise)
    assert set(game.current.cells()) == upright
    assert game.rotate(clockwise)
    assert set(game.current.cells()) == lying


# Where the NES puts a new T, J or L, and its clockwise turns, as (column,
# row). Each starts flat side up with its center at (5, 0).
NES_TJL_TURNS = {
    PIECE_T: (
        {(4, 0), (5, 0), (6, 0), (5, 1)},
        {(5, -1), (4, 0), (5, 0), (5, 1)},
        {(5, -1), (4, 0), (5, 0), (6, 0)},
        {(5, -1), (5, 0), (6, 0), (5, 1)},
    ),
    PIECE_J: (
        {(4, 0), (5, 0), (6, 0), (6, 1)},
        {(5, -1), (5, 0), (4, 1), (5, 1)},
        {(4, -1), (4, 0), (5, 0), (6, 0)},
        {(5, -1), (6, -1), (5, 0), (5, 1)},
    ),
    PIECE_L: (
        {(4, 0), (5, 0), (6, 0), (4, 1)},
        {(4, -1), (5, -1), (5, 0), (5, 1)},
        {(6, -1), (4, 0), (5, 0), (6, 0)},
        {(5, -1), (5, 0), (5, 1), (6, 1)},
    ),
}


@pytest.mark.parametrize("clockwise", [True, False])
@pytest.mark.parametrize("kind", NES_TJL_TURNS)
def test_classic_tjl_start_flat_side_up_and_turn_like_on_the_nes(kind, clockwise):
    game = make_game(MODE_CLASSIC)
    game._spawn(kind)
    states = NES_TJL_TURNS[kind]
    assert set(game.current.cells()) == states[0]
    order = (1, 2, 3, 0) if clockwise else (3, 2, 1, 0)
    for idx in order:
        assert game.rotate(clockwise)
        assert set(game.current.cells()) == states[idx]


@pytest.mark.parametrize(
    ("kind", "top_row"),
    [(PIECE_T, {(4, 0)}), (PIECE_J, {(3, 0)}), (PIECE_L, {(5, 0)})],
)
def test_modern_tjl_still_start_flat_side_down(kind, top_row):
    game = make_game(MODE_MODERN)
    game._spawn(kind)
    cells = set(game.current.cells())
    assert {(x, y) for x, y in cells if y == 0} == top_row
    assert {(x, y) for x, y in cells if y == 1} == {(3, 1), (4, 1), (5, 1)}


@pytest.mark.parametrize(
    ("kind", "columns"),
    [(PIECE_O, {4, 5}), (PIECE_T, {4, 5, 6}), (PIECE_J, {4, 5, 6}), (PIECE_L, {4, 5, 6})],
)
def test_classic_pieces_start_in_the_columns_of_the_nes(kind, columns):
    game = make_game(MODE_CLASSIC)
    game._spawn(kind)
    assert {x for x, _ in game.current.cells()} == columns
    assert {y for _, y in game.current.cells()} == {0, 1}


@pytest.mark.parametrize(
    ("kind", "rows_below"), [(PIECE_S, 0), (PIECE_Z, 0), (PIECE_I, 1)]
)
def test_classic_turns_a_piece_that_has_landed(kind, rows_below):
    # An S or Z that lies on the stack can still be turned. An I needs one row.
    game = make_game(MODE_CLASSIC)
    game._spawn(kind)
    while max(y for _, y in game.current.cells()) < BOARD_HEIGHT - 1 - rows_below:
        assert game.soft_drop()
    if rows_below:
        assert game.rotate()
        assert game.rotate()
        assert game.soft_drop()
        assert not game.rotate()
    else:
        assert game.rotate()


def test_classic_piece_can_lock_above_the_top():
    game = make_game(MODE_CLASSIC)
    for y in range(2, BOARD_HEIGHT):
        game.board[y][9] = PIECE_Z + 1
    game._spawn(PIECE_I)
    assert game.rotate()
    while game.move_right():
        pass
    assert not game.soft_drop()  # against the stack: locks in classic
    column = [row[9] for row in game.board]
    assert column == [PIECE_I + 1] * 2 + [PIECE_Z + 1] * (BOARD_HEIGHT - 2)
    assert not game.game_over


def test_only_a_classic_piece_can_stick_out_at_the_top():
    upright = Piece(PIECE_I, 1, x=3, y=-2)
    assert not make_game(MODE_CLASSIC)._collides(upright)
    assert make_game(MODE_MODERN)._collides(upright)
    in_the_wall = Piece(PIECE_I, 1, x=8, y=-4)
    assert make_game(MODE_CLASSIC)._collides(in_the_wall)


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


@pytest.mark.parametrize(
    ("mode", "lines", "tspin", "points"),
    [
        (MODE_CLASSIC, 1, None, 40 * 6),  # classic: x (level + 1)
        (MODE_CLASSIC, 2, None, 100 * 6),
        (MODE_CLASSIC, 3, None, 300 * 6),
        (MODE_CLASSIC, 4, None, 1200 * 6),
        (MODE_MODERN, 1, None, 100 * 5),  # modern: x level
        (MODE_MODERN, 2, None, 300 * 5),
        (MODE_MODERN, 3, None, 500 * 5),
        (MODE_MODERN, 4, None, 800 * 5),
        (MODE_MODERN, 1, "mini", 200 * 5),
        (MODE_MODERN, 2, "mini", 400 * 5),
        (MODE_MODERN, 1, "full", 800 * 5),
        (MODE_MODERN, 2, "full", 1200 * 5),
        (MODE_MODERN, 3, "full", 1600 * 5),
    ],
)
def test_points_for_a_clear_at_level_5(mode, lines, tspin, points):
    game = make_game(mode, level=5)
    game._score_clear(lines, tspin)
    assert game.score == points


def test_classic_pays_a_clear_at_the_level_it_reaches():
    # NES raises the level before it adds the points
    game = make_game(MODE_CLASSIC, level=0)
    game.lines_cleared = 9
    game._score_clear(1, None)
    assert game.level == 1
    assert game.score == 80  # 40 x (level 1 + 1)


@pytest.mark.parametrize(("tspin", "points"), [(None, 100), ("full", 800)])
def test_modern_pays_a_clear_at_the_level_before_it(tspin, points):
    game = make_game(MODE_MODERN, level=1)
    game.lines_cleared = 8
    game._score_clear(1, None)
    game._score_clear(1, tspin)
    assert game.level == 2
    assert game.score == 100 + points + 50  # the 50 is the combo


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


def test_modern_combo_grows_with_the_level_and_ends_without_a_clear():
    game = make_game(MODE_MODERN, level=3)
    game._score_clear(1, None)
    game._score_clear(1, None)
    assert game.score == 300 + 300 + 50 * 3
    set_piece(game, PIECE_O, 0, x=4, y=18)
    game._lock_piece()  # clears nothing
    game._score_clear(1, None)
    assert game.score == 750 + 300


def test_modern_back_to_back_ends_with_a_plain_clear():
    game = make_game(MODE_MODERN, level=1)
    for lines in (4, 1, 4):
        game._score_clear(lines, None)
    assert game.score == 800 + (100 + 50) + (800 + 100)  # no x1.5, two combos


def test_perfect_clear_bonus():
    game = make_game(MODE_MODERN, level=1)
    fill_row(game, 19, skip_columns=(4, 5))
    fill_row(game, 18, skip_columns=(4, 5))
    set_piece(game, PIECE_O, 0, x=4, y=17)
    game.hard_drop()
    finish_clear_animation(game)
    assert all(cell == 0 for row in game.board for cell in row)
    assert game.event == "PERFECT CLEAR!"


@pytest.mark.parametrize(
    ("kind", "rotation", "back_to_back", "points"),
    [
        (PIECE_I, 0, False, 100 + 800),
        (PIECE_O, 0, False, 300 + 1200),
        (PIECE_J, 1, False, 500 + 1800),
        (PIECE_I, 1, False, 800 + 2000),
        (PIECE_I, 1, True, 1200 + 3200),
    ],
    ids=["one line", "two lines", "three lines", "four lines", "back-to-back four"],
)
def test_perfect_clear_pays_by_lines(kind, rotation, back_to_back, points):
    game = make_game(MODE_MODERN, level=2)
    game.lines_cleared = 9  # reaches level 3, but level 2 counts
    game.back_to_back = back_to_back
    set_piece(game, kind, rotation, x=3, y=0)
    while game._try_move(0, 1):
        pass
    cells = game.current.cells()
    for y in {y for _, y in cells}:
        fill_row(game, y, skip_columns=[x for x, row in cells if row == y])
    game._lock_piece()
    assert game.score == points * 2  # at once, not after the flash
    finish_clear_animation(game)
    assert (game.level, game.score) == (3, points * 2)
    assert game.event == "PERFECT CLEAR!"


def test_perfect_clear_with_a_back_to_back_tspin_pays_by_lines():
    game = make_game(MODE_MODERN, level=1)
    game.back_to_back = True
    game._score_clear(2, "full", perfect=True)
    assert game.score == 1800 + 1200


def test_no_perfect_clear_in_classic():
    game = make_game(MODE_CLASSIC, level=0)
    set_piece(game, PIECE_O, 0, x=4, y=18)
    fill_row(game, 18, skip_columns=(4, 5))
    fill_row(game, 19, skip_columns=(4, 5))
    game._lock_piece()
    finish_clear_animation(game)
    assert game.score == 100
    assert game.event is None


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


@pytest.mark.parametrize("rotation", range(4))
@pytest.mark.parametrize(
    ("free_corner", "kick", "points"),
    [("back", 0, 400), ("front", 0, 100), ("front", 4, 400)],
)
def test_tspin_is_full_or_mini(rotation, free_corner, kick, points):
    # The corners beside the tip of a T that points up, right, down or left
    front = [
        {(0, 0), (2, 0)},
        {(2, 0), (2, 2)},
        {(0, 2), (2, 2)},
        {(0, 0), (0, 2)},
    ][rotation]
    corners = {(0, 0), (2, 0), (0, 2), (2, 2)}
    game = make_game(MODE_MODERN, level=1)
    set_piece(game, PIECE_T, rotation, x=4, y=10)
    free = min(front if free_corner == "front" else corners - front)
    for x, y in corners - {free}:
        game.board[10 + y][4 + x] = 1
    game._last_action_rotation = True
    game._last_kick_index = kick  # the last SRS kick always makes it full
    game._lock_piece()
    assert game.score == points


def test_tspin_is_lost_when_the_piece_falls_after_the_turn():
    game = make_game(MODE_MODERN, level=1)
    game.board[19][1] = 1
    set_piece(game, PIECE_T, 1, x=-1, y=16)  # along the wall, three corners taken
    game._last_action_rotation = True
    game.hard_drop()
    assert game.score == 2  # one row of hard drop
    assert game.event is None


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


def play_until_locked(game, action, frame, limit=60.0):
    """Repeat the action every frame; return the seconds until the lock."""
    piece, seconds = game.current, 0.0
    while game.current is piece and seconds < limit:
        action()
        game.update(frame)
        seconds += frame
    return seconds


@pytest.mark.parametrize("level", [1, 15])
@pytest.mark.parametrize("kind", [PIECE_I, PIECE_T, PIECE_S])
def test_turning_does_not_keep_a_piece_up_forever(kind, level):
    # Every few turns a kick lifts the piece and it falls back
    game = make_game(MODE_MODERN, level=level)
    set_piece(game, kind, 0, x=3, y=17)
    assert play_until_locked(game, game.rotate, frame=0.1) < 10


def test_stepping_off_a_ledge_does_not_keep_a_piece_up_forever():
    game = make_game(MODE_MODERN, level=1)
    fill_row(game, 18, skip_columns=(5, 6))
    set_piece(game, PIECE_O, 0, x=4, y=16)
    moves = iter([game.move_right, game.move_left] * 2000)
    assert play_until_locked(game, lambda: next(moves)(), frame=1 / 60) < 10


def test_a_row_it_has_not_reached_gives_the_whole_lock_delay_back():
    game = make_game(MODE_MODERN, level=1)
    game.hard_drop()  # the piece before this one went down to the floor
    for y in range(12, 20):
        fill_row(game, y, skip_columns=range(5, 10) if y < 16 else (9,))
    game._spawn(PIECE_O)
    piece = game.current
    piece.x, piece.y = 3, 9
    game.soft_drop()  # onto the ledge at row 12
    for _ in range(8):  # more moves than the delay restarts for
        assert game.move_left() and game.move_right()
    assert game.move_right() and game.move_right()  # over the edge
    while game.soft_drop():
        pass
    game.update(0.4)
    assert game.move_right()
    game.update(0.4)
    assert game.current is piece


def test_soft_drop_restarts_the_gravity_timer():
    game = make_game(MODE_MODERN, level=1)
    set_piece(game, PIECE_T, 0, x=3, y=0)
    game.update(0.9)
    game.soft_drop()
    game.update(0.9)
    assert game.current.y == 1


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


def test_classic_gravity_is_the_nes_table():
    frames = [48, 43, 38, 33, 28, 23, 18, 13, 8, 6, 5, 5, 5, 4, 4, 4, 3, 3, 3]
    frames += [2] * 10 + [1, 1]  # level 29 is the kill screen
    game = make_game(MODE_CLASSIC)
    for level, expected in enumerate(frames):
        game.level = level
        assert game._seconds_per_row() == pytest.approx(expected / 60), level


def test_modern_gravity_is_the_guideline_curve():
    game = make_game(MODE_MODERN)
    curve = {1: 1.0, 2: 0.793, 5: 0.3552, 10: 0.0642, 15: 0.0071, 30: 0.0071}
    for level, seconds in curve.items():
        game.level = level
        assert game._seconds_per_row() == pytest.approx(seconds, abs=0.0001), level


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
