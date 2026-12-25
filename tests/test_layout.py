"""Fixed chrome has to fit the smallest terminal the game allows."""

from types import SimpleNamespace

import pytest

from falliant import renderer
from falliant.constants import (
    BOARD_HEIGHT,
    BOARD_WIDTH,
    MODE_CLASSIC,
    MODE_MODERN,
    PIECE_I,
    PIECE_J,
    PIECE_L,
    PIECE_O,
    PIECE_S,
    PIECE_T,
    PIECE_Z,
)
from falliant.game import GameState
from falliant.renderer import MIN_HEIGHT, MIN_WIDTH, GameRenderer, attract_strip_layout
from falliant.scores import MAX_SCORES
from falliant.ui import STATE_HIGH_SCORES, GameUI


class FakeScreen:
    """Keeps what is drawn as rows of text."""

    def __init__(self, height, width):
        self.size = (height, width)

    def getmaxyx(self):
        return self.size

    def erase(self):
        height, width = self.size
        self.rows = [[" "] * width for _ in range(height)]

    def refresh(self):
        pass

    def addstr(self, y, x, text, attr=0):
        height, width = self.size
        assert y < height - 1 or x + len(text) < width, "curses fails in the last corner"
        self.rows[y][x : x + len(text)] = text


@pytest.fixture
def draw(monkeypatch):
    monkeypatch.setattr(renderer.curses, "color_pair", lambda number: 0)
    monkeypatch.setattr(GameRenderer, "_init_colors", lambda self: None)

    def draw(game, height=MIN_HEIGHT, width=MIN_WIDTH):
        screen = FakeScreen(height, width)
        GameRenderer(screen).draw_game(game)
        return ["".join(row) for row in screen.rows]

    return draw


@pytest.mark.parametrize("mode", [MODE_CLASSIC, MODE_MODERN])
@pytest.mark.parametrize("height", [MIN_HEIGHT, 25, 26, 27, 50])
def test_the_key_hints_leave_the_floor_of_the_well_alone(draw, height, mode):
    rows = draw(GameState(mode), height)
    top = next(y for y, row in enumerate(rows) if "╔" in row)
    left = rows[top].index("╔")
    well = [row[left : left + 2 * BOARD_WIDTH + 2] for row in rows[top:]]
    assert well[0] == "╔" + "═" * 2 * BOARD_WIDTH + "╗"
    assert all(row[0] == row[-1] == "║" for row in well[1 : BOARD_HEIGHT + 1])
    assert well[BOARD_HEIGHT + 1] == "╚" + "═" * 2 * BOARD_WIDTH + "╝"
    assert [y for y, row in enumerate(rows) if row.strip().endswith("Q quit")] == [
        max(height - 2, top + BOARD_HEIGHT + 2)
    ]


def test_a_paused_well_is_blank(draw):
    game = GameState(MODE_CLASSIC)
    game.board[BOARD_HEIGHT - 1][0] = 1
    assert any("║[]" in row for row in draw(game, height=30))
    game.toggle_pause()
    rows = draw(game, height=30)
    assert not any("║[]" in row for row in rows)
    assert any("PAUSED" in row for row in rows)


def test_a_message_wider_than_the_terminal_is_cut_off():
    screen = FakeScreen(3, 20)
    small = GameRenderer.__new__(GameRenderer)  # no colors without a terminal
    small.stdscr = screen
    small.resize()
    assert small.too_small()
    small.draw_too_small()
    assert "".join(screen.rows[2]) == "s at least 60x24 (c "


def test_the_score_screen_says_when_scores_are_not_saved(draw):
    screen = FakeScreen(MIN_HEIGHT, MIN_WIDTH)
    ui = GameUI.__new__(GameUI)  # only what drawing the scores needs
    ui.renderer = GameRenderer(screen)
    ui.state = STATE_HIGH_SCORES
    ui.scores_mode = MODE_MODERN
    entry = {"initials": "AAA", "score": 100, "level": 1, "lines": 0, "date": "2026-01-01"}
    ui.scores = SimpleNamespace(get=lambda mode: [entry] * MAX_SCORES, save_error="")
    ui._render()
    before = ["".join(row) for row in screen.rows]
    assert sum("AAA" in row for row in before) == MAX_SCORES

    # The longest reason I know of, from Windows
    ui.scores.save_error = "The system cannot find the path specified"
    ui._render()
    after = ["".join(row) for row in screen.rows]
    line = "Scores not saved: The system cannot find the path specified"
    changed = [y for y in range(MIN_HEIGHT) if before[y] != after[y]]
    assert [after[y].strip() for y in changed] == [line]
    assert not any(before[y].strip() for y in changed)


def test_menu_piece_strip_fits_the_minimum_terminal():
    origin, pitch, count = attract_strip_layout(MIN_WIDTH)
    right = origin + count * pitch
    assert origin >= 0, (
        "The menu piece strip starts left of column 0. "
        "Size it from attract_strip_layout, which uses the spawn width "
        "of the widest piece. Commit b4344de narrowed a 7*9 strip "
        "(63 columns) because it did not fit a 60-column terminal."
    )
    assert right <= MIN_WIDTH - 1, (
        "The menu piece strip runs into the last column, which curses "
        "will not draw. Size it from attract_strip_layout. "
        "Commit b4344de narrowed a 7*9 strip (63 columns) because it "
        "did not fit a 60-column terminal."
    )


def _next_preview_rows(rows):
    next_y = next(y for y, row in enumerate(rows) if "Next" in row)
    next_x = rows[next_y].index("Next") + 1
    return [rows[next_y + 1][next_x : next_x + 8], rows[next_y + 2][next_x : next_x + 8]]


@pytest.mark.parametrize(
    ("kind", "classic_rows", "modern_rows"),
    [
        (PIECE_T, ["[][][]  ", "  []    "], ["  []    ", "[][][]  "]),
        (PIECE_J, ["[][][]  ", "    []  "], ["[]      ", "[][][]  "]),
        (PIECE_L, ["[][][]  ", "[]      "], ["    []  ", "[][][]  "]),
        (PIECE_I, ["[][][][]", "        "], ["        ", "[][][][]"]),
        (PIECE_O, ["[][]    ", "[][]    "], ["[][]    ", "[][]    "]),
        (PIECE_S, ["  [][]  ", "[][]    "], ["  [][]  ", "[][]    "]),
        (PIECE_Z, ["[][]    ", "  [][]  "], ["[][]    ", "  [][]  "]),
    ],
)
def test_next_preview_matches_mode_spawn_orientation(draw, kind, classic_rows, modern_rows):
    classic = GameState(MODE_CLASSIC)
    classic.next_queue = [kind]
    assert _next_preview_rows(draw(classic)) == classic_rows

    modern = GameState(MODE_MODERN)
    modern.next_queue = [kind]
    assert _next_preview_rows(draw(modern)) == modern_rows
