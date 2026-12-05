"""curses reads ESCDELAY when it is first imported."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_MESSAGE = (
    "Set os.environ['ESCDELAY'] before importing curses, falliant.ui, "
    "or falliant.renderer. curses reads ESCDELAY at import time. "
    "Commit d960a01 imported curses at module scope, so Escape waited "
    "about a second."
)


def _sets_escdelay(node: ast.AST) -> bool:
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
        call = node.value
        func = call.func
        if (
            isinstance(func, ast.Attribute)
            and func.attr == "setdefault"
            and call.args
            and isinstance(call.args[0], ast.Constant)
            and call.args[0].value == "ESCDELAY"
        ):
            return True
    if isinstance(node, ast.Assign) and len(node.targets) == 1:
        target = node.targets[0]
        if (
            isinstance(target, ast.Subscript)
            and isinstance(target.slice, ast.Constant)
            and target.slice.value == "ESCDELAY"
        ):
            return True
    return False


def _imports_curses_stack(node: ast.AST) -> bool:
    if isinstance(node, ast.Import):
        return any(
            alias.name == "curses"
            or alias.name.startswith("curses.")
            or alias.name in {"falliant.ui", "falliant.renderer"}
            or alias.name.startswith("falliant.ui.")
            or alias.name.startswith("falliant.renderer.")
            for alias in node.names
        )
    if isinstance(node, ast.ImportFrom):
        module = node.module or ""
        if module == "curses" or module.startswith("curses."):
            return True
        if node.level == 1 and module in {"ui", "renderer"}:
            return True
        if module in {"falliant.ui", "falliant.renderer"}:
            return True
        if module == "falliant" and any(
            alias.name in {"ui", "renderer"} for alias in node.names
        ):
            return True
    return False


def _statements_in_order(nodes):
    for node in nodes:
        yield node
        for attr in ("body", "orelse", "finalbody"):
            nested = getattr(node, attr, None)
            if isinstance(nested, list):
                yield from _statements_in_order(nested)


def escdelay_imported_too_early(source: str):
    tree = ast.parse(source)
    seen = False
    for node in _statements_in_order(tree.body):
        if _sets_escdelay(node):
            seen = True
        elif _imports_curses_stack(node) and not seen:
            return _MESSAGE
    if not seen:
        return _MESSAGE
    return None


def test_escdelay_is_set_before_curses_is_imported():
    source = (ROOT / "falliant" / "__init__.py").read_text(encoding="utf-8")
    problem = escdelay_imported_too_early(source)
    assert problem is None, problem


def test_checker_flags_a_module_level_curses_import():
    source = "import curses\nimport os\n\ndef main():\n    os.environ.setdefault('ESCDELAY', '25')\n"
    assert escdelay_imported_too_early(source) is not None


def test_checker_accepts_escdelay_before_the_ui_import():
    source = (
        "import os\n"
        "def main():\n"
        "    os.environ.setdefault('ESCDELAY', '25')\n"
        "    import curses\n"
        "    from .ui import GameUI\n"
    )
    assert escdelay_imported_too_early(source) is None
