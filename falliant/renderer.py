"""
Renderer for Falliant. All curses drawing lives here.

Every screen uses erase() rather than clear(): both wipe the virtual
screen, but clear() also forces a full physical repaint, which flickers.
curses diffs the virtual and physical screens on refresh, so erase()
gives flicker-free rendering for free.
"""

import curses
from typing import Dict, List, Optional

from .constants import (
    BOARD_HEIGHT,
    BOARD_WIDTH,
    CLASSIC_SPAWN,
    GAME_NAME,
    MODE_CLASSIC,
    MODE_MODERN,
    PIECE_CELLS,
)
from .game import GameState

MIN_WIDTH = 60
MIN_HEIGHT = 24

CELL = "[]"
GHOST = "░░"


def attract_strip_layout(width: int):
    pitch = 0
    for states in PIECE_CELLS:
        for cx, _cy in states[0]:
            pitch = max(pitch, cx * len(CELL) + len(CELL))
    count = len(PIECE_CELLS)
    origin = (width - count * pitch) // 2
    return origin, pitch, count

# Color pair ids. Pairs 1-7 are the pieces, indexed by piece kind + 1.
PAIR_HIGHLIGHT = 8
PAIR_TITLE = 9

TITLE_ART = [
    "    _________    __    __    _______    _   ________",
    "   / ____/   |  / /   / /   /  _/   |  / | / /_  __/",
    "  / /_  / /| | / /   / /    / // /| | /  |/ / / /   ",
    " / __/ / ___ |/ /___/ /____/ // ___ |/ /|  / / /    ",
    "/_/   /_/  |_/_____/_____/___/_/  |_/_/ |_/ /_/     ",
]

MODE_LABELS = {MODE_CLASSIC: "Classic", MODE_MODERN: "Modern"}

BORDER_H = "═"
BORDER_V = "║"
BORDER_TL = "╔"
BORDER_TR = "╗"
BORDER_BL = "╚"
BORDER_BR = "╝"


