# Build Guide

This project uses Hatch for local environments, linting, test execution, and package builds.

The CLI is exposed as the installed `aws-route53-manager` command and as `python -m aws_route53_manager`.

## Prerequisites

- Python 3.14 or newer
- `hatch` installed locally
- Git metadata available for the repository (versions are derived from tags)

Install Hatch if needed:

```bash
python3 -m pip install hatch
```

## Quick Start

```bash
hatch run lint   # ruff check, ruff format --check, mypy --strict
hatch run test   # pytest (pass extra arguments after the script name)
hatch build      # sdist and wheel into dist/
hatch clean      # remove build artifacts
```

## Build Commands

Build all configured targets:

```bash
hatch build
```

Build only the wheel or only the source distribution:

```bash
hatch build -t wheel
hatch build -t sdist
```

Build artifacts are written to `dist/`.

## Running Tests

```bash
hatch run test
hatch run test -- -k validation -vv
```

Tests are written with `unittest` and run under `pytest`, which is the test runner the CI workflow uses.

## Versioning

Package versions are derived from Git tags through `hatch-vcs`, which delegates version calculation to
`setuptools-scm`. The version is read at runtime from the installed distribution metadata, so the package must
be installed (Hatch does this for you) rather than imported from a bare checkout.

- Tag `v1.2.3` checked out exactly: `1.2.3`
- Three commits after `v1.2.3`: `1.2.4.dev3+g<hash>`
- Dirty checkout after those commits: `1.2.4.dev3+g<hash>.dYYYYMMDD`

## Releasing

1. Make sure `main` is green.
2. Create and push a signed tag:

   ```bash
   git tag -s v0.2.0 -m "v0.2.0"
   git push origin v0.2.0
   ```

3. The release workflow builds the distributions and attaches them to a GitHub release with generated notes.

## Cleaning

```bash
hatch clean       # remove generated build artifacts
hatch env prune   # remove unused Hatch environments
```
