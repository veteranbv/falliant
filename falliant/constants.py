"""
Constants and data tables for Falliant.

Pure data only. No curses imports here, so the game logic stays testable
without a terminal. Piece cells are (x, y) offsets within each piece's
bounding box, with y increasing downward to match board indexing.
"""

GAME_NAME = "Falliant"

BOARD_WIDTH = 10
BOARD_HEIGHT = 20
FRAMERATE = 60

# Game modes
MODE_CLASSIC = "classic"  # NES-style rules (1989)
MODE_MODERN = "modern"  # Guideline-style rules (2006+)

# Starting level ranges per mode: (minimum, maximum)
LEVEL_RANGE = {
    MODE_CLASSIC: (0, 19),
    MODE_MODERN: (1, 15),
}

# Modern gravity stops speeding up past this level (the counter keeps going)
MODERN_SPEED_CAP = 15

# How many upcoming pieces are shown
PREVIEW_COUNT = {
    MODE_CLASSIC: 1,
    MODE_MODERN: 3,
}

# Piece kinds. The index doubles as the board cell value (offset by +1)
# and the renderer's color pair id (also offset by +1).
PIECE_I, PIECE_O, PIECE_T, PIECE_J, PIECE_L, PIECE_S, PIECE_Z = range(7)
PIECE_NAMES = "IOTJLSZ"

# Bounding box width per kind, used to center pieces at spawn
PIECE_BOX_SIZE = (4, 2, 3, 3, 3, 3, 3)

# SRS rotation states: 4 states per kind, each a tuple of (x, y) cells.
# State 0 is the spawn orientation; states advance clockwise.
PIECE_CELLS = (
    # I
    (
        ((0, 1), (1, 1), (2, 1), (3, 1)),
        ((2, 0), (2, 1), (2, 2), (2, 3)),
        ((0, 2), (1, 2), (2, 2), (3, 2)),
        ((1, 0), (1, 1), (1, 2), (1, 3)),
    ),
    # O (all states identical)
    (
        ((0, 0), (1, 0), (0, 1), (1, 1)),
        ((0, 0), (1, 0), (0, 1), (1, 1)),
        ((0, 0), (1, 0), (0, 1), (1, 1)),
        ((0, 0), (1, 0), (0, 1), (1, 1)),
    ),
    # T
    (
        ((1, 0), (0, 1), (1, 1), (2, 1)),
        ((1, 0), (1, 1), (2, 1), (1, 2)),
        ((0, 1), (1, 1), (2, 1), (1, 2)),
        ((1, 0), (0, 1), (1, 1), (1, 2)),
    ),
    # J
    (
        ((0, 0), (0, 1), (1, 1), (2, 1)),
        ((1, 0), (2, 0), (1, 1), (1, 2)),
        ((0, 1), (1, 1), (2, 1), (2, 2)),
        ((1, 0), (1, 1), (0, 2), (1, 2)),
    ),
    # L
    (
        ((2, 0), (0, 1), (1, 1), (2, 1)),
        ((1, 0), (1, 1), (1, 2), (2, 2)),
        ((0, 1), (1, 1), (2, 1), (0, 2)),
        ((0, 0), (1, 0), (1, 1), (1, 2)),
    ),
    # S
    (
        ((1, 0), (2, 0), (0, 1), (1, 1)),
        ((1, 0), (1, 1), (2, 1), (2, 2)),
        ((1, 1), (2, 1), (0, 2), (1, 2)),
        ((0, 0), (0, 1), (1, 1), (1, 2)),
    ),
    # Z
    (
        ((0, 0), (1, 0), (1, 1), (2, 1)),
        ((2, 0), (1, 1), (2, 1), (1, 2)),
        ((0, 1), (1, 1), (1, 2), (2, 2)),
        ((1, 0), (0, 1), (1, 1), (0, 2)),
    ),
)

# Classic: the (state, x, y) of a new piece, by kind. The NES starts each one
# with its center in the column right of the middle, and T, J and L with their
# flat side up. S, Z and I turn between states 2 and 1, where one cell stays
# in place, so an S or Z that lies on the stack can still turn: it reaches up,
# not down.
CLASSIC_SPAWN = (
    (2, 3, -2),  # I
    (0, 4, 0),  # O
    (2, 4, -1),  # T
    (2, 4, -1),  # J
    (2, 4, -1),  # L
    (2, 4, -1),  # S
    (2, 4, -1),  # Z
)

