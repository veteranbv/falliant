"""
Game state and rules for Falliant.

Pure logic, no curses. Two rule sets are supported:

- Classic: NES-style (1989). Biased re-roll randomizer, no wall kicks,
  pieces lock on the gravity tick that grounds them, no hold or hard
  drop, scoring multiplies by (level + 1).
- Modern: guideline-style (2006+). 7-bag randomizer, SRS wall kicks,
  lock delay with move resets, hold, ghost piece, hard drop, T-spins,
  combos, back-to-back bonuses, scoring multiplies by level.

Timing is real-time: the UI calls update(dt) with elapsed seconds, so
game speed is independent of the terminal's render rate.
"""

import random
from typing import List, Optional

from .constants import (
    BACK_TO_BACK_DENOMINATOR,
    BACK_TO_BACK_NUMERATOR,
    BOARD_HEIGHT,
    BOARD_WIDTH,
    CLASSIC_GRAVITY_FRAMES,
    CLASSIC_LINE_SCORES,
    CLASSIC_SPAWN,
    COMBO_SCORE,
    EVENT_DURATION,
    FRAMERATE,
    HARD_DROP_SCORE,
    KICKS_I,
    KICKS_JLSTZ,
    LEVEL_RANGE,
    LINE_CLEAR_DURATION,
    LOCK_DELAY,
    LOCK_RESET_LIMIT,
    MODE_CLASSIC,
    MODE_MODERN,
    MODERN_LINE_SCORES,
    MODERN_SPEED_CAP,
    PERFECT_CLEAR_BACK_TO_BACK_SCORE,
    PERFECT_CLEAR_SCORES,
    PIECE_BOX_SIZE,
    PIECE_I,
    PIECE_O,
    PIECE_S,
    PIECE_T,
    PIECE_Z,
    PREVIEW_COUNT,
    SOFT_DROP_SCORE,
    TSPIN_MINI_SCORES,
    TSPIN_SCORES,
)
from .piece import Piece


