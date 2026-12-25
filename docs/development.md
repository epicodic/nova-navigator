# Development

This page covers working on Nova Navigator from a source checkout.
For installing and using the application, see the [README](https://github.com/epicodic/nova-navigator/blob/main/README.md).

## Setup

```sh
git clone https://github.com/epicodic/nova-navigator.git
cd nova-navigator
uv sync
uv run nn
```

`uv sync` installs the development environment, including the `azure` extra and the local `devtools/` project.
`uv run` also syncs the environment, so `uv sync` is optional.
The tests need `zsh` installed (`sudo apt-get install zsh`), because the stub SSH server runs commands with it.

## Global commands `nn` and `ned`

Run `launchers/install.sh` once from the main checkout to link `nn` and `ned` into `~/.local/bin`.
The links point into that checkout, and the commands run its `.venv`.
Running the script from another worktree repoints the links there, so the last checkout to run it wins.
If a venv is already active, the commands leave it untouched.
They never change .venv themselves.
After exit, a hint tells you when `uv sync` is needed.
Use `launchers/install.sh --bin-dir DIR` to link into another directory instead.
The script warns if that directory is not in `PATH`.
Running the script again is safe; it only refreshes the two links.

## Profiling

Set `NN_PROFILE=1` to profile a whole session with [pyinstrument](https://github.com/joerick/pyinstrument).
On exit, an HTML report is written to `~/.cache/nova-navigator/profiles/` and its path is printed.
Only the main thread (the Textual event loop) is sampled; work in worker threads does not show up.
`pyinstrument` is a development dependency; without it, `nn` runs unprofiled and says so after exit.

```sh
NN_PROFILE=1 uv run nn
xdg-open ~/.cache/nova-navigator/profiles/nn-*.html   # open a report in the browser
```

The measurement tools are described in [terminal_measurements.md](terminal_measurements.md).

## Tests

```sh
uv run pytest                                   # all tests
uv run pytest tests/test_archives.py            # single file
uv run pytest tests/test_archives.py::test_foo  # single test
```

Every test has a limit of 120 s.
A timeout ends a run without `-n` after printing all stacks.
With `-n` only that worker is lost, the test is reported by name, and the run continues.

Run the tests in parallel, then run the wall-clock tests serially:

```sh
uv run pytest -n 4 --dist worksteal -m "not wall_clock"
uv run pytest -m wall_clock
```

Wall-clock budget tests carry `@pytest.mark.wall_clock`, because they assert an elapsed-time budget that parallel load can break.
New elapsed-time assertions must carry the marker.

Tests marked `real_server` start pinned Docker containers, so they need a running Docker daemon.
See [testing.md](testing.md) for the real-server tests.

## Quality checks

```sh
uv run qa                 # all QA checks: lint, format check, type check, tests
uv run qa --fix           # same, with auto-fixes applied where possible
uv run qa --no-tests      # only lint, format check and type check
uv run qa --no-real-server-tests    # everything except the real-server pass
uv run qa --only-real-server-tests  # only the real-server pass
```

`uv run qa` runs the quality checks first, then three test passes:

1. The tests that are neither `wall_clock` nor `real_server`.
   They run in parallel only when `PYTEST_ADDOPTS="-n 4 --dist worksteal"` is set, as in CI.
   A bare `uv run qa` runs them serially.
2. The `wall_clock` tests, except those also marked `real_server`, serially with `-n 0`.
3. The `real_server` tests, serially with `-n 0`, because they start Docker containers.
   `--no-integration-tests` and `--no-real-server-tests` skip this pass.

Individual tools:

```sh
uv run ruff check .   # lint
uv run ruff format .  # format
uv run ty check .     # type check
```

## Install check

```sh
uv run install_check              # build, then install the wheel and the sdist into empty environments
uv run install_check --dist DIR   # check an existing build in DIR
uv run install_check --tool       # build, then install with uv tool install instead of a virtual environment
```

The install check starts `nn` and `ned` from each installed environment.

## Releasing

The workflow in `.github/workflows/release.yml` publishes the package.
A pushed `v*` tag publishes to PyPI, and the tag must equal `v` plus the project version.
A manual run on `main` rehearses the release: it publishes a `.devN` version to TestPyPI, downloads it again, and installs it on Ubuntu 24.04 and 26.04.
A manual run on any other branch only runs the checks and the build.
Both publish jobs wait for the QA job and the build, which includes the install check.
If one of them fails, nothing is published.
Each release needs a section in `CHANGELOG.md` for the project version.

Before the first run, the owner must set up:

- trusted publishing on TestPyPI and on PyPI for this project, so that the workflow can publish with its OpenID Connect token;
- the GitHub environments `testpypi` and `pypi`, which the two publish jobs use.

The release steps are also available as commands:

```sh
uv run release_tool preflight --event EVENT --ref-name REF --run-number N --run-attempt N --notes FILE
uv run release_tool fetch --version VERSION --built DIR --out DIR
```

`preflight` computes the version, checks the tag and changelog, and writes the release notes to `FILE`.
`fetch` downloads the files of `VERSION` from TestPyPI and compares their SHA-256 with the files in `DIR`.

## Continuous integration

The workflow in `.github/workflows/ci.yml` has two jobs, which run at the same time.
Each runs on Ubuntu 24.04 and 26.04 with Python 3.12, 3.13 and 3.14, and each installs `zsh`.

- `qa` runs `uv run qa --no-real-server-tests` with `PYTEST_ADDOPTS="-n 4 --dist worksteal -v"`.
  It is stopped after 20 minutes.
- `real-servers` prepares the Docker images, runs `uv run qa --only-real-server-tests` and then `uv run install_check`.
  It is stopped after 10 minutes.

A failure in either job fails the workflow, and therefore stops a release.
The tests in `tests/tools/test_qa.py` check that the passes of the two jobs together run every test exactly once.
