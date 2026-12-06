"""Fixed chrome has to fit the smallest terminal the game allows."""

from falliant.renderer import MIN_WIDTH, attract_strip_layout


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
