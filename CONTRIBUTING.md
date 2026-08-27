# Contributing

## Running the tests

```bash
pip install -r requirements_test.txt
pytest
```

That is the whole setup. `requirements_test.txt` pulls in
[`pytest-homeassistant-custom-component`][phacc], which brings Home Assistant
itself plus the test fixtures core uses (`hass`, `entity_registry`,
`device_registry`, `snapshot`, ...), and it pins the integration's own
`keba-kecontact` requirement, which nothing else installs.

To see coverage:

```bash
pytest --cov=custom_components/keba --cov-report=term-missing
```

### You need Python 3.14, on Linux or macOS

Both halves of that matter:

- `pytest-homeassistant-custom-component` requires Python **3.14** or newer,
  because the Home Assistant release it pins does.
- **The test suite cannot run on Windows at all.** It is not a packaging
  problem that can be worked around: the plugin imports
  `homeassistant.runner`, which imports the POSIX-only `fcntl` module, so
  collection fails before any test runs. Home Assistant core does not support
  Windows for development either.

  Use WSL2, or a container. With Docker installed, this works from a Windows
  checkout with no further setup:

  ```bash
  docker run --rm -v "$PWD:/workspace" -w /workspace python:3.14-slim \
      bash -c "pip install -r requirements_test.txt && pytest"
  ```

  The repository also ships a `.devcontainer/`, which VS Code and GitHub
  Codespaces pick up automatically.

## Why the pin is exact

`requirements_test.txt` pins `pytest-homeassistant-custom-component` to an
exact version rather than a range. That package re-exports Home Assistant's
_private_ test API, which carries no stability guarantee between releases, so
an unpinned install would break the suite at random.

Two things keep the pin from going stale:

- **Dependabot** opens a weekly bump PR, which runs the full suite against the
  new version before anyone merges it.
- **The `Canary` workflow** runs weekly against the newest release of the
  package and is allowed to fail. It exists to warn us that Home Assistant
  changed something underneath the integration, rather than letting a pinned,
  passing suite hide a real breakage.

## Snapshot tests

Entity platforms are covered by [syrupy][syrupy] snapshots, stored in
`tests/snapshots/*.ambr`. When a change legitimately alters entities or their
states:

```bash
pytest --snapshot-update
```

Then **read the diff before committing it**. A snapshot diff is the review
surface for entity changes: unique IDs, entity IDs, device info and default
enabled/disabled state all show up there. An unexplained diff in an unrelated
change is a failing test, not a snapshot to refresh.

## Linting

The repository ships a `.pre-commit-config.yaml` (ruff, codespell, yamllint,
prettier, mypy). CI runs it on every push and pull request. To run it locally:

```bash
pip install pre-commit
pre-commit run --all-files
```

[phacc]: https://github.com/MatthewFlamm/pytest-homeassistant-custom-component
[syrupy]: https://github.com/syrupy-project/syrupy
