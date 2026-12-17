# Contributing

Thanks for helping. bl is a small tool and stays small: stdlib only, one command per job, every behavior tested.

## Setup

```bash
git clone https://github.com/h6y3/bl && cd bl
python3 -m unittest discover -s tests          # the suite
uv run --with mypy mypy src                    # strict typing (src only)
PYTHONPATH=src python3 -m bl doctor            # run it from the checkout
```

## Pull requests

- Write the test first and watch it fail against the unchanged code; if it passes, strengthen it.
- Prefer a check inside a command to a rule in prose. A rule only in a reference is read after the mistake.
- Keep text plain: normal sentences, no em or en dashes, none of the words banned by `tests/test_hygiene.py`.
- Bump the version in `src/bl/__init__.py`, `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`, and add a `CHANGELOG.md` entry. `tests/test_hygiene.py` checks they agree.
- `main` takes fast-forward merges only. If `main` moved, rebase and renumber your version above it.

## Contributing lessons

Teams that run bl with agents contribute through the `backlog-harvest` skill: classify the lesson, generalize it, add a provenance comment, bump the version and open a pull request. The skill spells out the steps.

## Releases

A maintainer tags `backlog--v<version>` with `claude plugin tag --push` after the suite passes on `main`; the same tag is the release for the CLI (`pipx install git+https://github.com/h6y3/bl@backlog--v<version>`). CI creates the GitHub release from the tag.
