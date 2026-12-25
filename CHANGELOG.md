# Changelog

## 2.0.3 (2026-12-25)

### Fixed

- Terminals without color, such as `vt100` and `dumb`, show the color-terminal
  message instead of ending with a traceback on Python 3.10 and newer.
- Unrecognized escape sequences in terminals like tmux, such as arrows pressed
  with Shift, Ctrl, or Alt, are ignored instead of discarding a high score on
  the initials screen or moving pieces unexpectedly.
- Classic: S, Z, and I now rotate around the NES cells, pieces start in the
  NES columns, T, J, and L start flat side up (both on the board and in the
  next-piece preview), turned pieces may extend above the top row, and soft
  drop waits for a new Down press on each piece.
- Modern: perfect clears pay by line count (800 / 1200 / 1800 / 2000 x level,
  or 3200 x level for a back-to-back four-line clear) using the level before
  the clear, and the bonus is added with the line score instead of after the
  clear flash.
- The high score screen shows an error line when the score file cannot be
  saved, until a save succeeds.

## 2.0.2 (2026-12-24)

### Fixed

- Two games open at the same time no longer erase each other's high scores.
  Each one used to write back the list it had read at its start.
- Arrow keys work in terminals that send them in the form curses does not
  expect. There they moved the piece the wrong way, and on the initials
  screen they discarded the score.
- Pressing Q in the same instant as the drop that ends the game no longer
  loses the high score.
- A high score file that is a link stays a link. 2.0.1 replaced it with a
  plain file.
- An empty or relative `XDG_DATA_HOME` is ignored, as the XDG spec asks.
  Scores went to the current directory.
- Modern: turning a piece on the stack, or stepping it on and off a ledge,
  no longer keeps it up forever. The lock delay restarts 15 times, and only
  a row the piece has not reached before gives it a fresh delay.
- Classic: a clear that reaches a new level is paid at that level, as on
  the NES. It was paid at the old one.
- In a terminal of 24 rows, the usual size, the key hints no longer cover
  the floor of the well.
- A game pauses when the terminal gets too small to show it. It used to go
  on unseen until it was over.
- The game starts in color terminals that cannot hide the cursor.
- GAME OVER stays for at least a second. A key still held down from the
  game used to close it at once.
- Keys that arrive together, as over a slow connection, no longer act on a
  screen that is already closed. Y and Enter in the quit dialog went back to
  the game instead of leaving it.
- A high score file the game may not read, such as one a run with sudo left
  behind, is moved to `high_scores.json.bak` before a new one is saved. It
  was replaced without a copy.

### Changed

- Building the package needs setuptools 77 or newer. The license field
  already needed it, but the build file asked for 61.

## 2.0.1 (2026-12-23)

### Fixed

- A game ended by a keypress (a hard drop that tops out) now offers
  initials entry when the score qualifies. The check ran after input was
  handled, so only games ended by the clock reached the leaderboard.
- The first hard drop is no longer ignored when the system's monotonic
  clock is within the cooldown of zero.
- A damaged high score file no longer stops the game from starting.
  Files that are not UTF-8 or not JSON load as empty, and entries with
  wrong-typed fields are repaired or dropped instead of crashing the
  leaderboard screen. The damaged file is copied to `high_scores.json.bak`
  before anything overwrites it.
- Scores are written to a temp file and swapped in, so an interrupted
  save leaves the previous file intact.
- The menu piece strip is sized from the pieces themselves.
- The package version has one source, `pyproject.toml`. An unrelated
  `pyproject.toml` beside the installed package is ignored.

### Changed

- CI runs the tests on Python 3.9, 3.12, and 3.14.

## 2.0.0 (2026-07-10)

The arcade release. Full engine rewrite around two authentic rule sets.

### Added

- **Classic mode**: NES-style rules. Biased re-roll randomizer, no wall
  kicks, two-state S/Z/I rotation, lock on the gravity tick, NES scoring
  (x level + 1) and speed curve including the level 29 kill screen,
  starting levels 0-19.
- **Modern mode**: guideline-style rules. 7-bag randomizer, Super
  Rotation System with wall kicks, lock delay with move resets, hold
  piece, ghost piece, hard drop, three-piece preview, T-spin detection
  (full and mini), combos, back-to-back bonuses, perfect clears,
  starting levels 1-15.
- Line clear flash animation and score callouts: FALLIANT!, T-SPIN!,
  B2B, COMBO, PERFECT CLEAR!
- Counter-clockwise rotation on Z, clockwise also on X.
- Per-mode top-10 leaderboards. Initials entry accepts direct typing.
- Minimum terminal size guard with a friendly message.
- Test suite covering rotation, kicks, scoring, T-spins, hold, lock
  delay, level progression, and score persistence.

### Changed

- High scores now live in a per-user data directory (XDG on Linux,
  Application Support on macOS, APPDATA on Windows) instead of the
  current working directory. Old score files migrate to the classic
  leaderboard automatically when found at the new location.
- Gravity and lock timing run on real time instead of frame counts, so
  game speed is identical on every terminal.
- Input is drained fully every frame; fast play no longer loses
  keystrokes. The old blanket drop debounce is gone (hard drop keeps a
  short cooldown against key repeat).
- Rendering uses erase() rather than clear(): no more flicker.
- The board blanks while paused.
- Menu redesigned with mode and level selection built in; the separate
  level select and intro screens are gone.
- L-piece renders orange on 256-color terminals.
- ESC responds instantly in menus (no more one-second delay).
- Requires Python 3.9+.

### Fixed

- Enter key now recognized on terminals that send code 13 or KEY_ENTER.
- Hold-swap now checks for collision and can trigger game over instead
  of embedding a piece in the stack.
- Terminal resize is handled through KEY_RESIZE without recreating the
  renderer mid-frame.

## 1.0.2 (2026-07-10)

- Version metadata sync, quit-flow high score fix, auto-release workflow.

## 1.0.1

- Project configuration and documentation updates.

## 1.0.0

- Initial release: curses block stacking with hold, next preview, level
  progression, and local high scores.