class GameState:
    """One game in progress, under either classic or modern rules."""

    def __init__(
        self,
        mode: str = MODE_MODERN,
        starting_level: Optional[int] = None,
        rng: Optional[random.Random] = None,
    ):
        if mode not in (MODE_CLASSIC, MODE_MODERN):
            raise ValueError(f"unknown mode: {mode!r}")
        self.mode = mode
        self.rng = rng if rng is not None else random.Random()

        low, high = LEVEL_RANGE[mode]
        if starting_level is None:
            starting_level = low
        self.starting_level = max(low, min(high, starting_level))
        self.level = self.starting_level

        self.board = [[0] * BOARD_WIDTH for _ in range(BOARD_HEIGHT)]
        self.score = 0
        self.lines_cleared = 0
        self.game_over = False
        self.paused = False

        # Piece supply
        self._bag: List[int] = []
        self._last_kind: Optional[int] = None
        self.next_queue = [self._next_kind() for _ in range(PREVIEW_COUNT[mode])]
        self.hold_kind: Optional[int] = None
        self.can_hold = True

        # Timers and per-piece state
        self.current: Optional[Piece] = None
        self._gravity_accum = 0.0
        self._grounded = False
        self._lock_timer = 0.0
        self._lock_resets = 0
        self._lowest_row = 0
        self._last_action_rotation = False
        self._last_kick_index = 0

        # Line clear animation
        self.clearing_lines: List[int] = []
        self.clear_timer = 0.0

        # Clear callouts ("FALLIANT!", "T-SPIN DOUBLE!", ...)
        self.event: Optional[str] = None
        self.event_timer = 0.0

        # Modern scoring state
        self.combo = -1
        self.back_to_back = False

        self._spawn_from_queue()

    # ------------------------------------------------------------------
    # Piece supply

    def _next_kind(self) -> int:
        if self.mode == MODE_MODERN:
            # 7-bag: every piece appears once per bag, no droughts
            if not self._bag:
                self._bag = list(range(7))
                self.rng.shuffle(self._bag)
            return self._bag.pop()
        # NES randomizer: roll 0-7; 7 or a repeat triggers one re-roll,
        # which biases against repeats but never rules them out
        roll = self.rng.randrange(8)
        if roll == 7 or roll == self._last_kind:
            roll = self.rng.randrange(7)
        self._last_kind = roll
        return roll

    def _spawn_from_queue(self):
        kind = self.next_queue.pop(0)
        self.next_queue.append(self._next_kind())
        self._spawn(kind)
        self.can_hold = True

    def _spawn(self, kind: int):
        if self.mode == MODE_CLASSIC:
            piece = Piece(kind, *CLASSIC_SPAWN[kind])
        else:
            piece = Piece(kind, 0, (BOARD_WIDTH - PIECE_BOX_SIZE[kind]) // 2, 0)
        self.current = piece
        self._gravity_accum = 0.0
        self._lock_timer = 0.0
        self._lock_resets = 0
        self._lowest_row = 0
        self._last_action_rotation = False
        self._grounded = False
        if self._collides(piece):
            self.game_over = True
        else:
            self._update_grounded()

    # ------------------------------------------------------------------
    # Collision and grounding

    def _collides(self, piece: Piece) -> bool:
        for x, y in piece.cells():
            if x < 0 or x >= BOARD_WIDTH or y >= BOARD_HEIGHT:
                return True
            if y < 0:
                # The NES lets a piece stick out above the top, unseen
                if self.mode == MODE_MODERN:
                    return True
            elif self.board[y][x]:
                return True
        return False

    def _update_grounded(self):
        piece = self.current
        assert piece is not None
        piece.y += 1
        self._grounded = self._collides(piece)
        piece.y -= 1

    def _after_successful_action(self):
        was_grounded = self._grounded
        self._update_grounded()
        assert self.current is not None
        lowest = max(y for _, y in self.current.cells())
        if lowest > self._lowest_row:
            # Only a row it has not reached before gives the piece a fresh
            # lock delay. A kick can lift it, and falling back is no progress.
            self._lowest_row = lowest
            self._lock_timer = 0.0
            self._lock_resets = 0
        elif was_grounded and self._lock_resets < LOCK_RESET_LIMIT:
            # Moving or rotating on the ground restarts the lock delay,
            # a limited number of times so pieces can't float forever
            self._lock_timer = 0.0
            self._lock_resets += 1

    def _active(self) -> bool:
        return (
            self.current is not None
            and not self.paused
            and not self.game_over
            and not self.clearing_lines
        )

    # ------------------------------------------------------------------
    # Player actions

    def _try_move(self, dx: int, dy: int) -> bool:
        piece = self.current
        assert piece is not None  # callers check _active() first
        piece.x += dx
        piece.y += dy
        if self._collides(piece):
            piece.x -= dx
            piece.y -= dy
            return False
        self._last_action_rotation = False
        self._after_successful_action()
        return True

    def move_left(self) -> bool:
        return self._active() and self._try_move(-1, 0)

    def move_right(self) -> bool:
        return self._active() and self._try_move(1, 0)

    def soft_drop(self) -> bool:
        if not self._active():
            return False
        if self._try_move(0, 1):
            self.score += SOFT_DROP_SCORE
            self._gravity_accum = 0.0
            return True
        if self.mode == MODE_CLASSIC:
            # NES: pressing down against the stack locks immediately
            self._lock_piece()
        return False

    def hard_drop(self) -> bool:
        if self.mode != MODE_MODERN or not self._active():
            return False
        distance = 0
        while self._try_move(0, 1):
            distance += 1
        self.score += HARD_DROP_SCORE * distance
        self._lock_piece()
        return True

    def rotate(self, clockwise: bool = True) -> bool:
        if not self._active():
            return False
        piece = self.current
        assert piece is not None
        if piece.kind == PIECE_O:
            return False

        old = piece.rotation
        if self.mode == MODE_CLASSIC and piece.kind in (PIECE_S, PIECE_Z, PIECE_I):
            # NES S/Z/I only have two orientations, states 2 and 1
            new = 3 - old
        else:
            new = (old + (1 if clockwise else 3)) % 4

        kicks: tuple
        if self.mode == MODE_CLASSIC:
            kicks = ((0, 0),)  # NES has no wall kicks
        else:
            table = KICKS_I if piece.kind == PIECE_I else KICKS_JLSTZ
            kicks = table[(old, new)]

        for index, (dx, dy) in enumerate(kicks):
            piece.rotation = new
            piece.x += dx
            piece.y += dy
            if not self._collides(piece):
                self._last_action_rotation = True
                self._last_kick_index = index
                self._after_successful_action()
                return True
            piece.x -= dx
            piece.y -= dy
            piece.rotation = old
        return False

    def hold(self) -> bool:
        if self.mode != MODE_MODERN or not self._active() or not self.can_hold:
            return False
        assert self.current is not None
        kind = self.current.kind
        if self.hold_kind is None:
            self.hold_kind = kind
            self._spawn_from_queue()
        else:
            swapped = self.hold_kind
            self.hold_kind = kind
            self._spawn(swapped)
        self.can_hold = False
        return True

    def toggle_pause(self):
        if not self.game_over:
            self.paused = not self.paused

    # ------------------------------------------------------------------
    # Time step

    def _seconds_per_row(self) -> float:
        if self.mode == MODE_CLASSIC:
            frames = CLASSIC_GRAVITY_FRAMES.get(self.level)
            if frames is None:
                frames = 2 if self.level < 29 else 1
            return frames / FRAMERATE
        speed_level = min(self.level, MODERN_SPEED_CAP)
        return (0.8 - (speed_level - 1) * 0.007) ** (speed_level - 1)

    def update(self, dt: float):
        """Advance the game by dt seconds of real time."""
        if self.paused or self.game_over:
            return

        if self.event_timer > 0:
            self.event_timer = max(0.0, self.event_timer - dt)

        if self.clearing_lines:
            self.clear_timer -= dt
            if self.clear_timer <= 0:
                self._finish_clear()
            return

        if self.current is None:
            return

        self._update_grounded()
        if self._grounded and self.mode == MODE_MODERN:
            # Lock delay: the piece rests until the timer expires
            self._gravity_accum = 0.0
            self._lock_timer += dt
            if self._lock_timer >= LOCK_DELAY:
                self._lock_piece()
            return

        self._gravity_accum += dt
        seconds_per_row = self._seconds_per_row()
        while self._gravity_accum >= seconds_per_row:
            self._gravity_accum -= seconds_per_row
            if not self._try_move(0, 1):
                if self.mode == MODE_CLASSIC:
                    self._lock_piece()
                break
            if self.current is None or self.clearing_lines:
                break

    # ------------------------------------------------------------------
    # Locking, clearing, scoring

    def _lock_piece(self):
        piece = self.current
        assert piece is not None
        tspin = None
        if (
            self.mode == MODE_MODERN
            and piece.kind == PIECE_T
            and self._last_action_rotation
        ):
            tspin = self._detect_tspin(piece)

        for x, y in piece.cells():
            if 0 <= y < BOARD_HEIGHT and 0 <= x < BOARD_WIDTH:
                self.board[y][x] = piece.kind + 1
        self.current = None

        full_rows = [y for y in range(BOARD_HEIGHT) if all(self.board[y])]
        if full_rows:
            perfect = all(all(row) or not any(row) for row in self.board)
            self._score_clear(len(full_rows), tspin, perfect)
            self.clearing_lines = full_rows
            self.clear_timer = LINE_CLEAR_DURATION
            return

        if self.mode == MODE_MODERN:
            self.combo = -1
            if tspin:
                table = TSPIN_MINI_SCORES if tspin == "mini" else TSPIN_SCORES
                self.score += table[0] * self.level
                prefix = "MINI " if tspin == "mini" else ""
                self._set_event(f"{prefix}T-SPIN!")
        self._spawn_from_queue()

    def _detect_tspin(self, piece: Piece) -> Optional[str]:
        """3-corner rule: a T locked by rotation with 3+ occupied corners.

        Full spin if both corners on the pointing side are occupied, or
        if the rotation used the last SRS kick (the classic TST setup).
        Otherwise it's a mini.
        """

        def occupied(x: int, y: int) -> bool:
            if x < 0 or x >= BOARD_WIDTH or y < 0 or y >= BOARD_HEIGHT:
                return True
            return self.board[y][x] != 0

        corners = [(0, 0), (2, 0), (0, 2), (2, 2)]
        count = sum(occupied(piece.x + cx, piece.y + cy) for cx, cy in corners)
        if count < 3:
            return None
        if self._last_kick_index == 4:
            return "full"
        front = {
            0: ((0, 0), (2, 0)),
            1: ((2, 0), (2, 2)),
            2: ((0, 2), (2, 2)),
            3: ((0, 0), (0, 2)),
        }[piece.rotation]
        if all(occupied(piece.x + cx, piece.y + cy) for cx, cy in front):
            return "full"
        return "mini"

    def _score_clear(self, lines: int, tspin: Optional[str], perfect: bool = False):
        if tspin == "mini" and lines >= 3:
            tspin = "full"  # a mini triple is not possible; treat as full

        level = self.level
        self.lines_cleared += lines
        self._update_level()

        if self.mode == MODE_CLASSIC:
            # NES raises the level first, so a clear that reaches a new
            # level is already paid at that level
            points = CLASSIC_LINE_SCORES[lines] * (self.level + 1)
        elif tspin:
            table = TSPIN_MINI_SCORES if tspin == "mini" else TSPIN_SCORES
            points = table[lines] * level
        else:
            points = MODERN_LINE_SCORES[lines] * level

        b2b_applied = False
        if self.mode == MODE_MODERN:
            difficult = lines == 4 or tspin is not None
            if difficult and self.back_to_back:
                points = points * BACK_TO_BACK_NUMERATOR // BACK_TO_BACK_DENOMINATOR
                b2b_applied = True
            self.back_to_back = difficult
            self.combo += 1
            if self.combo >= 1:
                points += COMBO_SCORE * self.combo * level
            if perfect and lines == 4 and b2b_applied:
                points += PERFECT_CLEAR_BACK_TO_BACK_SCORE * level
            elif perfect:
                points += PERFECT_CLEAR_SCORES[lines] * level

        self.score += points

        text = None
        if tspin:
            names = {1: "SINGLE", 2: "DOUBLE", 3: "TRIPLE"}
            prefix = "MINI " if tspin == "mini" else ""
            text = f"{prefix}T-SPIN {names[lines]}!"
        elif lines == 4:
            text = "FALLIANT!"
        if text and b2b_applied:
            text = f"B2B {text}"
        if text is None and self.mode == MODE_MODERN and self.combo >= 2:
            text = f"COMBO x{self.combo}"
        if text:
            self._set_event(text)

    def _finish_clear(self):
        cleared = set(self.clearing_lines)
        remaining = [row for y, row in enumerate(self.board) if y not in cleared]
        new_rows = [[0] * BOARD_WIDTH for _ in range(len(cleared))]
        self.board = new_rows + remaining
        self.clearing_lines = []
        self.clear_timer = 0.0
        if self.mode == MODE_MODERN and all(
            cell == 0 for row in self.board for cell in row
        ):
            self._set_event("PERFECT CLEAR!")
        self._spawn_from_queue()

    def _update_level(self):
        if self.mode == MODE_CLASSIC:
            # NES rule: the first level-up needs more lines when starting
            # high, then it's one level per 10 lines
            first = min(
                self.starting_level * 10 + 10,
                max(100, self.starting_level * 10 - 50),
            )
            if self.lines_cleared >= first:
                self.level = self.starting_level + 1 + (self.lines_cleared - first) // 10
        else:
            self.level = self.starting_level + self.lines_cleared // 10

    def _set_event(self, text: str):
        self.event = text
        self.event_timer = EVENT_DURATION

    # ------------------------------------------------------------------
    # Rendering support

    def ghost_cells(self) -> list:
        """Where the current piece would land (modern mode only)."""
        if self.mode != MODE_MODERN or self.current is None:
            return []
        piece = self.current
        start_y = piece.y
        while True:
            piece.y += 1
            if self._collides(piece):
                piece.y -= 1
                break
        cells = piece.cells()
        piece.y = start_y
        return cells
