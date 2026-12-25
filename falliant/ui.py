"""
UI for Falliant: input handling, screen state machine, and the frame loop.

Input is fully drained every frame so fast play never loses keystrokes,
and the game clock uses monotonic time so speed is identical on every
terminal regardless of render cost.
"""

import curses
import re
import time
from typing import List, Optional

from .constants import (
    FRAMERATE,
    GAME_OVER_HOLD,
    HARD_DROP_COOLDOWN,
    KEY_REPEAT_GAP,
    LEVEL_RANGE,
    MODE_CLASSIC,
    MODE_MODERN,
)
from .game import GameState
from .piece import Piece
from .renderer import GameRenderer
from .scores import HighScores

STATE_MENU, STATE_GAME, STATE_HIGH_SCORES, STATE_CONFIRM_QUIT, STATE_ENTER_INITIALS = range(5)

MENU_START, MENU_MODE, MENU_LEVEL, MENU_SCORES, MENU_QUIT = range(5)
MENU_ITEM_COUNT = 5

ENTER_KEYS = (10, 13, curses.KEY_ENTER)
KEY_ESC = 27
MAX_KEYS_PER_FRAME = 16

# A key that the terminal's description does not name comes from curses byte by
# byte: ESC, "[" or "O", parameters, and one last character
RAW_KEY = re.compile(r"\x1b([\[O][ -?]*[@-~]?)")
RAW_KEY_START = re.compile(r"\x1b([\[O][ -?]*)?\Z")
# These count as the key they are. Any other does nothing.
RAW_KEYS = {
    "[A": curses.KEY_UP,
    "OA": curses.KEY_UP,
    "[B": curses.KEY_DOWN,
    "OB": curses.KEY_DOWN,
    "[C": curses.KEY_RIGHT,
    "OC": curses.KEY_RIGHT,
    "[D": curses.KEY_LEFT,
    "OD": curses.KEY_LEFT,
    "OM": curses.KEY_ENTER,  # on the number pad
}


