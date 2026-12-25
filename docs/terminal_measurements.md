# Terminal Measurements

Two command-line tools measure the performance of the embedded terminal (`nova_navigator/terminal/`) and read profiler reports.
`measure_terminal` feeds deterministic output into the `Terminal` widget and prints one JSON object with timings.
`profile_summary` condenses a pyinstrument HTML report into a ranked list of functions.
Use them to compare two versions of `terminal.py` (or of anything on its feed path) before and after a change.
For the design of the pipeline being measured, see [terminal.md](terminal.md).

Both tools live in `src/tools/` and are installed as scripts by `pyproject.toml`:

```sh
uv run measure_terminal --help
uv run profile_summary --help
```

The equivalent module form is `uv run python -m tools.measure_terminal` and `uv run python -m tools.profile_summary`.

## measure_terminal

```sh
uv run measure_terminal MODE --workload NAME [--size N] [--chunk N] [--cols N] [--rows N] [--scrollback N] [--profile DIR]
```

`MODE` is `phases` or `e2e`.
Each run prints exactly one JSON object on stdout and nothing else.
The workload text is generated first, so generation time is not part of any metric.

### Options

| Option | Default | Meaning |
|---|---|---|
| `MODE` | required | `phases` or `e2e` |
| `--workload` | required | `fullscreen`, `plain`, `sgr` or `unicode` (see [Workloads](#workloads)) |
| `--size` | `20000` lines; `500` frames for `fullscreen` | Amount of output to generate |
| `--chunk` | `4096` | Characters per simulated PTY read |
| `--cols` | `120` | Terminal width |
| `--rows` | `40` | Terminal height |
| `--scrollback` | `1000` | Scrollback lines of the `Terminal` |
| `--profile` | off | `e2e` only: write a pyinstrument HTML report into this directory |

`fullscreen` always draws 40 rows of 120 columns, whatever `--cols` and `--rows` are.
Those options still size the terminal, so a different size changes how the fixed frames are clipped or padded, not their content.

`--profile` is an option of `e2e`, not a separate subcommand.
With `phases` it is accepted but silently ignored: no profiler runs and the result has no `profile` key.
Without it, no profiler runs and the numbers are not distorted by sampling.
With it, the result gains a `profile` key holding the report path.
For a quick smoke run, use a small `--size`, for example `--size 2000`.

### phases

`phases` does not mount the widget.
It builds a `Terminal`, sets its screen size to `--cols` by `--rows`, and splits the text into `--chunk`-sized pieces.
It calls `Terminal._feed_stdout` for every piece and times the whole loop.
It then calls `Terminal._rebuild_display` 50 times and records each call.

Because the widget is not mounted, the rebuild covers only the conversion of screen rows, not scrolling or Textual's repaint.
Use `phases` to see whether a change moved the feed or the row conversion; use `e2e` for what the user feels.

| Key | Meaning |
|---|---|
| `kind` | `"phases"` |
| `chars` | Length of the generated text |
| `feed_seconds` | Wall time to feed all chunks into pyte, including scrollback conversion |
| `feed_mchars_per_second` | `chars / feed_seconds`, in millions of characters per second |
| `rebuild_ms_median` | Median of the 50 `_rebuild_display` calls, in ms |
| `rebuild_ms_max` | Slowest of the 50 calls, in ms |
| `history_lines` | Lines held in the scrollback after the feed |

The 50 calls follow one feed without new input in between.
A later call can find less to do than the first, so the median can be far below the max.
Read `rebuild_ms_max` as the cost of a rebuild after a feed.

### e2e

`e2e` mounts the `Terminal` in a bare Textual app under `App.run_test(size=(cols, rows))`.
It sizes the pyte screen to the mounted widget, as `Terminal.on_resize` does once the terminal is started.
With scrollback enabled, `terminal_cols` in the result is therefore smaller than `--cols` by the width of the vertical scrollbar gutter.
With `--scrollback 0` the gutter is absent (`overflow_y` is hidden) and the two are equal.

It then puts every chunk as a `["stdout", chunk]` message on `recv_queue` and lets `Terminal.recv()` drain it, as it would for a real PTY.
`recv()` is the real code path: sliced feeding, the fast draw path and the rate-limited rebuild all run.
Meanwhile a probe task measures event-loop lag.
The run ends when the queue is empty, no rebuild is pending and the app has been idle once more.
If the terminal does not settle within 120 s, the run fails with `TimeoutError`.

| Key | Meaning |
|---|---|
| `kind` | `"e2e"` |
| `chars` | Length of the generated text |
| `seconds` | Wall time from the first chunk until the terminal has settled |
| `mchars_per_second` | `chars / seconds`, in millions of characters per second |
| `ticks` | Number of probe samples taken during the run |
| `lag_ms_p95` | 95th percentile of the probe lag, in ms |
| `lag_ms_max` | Largest probe lag, in ms |
| `terminal_cols`, `terminal_rows` | Screen size actually used |
| `profile` | Report path; only with `--profile` |

Both modes append the options used (`workload`, `size`, `chunk`, `cols`, `rows`, `scrollback`) to the result, so a stored line is self-describing.

### How the lag probe works

The probe runs on the same event loop as the terminal.
In a loop it records the time, awaits `asyncio.sleep(0.005)` and measures how much longer than 5 ms the sleep took.
That overshoot is the lag of one sample: how long the loop could not run other tasks, such as input handling or painting.
Samples are never negative.

- `lag_ms_max` is the longest stall.
  It is the number to watch for stutter: anything above one frame (about 16 ms at 60 Hz) is visible.
- `lag_ms_p95` is the typical worst case.
  Five percent of the samples were worse.
- `ticks` shows how many samples fit into the run.
  A busy loop produces fewer ticks, so a low `ticks` count together with a large `seconds` means the loop was kept busy.
  Do not compare `lag_ms_p95` between runs whose `ticks` differ by a large factor without looking at both.

`seconds` and `mchars_per_second` describe throughput: how fast the whole pipeline absorbs the output.
Lag and throughput can trade against each other.
A change that gives the loop back to Textual more often lowers lag and may cost throughput.
Judge both.

## Workloads

The workloads are deterministic, so two runs of the same options feed identical text.
They are defined in `src/tools/_terminal_workloads.py` as the `WORKLOADS` mapping.
Line-based workloads end each line with CRLF, as a PTY does.

| Name | Size unit | Content | Resembles |
|---|---|---|---|
| `plain` | lines | Seven-digit counter followed by ten ASCII words | `cat` of a log file |
| `sgr` | lines | Six colour-and-bold fields per line, each reset afterwards | `ls --color=always -l` |
| `fullscreen` | frames | Cursor-addressed redraw of 40 rows of 120 columns per frame, with reverse video, colour and erase-to-end-of-line | `htop` |
| `unicode` | lines | Wide CJK, emoji and combining characters mixed with symbols | Non-ASCII output |

`plain` mostly exercises the fast ASCII draw path.
`sgr` and `unicode` leave it, and `fullscreen` stresses cursor movement and in-place line replacement more than scrolling.
Measure all four when a change touches the feed path, since a gain on one can hide a loss on another.

## Comparing two versions

Run the same commands on both versions, on the same machine, and compare the medians.
The recommended way is two worktrees, one at the base and one with the change, for example `git worktree add ../nn-base main` next to the checkout that holds the change.
Write the results to a scratch directory outside the repository.
In each worktree, with `LABEL` set to `base` or `change`:

```sh
mkdir -p /tmp/nn-measure
LABEL=base   # or: LABEL=change
for w in plain sgr fullscreen unicode; do
  for i in 1 2 3; do
    uv run measure_terminal e2e --workload $w
  done
done > /tmp/nn-measure/e2e-$LABEL.jsonl
```

Do the same with `phases` if the change is on the feed or rebuild path.
Then, per workload:

1. Take the median of the three runs for `seconds`, `lag_ms_p95` and the feed/rebuild keys.
2. Look at the three individual `lag_ms_max` values; do not reduce them to a median.
   One stall in one run is a real stall.
3. Compare base and change on the same workload only.

Use the same options on both sides; the result lines record them.
The tools run against whatever `nova_navigator` the worktree provides, so a worktree without the change measures the old code.

## Profiling

Two ways produce a pyinstrument HTML report:

```sh
uv run measure_terminal e2e --workload sgr --profile /tmp/profiles   # one e2e run
NN_PROFILE=1 uv run nn                                               # a whole interactive session
```

`NN_PROFILE=1` is handled by `nova_navigator/profiling.py`.
pyinstrument is a development dependency, so an installed `nn` without it runs unprofiled and says so after exit.
It samples only the main thread, the Textual event loop, and writes `nn-<timestamp>-<pid>.html` on exit into `~/.cache/nova-navigator/profiles` by default.
`--profile DIR` uses the same writer with `DIR` as the output directory.
Profiling slows the process, so use the timings of a profiled run for the call breakdown, not as measurements.

### profile_summary

```sh
uv run profile_summary REPORT.html [--filter TEXT] [--top N] [--self]
```

| Option | Default | Meaning |
|---|---|---|
| `REPORT` | required | pyinstrument HTML report, from either source above |
| `--filter` | empty | Only rank functions whose name or path contains this text |
| `--top` | `30` | Number of ranked functions to print |
| `--self` | off | Rank by self time instead of inclusive time |

The first line shows `wall`, `cpu`, `idle` and `busy` seconds.
Idle time is the event loop waiting in `select` of `selectors.py`; it is taken out of the ranking.
`busy` is the rest, so it is the time the loop spent working.
Each following line is a time in seconds and `function (path:line)`.
Paths are shortened to start after `site-packages/` or `src/`; paths inside the standard library (`/python3.12/`) become `stdlib/...`.

- Inclusive time (default) counts a function with everything it calls.
  A function that calls itself recursively is counted once per stack.
  Use it to find which part of the pipeline is expensive.
- Self time (`--self`) counts only time spent in the function body.
  Use it to find the line of work that is actually slow.
- `--filter terminal` restricts the list to frames from the terminal package; `--filter pyte` to the emulator.

The report is read from the `sessionData` object embedded in the HTML.
If a newer pyinstrument changes that layout, `load_session` fails and needs adapting.

## Caveats

### Machine load

Every number depends on what else the machine does.
Run on an idle machine: close other applications and builds, and do not use the machine during a run.
Repeat each measurement three times and take the median.
Always look at all single `lag_ms_max` values as well, because a background process produces exactly the kind of isolated stall that the median hides, and a real regression produces one in every run.
If the three runs of one side differ widely, repeat them before drawing conclusions.

### The harness is a bare app, without the GC freeze

`e2e` hosts the terminal in a minimal `App` subclass, not in `NovaNavigator`.
The `nn` entry point builds `NovaNavigator` with `tune_gc=True`, and `NovaNavigator.on_ready` then calls `configure_gc()` from `nova_navigator/gc_tuning.py`.
That function runs `gc.collect()` followed by `gc.freeze()`, which moves the start-up objects out of the generations that gen-2 collections scan.
The harness never calls it.
Its process therefore runs with the default GC and no frozen heap.

The effect on lag numbers:

- Gen-2 collections in the harness scan all tracked objects, so they can show up as stalls in `lag_ms_max` and `lag_ms_p95` that are longer than in `nn`, where the frozen start-up heap makes gen-2 collections shorter.
- The harness process holds far fewer objects than the full application, so each gen-2 pass is shorter than it would be in an unfrozen `nn`.
  The two effects point in different directions, which is why `e2e` lag values are not a prediction of the lag in `nn`.
- Use them to compare versions of the code with each other, not as an absolute figure for the application.
- Measuring the real application, with the freeze, needs a session with `NN_PROFILE=1` or manual observation in `nn` itself.

A comparison between two versions is still sound, as both sides run under the same GC conditions.
Do not mix numbers from a harness that has been changed to call `configure_gc()` with older ones.

### Workload copies

The tool workloads in `src/tools/_terminal_workloads.py` are separate from the ones in `tests/_utils/terminal_workloads.py`.
The test copy is used by the rendering tests under `tests/terminal/`.
It exists because the rendering-test helper modules must not import `nova_navigator` or `tools`, which `test_helper_modules_do_not_import_production_code` in `tests/terminal/test_rendering_reference.py` enforces.
Tests under `tests/tools/` do import `tools`.
It is a port, not a re-export: for example its `fullscreen` takes `rows` and `cols` arguments, while the tool version uses fixed constants (40 rows, 120 columns).
Nothing checks that the two produce the same text, so change a workload in both places if the two should stay comparable.
`tests/tools/test_terminal_workloads.py` tests only the tool copy.

### Other limits

- `phases` excludes scrolling and the Textual repaint; `e2e` includes the paints that happen on the event loop during the run, but the last paint is not guaranteed to be included.
- The harness feeds the queue without a real PTY, so PTY read sizes are those of `--chunk`, not of a real program.
- Both modes use `/bin/sh` as the nominal shell and never start it.
