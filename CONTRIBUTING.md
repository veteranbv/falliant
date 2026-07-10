# Contributing to Falliant

## Development Setup

```bash
git clone https://github.com/veteranbv/falliant.git
cd falliant
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -e ".[dev]"
```

Run the game from your checkout with `falliant` or `python -m falliant`.

## Tests

The rules engine has no curses dependency, so tests run anywhere:

```bash
python -m pytest tests/
```

Please add tests for any change to game logic (scoring, rotation,
randomizers, persistence). The suite in `tests/test_game.py` shows the
patterns for setting up board states and pieces directly.

## Architecture

```bash
falliant/
├── constants.py   # All data tables: pieces, kicks, gravity, scoring
├── piece.py       # Piece dataclass (kind, rotation, position)
├── game.py        # Rules engine, pure logic, both modes
├── scores.py      # Per-user high score persistence
├── renderer.py    # All curses drawing
├── ui.py          # Input handling, state machine, frame loop
└── __main__.py    # python -m falliant entry
```

Keep game rules out of the renderer and curses out of the engine. If a
change needs the renderer to know about scoring or the engine to know
about colors, reconsider the design.

## Version Management

Semantic versioning: MAJOR.MINOR.PATCH.

- `pyproject.toml` is the source of truth for the version number.
  `falliant/__init__.py` mirrors it.
- PyPI releases are triggered only by GitHub Releases, published via
  trusted publishing.

### Release Process

1. Bump the version in `pyproject.toml` and `falliant/__init__.py`
   (or run the Bump Version workflow in GitHub Actions).
2. Update `CHANGELOG.md`.
3. Ensure tests pass: `python -m pytest tests/`.
4. Merge to `main`. The Auto Release workflow tags the commit and
   creates a GitHub Release with generated notes when the version's
   tag does not exist yet.
5. Publish to PyPI. Releases created by the Auto Release workflow do
   not trigger the publish workflow automatically (GitHub does not
   chain workflows off GITHUB_TOKEN events), so either run the
   "Upload Python Package" workflow manually from the Actions tab, or
   create the release yourself (`gh release create vX.Y.Z`), which
   does trigger it. Approve the `pypi` environment gate when prompted.
6. Verify: check the GitHub release page and PyPI, then
   `pip install falliant==X.Y.Z` in a fresh venv and play a game.

Workflow-file and documentation-only changes do not need version bumps.
