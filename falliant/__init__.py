"""
Falliant - a terminal-based block stacking game
"""

__version__ = "2.0.0"

import os
import sys

from .constants import GAME_NAME


def main():
    """Main entry point for the game."""
    # Must be set before curses initializes: gives ESC an instant response
    # instead of the default ~1 second escape-sequence wait
    os.environ.setdefault("ESCDELAY", "25")

    import curses

    from .ui import GameUI

    try:
        curses.wrapper(lambda stdscr: GameUI(stdscr).run())
        return 0
    except KeyboardInterrupt:
        return 130
    except curses.error as e:
        print(f"Terminal error: {e}")
        print(f"{GAME_NAME} needs a color terminal of at least 60x24.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