class GameRenderer:
    """Draws every screen of the game to the terminal."""

    def __init__(self, stdscr):
        self.stdscr = stdscr
        self.resize()
        self._init_colors()

    def resize(self):
        self.height, self.width = self.stdscr.getmaxyx()

    def too_small(self) -> bool:
        return self.width < MIN_WIDTH or self.height < MIN_HEIGHT

    def _init_colors(self):
        curses.start_color()
        if not curses.has_colors():
            # start_color() lets this pass, and init_pair() below then raises
            # ValueError, not curses.error, since Python 3.10
            raise curses.error("this terminal has no color")
        # L-piece is orange when the terminal has 256 colors, white otherwise
        orange = 208 if curses.COLORS >= 256 else curses.COLOR_WHITE
        piece_colors = [
            curses.COLOR_CYAN,  # I
            curses.COLOR_YELLOW,  # O
            curses.COLOR_MAGENTA,  # T
            curses.COLOR_BLUE,  # J
            orange,  # L
            curses.COLOR_GREEN,  # S
            curses.COLOR_RED,  # Z
        ]
        for i, color in enumerate(piece_colors):
            try:
                curses.init_pair(i + 1, color, curses.COLOR_BLACK)
            except curses.error:
                curses.init_pair(i + 1, curses.COLOR_WHITE, curses.COLOR_BLACK)
        curses.init_pair(PAIR_HIGHLIGHT, curses.COLOR_BLACK, curses.COLOR_WHITE)
        curses.init_pair(PAIR_TITLE, curses.COLOR_YELLOW, curses.COLOR_BLACK)

    # ------------------------------------------------------------------
    # Low-level helpers

    def _safe_addstr(self, y: int, x: int, string: str, attr=0):
        if not 0 <= y < self.height:
            return
        if x < 0:
            string = string[-x:]
            x = 0
        max_len = self.width - x - 1  # curses cannot fill the last corner
        if max_len <= 0:
            return
        try:
            self.stdscr.addstr(y, x, string[:max_len], attr)
        except curses.error:
            pass

    def _center(self, y: int, text: str, attr=0):
        self._safe_addstr(y, (self.width - len(text)) // 2, text, attr)

    def _draw_borders(self, top: int, left: int, inner_height: int, inner_width: int):
        for x in range(left + 1, left + inner_width + 1):
            self._safe_addstr(top, x, BORDER_H)
            self._safe_addstr(top + inner_height + 1, x, BORDER_H)
        for y in range(top + 1, top + inner_height + 1):
            self._safe_addstr(y, left, BORDER_V)
            self._safe_addstr(y, left + inner_width + 1, BORDER_V)
        self._safe_addstr(top, left, BORDER_TL)
        self._safe_addstr(top, left + inner_width + 1, BORDER_TR)
        self._safe_addstr(top + inner_height + 1, left, BORDER_BL)
        self._safe_addstr(top + inner_height + 1, left + inner_width + 1, BORDER_BR)

    def _draw_mini_piece(
        self, kind: int, y: int, x: int, attr_extra=0, mode: str = MODE_MODERN
    ):
        """Draw a piece in its spawn orientation at a screen position."""
        if mode == MODE_CLASSIC:
            state, _, dy = CLASSIC_SPAWN[kind]
        else:
            state, dy = 0, 0
        attr = curses.color_pair(kind + 1) | attr_extra
        for cx, cy in PIECE_CELLS[kind][state]:
            self._safe_addstr(y + cy + dy, x + cx * 2, CELL, attr)

    def draw_too_small(self):
        self.stdscr.erase()
        self._center(self.height // 2 - 1, "Terminal too small!")
        self._center(
            self.height // 2 + 1,
            f"{GAME_NAME} needs at least {MIN_WIDTH}x{MIN_HEIGHT} "
            f"(current: {self.width}x{self.height})",
        )
        self.stdscr.refresh()

    # ------------------------------------------------------------------
    # Game screen

    def draw_game(self, game: GameState, high_score_pending: bool = False):
        self.stdscr.erase()

        board_width = BOARD_WIDTH * 2  # each cell is two characters
        sidebar_width = 18
        total = board_width + 2 + 3 + sidebar_width
        board_x = max(0, (self.width - total) // 2)
        board_y = max(1, (self.height - (BOARD_HEIGHT + 2)) // 2)
        sidebar_x = board_x + board_width + 2 + 3

        self._draw_borders(board_y, board_x, BOARD_HEIGHT, board_width)

        if game.paused:
            # Blank the well while paused: no planning on company time
            mid = board_y + BOARD_HEIGHT // 2
            self._center_in_board(mid, board_x, board_width, "PAUSED", curses.A_BOLD)
            self._center_in_board(mid + 1, board_x, board_width, "P to resume")
        else:
            self._draw_cells(game, board_y, board_x)

        self._draw_sidebar(game, board_y, sidebar_x)

        if game.event_timer > 0 and game.event and not game.paused:
            self._center_in_board(
                board_y - 1,
                board_x,
                board_width,
                f" {game.event} ",
                curses.color_pair(PAIR_TITLE) | curses.A_BOLD | curses.A_BLINK,
            )

        hint = (
            "←→↓ move  ↑/Z rotate  SPACE drop  C hold  P pause  Q quit"
            if game.mode == MODE_MODERN
            else "←→ move  ↓ drop  ↑/Z rotate  P pause  Q quit"
        )
        # In 24 rows only the last one is free below the floor of the well
        self._center(max(self.height - 2, board_y + BOARD_HEIGHT + 2), hint)

        if game.game_over:
            self._draw_game_over(game, high_score_pending)

        self.stdscr.refresh()

    def _center_in_board(self, y: int, board_x: int, board_width: int, text: str, attr=0):
        x = board_x + 1 + (board_width - len(text)) // 2
        self._safe_addstr(y, x, text, attr)

    def _draw_cells(self, game: GameState, board_y: int, board_x: int):
        # Placed cells, with completed rows flashing during the clear animation
        flash_on = int(game.clear_timer / 0.09) % 2 == 0 if game.clearing_lines else False
        clearing = set(game.clearing_lines)
        for y in range(BOARD_HEIGHT):
            row_flashes = y in clearing and flash_on
            for x in range(BOARD_WIDTH):
                value = game.board[y][x]
                if not value:
                    continue
                attr = (
                    curses.A_REVERSE | curses.A_BOLD
                    if row_flashes
                    else curses.color_pair(value)
                )
                self._safe_addstr(board_y + 1 + y, board_x + 1 + x * 2, CELL, attr)

        if game.game_over:
            return

        # Ghost first so the real piece draws over it when they overlap
        if game.current:
            pair = curses.color_pair(game.current.kind + 1)
            for x, y in game.ghost_cells():
                if 0 <= y < BOARD_HEIGHT and 0 <= x < BOARD_WIDTH:
                    self._safe_addstr(
                        board_y + 1 + y, board_x + 1 + x * 2, GHOST, pair | curses.A_DIM
                    )
            for x, y in game.current.cells():
                if 0 <= y < BOARD_HEIGHT and 0 <= x < BOARD_WIDTH:
                    self._safe_addstr(
                        board_y + 1 + y, board_x + 1 + x * 2, CELL, pair | curses.A_BOLD
                    )

    def _draw_sidebar(self, game: GameState, board_y: int, x: int):
        title_attr = curses.color_pair(PAIR_TITLE) | curses.A_BOLD
        self._safe_addstr(board_y, x, GAME_NAME.upper(), title_attr)
        self._safe_addstr(board_y + 1, x, f"{MODE_LABELS[game.mode]} Mode")

        self._safe_addstr(board_y + 3, x, f"Score {game.score:>9}")
        self._safe_addstr(board_y + 4, x, f"Level {game.level:>9}")
        self._safe_addstr(board_y + 5, x, f"Lines {game.lines_cleared:>9}")

        self._safe_addstr(board_y + 7, x, "Next", curses.A_UNDERLINE)
        for i, kind in enumerate(game.next_queue):
            self._draw_mini_piece(kind, board_y + 8 + i * 3, x + 1, mode=game.mode)

        if game.mode == MODE_MODERN:
            self._safe_addstr(board_y + 17, x, "Hold", curses.A_UNDERLINE)
            if game.hold_kind is not None:
                extra = 0 if game.can_hold else curses.A_DIM
                self._draw_mini_piece(game.hold_kind, board_y + 18, x + 1, extra)

    def _draw_game_over(self, game: GameState, high_score_pending: bool):
        box_width = 40
        box_height = 7
        top = self.height // 2 - box_height // 2
        left = (self.width - box_width) // 2
        for y in range(box_height):
            self._safe_addstr(top + y, left, " " * box_width, curses.A_REVERSE)
        self._center(top + 1, "GAME OVER", curses.A_REVERSE | curses.A_BOLD)
        self._center(top + 3, f"Final Score: {game.score}", curses.A_REVERSE)
        message = (
            "NEW HIGH SCORE! Press any key..."
            if high_score_pending
            else "Press any key to continue..."
        )
        self._center(top + 5, message, curses.A_REVERSE)

    # ------------------------------------------------------------------
    # Menu

    def draw_menu(self, selected: int, mode: str, level: int, best: Optional[int]):
        self.stdscr.erase()

        art_y = max(1, self.height // 2 - 10)
        art_x = (self.width - len(TITLE_ART[0])) // 2
        title_attr = curses.color_pair(PAIR_TITLE) | curses.A_BOLD
        for i, line in enumerate(TITLE_ART):
            self._safe_addstr(art_y + i, art_x, line, title_attr)

        strip_y = art_y + 6
        origin, pitch, count = attract_strip_layout(self.width)
        for kind in range(count):
            self._draw_mini_piece(kind, strip_y, origin + kind * pitch)

        items = [
            "Start Game",
            f"Mode  < {MODE_LABELS[mode]:7} >",
            f"Level < {level:2d}      >",
            "High Scores",
            "Quit",
        ]
        menu_y = strip_y + 4
        for i, item in enumerate(items):
            attr = curses.color_pair(PAIR_HIGHLIGHT) if i == selected else 0
            self._center(menu_y + i, f"  {item}  ", attr)

        if best is not None:
            self._center(
                menu_y + len(items) + 2,
                f"Best ({MODE_LABELS[mode]}): {best}",
                curses.A_BOLD,
            )

        self._center(self.height - 2, "↑↓ select  ←→ adjust  ENTER confirm  Q quit")
        self.stdscr.refresh()

    # ------------------------------------------------------------------
    # High scores

    def draw_high_scores(self, entries: List[Dict], mode: str, save_error: str = ""):
        self.stdscr.erase()
        self._center(2, "HIGH SCORES", curses.color_pair(PAIR_TITLE) | curses.A_BOLD)

        tabs_y = 4
        tab_x = self.width // 2 - 11
        for i, m in enumerate((MODE_CLASSIC, MODE_MODERN)):
            label = f" {MODE_LABELS[m].upper()} "
            attr = curses.color_pair(PAIR_HIGHLIGHT) if m == mode else 0
            self._safe_addstr(tabs_y, tab_x + i * 12, label, attr)

        header_y = 6
        header_x = self.width // 2 - 24
        columns = (("RANK", 0), ("NAME", 7), ("SCORE", 14), ("LEVEL", 24), ("LINES", 31), ("DATE", 38))
        for label, offset in columns:
            self._safe_addstr(header_y, header_x + offset, label, curses.A_UNDERLINE)

        if entries:
            for i, entry in enumerate(entries):
                y = header_y + 2 + i
                self._safe_addstr(y, header_x, f"{i + 1:2d}.")
                self._safe_addstr(y, header_x + 7, entry.get("initials", "---"))
                self._safe_addstr(y, header_x + 14, f"{entry['score']:>8}")
                self._safe_addstr(y, header_x + 24, f"{entry.get('level', 0):>5}")
                self._safe_addstr(y, header_x + 31, f"{entry.get('lines', 0):>5}")
                self._safe_addstr(y, header_x + 38, entry.get("date", ""))
        else:
            self._center(header_y + 2, "No high scores yet!")

        if save_error:
            self._center(self.height - 4, f"Scores not saved: {save_error}", curses.A_BOLD)
        self._center(self.height - 2, "←→ switch mode  ESC back")
        self.stdscr.refresh()

    # ------------------------------------------------------------------
    # Initials entry

    def draw_enter_initials(
        self, initials: List[str], selected: int, score: int, mode: str
    ):
        self.stdscr.erase()
        top = self.height // 2 - 6

        self._center(top, "NEW HIGH SCORE!", curses.color_pair(PAIR_TITLE) | curses.A_BOLD)
        self._center(top + 2, f"{score} points  ({MODE_LABELS[mode]} Mode)")
        self._center(top + 4, "Enter your initials:")

        boxes_y = top + 6
        total_width = 3 * 5 + 2 * 2
        start_x = (self.width - total_width) // 2
        for i in range(3):
            x = start_x + i * 7
            attr = curses.A_BOLD if i == selected else 0
            self._safe_addstr(boxes_y, x, "+---+", attr)
            self._safe_addstr(boxes_y + 1, x, "|", attr)
            self._safe_addstr(boxes_y + 1, x + 4, "|", attr)
            self._safe_addstr(boxes_y + 2, x, "+---+", attr)
            letter_attr = curses.A_BOLD | (curses.A_REVERSE if i == selected else 0)
            self._safe_addstr(boxes_y + 1, x + 2, initials[i], letter_attr)

        self._center(boxes_y + 5, "Type letters, or ↑↓ to cycle and ←→ to move")
        self._center(boxes_y + 6, "ENTER confirm  ESC cancel")
        self.stdscr.refresh()

    # ------------------------------------------------------------------
    # Quit confirmation

    def draw_confirm_quit(self, yes_selected: bool):
        self.stdscr.erase()
        top = self.height // 2 - 3
        left = (self.width - 40) // 2
        self._draw_borders(top, left, 4, 40)
        self._center(top + 2, "Quit to menu? Progress will be lost.")
        no_attr = 0 if yes_selected else curses.color_pair(PAIR_HIGHLIGHT)
        yes_attr = curses.color_pair(PAIR_HIGHLIGHT) if yes_selected else 0
        center_x = self.width // 2
        self._safe_addstr(top + 4, center_x - 8, " No ", no_attr)
        self._safe_addstr(top + 4, center_x + 4, " Yes ", yes_attr)
        self._center(self.height - 2, "←→ select  ENTER confirm  ESC back")
        self.stdscr.refresh()