class GameUI:
    """Runs the game loop and routes input to the active screen."""

    def __init__(self, stdscr):
        self.stdscr = stdscr
        try:
            curses.curs_set(0)
        except curses.error:
            pass  # not every terminal can hide its cursor
        stdscr.nodelay(True)
        stdscr.keypad(True)

        self.renderer = GameRenderer(stdscr)
        self.scores = HighScores()
        self.state = STATE_MENU
        self.running = True

        self.game: Optional[GameState] = None
        self.game_over_qualifies = False
        self._game_over_time = 0.0
        # No drop yet: -inf, not 0.0, because the monotonic clock can itself
        # be near zero and would make the first drop look like a repeat
        self._last_hard_drop = float("-inf")
        self._last_down = float("-inf")
        self._down_presses: List[Optional[Piece]] = []
        self._down_piece: Optional[Piece] = None

        self.menu_index = MENU_START
        self.mode = MODE_MODERN
        self.level = LEVEL_RANGE[MODE_MODERN][0]
        self.scores_mode = MODE_MODERN

        self.confirm_quit_yes = False

        self.initials = ["A", "A", "A"]
        self.initial_index = 0
        self.pending: Optional[dict] = None

    # ------------------------------------------------------------------
    # Input plumbing

    def _read_keys(self) -> List[int]:
        """Drain all pending input for this frame."""
        keys = ""
        # Past the limit, finish a sequence that has started
        while len(keys) < MAX_KEYS_PER_FRAME or RAW_KEY_START.search(keys):
            key = self.stdscr.getch()
            if key == -1:
                break
            if key == curses.KEY_RESIZE:
                self.renderer.resize()
                continue
            keys += chr(key)
        return [ord(key) for key in RAW_KEY.sub(self._raw_key, keys)]

    @staticmethod
    def _raw_key(sequence: "re.Match[str]") -> str:
        name = sequence[1]
        return chr(RAW_KEYS[name]) if name in RAW_KEYS else ""

    @staticmethod
    def _is(key: int, *chars: str) -> bool:
        return any(key in (ord(c.lower()), ord(c.upper())) for c in chars)

    # ------------------------------------------------------------------
    # Menu
    #
    # Several keys can arrive in one frame. Each handler returns when a key
    # leaves its screen, so the rest are not taken as input for a closed one.

    def _handle_menu(self, keys: List[int]):
        for key in keys:
            if key == curses.KEY_UP or self._is(key, "w"):
                self.menu_index = (self.menu_index - 1) % MENU_ITEM_COUNT
            elif key == curses.KEY_DOWN or self._is(key, "s"):
                self.menu_index = (self.menu_index + 1) % MENU_ITEM_COUNT
            elif key == curses.KEY_LEFT or self._is(key, "a"):
                self._adjust_menu(-1)
            elif key == curses.KEY_RIGHT or self._is(key, "d"):
                self._adjust_menu(1)
            elif key in ENTER_KEYS:
                self._select_menu()
                if self.state != STATE_MENU or not self.running:
                    return
            elif self._is(key, "q"):
                self.running = False
                return

    def _adjust_menu(self, delta: int):
        if self.menu_index == MENU_MODE:
            self._toggle_mode()
        elif self.menu_index == MENU_LEVEL:
            low, high = LEVEL_RANGE[self.mode]
            self.level = max(low, min(high, self.level + delta))

    def _toggle_mode(self):
        self.mode = MODE_CLASSIC if self.mode == MODE_MODERN else MODE_MODERN
        low, high = LEVEL_RANGE[self.mode]
        self.level = max(low, min(high, self.level))

    def _select_menu(self):
        if self.menu_index == MENU_START:
            self._start_game()
        elif self.menu_index == MENU_MODE:
            self._toggle_mode()
        elif self.menu_index == MENU_SCORES:
            self.scores_mode = self.mode
            self.state = STATE_HIGH_SCORES
        elif self.menu_index == MENU_QUIT:
            self.running = False

    def _start_game(self):
        self.game = GameState(self.mode, self.level)
        self.game_over_qualifies = False
        self._last_hard_drop = float("-inf")
        self.state = STATE_GAME

    # ------------------------------------------------------------------
    # Gameplay

    def _handle_game(self, keys: List[int]):
        game = self.game
        if game is None:
            return
        if game.game_over:
            if keys and self._game_over_time >= GAME_OVER_HOLD:
                if self.game_over_qualifies:
                    self._begin_initials()
                else:
                    self.state = STATE_MENU
            return

        for key in keys:
            if game.game_over:
                return  # an earlier key of this frame ended the game
            if key == curses.KEY_LEFT or self._is(key, "a"):
                game.move_left()
            elif key == curses.KEY_RIGHT or self._is(key, "d"):
                game.move_right()
            elif key == curses.KEY_DOWN or self._is(key, "s"):
                if game.mode == MODE_MODERN or self._is_down_for(game.current):
                    game.soft_drop()
            elif key == curses.KEY_UP or self._is(key, "w", "x"):
                game.rotate(clockwise=True)
            elif self._is(key, "z"):
                game.rotate(clockwise=False)
            elif key == ord(" "):
                # Terminal key repeat makes a held spacebar fire many times;
                # a short cooldown keeps one press to one drop
                now = time.monotonic()
                if now - self._last_hard_drop >= HARD_DROP_COOLDOWN:
                    if game.hard_drop():
                        self._last_hard_drop = now
            elif self._is(key, "c"):
                game.hold()
            elif self._is(key, "p"):
                game.toggle_pause()
            elif self._is(key, "q"):
                # Deliberately not bound to ESC: terminals that don't use
                # application keypad mode leak a bare ESC before every
                # arrow key, which would open this dialog constantly
                self.confirm_quit_yes = False
                self.state = STATE_CONFIRM_QUIT
                return

    def _handle_confirm_quit(self, keys: List[int]):
        for key in keys:
            if key == curses.KEY_LEFT or self._is(key, "a", "n"):
                self.confirm_quit_yes = False
                if self._is(key, "n"):
                    self.state = STATE_GAME
                    return
            elif key == curses.KEY_RIGHT or self._is(key, "d"):
                self.confirm_quit_yes = True
            elif self._is(key, "y"):
                self._quit_game()
                return
            elif key in ENTER_KEYS:
                if self.confirm_quit_yes:
                    self._quit_game()
                else:
                    self.state = STATE_GAME
                return
            elif key == KEY_ESC or self._is(key, "q"):
                self.state = STATE_GAME
                return

    def _quit_game(self):
        game = self.game
        if game and not game.game_over and self.scores.qualifies(game.mode, game.score):
            self._begin_initials()
        else:
            self.state = STATE_MENU

    def _is_down_for(self, piece: Optional[Piece]) -> bool:
        """Whether a Down key was pressed for this piece or is held since another.

        The NES wants a new press for each piece. A terminal does not say when a
        key is let go. It sends a held key once, waits, and then repeats it fast.
        """
        now = time.monotonic()
        fast = now - self._last_down <= KEY_REPEAT_GAP
        self._last_down = now
        if not fast:
            # A new press, or the first repeat of the one before
            self._down_presses = self._down_presses[-1:] + [piece]
            return True
        if self._down_presses:
            # The last one was a first repeat if there is one before it
            self._down_piece = self._down_presses[0]
            self._down_presses = []
        return piece is self._down_piece

    # ------------------------------------------------------------------
    # High scores and initials

    def _handle_high_scores(self, keys: List[int]):
        for key in keys:
            if key in (curses.KEY_LEFT, curses.KEY_RIGHT, ord("\t")) or self._is(
                key, "a", "d"
            ):
                self.scores_mode = (
                    MODE_CLASSIC if self.scores_mode == MODE_MODERN else MODE_MODERN
                )
            elif key == KEY_ESC or key in ENTER_KEYS or self._is(key, "q"):
                self.state = STATE_MENU
                return

    def _begin_initials(self):
        game = self.game
        self.pending = {
            "mode": game.mode,
            "score": game.score,
            "level": game.level,
            "lines": game.lines_cleared,
        }
        self.initials = ["A", "A", "A"]
        self.initial_index = 0
        self.state = STATE_ENTER_INITIALS

    def _handle_initials(self, keys: List[int]):
        for key in keys:
            if key == curses.KEY_UP:
                self._cycle_initial(1)
            elif key == curses.KEY_DOWN:
                self._cycle_initial(-1)
            elif key == curses.KEY_LEFT:
                self.initial_index = (self.initial_index - 1) % 3
            elif key == curses.KEY_RIGHT:
                self.initial_index = (self.initial_index + 1) % 3
            elif key in ENTER_KEYS:
                self._save_initials()
                return
            elif key == KEY_ESC:
                self.pending = None
                self.state = STATE_MENU
                return
            elif ord("a") <= key <= ord("z") or ord("A") <= key <= ord("Z"):
                self.initials[self.initial_index] = chr(key).upper()
                self.initial_index = min(2, self.initial_index + 1)

    def _cycle_initial(self, step: int):
        current = ord(self.initials[self.initial_index]) - ord("A")
        self.initials[self.initial_index] = chr((current + step) % 26 + ord("A"))

    def _save_initials(self):
        pending = self.pending
        self.scores.add(
            pending["mode"],
            "".join(self.initials),
            pending["score"],
            pending["level"],
            pending["lines"],
        )
        self.scores_mode = pending["mode"]
        self.pending = None
        self.state = STATE_HIGH_SCORES

    # ------------------------------------------------------------------
    # Main loop

    def run(self):
        frame = 1.0 / FRAMERATE
        last = time.monotonic()
        next_frame = last + frame

        while self.running:
            now = time.monotonic()
            dt = min(now - last, 0.1)  # clamp huge gaps (suspend, debugger)
            last = now

            self._step(self._read_keys(), dt)

            self._render()

            next_frame += frame
            delay = next_frame - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            else:
                next_frame = time.monotonic()

    def _step(self, keys: List[int], dt: float):
        """Advance one frame: route input, then run the game clock."""
        if self.state == STATE_GAME and self.renderer.too_small():
            # Nobody can play what the screen does not show
            if self.game and not self.game.paused:
                self.game.toggle_pause()
            return

        # A game can end from a keypress (a hard drop that tops out) as well
        # as from the clock, so note the game before input is handled. The
        # identity check keeps a finished game from masking a new one.
        game_before = self.game
        was_over = game_before is not None and game_before.game_over

        if self.state == STATE_MENU:
            self._handle_menu(keys)
        elif self.state == STATE_GAME:
            self._handle_game(keys)
        elif self.state == STATE_HIGH_SCORES:
            self._handle_high_scores(keys)
        elif self.state == STATE_CONFIRM_QUIT:
            self._handle_confirm_quit(keys)
        elif self.state == STATE_ENTER_INITIALS:
            self._handle_initials(keys)

        if self.state == STATE_GAME and self.game:
            if self.game is not game_before:
                was_over = False
            self.game.update(dt)
            self._game_over_time += dt
            if self.game.game_over and not was_over:
                self._game_over_time = 0.0
                self.game_over_qualifies = self.scores.qualifies(
                    self.game.mode, self.game.score
                )

    def _render(self):
        if self.renderer.too_small():
            self.renderer.draw_too_small()
            return
        if self.state == STATE_MENU:
            self.renderer.draw_menu(
                self.menu_index, self.mode, self.level, self.scores.best(self.mode)
            )
        elif self.state == STATE_GAME and self.game:
            self.renderer.draw_game(self.game, self.game_over_qualifies)
        elif self.state == STATE_HIGH_SCORES:
            self.renderer.draw_high_scores(
                self.scores.get(self.scores_mode), self.scores_mode, self.scores.save_error
            )
        elif self.state == STATE_CONFIRM_QUIT:
            self.renderer.draw_confirm_quit(self.confirm_quit_yes)
        elif self.state == STATE_ENTER_INITIALS and self.pending:
            self.renderer.draw_enter_initials(
                self.initials,
                self.initial_index,
                self.pending["score"],
                self.pending["mode"],
            )