# SRS wall kick offsets, keyed by (from_state, to_state). Values are
# (dx, dy) with y increasing downward (the guideline tables use y-up,
# so their y values are negated here). The first kick is always (0, 0).
KICKS_JLSTZ = {
    (0, 1): ((0, 0), (-1, 0), (-1, -1), (0, 2), (-1, 2)),
    (1, 0): ((0, 0), (1, 0), (1, 1), (0, -2), (1, -2)),
    (1, 2): ((0, 0), (1, 0), (1, 1), (0, -2), (1, -2)),
    (2, 1): ((0, 0), (-1, 0), (-1, -1), (0, 2), (-1, 2)),
    (2, 3): ((0, 0), (1, 0), (1, -1), (0, 2), (1, 2)),
    (3, 2): ((0, 0), (-1, 0), (-1, 1), (0, -2), (-1, -2)),
    (3, 0): ((0, 0), (-1, 0), (-1, 1), (0, -2), (-1, -2)),
    (0, 3): ((0, 0), (1, 0), (1, -1), (0, 2), (1, 2)),
}

KICKS_I = {
    (0, 1): ((0, 0), (-2, 0), (1, 0), (-2, 1), (1, -2)),
    (1, 0): ((0, 0), (2, 0), (-1, 0), (2, -1), (-1, 2)),
    (1, 2): ((0, 0), (-1, 0), (2, 0), (-1, -2), (2, 1)),
    (2, 1): ((0, 0), (1, 0), (-2, 0), (1, 2), (-2, -1)),
    (2, 3): ((0, 0), (2, 0), (-1, 0), (2, -1), (-1, 2)),
    (3, 2): ((0, 0), (-2, 0), (1, 0), (-2, 1), (1, -2)),
    (3, 0): ((0, 0), (1, 0), (-2, 0), (1, 2), (-2, -1)),
    (0, 3): ((0, 0), (-1, 0), (2, 0), (-1, -2), (2, 1)),
}

# Classic gravity: frames per row at 60 fps, by level (NES table).
# Levels 19-28 run at 2 frames, 29+ at 1 frame (the kill screen).
CLASSIC_GRAVITY_FRAMES = {
    0: 48, 1: 43, 2: 38, 3: 33, 4: 28, 5: 23, 6: 18, 7: 13, 8: 8,
    9: 6, 10: 5, 11: 5, 12: 5, 13: 4, 14: 4, 15: 4, 16: 3, 17: 3, 18: 3,
}

# Scoring. Classic multiplies by (level + 1), matching NES exactly.
# Modern multiplies by level, matching the guideline standard.
CLASSIC_LINE_SCORES = {1: 40, 2: 100, 3: 300, 4: 1200}
MODERN_LINE_SCORES = {1: 100, 2: 300, 3: 500, 4: 800}

# T-spin scores by lines cleared (modern only), also x level
TSPIN_SCORES = {0: 400, 1: 800, 2: 1200, 3: 1600}
TSPIN_MINI_SCORES = {0: 100, 1: 200, 2: 400}

BACK_TO_BACK_NUMERATOR = 3  # back-to-back bonus is x1.5, kept as integer math
BACK_TO_BACK_DENOMINATOR = 2
COMBO_SCORE = 50  # x combo count x level

# Perfect clear bonus by lines cleared (modern only), also x level. Four lines
# that also get the back-to-back bonus have a score of their own.
PERFECT_CLEAR_SCORES = {1: 800, 2: 1200, 3: 1800, 4: 2000}
PERFECT_CLEAR_BACK_TO_BACK_SCORE = 3200

SOFT_DROP_SCORE = 1  # per cell
HARD_DROP_SCORE = 2  # per cell, modern only

# Timing (seconds)
LOCK_DELAY = 0.5  # modern: grace period after a piece lands
LOCK_RESET_LIMIT = 15  # modern: max moves/rotations that restart the delay
LINE_CLEAR_DURATION = 0.45  # flash animation before rows collapse
EVENT_DURATION = 2.0  # how long clear callouts stay on screen
HARD_DROP_COOLDOWN = 0.25  # ignore repeated hard drops (held spacebar)
KEY_REPEAT_GAP = 0.12  # a held key repeats faster than this
GAME_OVER_HOLD = 1.0  # a key held down from the game must not close GAME OVER
