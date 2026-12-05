"""Keys that confirm a menu."""

import curses

from falliant.ui import ENTER_KEYS


def test_enter_accepts_cr_lf_and_keypad_enter():
    missing = {10, 13, curses.KEY_ENTER} - set(ENTER_KEYS)
    assert not missing, (
        "Treat 10 (line feed), 13 (carriage return), and curses.KEY_ENTER "
        "as Enter. Commit d960a01 only accepted 10, so some terminals "
        f"could not confirm a menu. Missing: {sorted(missing)}."
    )
