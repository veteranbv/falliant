"""Starts the real game with the real curses in a pseudo terminal."""

import os
import subprocess
import sys
import threading

import pytest

pty = pytest.importorskip("pty")


def start(term, home):
    """Run the game, press Q in its menu, and return its exit code and all it wrote."""
    ours, its = pty.openpty()
    env = {**os.environ, "TERM": term, "HOME": str(home), "XDG_DATA_HOME": str(home)}
    game = subprocess.Popen(
        [sys.executable, "-m", "falliant"], stdin=its, stdout=its, stderr=its, env=env
    )
    os.close(its)
    timer = threading.Timer(20, game.kill)
    timer.start()
    written = b""
    in_menu = False
    while True:
        try:
            part = os.read(ours, 4096)
        except OSError:  # how Linux says that the game has closed its end
            break
        if not part:
            break
        written += part
        if not in_menu and b"Start Game" in written:
            in_menu = True
            os.write(ours, b"q")
    code = game.wait()
    timer.cancel()
    os.close(ours)
    return code, written.decode(errors="replace")


@pytest.mark.parametrize("term", ["vt100", "dumb"])
def test_a_terminal_without_color_gets_a_message(term, tmp_path):
    code, written = start(term, tmp_path)
    assert "needs a color terminal of at least 60x24" in written
    assert "Traceback" not in written
    assert code == 1


@pytest.mark.parametrize("term", ["xterm", "xterm-256color"])
def test_a_color_terminal_shows_the_menu(term, tmp_path):
    code, written = start(term, tmp_path)
    assert "High Scores" in written
    assert code == 0
