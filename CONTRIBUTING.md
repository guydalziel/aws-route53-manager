# Contributing

This is a small, single-maintainer project. Issues and pull requests are welcome.

## Development setup

Python 3.14 or newer and [Hatch](https://hatch.pypa.io/) are required.

```bash
hatch run lint   # ruff check, ruff format --check, mypy --strict
hatch run test   # pytest
hatch build      # sdist and wheel into dist/
```

## Pull requests

- Open an issue first for anything beyond a small fix so the approach can be agreed.
- Keep changes focused; one logical change per pull request.
- All CI checks must pass and commits must be signed (the `main` branch requires verified signatures).
- Pull requests are squash-merged.
