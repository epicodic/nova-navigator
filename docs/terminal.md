# Terminal Sub-Package

Architecture documentation for `nova_navigator/terminal/`.

---

## Overview

The terminal sub-package embeds an interactive shell inside the Textual application.
It is split into three layers, each with a single responsibility:

- **PtyBackend** — OS-level process and PTY management (start, stop, read, write, resize).
- **ShellDriver** — shell-language knowledge (init hooks, argument quoting).
- **Terminal** — Textual widget that owns rendering, draining, and event handling.

Each layer is unaware of the layers above it.
`PtyBackend` knows nothing about shell syntax.
`ShellDriver` knows nothing about rendering or Textual.
`Terminal` delegates downward to both.

---

## Package Layout

```
nova_navigator/terminal/
├── __init__.py          # Public API re-exports
├── pty_backend.py       # PtyBackend ABC + LocalPtyBackend
├── process_state.py     # What /proc says about the local shell and its programs
├── ssh_pty_backend.py   # SshPtyBackend (paramiko-based)
├── local_shell.py       # resolve_local_shell(): the local shell from $SHELL, the login shell or /bin/sh
├── shell_driver.py      # ShellDriver ABC + ZshDriver, BashDriver, FallbackDriver, detect_driver()
├── terminal.py          # Terminal widget, TerminalDisplay, TerminalPyteScreen
└── terminal_pool.py     # TerminalPool — manages one terminal per filesystem
```

---

## Shell Choice

The local terminal starts the shell named by `$SHELL`.
`resolve_local_shell()` (`local_shell.py`) picks it:

1. `$SHELL`, when `shutil.which` finds it executable, whatever shell it is.
2. Otherwise the login shell of the account from the password database, when it is executable.
3. Otherwise `/bin/sh`.

When `$SHELL` is set but cannot be executed, the choice is reported to `MainScreen`, which shows a warning naming the rejected value.
An unset or empty `$SHELL` is not reported.

The shell's driver comes from `detect_driver()`: `ZshDriver` and `BashDriver` have full integration, and every other shell gets `FallbackDriver`.
A shell that reports no hook within 5 s of starting (see [Startup Bootstrap](#startup-bootstrap)) runs as a plain terminal.

---

## PtyBackend Layer

`PtyBackend` is an abstract base class defining the contract for terminal process backends.
It manages the lifecycle of a shell process and provides byte-level I/O.

### ABC Contract

| Method | Purpose |
|--------|---------|
| `open(command, rows, cols)` | Start the shell process |
| `write(data)` | Write raw bytes to the shell's stdin |
| `resize(rows, cols)` | Resize the terminal via `TIOCSWINSZ` |
| `resume()` | Send `SIGCONT` to the shell process (no-op for SSH) |
| `attach_readers(loop, recv_queue)` | Register callbacks that push messages into recv_queue |
| `detach_readers()` | Remove reader callbacks |
| `post_after_output(loop, recv_queue, message)` | Queue *message* behind the output the shell has emitted so far (see [Reports older than user input](#reports-older-than-user-input)) |
| `hidden_write_ready(line_editor, report_overdue)` | Whether hidden text may be written now (see [Readiness check](#readiness-check)) |
| `command_running` | Property — True while the last report says that the shell runs a command |
| `teardown()` | Terminate the process and close all file descriptors |
| `supports_precmd` | Property — True if this backend delivers precmd CWD notifications (always True) |

### In-Band CWD Tracking via OSC 7

CWD tracking uses in-band OSC 7 escape sequences rather than an out-of-band pipe.
The shell's precmd hook (installed by `ShellDriver.init_code()`) emits:

```
\033]7;panel=pid=4711;file:///current/path\007
```

The `panel=` value is a comma-separated list.
`pid=` is the process ID of the shell (`$$`).
bash and zsh put `noedit` in it when they cannot set the line aside (see [bash without line editing](#bash-without-line-editing)).

bash and zsh also report that they start a command:

```
\033]7;panel=busy;\007
```

bash prints it through `PS0` (bash 4.4 and newer), zsh through a `preexec` function.
The report comes whatever key submitted the line.
The user's own `PS0` and `preexec` stay; `PS0` gains the invisible report.

The `panel=` prefix distinguishes Nova Navigator's own hook from third-party hooks (e.g. oh-my-zsh) that emit plain `file://` OSC 7 sequences.
The inherited `PtyBackend._process_chunk()` method scans stdout for OSC sequences, strips them, and posts `["pre_cmd", path, from_nn]` messages.
A `noedit` report adds `False` as a fourth field.
A start report is posted as `["busy"]`.
While scanning, the backend also records whether a command runs and which process the shell is.

Over SSH, bash and zsh add `mark` to the `panel=` list and print a second sequence with their prompt, `\033]7;panel=prompt;\007` (see [Over SSH](#over-ssh)).

### LocalPtyBackend

`LocalPtyBackend` is the concrete implementation for local shell processes.
It uses `pty.fork()` to create a pseudo-terminal.

In `open()`, the child process prepares a clean environment (sets `TERM`, removes inherited `VIRTUAL_ENV` variables) and calls `os.execvpe()`.
The child never returns into the application: a failed start is reported on the terminal and the child exits with status 127 (`os._exit` in a `finally`).
The parent process makes the master fd non-inheritable, stores it and applies the initial terminal size.
Without this, every later shell and its jobs would hold the master of an earlier terminal open, and closing it would not hang that terminal up.

A reader callback registered via `attach_readers()` uses `loop.add_reader()` on the master fd.
It pushes `["stdout", ...]` messages (with OSC sequences extracted) into `recv_queue`.
On read errors, a `["disconnect", 1]` message is pushed.
The callback polls the master before it reads, because `post_after_output()` may already have taken the output it was scheduled for, and a read of the empty blocking master would stall the event loop.

### SshPtyBackend

`SshPtyBackend` runs a shell over a paramiko SSH channel.
A daemon thread reads from `channel.recv()` and forwards data through `_process_chunk()`.
The `resume()` method is a no-op since SIGSTOP is not used over SSH.
The shell process cannot be inspected, so `hidden_write_ready()` works as described under [Over SSH](#over-ssh).

### Lifecycle

The full lifecycle is: `open()` → `attach_readers()` → normal operation → `detach_readers()` → `teardown()`.
`teardown()` sends `SIGTERM` (local) or closes the channel (SSH), then closes file objects.
It is safe to call before `open()` and more than once.
`SshPtyBackend` cannot signal the remote shell: closing the channel is all it does.

The local `teardown()` removes its own reader before it closes the master, because the event loop cannot remove the reader of a closed file.
Interactive shells ignore `SIGTERM`; they end because closing the master hangs up the terminal (`SIGHUP`).
The effect on the shell's jobs is that of closing a terminal window.
The kernel sends `SIGHUP` to the foreground process group, and bash and zsh, at their default settings, normally pass the hangup on to their other jobs.
Passing it on is not guaranteed: the shell can read the end of its input before it acts on the signal, and then ends without hanging up its jobs.
A job started with `nohup`, removed from the job table with `disown`, or put into its own session with `setsid` keeps running.
After `teardown()`, `write()` and `resize()` do nothing.

`teardown()` does not wait for the shell to exit.
A local child that has already exited is reaped with `WNOHANG`.
For one that is still alive, a thread polls it with `waitpid(WNOHANG)`: it reaps the child when it ends, and sends `SIGKILL` first when it is still alive after `_HANGUP_GRACE` (3 s), which leaves time for exit hooks and for saving the history.
Only the shell itself is killed, not its jobs.
Nothing else waits for this child, so its pid cannot belong to another process before the thread has reaped it.
No pidfd is used, because some Python builds have none.
The thread is not a daemon, so the interpreter does not exit before it is done, also when `teardown()` was the last thing the application did.
A killed process that does not end (uninterruptible sleep) therefore holds up the exit.
When no thread can be started, `teardown()` kills and reaps the child itself.
In every case the pid is forgotten (`-1`), so a later `teardown()` or `resume()` never signals a reused pid.
Nothing ends the shell when Nova Navigator itself crashes or is killed; it only sees its terminal hang up then.

---

## ShellDriver Layer

`ShellDriver` is an abstract base class that isolates all shell-language knowledge from the Terminal widget.

### ABC Contract

| Method | Purpose |
|--------|---------|
| `init_code()` | Return shell code to inject at startup (installs precmd hook) |
| `quote(arg)` | Return a shell-safe quoted form of an argument |
| `min_rows` | Property — smallest height of the PTY and the screen model, 0 for none (see [Two-row minimum](#two-row-minimum-and-the-one-row-view)) |
| `resize_waits_for_hook` | Property — True if the PTY's size changes wait for the first hook report (see [Two-row minimum](#two-row-minimum-and-the-one-row-view)) |
| `cd_command(path)` | Return a complete `cd` command string |
| `supports_line_editing` | Property — True if the shell has a line editor the terminal can clear and refill for hidden navigation |
| `set_aside_sequence()`, `put_back_sequence()` | Bytes that make the shell set aside everything its line editor holds and put it back (see [Line sequences](#the-line-sequences-are-driver-specific)) |

### Concrete Drivers

**ZshDriver** — installs a precmd hook via `precmd_functions+=(_nn_precmd)` and the start report via `preexec_functions+=(_nn_preexec)`.
The hook emits an OSC 7 CWD sequence, with `noedit` after `unsetopt zle`.
The init code also installs the widgets and private key bindings for hidden writes.
The init line is read under the user's options: every closing brace of a group follows a `;`, and `{name}` redirections go through `eval` after `emulate`, because `ignore_braces` and `ignore_close_braces` change both.

**BashDriver** — installs a precmd hook via `PROMPT_COMMAND`.
The hook appends the start report to `PS0`, and appends it again when something has set `PS0` since.
The same init line turns readline's `horizontal-scroll-mode` off in the embedded shell, because bash can loop forever with it (see [Two-row minimum](#two-row-minimum-and-the-one-row-view)).
This overrides the user's `inputrc` or rc setting for that shell only, from the moment the init line has run.
It also binds the private key sequences for hidden writes.

**FallbackDriver** — generic POSIX sh driver.
Installs a `PS1`-based hook that emits OSC 7.
Is treated as having no line editor, so directory navigation writes a visible `cd` without input preservation and binds no keys.
A `cd` is written only at a prompt whose line looks empty to the terminal; otherwise the target is kept and tried again at the next precmd.
The check covers a command that is running, text typed at a ready prompt that is still on the line, and input sent before the shell's first hook report (see [Input typed before the first hook report](#input-typed-before-the-first-hook-report)).
It does not detect input typed while a command is still running, whether or not it was entered, nor further lines of a multi-line paste made at a prompt in shells without bracketed paste (sh, dash).
A panel change then can write the `cd` into that input, so the combined line may run.
A vi mode of such a shell is not handled either (see [Known limits of hidden writes](#known-limits-of-hidden-writes)).
No `_nav_future` is created for this driver, so `set_terminal_directory` returns at once and `run_command` never waits for a plain `cd`.
The init code sets `stty erase '^H'` so that Backspace erases in shells that do not use the PTY's `^?` default.
The same fallback init code is used for SSH hosts whose shell gets `FallbackDriver` (remote shells are started through `remotes/ssh.py`), so the erase setting also applies on those remote hosts.
Uses `printf '%b_'` with octal escapes for cd commands (Midnight Commander technique).

### Quoting

`ZshDriver` and `BashDriver` use ANSI-C `$'...'` quoting with octal escapes for every byte outside `[a-zA-Z0-9/._-]`.
Every 250 bytes the quote is split as `'\<newline>$'` (the quote is closed, a backslash and newline follow outside it, and `$'` reopens it), so the shell still reads one word and each physical line stays within kernel cooked-mode buffer limits.

`FallbackDriver.cd_command()` uses POSIX octal escapes via `printf '%b_'` because POSIX sh does not support `$'...'`.

### detect_driver()

`detect_driver(command)` splits the command string with `shlex` and inspects the basename of the first word.
It returns `ZshDriver` for `zsh`, `BashDriver` for `bash`, and `FallbackDriver` for anything else.

---

## Terminal Widget Layer

The `Terminal` class is a focusable Textual `Widget` that owns rendering, draining, and event handling.
It delegates downward to `PtyBackend` (process I/O) and `ShellDriver` (shell syntax).

### Supporting Classes

**`TerminalPyteScreen`** — subclass of `pyte.Screen` that drops the unsupported `private` keyword from `set_margins`.
This is a compatibility shim for a pyte bug triggered by certain escape sequences.

**`TerminalDisplay`** — a `rich.ConsoleRenderable` holding one `rich.text.Text` per terminal row plus the cursor position.
Its `__rich_console__` method copies the cursor row and applies a `"reverse"` style span at the cursor character before yielding.
The stored lines in `_display` are never mutated.

**`_ScrollbackRow`** — a private immutable `NamedTuple` holding one row that scrolled off the live screen, without any Rich objects.
Its fields are `plain`, the row text, and `runs`, a flat tuple of triples `(start, end, key)`.
Each triple holds the arguments of one `Text.stylize` call that `_row_to_text` would have made: `start` and `end` are column offsets, and `end` is clamped to the text length at that moment.
Runs that Rich would not record are omitted.
`key` is an interned style key, a tuple of the same eight fields that `_char_style_key` returns.
`str(row)` returns `plain`, so code that only needs the text can treat a row like a `Text`.

### Key Attributes

| Attribute | Type | Purpose |
|-----------|------|---------|
| `command` | `str` | The shell command to run, quoted with `shlex.quote` (e.g. `"/bin/bash"`; the local terminal passes the shell chosen by `resolve_local_shell()`) |
| `ncol`, `nrow` | `int` | Current terminal dimensions |
| `mouse_tracking` | `bool` | Whether the child app has enabled mouse reporting |
| `keep_alive` | `bool` | Whether to respawn the shell on disconnect |
| `_backend` | `PtyBackend` | The backend instance (default: `LocalPtyBackend`) |
| `_driver` | `ShellDriver` | The driver instance (auto-detected from `command`) |
| `_screen` | `TerminalPyteScreen` | pyte virtual screen (VT100 state machine) |
| `_stream` | `pyte.Stream` | pyte ANSI parser; feeds bytes into `_screen` |
| `_display` | `TerminalDisplay` | The last rendered frame, returned by `render()` |
| `send_queue` | `asyncio.Queue \| None` | Commands from the widget to the PTY writer task |
| `recv_queue` | `asyncio.Queue \| None` | Events from the backend readers, consumed by `recv()` |
| `_draining` | `bool` | When True, stdout is discarded (not fed to pyte) |
| `_unreached_input` | `list[_SentInput]` | Input whose mark in `recv_queue` `recv()` has not reached (see [Reports older than user input](#reports-older-than-user-input)) |
| `_queued_input` | `deque[_SentInput]` | The part of it that is still in `send_queue` |
| `_input_since_precmd` | `bool` | True once any user-originated byte was sent since the last precmd, or while `_startup_input` is set |
| `_startup_input` | `bool` | User input was sent before the first hook report and no Enter has followed that report |
| `_prompt_snapshot` | `tuple[int, int, str] \| None` | Cursor line, column, and row text captured after every stdout chunk until the first user byte |
| `_rows_snapshot` | `dict[int, str]` | The other screen rows at the same moment, keyed by their distance from the cursor |
| `_at_prompt` | `bool` | True while the shell waits for a command line; cleared by a submitted line, a hidden line and a start report |
| `owner` | `object \| None` | Token set by the host (the active pane); recorded on command submission |
| `_command_owner` | `object \| None` | Copy of `owner` taken when the user submits a command; attached to the next user-initiated `PathChanged` |
| `_nav_target` | `PurePath \| None` | Newest requested directory not yet confirmed by the shell |
| `_nav_busy` | `bool` | A transaction is active: its `cd` waits for the shell, or was written and its precmd is awaited |
| `_cd_pending` | `bool` | The `cd` of the transaction is not written yet |
| `_restore_due` | `bool` | A restore waits for the shell to read its line (see [Writing the restore](#writing-the-restore)) |
| `_typed_ahead` | `bool` | The user sent input that may have entered a line since the last hidden line was written (see [Writing the restore](#writing-the-restore)) |
| `_prefix_key` | `str` | The last key, if it was Escape or Ctrl+X, which begin a two-key sequence that enters a line |
| `_write_retry` | `TimerHandle \| None` | Next try of a waiting hidden write |
| `_nav_last_sent_target` | `PurePath \| None` | The target most recently written as a `cd`; used to tell a newer target from a repeated one |
| `_nav_same_target_attempts` | `int` | Consecutive `cd` writes for `_nav_last_sent_target` without the shell reporting it as cwd |
| `_nav_stashed` | `bool` | The line was set aside and is restored on completion |
| `_stash_held_input` | `bool` | The line set aside held input, or the user typed while it was set aside |
| `_shell_edits` | `bool` | False while the hook reports `noedit` (see [bash without line editing](#bash-without-line-editing)) |
| `_key_echoes`, `_held_echo` | `list[str]`, `str` | Echoes of private keys still to be removed from the output (see [Echo of the private keys](#echo-of-the-private-keys)) |
| `_nav_future` | `Future[PurePath] \| None` | Resolved when the transaction chain completes |
| `_nav_watchdog` | `TimerHandle \| None` | Fires when no precmd follows a `cd` |
| `_history` | `deque[Text \| _ScrollbackRow]` | Scrolled-off rows, oldest first; `maxlen` is `scrollback_lines`. Production appends `_ScrollbackRow` only; `Text` rows are accepted so tests can inject them |
| `_style_keys` | `dict[_StyleKey, _StyleKey]` | Interning table: equal style keys share one tuple object across stored rows |
| `_styles` | `dict[_StyleKey, Style]` | Rich `Style` per style key, colors resolved through the active palette; cleared on a theme change; also used by `char_rich_style` |
| `_hook_repaired` | `bool` | True after the precmd hook has been re-installed once this shell session |
| `_cwd` | `PurePath \| None` | Last known working directory reported by the shell via precmd |
| `_rebuild_handle` | `TimerHandle \| None` | Pending `call_later` for the next deferred display rebuild |
| `_live_rows` | `list[Text]` | Cached `Text` per screen line, refreshed only for pyte's dirty rows (see Phase 2) |
| `_live_screen` | `TerminalPyteScreen \| None` | Screen object the cache was built from; a different object forces a full conversion |
| `_live_size` | `tuple[int, int]` | Lines and columns the cache was built for; a size change forces a full conversion |

### Module-Level Constants

| Constant | Value | Purpose |
|----------|-------|---------|
| `_CTRL_KEYS` | `dict[str, str]` | Maps Textual key names (arrows, F-keys, etc.) to VT escape sequences |
| `_MOUSE_TRACKING_MODES` | `frozenset({"1000", "1002", "1003", "1006"})` | DECSET mode numbers that toggle mouse tracking |
| `_RECV_DRAIN_LIMIT` | `100` | Maximum messages drained per `recv()` iteration; a message beyond it stays in the queue for the next one |
| `_FEED_SLICE` | `512` | Characters passed to each pyte feed call (see Phase 1) |
| `_FEED_BUDGET_S` | `0.0015` | CPU seconds per event-loop turn in `recv()` before it yields to the event loop |
| `_CHAR_DATA_OF` | `operator.itemgetter(0)` | Extracts `Char.data` from a pyte cell at C level; used by `_compact_row` |
| `_STYLE_TABLE_LIMIT` | `1024` | Entries allowed in the style-key and style caches before both are cleared (see [Scrollback storage](#scrollback-storage)) |
| `_STYLE_KEY_OF` | `operator.itemgetter(1..8)` | Extracts a `_StyleKey` (`tuple[str, str, bool, bool, bool, bool, bool, bool]`, the type alias for a pyte `Char` style) from a cell; C-level equivalent of `Terminal._char_style_key` |
| `_DISPLAY_FPS` | `60.0` | Maximum display rebuild rate in frames per second |
| `_FLOOD_FPS` | `20.0` | Repaint rate while a feed backlog is pending (a budget yield within the last frame); see the flood policy in Phase 2 |
| `_FAST_DRAW_RUN` | `re.compile(r"[\x20-\x7e]+")` | Matches the printable-ASCII run that `TerminalPyteScreen.draw` may draw itself (see [Fast draw path](#fast-draw-path)) |
| `_CELL_CACHE_ATTRS` | `64` | attrs values memoised by `TerminalPyteScreen._cells_for` before the memo is reset |
| `_NAV_WATCHDOG_TIMEOUT` | `2.0` | Seconds to wait for a precmd after a `cd` before repairing the hook |
| `_NAV_MAX_SAME_TARGET_ATTEMPTS` | `3` | Consecutive `cd` attempts for one target before giving up on a mismatched cwd |
| `_NAV_DEFERRALS_BEFORE_SHOWING` | `2` | Watchdog intervals without a ready shell after which the output of a hidden line is shown |
| `_WRITE_RETRY_MIN`, `_WRITE_RETRY_MAX` | `0.01`, `0.2` | Seconds between tries of a waiting hidden write, doubling |
| `_RUN_COMMAND_WAIT` | `1.0` | Seconds `run_command()` waits for the shell to read its line |

### Lifecycle

```
Terminal.__init__()   → allocates pyte screen/stream; queues are None
Terminal.start()      → opens backend, creates async tasks
Terminal.stop()       → cancels tasks, tears down backend, resets display
Terminal.respawn()    → tears down and restarts backend (keeps recv loop alive)
```

`start()` and `stop()` are called explicitly by the host (`MainScreen`).
The widget renders an empty line until `start()` is called.

### Cyclic garbage collector at start-up

`nova_navigator/gc_tuning.py` provides `configure_gc()`, which runs `gc.collect()` and then `gc.freeze()`.
`NovaNavigator.on_ready` calls it once the main screen is mounted, but only when `NovaNavigator` was built with `tune_gc=True`.
The `nn` entry point (`nova_navigator/main.py`) is the only place that opts in.
Gen-2 collections of the cyclic GC scan every tracked object.
With the start-up heap (about 100k objects), each gen-2 pass took 15-20 ms and produced the terminal's event-loop lag tail, with stalls above one 60 Hz frame.
Freezing moves the start-up objects to the permanent generation, so later gen-2 passes stay short.
The collection runs first so that start-up garbage is freed rather than frozen.
Apps built in tests use the default `tune_gc=False` and do not configure the GC, because `gc.freeze()` is process-wide.
The setting was tuned on Python 3.12.13.
After a Python upgrade, re-check the gen-2 pause length and the lag tail before relying on it.

---

## Two-row minimum and the one-row view

bash 5.2 can loop forever, using a whole CPU and ignoring `SIGTERM`, `SIGHUP` and `SIGINT`, when its prompt has invisible `\[...\]` characters, the typed line is wider than the terminal, and

- the PTY has one row and its width changes, or it shrinks to one row, or
- readline's `horizontal-scroll-mode` is on and the width changes, at any height.

The navigator's terminal is one row high by default, so for every driver whose `min_rows` is 2 the PTY and the pyte screen never have fewer rows, also when the widget has one row or none.
`BashDriver` and `FallbackDriver` have this minimum, local and over SSH.
`FallbackDriver` has it because the shell behind it can be anything, bash included (`sh` linking to bash, or a failed shell detection on SSH).
`ZshDriver` has none: zsh handles a one-row terminal, and gets the widget's height.
`VfsShellDriver` has none either: the virtual shell does not use readline.
The driver is fixed when the `Terminal` is constructed, so no size reaches a shell without its minimum applied.

A shell starts with horizontal scrolling still as the user configured it, and a size change that arrives while bash reads the setup line can already start the loop.
For a driver with `resize_waits_for_hook` (`BashDriver`), the PTY therefore keeps the size it was opened with until the first hook report, also after a restart of the shell.
The screen model follows the widget at once, and `_send_size()` gives the PTY the same size with that report.
When no report arrives within the startup timeout (5 s, see [Startup Bootstrap](#startup-bootstrap)), the size is sent then, so that a shell without the hook is not left with a stale one.
Until its first prompt report, bash and its startup files see the opening size (80x24 at first start), not the real terminal size.
A startup file that asks a question or starts another program keeps that size until the startup timeout.
Output shown by the timeout was formatted for that size.

When a widget of such a terminal has one row, the document it displays ends with the cursor's row.
The rows above the cursor and the scrollback are reached by scrolling back; rows below the cursor are not shown.
A long line therefore wraps, and the view shows the part with the cursor.
Mouse reports name the cursor's row, and selection and double-click work on the visible text.

What remains:

- A bash that takes longer than the startup timeout (5 s) to report, for example because of a slow rc file, gets size changes again while it may still be reading the setup line.
  With `horizontal-scroll-mode` on, it can then loop.
- Horizontal scrolling is turned off only by `BashDriver`, and only once its init line has run.
  A bash behind `FallbackDriver` (`sh` linking to bash, or an SSH shell that could not be detected) keeps its own setting.
  A bash started inside it, or reached by a typed `ssh`, reads its own configuration and can still loop if that turns the mode on, also if you turn it on again yourself.
- A bash started inside zsh, or reached by a typed `ssh` from a zsh terminal, gets a one-row PTY and can loop.
- Closing the terminal does not end a shell that loops.
  A local embedded shell is killed (see [LocalPtyBackend](#localptybackend)); a shell on an SSH server, and a nested bash, stay.
- If Nova Navigator crashes or is killed, nothing kills a looping shell.

---

## Screen Rendering Pipeline

Rendering is split into two phases with different frequencies.

### Phase 1 — per stdout message: `_feed_stdout_sliced(chars, deadline)`

Called once per `stdout` message received from the PTY, at full read rate.
`recv()` first removes the expected echoes of private keys (`_strip_key_echo`, see [Echo of the private keys](#echo-of-the-private-keys)) and then feeds each message through `_feed_stdout_sliced`:

1. **ANSI scan:** `_scan_modes(chars)` runs once over the whole message and searches it with `_re_ansi_sequence` for DECSET sequences.
Any sequence whose mode numbers intersect `_MOUSE_TRACKING_MODES` updates `mouse_tracking` — `h` enables, `l` disables.
Bracketed paste (mode `2004`) is tracked the same way.
Scanning the whole message first means a slice boundary can never split a mode sequence.

2. **Sliced pyte feed:** The message is passed to `_feed_stream(chars)` in slices of `_FEED_SLICE` (512) characters.
Each slice parses the ANSI escape sequences and updates the pyte `TerminalPyteScreen` buffer.
Before every slice after the first, the loop checks the turn budget.
Once `_FEED_BUDGET_S` (0.0015 s) is spent, it schedules a rebuild if not draining, yields with `asyncio.sleep(0)`, and starts a new budget.
The budget spans messages, so one turn of `recv()` can cover several messages.
The first slice is fed without a budget check, so a message of at most `_FEED_SLICE` characters never yields inside the feed.
If `respawn()` replaces the pyte stream during a yield, the rest of the message is dropped, because it belongs to the old process.
A message dropped this way does not refresh the prompt snapshot.
Other synchronous feeds, such as `_end_draining`, can run at a slice yield, exactly as they could between two PTY reads.
`_draining` is checked at message start: while draining, the message is skipped without being fed, and during startup draining it is kept in `_startup_output`.
When a row is scrolled off the top of the screen, the scroll-off hook appends `_compact_row(...)` to `_history`.
No `rich.text.Text` or `Style` is built during the feed; see [Scrollback storage](#scrollback-storage).

When a drain pass has fed stdout, `recv()` calls `_schedule_rebuild()`, which posts a `call_later(1 / _DISPLAY_FPS)` timer if one is not already pending.
Many consecutive reads cause only one rebuild per frame.

`_feed_stdout(chars)` is the synchronous whole-message path: it scans and feeds the message in one call, without yielding.
It is used by `_process_stdout` and `_end_draining`, not by `recv()`.

### Fast draw path

`TerminalPyteScreen.draw` draws the leading run of printable ASCII (0x20 to 0x7E) itself when the screen state allows it.
The run is drawn by `_draw_fast`, which writes the same cells that pyte's `Screen.draw` would write.
Each cell is an immutable `Char` built once per attrs value and shared through the memo returned by `_cells_for`.
The memo is reset when it holds `_CELL_CACHE_ATTRS` (64) attrs values.

The fast path is used only when all of these hold: DECAWM is on, IRM is off, the active charset is pyte's default `LAT1_MAP`, and the cursor lies inside the screen.
Otherwise the whole `data` is delegated to pyte's `Screen.draw`.
When the run is shorter than `data`, the rest of `data` is delegated in the same way, so wide characters, combining characters, control characters and non-ASCII text are drawn by pyte unchanged.

The A4 mark (row y-1 when a draw starts at column 0) is applied once, at the start of `draw`, before the fast path is chosen, so the fast path keeps it.
The delegated call goes to `pyte.Screen.draw`, which does not apply the mark again.

The guard tests in `tests/terminal/test_fast_draw.py` pin the pyte version to 0.8.2 and check that printable ASCII has wcwidth 1.
On a pyte or wcwidth upgrade, re-check `pyte.Screen.draw` against `_draw_fast` and update the version pin in `tests/terminal/test_fast_draw.py`.

### Phase 2 — rate-limited: `_rebuild_display()`

Called by the event loop timer at most `_DISPLAY_FPS` (60) times per second, or at `_FLOOD_FPS` (20) while a feed backlog is pending (see the flood policy after step 5):

3. **Dirty-row conversion:** `_update_live_rows()` converts only the rows in pyte's `screen.dirty` set, through `_live_row_text`, and stores the results in `_live_rows`, one cached `Text` per screen line.
The whole screen is converted when the screen object or its size changed (`respawn`, resize), as recorded in `_live_screen` and `_live_size`.
Cached `Text` objects are never mutated; overlays copy them.
`render_line` builds the strip of a live row without cursor or selection overlay directly from the cached `Text`'s plain string and spans (`_strip_from_spans`), skipping `Text.render`; the cursor row and rows with a selection span still take the `Text.render` path, which stays callable as the reference (`_live_row_strip(..., direct=False)`).
`_live_row_text` uses the same compact run path as the scrollback: `_compact_row` followed by `_scrollback_text`.
`_row_to_text` is kept only as the test reference and is not called in production.
The `TerminalPyteScreen.draw` override marks row y-1 dirty when a draw starts at column 0, because pyte attaches a combining character to the last cell of the previous row without marking that row dirty.
The [fast draw path](#fast-draw-path) keeps this mark.
After conversion, `dirty` is cleared.
Scrollback rows are not converted here; they are built when painted (see [Scrollback storage](#scrollback-storage)).

4. **`TerminalDisplay` creation:** A copy of the `_live_rows` list and the cursor position are wrapped in a new `TerminalDisplay` and stored as `self._display`.
In the [one-row view](#two-row-minimum-and-the-one-row-view) the copy ends with the cursor's row (`_live_row_count()`); the cache always holds the whole screen.

5. **`refresh()`:** The widget is marked dirty.
Textual calls `render()` which returns `self._display`.
`TerminalDisplay.__rich_console__` yields the lines with cursor highlighting applied.

**Flood policy.** `recv()` records the time of each budget yield (`_last_budget_yield_at`), and `_rebuild_display()` records the time of each rebuild (`_last_rebuild_at`).
A feed backlog is pending while the last budget yield is less than one frame old.
In that state `_on_rebuild_timer` defers the rebuild until `_FLOOD_FPS` allows the next one, re-checking at most once per frame, so the flood is painted at 20 fps.
Typing echo without a backlog is not deferred, because no budget yield happened within the last frame.
Once output stops, rebuilds are no longer deferred, so the display returns to 60 fps within one frame.

### Scrollback storage

Rows that scroll off the live screen are kept in `_history` in compact form, so a full scrollback costs little memory and no Rich objects are built while pyte parses output.

**Storing a row.** `_on_history_line` calls `_compact_row(line, columns)`.
It reads the cells `line[x]` for `x` in `range(columns)`, the same cells `_row_to_text` reads, so pyte's default cell and reverse-mode defaults are preserved.
The text is `plain`, with control characters stripped as `Text` would strip them.
Consecutive cells with equal style keys form one run, where the key is `_char_style_key` of the cell.
Each run is stored as `(start, end, key)`, where `start` and `end` are the column offsets `_row_to_text` passed to `stylize`.
The `end` is clamped to the text length at that moment, because a wide character leaves an empty trailing cell and so the text can be shorter than `columns`.
Runs that `stylize` would have dropped are omitted.
Each key is passed through `_intern_style_key`, so equal keys in all stored rows are one tuple object.
When every cell holds exactly one character and stripping control codes leaves `columns` characters, the text offsets equal the columns, so `_compact_row` takes a fast path and skips the clamping (`_unclamped_runs`).
Otherwise `_compact_cells` computes the clamped run ends per cell.

**Building a row for display.** `render_line` paints a scrollback row through `_render_history_row`, which calls `_scrollback_text(row)`.
That builds one `Text(row.plain, spans=...)`, with one `Span` per stored triple whose style is not null, in the original order.
Because the plain text, the offsets and the span order are the same as the `stylize` calls of `_row_to_text`, the built `Text` renders identically to the one the eager path produced.
Selection highlighting is applied to the freshly built `Text`, so it needs no copy.
There is no cache of built `Text` objects, so a visible scrollback row is rebuilt on every paint.
Live rows are the opposite: they are cached in `_live_rows` and converted only when pyte marks them dirty.

**Styles.** `_style_for_key(key)` returns the cached `Style` for the key and builds it on the first use.
`char_rich_style(char)` is `_style_for_key(_char_style_key(char))`, so the live path and the scrollback path share one table.
If Rich rejects a colour, `_style_for_key` logs a warning and caches `Style()` for that key.
The warning is therefore logged once per style key per table lifetime, at the first render that uses the key, not once per run at scroll-off.

**Bounds and reset.**

- `_history` is a `deque` with `maxlen = scrollback_lines`, so the oldest rows are evicted as before.
- `_style_keys` and `_styles` are cleared together when either reaches `_STYLE_TABLE_LIMIT` (1024) entries, which protects against truecolour output such as gradients.
- `_clear_scrollback` empties `_history` and both tables.
  It runs on ED 3 (`clear -x`, `erase_in_display(3)`), on `stop()` and on `respawn()`.
- Clearing a table does not change stored rows, because each row keeps its own key tuples.
  Rows stored before a reset still build the same `Text`; they just stop sharing key objects with rows stored later.

**Width.** A stored row keeps the width it had when it scrolled off.
Rendering crops or pads it at the `Strip` stage, as it did for stored `Text` rows.

**`scrollback_lines = 0`.** No scroll-off hook is wired, so `_compact_row` never runs and nothing is stored.
`overflow_y` is `hidden`, so there is no scrollbar.

---

## Measuring Performance

The feed, fast draw path and rebuild described above are measured with the tools in `src/tools/`.
`measure_terminal` times pyte feeding and display rebuilds (`phases`) and the end-to-end throughput and event-loop lag (`e2e`) for four deterministic workloads.
`profile_summary` condenses a pyinstrument report.
Use them to compare a change against its base; see [terminal_measurements.md](terminal_measurements.md) for options, metrics and caveats.

---

## Precmd-Gated Draining

Some data must be sent to the shell without its echo appearing in the terminal display.
The primary use cases are shell init code at startup and programmatic directory navigation.

### Why termios ECHO Suppression Does Not Work

Clearing the PTY `ECHO` flag via `termios.tcsetattr` is ineffective for interactive shells.
When zsh or bash runs in interactive mode, they use their own line editor in raw mode, managing echo internally and ignoring the PTY line discipline's `ECHO` flag.

### Inspiration: Midnight Commander

MC's `feed_subshell(QUIETLY, ...)` reads and discards all PTY output until the shell prompt reappears.
The same approach is applied here at the application layer.

### The Draining State

`Terminal._draining: bool` controls whether PTY output is forwarded to the display.

```
Normal mode (_draining=False)
  stdout → pyte feed → _schedule_rebuild → display updated

Draining mode (_draining=True)
  stdout → discarded (pyte not fed, no rebuild)
  ...more stdout...
  pre_cmd fires → _draining=False → next stdout feeds pyte and triggers rebuild
```

The precmd hook's OSC 7 sequence is the reliable "shell is back at prompt" signal — exactly as MC uses its `subshell_pipe`.
No SIGSTOP/SIGCONT synchronisation is required.
The shell runs continuously; draining simply discards output until precmd fires.

### How It Works Without SIGSTOP

The timing is inherently correct because precmd fires *before* the shell prints its prompt:

1. `cd` command sent → shell echoes the command (suppressed by draining)
2. Shell executes the `cd`
3. Precmd hook runs → emits OSC 7 → `_handle_pre_cmd` clears draining
4. Shell prints PS1 prompt → first stdout after precmd → displayed normally

The OSC 7 sequence is parsed from the stdout byte stream by `PtyBackend._process_chunk()`.
It is posted as a `["pre_cmd", ...]` message *before* any remaining text in the same chunk.
This ensures draining ends at exactly the right moment.

### `send(data, mode="silent")`

Public method on `Terminal`.
When `mode` is `"silent"` and the backend supports precmd, sets `_draining = True` before writing `data` to the backend.
The data reaches the shell as regular input; the echo is swallowed by the draining logic.
Once the shell's precmd hook fires, draining ends and the display is live again.

### Startup Bootstrap

`_start_backend()` sets `_draining = True` before writing the init code.
The shell processes the init code (echo suppressed) and fires its first precmd hook.
When the first OSC 7 arrives, draining ends and the prompt is displayed.

While startup draining is on, the discarded output is also kept in `_startup_output` (last 64 KiB).
A timer (`_STARTUP_TIMEOUT`, 5 s) is armed per shell process; it is cancelled on every hook report, restart and `stop()`, and a timer of an older shell is ignored.
If no hook report arrives in time, `_reveal_startup_output()` shows the buffer and ends draining.
The revealed output can include the echoed init code (the setup line that `_start_backend()` wrote); it is shown as it was printed and is not stripped.
The terminal is then a plain terminal: `_at_prompt` stays False, the terminal itself writes no `cd` to the shell, a waiting navigation is resolved with the last known directory (after a restart, the previous shell's) or, when none is known, the requested path, and `run_command()` reports busy.
The newest navigation target is kept, both one requested before the timeout and one requested after it, except that before the timeout a request equal to the last known directory, with no other target pending, is not stored.
No future is created for it and nothing is written; a hook report that arrives later enables the integration and applies the kept target through the normal path (the plain driver's empty-line check, or the line-editing transaction), unless user input was forwarded before that report (see below).
Giving up or restarting the shell drops the kept target.
A hook report that arrives later still enables the integration.
A restart also discards the output held back for the previous shell, so a shell that exits quickly without a hook report leaves nothing of its output on screen; only the give-up keeps it visible.

A shell that exits within `_EARLY_EXIT_SECONDS` (2 s) without any hook report counts as a quick exit.
After `_MAX_EARLY_EXITS` (3) quick exits in a row the shell is not restarted (`_give_up()`): its output and a message stay visible, the reader and run task are removed, `send()` is ignored, and the backend is torn down (see [LocalPtyBackend](#localptybackend)).
Any hook report resets the count.

### Input typed before the first hook report

The terminal cannot tell what became of input sent to a shell that has not reported yet: the text may sit unentered on the first prompt line, or behind commands that were entered ahead of it.
`_note_user_input` therefore sets `_startup_input` for every user path (keys, paste, `send()` such as file-name insertion, Enter from a pane) while the shell is held back or revealed without a report.
Init code, `cd` writes, resizes and mouse reports do not set it.

At the first report, and at every later one while the flag is set:

- The line counts as occupied: `has_input()` is True, so Enter in a pane goes to the shell.
- No automatic `cd` is written, for any driver, so the line-editing drivers do not stash and `cd` either.
  The newest target is kept, and `set_terminal_directory` returns the last known directory at once.
- `run_command()` treats the line as typed input: bash and zsh stash and restore it, a plain shell reports busy.

An Enter (or any input containing a newline) forwarded after the first report clears the flag.
The kept target is applied at the next precmd, also when the entered command changed the directory itself.
Until that Enter the state stays, even if the early input already ended with Enter (for example an answer to a question in an rc file) or the line was cleared with Ctrl+U, or with Ctrl+C after the first report: panel changes are not followed, and one Enter, also on an empty line, resumes them.
Ctrl+C pressed before the shell is ready can discard the setup line that installs the hooks.
No report then arrives, Enter does not help, and the shell does not follow the panels until it is restarted (a local shell restarts after `exit`).
Restart Nova Navigator to recover, for SSH terminals too: an SSH shell does not restart after `exit`.
A restart of the shell clears the flag.

---

## Input Detection (`has_input()`)

`has_input()` tells the host whether the shell line holds user input, so Enter from a pane can execute a typed command or, when the line is empty, act on the pane.

It uses two facts that Nova Navigator owns and needs nothing from the shell.

### Fact A: user bytes since precmd

Every path into the shell goes through the widget: `on_key`, `_paste_text`, and `send()`.
Each sets `_input_since_precmd`; every precmd clears it, except while input typed before the first hook report may still be on the line (see [Input typed before the first hook report](#input-typed-before-the-first-hook-report)).
Internal writes (set aside, `cd`, put back, init code) never set it.
A restore sets it only when the line set aside held input or the user typed meanwhile.
Keys typed into a running command count as such typing: after a `run_command()` line that read keys (a question, a pager, an editor), `has_input()` stays True also when the line was and is empty.
The terminal cannot tell whether the program read the keys or left them for the prompt, so it takes the safe side: the next Enter on a panel goes to the terminal, and the one after it navigates.
If no user byte was sent since the last precmd, the line is taken to be empty.
"Since the last precmd" refers to the moment the shell emitted it, not to the moment it is processed (see [Reports older than user input](#reports-older-than-user-input)).
This is wrong for input typed while a command was still running: that command's precmd clears the flag, so such input is not detected, for any driver.
It is also wrong for a line that the shell puts at the prompt by itself, such as zsh's `hist_verify`, `push-line` and `print -z`.
Hidden writes to a line-editing shell therefore do not depend on `has_input()`; only the choice what Enter on a panel does is affected, and plain shells.

### Fact B: the screen before the first user byte

After precmd, `_prompt_snapshot` is refreshed after every stdout chunk while `_input_since_precmd` is false.
It is therefore frozen at the moment the user starts typing, when the prompt is fully drawn on screen.
No prompt-end marker or timing guess is needed, and multi-chunk or asynchronous prompts are handled by construction.

The snapshot's row is a line number that counts the rows the screen has scrolled (`TerminalPyteScreen.scrolled`), for every shell.
A typed line that wraps can scroll the prompt up, and deleting it leaves the cursor higher on the screen than before, on the same line.
Input that scrolls the prompt up and leaves the cursor on the prompt's screen row is on another line.

The snapshot also holds the other rows of the screen, keyed by their distance from the cursor.
The cursor can be where the prompt left it while the input is elsewhere: Ctrl+A on a recalled command whose first line is empty or all spaces, or a screen redraw that puts a later line of a command there.
A row counts as new when it is not blank and differs from the snapshot, so what an earlier program left around the prompt does not count.
When the screen gets smaller and drops new rows, the snapshot is discarded, and the line counts as occupied until the next precmd.

### Decision

| Bytes sent since precmd | Screen vs snapshot | Result |
|---|---|---|
| no | — | `False` |
| yes | cursor and row text identical, no new row | `False` (typed, then deleted everything) |
| yes | cursor or row text differs, or a row is new | `True` |

Comparing the row text as well as the cursor handles Home, wide characters, and wrapped input.
After a navigation that restored input, the flag is set and the snapshot is left empty, so the answer is `True` for that prompt line.
A `True` for an empty line is harmless: Enter then executes an empty line (see the limitations below).
A `False` for a line with input is not, because an automatic `cd` is then written into it.
The screen cannot show input that is not echoed (`stty -echo`), or input that leaves every row as it was when the prompt was drawn.

The mechanism is identical for zsh, bash, local, and SSH terminals.

**Known limitation.** `has_input()` can stay True on a line that is empty again.
The line is then treated as occupied, so one Enter on a file panel goes to the terminal instead of navigating.
That Enter clears the state, and the next Enter navigates.
A plain shell (no line editor) also holds back panel changes until then.

- **bash:** after deleting a line that needed more rows than the screen has, which in the one-row view means more than two.
  The prompt has scrolled off, so the one-row view also shows an empty row until the prompt is drawn again (Ctrl+L or Enter).
  bash 5.3 instead redraws such a line on a cleared screen (see the known issue below).
- **zsh:** in a one-row terminal, after deleting a line that was wider than the terminal.
- **Plain shells (sh, dash):** after deleting a line that had wrapped, at any height, because the cursor cannot be erased back over the line break.
- **Any shell:** when the prompt is drawn late, for example by a slow command in it, and you type in the gap, deleting that text can likewise leave one Enter swallowed.
- **Any shell:** when another row gets new text after you started typing, for example a part of the prompt that is redrawn later, or a list printed below the line and not erased again.
- **Any shell:** when the terminal was made smaller while input was in rows that the smaller screen dropped.

The screen cannot tell an empty line from one with typed text in these cases, so no safe fix based on the screen is known.

**Known issue (bash 5.3, as in Ubuntu 26.04).** Once a typed line is taller than the terminal, which in the one-row view means more than two rows, bash redraws it by clearing the screen.
These redraws add copies of the prompt to the scrollback.
After deleting such a line, `has_input()` stays True.

---

## Directory Navigation Flow

A pane-driven directory change is one serialised transaction per terminal.

`request_cd(path)` stores *path* as `_nav_target` and, when the shell is at a prompt and no transaction is busy, calls `_start_nav()`.
If the shell is running a command, the target waits and is applied on the next precmd.
If the shell already reports *path* and nothing is pending, the request is a no-op.

`_start_nav()` starts the transaction; the `cd` is written once the [readiness check](#readiness-check) passes.
`_write_cd()` then enables draining, has the shell set its line aside with the driver's `set_aside_sequence()`, writes ` cd <quoted>\n`, and arms the watchdog.
This happens before every `cd`, also when the line looks empty, because the shell can hold input that `has_input()` cannot see.
For a driver with `supports_editor_protocol` the stash request is sent only when `has_input()` is true, once per chain.

The precmd hook's OSC 7 completes the step.
If a newer target arrived meanwhile, `_handle_pre_cmd` chains directly into another `_start_nav()` while draining stays on, so intermediate prompts are never shown.
Otherwise `_finish_nav()` restores what was set aside, once per chain, with the driver's `put_back_sequence()` (see [Writing the restore](#writing-the-restore)), ends draining with the `\r\x1b[K` in-place redraw, and resolves `_nav_future`.
See [Giving up on an unreachable target](#giving-up-on-an-unreachable-target) for what happens when the reported cwd keeps mismatching the *same* target instead.

### Readiness check

Hidden text is a `cd`, the setup line sent again, the line of `run_command()`, and the set-aside and restore keys.
It is written only when the shell said it is at its prompt and the backend confirms it at that moment.
The restore at a prompt report is the exception, see [Writing the restore](#writing-the-restore).
The aim is that it never reaches a program the user started; [the remaining windows](#where-hidden-text-can-still-reach-a-program) are listed below.

`PtyBackend.hidden_write_ready(line_editor=..., report_overdue=...)` answers for the moment of the call.
A False answer is asked again later, so a backend may start a check in one call and answer it in a later one.
The base answer only refuses while the last report says that a command runs.

`LocalPtyBackend` also inspects the PTY and the shell:

1. No input waits to be read on the terminal (`FIONREAD` on the slave, which is opened for this check only, with `O_NOCTTY`).
   The slave is polled first, which takes in what was written and is still on its way through the kernel.
   In canonical mode only complete lines count.
2. The reporting shell (`pid=`) sleeps, is in the foreground of its terminal, and does not run once during the next 2 ms.
3. The shell waits for input: in a read of its terminal or in `poll`, `select` or `epoll` (`/proc/<pid>/syscall`).
   A shell that waits for a program, a signal or a pipe is not ready.
   This covers a program started by a line editor widget, also one whose output the widget captures (as fzf's widgets do), although that program runs in the shell's process group without a start report.
   Helpers that run beside the shell (coprocesses, background jobs, prompt workers) do not matter.
4. With a line editor, the terminal is as the editor sets it: canonical mode and echo are off, and Enter arrives as the editor wants it (zsh's editor turns `INLCR` on, readline turns `ICRNL` off).
   The last part tells the editor from builtins such as `read -s -n` and `read -k`, which wait like it, in a read or, with a time limit, in `poll`.
5. The output still in the PTY is read, and no start report is in it.

The call blocks the event loop for the 2 ms, only when checks 1 to 4 pass.
The other checks take about 0.2 ms together.

For a `cd` and the line of `run_command()` the terminal adds that no key is still in `send_queue`.

With `report_overdue` (the watchdog, after a `cd` that brought no report), a shell that passes checks 1 to 4 with a line editor counts as ready even though the last report said that a command runs: the report that ended it is lost.
The terminal settings of check 4 are the evidence for that, so this also works where the system call may not be read.
Time alone never overrides a start report.

#### The reporting shell

`$$` names the shell's process, which need not be the process started on the PTY.
An rc file can start a second shell through `script`, or in a new PID namespace.
The backend therefore looks for the process that calls itself by the reported number among the started process and its descendants (`NSpid` in `/proc/<pid>/status`).
It looks once per reported number.

A shell found on a PTY of its own is checked like any other: its terminal is opened through `/proc/<pid>/fd/0`.
The terminal on this side must then only have no unread input.

A shell that is not found is decided by the reports alone, the start report included.
This is a shell that no descendant of the started process is, such as one in a container run by a daemon.
It is also the answer when two descendants use the same number.
A tmux or screen started from an rc file swallows the reports, so such a shell is a [plain terminal](#startup-bootstrap).

#### Over SSH

The shell runs on the server, where the backend can inspect neither the process nor its terminal.
For bash and zsh, `SshPtyBackend.hidden_write_ready()` therefore asks for all of these since the last prompt report:

1. No start report.
2. The prompt marker: the shell printed its prompt, so its precmd hooks are through.
3. The server's answer to a request made after the last thing written to the shell, followed by 0.1 s.
   The server has then received all input, and a line that the shell had waiting has had time to report its start.

A report, a start report and every write begin with another request.
An entered line (a line end outside a bracketed paste), a report and a start report also call for a new marker.

The request is a channel request of type `keepalive@openssh.com` on the shell's own channel, with "want reply".
It takes no session of the connection (`MaxSessions`), and neither OpenSSH nor the application logs it.
The terminal itself and the SFTP session hold one session each, so `MaxSessions 3` leaves one for listings and commands.
Two listings at once, such as those of both panels, then find none free for the second; when the first takes longer than the pauses before it is asked again (0.25 s together), the connection switches to SFTP listing for good.
It does nothing: RFC 4254 (5.4) has a server answer a request it does not know with a failure, and the failure is the answer.
The name is the one OpenSSH uses for its own sign-of-life requests, so that gateways are likely to know it.
The server handles it behind the input that was written before it.
paramiko closes a channel when a request on it fails, so the backend takes the replies of the shell's channel out of paramiko's handlers, on this connection only (`_receive_replies`).
This uses paramiko's internal handler table and its method that sends a message, so a paramiko upgrade needs the SSH terminal tests.
paramiko's global requests are not used: all of them wait on one event per connection, which a key exchange sets as well.
Nothing is sent during a key exchange, and the check never blocks.

A server that has never answered a request is given 5 s instead (`_ANSWER_TIMEOUT`), counted from the request.
One request is made when the shell is opened, so a server that answers is known early.
What protects the user with such a server is the same as without a marker: the start report, the marker, and 5 s for both to arrive.
A server that has answered before is waited for: the connection stalls then, and nothing hidden is written.
When the connection ends, the terminal is reset.

bash prints the marker from `PS1`.
`PS1` only holds `${_nn_mark-}`; the variable is not exported.
It holds readline's marks for invisible text around the marker, so the marker takes no room in the line; without line editing it holds the marker alone.
A shell started from the terminal inherits `PS1` only when the user exports it.
sh, dash, ash and bash expand the unset variable to nothing there, so nothing is shown.
zsh expands no variables in a prompt unless `prompt_subst` is set, so a zsh that inherits such a `PS1` and sets no prompt of its own shows the text `${_nn_mark-}`.
The hook appends the reference again when something has set `PS1` since, and takes it out while `promptvars` is off.
zsh prints the marker from a widget that the line editor calls once it waits for input.
The hook registers it at every prompt with `zle -F` on a descriptor of `/dev/null`, which is always readable.
It is none of the user's `zle-line-init` widgets, so their result and order do not matter to it, and they run and fail as they would without the terminal.
A precmd hook that runs after the terminal's and calls `vared` starts the line editor first: the widget is called for that question, prints nothing and is gone, so the prompt gets no marker.
Only a backend with `needs_prompt_marker` gets this code, so the local init line is unchanged.

When no marker comes, the prompt counts as drawn 5 s after the report (or after the entered line).
This happens when something sets `PS1` after the terminal's hook at every prompt, turns `promptvars` off, redefines the zsh marker widget, asks with `vared` in a later precmd hook, or after `unsetopt zle`.
`run_command()` waits only one second, so it reports a busy terminal during those 5 s.

`sh`, dash, ash and other shells have no start report and no marker, and are written to as soon as they report.

A hidden write is delayed by the round trip time plus about 0.1 s.
With a round trip of 0, 50, 200 and 400 ms, a panel change took 0.12, 0.22, 0.52 and 0.92 s instead of 0, 0.05, 0.2 and 0.4 s, and a command from the menu about the same.
With a round trip of more than about 0.85 s, `run_command()` reports a busy terminal.

#### Waiting writes

A waiting write is tried again after 10 ms, doubling to 200 ms (20 ms over SSH); nothing is given up.

- A `cd` waits for the shell's report of the prompt.
  When a command starts meanwhile, the next report starts it again.
  A report that arrives while a `cd` waits ends a command of the user, unless it reports the target.
- A restore that has to wait does so likewise; input typed meanwhile does not wait for it.
- `run_command()` waits for up to one second and then raises `TerminalBusyError`, saying that the shell is not at its prompt yet.

#### Writing the restore

User input is never held back, changed or dropped for a restore; it is written in the order typed.

At the prompt report that ends a `cd` or the line of `run_command()`, the restore keys are written at once, without the readiness check.
Input typed from then on follows them, so it follows the restored text, also while a slow prompt or a slow precmd hook keeps the shell from reading.
The terminal driver holds keys and input until the shell reads.

The restore waits for the readiness check instead when a line may have been typed ahead, which could have started a program:

- the user sent input that enters a line by the default bindings of bash and zsh, in emacs or vi mode, since the hidden line was written;
- or a start report says that a command runs.

These inputs count:

| Input | Default binding |
|---|---|
| Enter, Ctrl+J, Ctrl+M, an unbracketed paste with a line end | accept the line |
| Ctrl+O | bash `operate-and-get-next`, zsh `accept-line-and-down-history` |
| Ctrl+X Ctrl+E | bash `edit-and-execute-command` |
| Escape or Alt, then `a` or `A` | zsh `accept-and-hold` |
| Escape or Alt, then `h`, `H` or `?` | zsh `run-help`, `which-command` |
| Escape or Alt, then `z` | zsh `execute-last-named-cmd` |
| Escape or Alt, then `#` or `v` | bash `insert-comment`; bash vi `#`, `v` |
| `#` or `v` at any time after an Escape | bash vi `#`, `v` in command mode, also after other keys have moved in the line |

All other keys do not count: cursor keys, Home, End, Delete, Page keys, function keys, the other Ctrl letters, and a bracketed paste, also one with several lines.
In vi mode, Escape followed by one of the letters above counts too, so the restore then waits although no line was entered.
The same holds for a `v` or `#` that is typed as text after an Escape.
An Escape that starts a key sequence, as in a cursor key, does not count as an Escape here.
A key of your own that enters a line and is not in the table is not covered, see [the remaining windows](#where-hidden-text-can-still-reach-a-program).

Unread input alone does not decide this: in canonical mode a line that only a bound key enters does not count, and in raw mode a typed Tab does.

A waiting restore is tried again like a waiting `cd`, and at the next prompt report it is decided anew.
The shell keeps the line until a restore reaches it, so it comes back once.
What was typed at the new prompt before it is then on the line too: bash appends the restored text behind it, zsh inserts it at the cursor.
A line entered at that prompt before the restore is written runs without the earlier text.

An interrupt has no special handling.
When restore keys are still unread, the terminal driver discards them together with the rest of the typed input.
The shell then still has the saved line, and the next panel change or command puts it back.

#### Where hidden text can still reach a program

For bash and zsh, local or over SSH:

- A key of your own that is bound to enter a line and is not in the table above, a printable key or for example Ctrl+T: the restore is not held back, so a program that the line starts while the hidden `cd` runs reads the restore keys.
  A `cd` or a command does not reach it: the start report covers those.
  The set-aside text comes back with the next folder change or command.

For a bash or zsh over SSH:

- The server needs more than about 0.1 s to start a line that was typed ahead (a stalled or swapping server, a slow widget on `accept-line`).
  Closing this fully would need an answer from the line editor, which has to be asked for with input, and a running program would read that.
- A shell that cannot report a command start, which is bash older than 4.4 (it has no `PS0`) or a setup that clears `PS0` after the terminal's hook: a line typed ahead starts a program unnoticed, and the `cd` or command goes into it.
  Reproduced with bash 4.2, 4.3 and, with `PS0` cleared, 5.2.
  A local shell is protected by the inspection of its process.
- The prompt marker is missing and the prompt is drawn more than 5 s after its report.
- A zsh `zle-line-init` widget that asks a question through the line editor (`zle recursive-edit`, `read-from-minibuffer`) receives it: the editor waits for input, so the marker has come.
- A precmd hook that runs after the terminal's own, or a program in the prompt, waits for an answer for more than 5 s: no marker has come, so the text goes into it.
- A widget (bash `bind -x`, zsh `zle`) that runs a program from the line, such as a history search or an editor: no start is reported and the marker of this prompt has arrived, so a panel change types into it.

For a local bash or zsh:

- Between the line editor taking the last byte of a line submitted by a key and leaving raw mode: microseconds, and a panel change must fall exactly there.
- A builtin that reads a whole line through readline or the zsh line editor, started from the command line or from a hook without a start report: `read -e` in bash, `vared` and `select` in zsh.
- A widget (bash `bind -x`, zsh `zle`) or a `zle -F` handler that reads the terminal itself runs with the terminal as the editor set it and looks like the editor.
- With `stty -icrnl`, bash's `read -s -n` looks like the line editor.
- A shell behind `script` or the like: a start report that the program in between has not passed on yet.
- A shell that is not found (see above): only the reports protect it, so a line typed ahead and a widget's program are not noticed.
  The watchdog then never overrides a start report, so a precmd hook lost there is not repaired (see [Watchdog and hook repair](#watchdog-and-hook-repair)).
- A program that a precmd hook or the prompt starts after the report reads the restore keys that the shell has not read, see below.

#### A program behind the report

A precmd hook that runs after the terminal's own, or a program in the prompt, can ask for input while the restore keys are still unread.
The keys are then the first thing it reads:

- `sudo` (classic and `sudo-rs`) takes them as the start of the password, rejects the first attempt and asks again.
- `read -s` returns them in front of what is typed, so a password compared by the hook does not match.
- `su` and Python's `getpass` discard unread input first, so they get the password alone.

Nothing is shown or run.
The text that was set aside is not on the line at this prompt; the next panel change or command puts it back.
The Enter that answers the program also counts as a line entered in the shell, so the shell follows the panels again only after the next prompt report.

A line entered while the hidden `cd` itself still runs, for example in a slow `cd` function or `chpwd` hook, goes to the shell at once and runs without the text that was on the line before, which comes back afterwards.
The same applies to a line entered while the command of `run_command()` runs and does not read it.

For `sh`, dash and other shells without a start report, a builtin `read` in a typed-ahead line or loop receives hidden text.
Over SSH, `sh`, dash and ash receive hidden text in every program that was started by a line typed ahead or entered just before the new prompt arrived.

### The line sequences are driver-specific

`ShellDriver.set_aside_sequence()` and `put_back_sequence()` return the exact bytes each shell needs, so `Terminal` never hardcodes control characters itself.

The rule for a line-editing shell is: before every hidden line (a `cd`, the line of `run_command()`, the setup line sent again) the shell itself sets aside whatever its editor holds, empty or not, and one restore follows.
Nothing is guessed from the screen.
What is set aside accumulates in shell variables until the restore, so a second stash never overwrites saved text, and running the setup line again keeps it.

`ZshDriver` and `BashDriver` bind private, unassigned CSI sequences in their init code.
No other binding is changed.
Standard keys are not usable here: in vi insert mode Ctrl+E inserts itself (and in zsh so does Ctrl+Y), in vi command mode characters are editor commands, and the user can bind any of them to something else.
zsh binds them in every keymap except the protected `.safe` and the special `isearch` and `command` ones; bash in the emacs and vi insert keymaps, and `ESC[95~` and the dismiss key also in vi command mode.

| Sequence | zsh | bash |
|---|---|---|
| `set_aside_sequence()` | S, `ESC[93~` (vi-history-search-backward), `ESC[92~` (send-break), S, where S is `ESC[95~`, `ESC[96~` (stash widget) | I, D, I, `ESC[96~` (stash function) |
| `put_back_sequence()` | `ESC[94~` (restore widget) | I, D, I, `ESC[94~` (restore function) |

In the bash column, I is `ESC[95~` (leave vi command mode) and D is the dismiss key, `ESC[93` followed by Ctrl+G.

readline's completion question (`Display all 150 possibilities? (y or n)`) and its `--More--` list read single keys.
They would ignore the private keys and take the space in front of ` cd` as "yes", so that the rest, with its Enter, reached the line editor behind the typed line and ran it.
Both ignore the bytes of I and of `ESC[93`, and Ctrl+G ends them without touching the line.
At the line editor D is bound to nothing, so the user's own Ctrl+G binding is not involved.
The first I takes the escape byte that a pending Ctrl+V or lone Escape reads, and the second one is needed because a question asked in vi command mode leaves that mode on.
The put-back starts the same way, because keys typed while a `cd` ran can open a question before it arrives.
zsh needs no extra key: its question and its scrolling list take the private keys without running anything.

`ESC[95~` leaves vi command mode, so after a hidden write the shell is in vi insert mode also when the user was in vi command mode before.
The zsh widgets also leave visual mode, and every keymap that is not `main`, `emacs` or `viins`, for `main`.
A keymap selected with `zle -K` is therefore left for `main`.

A zsh vi search (`/`, `?`) or named command (`:`, Alt+x) that waits for keys would take the `cd` as its text and run the typed line.
It ignores the first S, `send-break` cancels it with the line intact, and the second S sets the line aside.
With nothing waiting, the first S sets the line aside, a search opens, and `send-break` closes it again on the empty line.
The user's last search pattern stays, so `n` still repeats it.
Widget wrappers and hooks see the search open and break off, and the keymap change, at every hidden write.
A pending search or named command of the user's is cancelled.

The stash clears the whole buffer, which holds several lines after a multi-line command was recalled from the history.
The restored text is the same, with the cursor at its end.

The zsh widget keeps the buffer in a shell variable and leaves the kill ring alone.
`kill-buffer` would append to a kill the user made just before, so the restore would add text.
It also empties zsh's buffer stack (`push-line`, `push-input`, `print -z`) into a shell array, and the restore pushes the entries back in their order.
Without this, the prompt after the `cd` would put the next entry on the line.
Empty entries are dropped.
The widgets set the buffer themselves, so no key that zsh-autosuggestions treats as accepting a suggestion is involved.
The zsh precmd hook binds the sequences again before every prompt, so they survive `bindkey -d` and follow a `main` keymap that was changed.
An unbound stash key would leave the typed line in place, to be run together with the `cd`.

bash runs two shell functions with `bind -x`, which see the line as `READLINE_LINE`.
The stash function appends the line to a shell variable and empties it; the restore function puts it back and moves the cursor to the end.
The kill ring is left alone.
bash runs a `DEBUG` trap for these functions like for any command, so a trap (as installed by bash-preexec or a title setter) sees `_nn_stash` and `_nn_restore` at every hidden write.
With `shopt -s extdebug`, a trap that returns non-zero skips them, and the typed line can then run with the `cd`.

Appending means that a second stash, also of an empty line, never overwrites saved text.
The saved text is lost only with the shell process (exit, restart, `exec`).

### Echo of the private keys

The shell reports a prompt before its line editor reads.
Until then, for example while a prompt with a slow command is drawn, the PTY is in its cooked mode and echoes whatever is written, so the private keys would stay on screen as `^[[95~...`.
`_write_keys()` therefore remembers what it wrote, in the `^X` form and in the raw form (`stty -echoctl`), and `_strip_key_echo()` removes that text once from the output.
The keys themselves stay queued and reach the editor.
An echo cut off at the end of a read is held back until the rest arrives, but only when the cut-off part is at least three characters long (`^[[`); a shorter part is shown at once.
Output that ends in such a prefix therefore shows it only when more output arrives.
The next hook report drops what is still expected.

### bash without line editing

bash without line editing (`set +o emacs` with no vi mode) reads all of these sequences as plain input, and nothing can set its line aside.
Its precmd hook therefore reports `noedit` before every prompt where this is so, also after editing was switched off at the prompt.
A bash older than version 5 always reports it, because such a bash may not run the functions behind the private keys.

While the last report was `noedit`, the terminal treats the shell like a plain shell:

- no stash, restore or other key sequence is written;
- a `cd` is written only onto a line that looks empty, otherwise the target waits for the next precmd;
- `run_command()` reports busy while the line holds typed input;
- `set_terminal_directory` returns at once.

A navigation that is under way when the report arrives ends there, and waiting callers get the reported directory.
A target it has not reached yet is kept and applied at the next precmd, as for a plain shell.
A line set aside before the report stays in the shell's variable and is put back by the first restore after editing is on again, in front of what the line then holds.
Like any plain shell, it does not detect input typed while a command was still running.

#### Known limits of hidden writes

A line editor command that waits for further keys takes the first bytes of a hidden write.
The first key of `set_aside_sequence()` absorbs this for a pending Ctrl+V or a lone Escape, and the stash key still arrives whole.
bash's completion question and `--More--` list are ended (see above), and a pending zsh vi search or named command is cancelled.

With bash 5.2 and zsh 5.9, none of the pending commands tried ran the typed line or one recalled from the history, but the line can differ:

- after a pending Ctrl+V, lone Escape or Ctrl+X, and in emacs mode after Alt+[ or Esc O, it ends with characters of the first key (such as `[95~`);
- the same happens when zsh asks whether to list all completions;
- in zsh vi command mode, after a pending `r`, `f`, `F`, `t`, `T`, `m`, backtick, `"` or `g`, the case of one character can change, and after a pending `'` the case of the whole line is swapped;
- in bash vi command mode, after a pending `m`, backtick, `@` or `R`, the case of one character can change;
- after Ctrl+R with a pattern, the line found in the history stays instead of the typed line;
- in a zsh completion menu, the selected completion is accepted into the line;
- in bash, an emacs mode search with Alt+P or Alt+N drops a line recalled from the history (it stays in the history).

The following can still run what was typed.

- bash without line editing (see [above](#bash-without-line-editing)): a panel change can run input that was typed while a command was still running.
  With `stty -echo` typed input is invisible to the terminal, and a panel change runs it.
- A zsh keymap first created after the prompt hook ran has no private bindings until the next prompt, and a panel change can run the typed line while it is selected.
- An editor opened from the line (bash vi `v`, Ctrl+X Ctrl+E) gets the hidden writes as its input, because no precmd or Enter tells the terminal that the prompt is gone.
- In bash, removing the private bindings (`bind -r`) makes the stash do nothing, and the typed line can run with the `cd`.
- The private bindings were not tried together with line editor plugins such as zsh-vi-mode or zsh-autosuggestions.
- A plain shell with a vi mode (bash running as `sh`, for example) gets a `cd` on a line that is empty in vi command mode as editor commands.
  The `cd` is garbled, and what runs then is unpredictable.
  dash has no vi mode editing: Escape becomes part of the line, which then counts as typed input.

These remain too, and run nothing:

- Lines that zsh puts back at the prompt by itself (`setopt hist_verify`, `push-line`, `print -z`) are kept by hidden writes but count as empty for Enter on a panel, because no key was sent since the prompt (see [Input Detection](#input-detection-has_input)).
- With zsh `hist_verify`, a `run_command()` line that contains a history expansion is put back expanded instead of run, and the call reports done.
- bash with `shopt -s histverify` puts the expanded line back without reporting a new prompt.
  The terminal still takes the entered command as running: it writes no `cd` while the line is there, and the line is not run.
  The panel's folder is followed after you enter the line, or cancel it with Ctrl+C.
  `shopt -s histreedit` behaves the same way after a failed history expansion.
- In zsh, a lone Esc typed while a directory change is still running can keep the set-aside line from being put back.
  It stays hidden and returns joined with later input at the next directory change.
- In zsh with `zstyle ':completion:*' menu select`, Ctrl+S (search) inside the completion menu stops the terminal following the panel: the folder is not changed and a command run from the application does not start.

`has_input()`'s snapshot cannot be safely recaptured immediately after a restore: the shell's echo of the restored text can arrive fused with the freshly drawn prompt in the very same stdout chunk, so there is no reliable way to isolate "prompt only" from "prompt plus restored text" by observing chunk boundaries.
This is why a restore of input sets `_input_since_precmd` rather than trying to snapshot.

### Reports older than user input

The feed is time-sliced, so a prompt report can wait in `recv_queue` behind unfed output for seconds.
The user may have typed, or started another program, in the meantime.
Such a report must not mark the line as empty, and if a line was entered it must not mark the shell as at a prompt.

Every user input (`on_key`, paste, `send()`) and the line of `run_command()` is recorded as a `_SentInput`.
Right before it is written, `_mark_input` puts an `["input", sent]` mark into `recv_queue` with `PtyBackend.post_after_output()`.
The mark lands behind all output the shell emitted before:

- `LocalPtyBackend` first reads what the PTY still holds, for at most 64 reads of up to 64 KiB each.
  Output still held after that is queued behind the mark, so it is taken to be newer than the input.
- While only the start of a report has arrived, the mark is held until the rest of it has been queued.

A report processed while a mark is still ahead is older than that input:

- The line counts as occupied: `has_input()` is True.
- If that input submits a line, `_at_prompt` stays False and nothing is written.
  A running navigation is left (`_leave_nav`), a `run_command()` is reported done, and a line set aside for either is restored at the next report.
  A target not reached yet is kept and applied at the next report.
- A report in front of the `run_command()` line does not end that command.
- The report's `PathChanged` carries the owner of the command it ends, not of one entered since.
- The navigation watchdog writes nothing while a submitted line is still ahead of its mark.

What the report says about the shell itself (its directory, the hook, `noedit`) always applies.
Mouse reports, resizes and hidden writes set no mark.

A report alone does not tell that the shell still waits: a line entered while a command ran is run after that command's report.
The [readiness check](#readiness-check) and the start report cover this for local shells that the backend can inspect.
Over SSH, the backend cannot inspect the shell; what covers these cases there is described under [Over SSH](#over-ssh).

### Precmd classification

A precmd that arrives while `_nav_busy` is true belongs to the transaction, unless the transaction's `cd` is still waiting and the report is for another directory.
Any other precmd is a user command cycle: a changed cwd posts `PathChanged` with the recorded `owner`, and a stored target is then applied.

The shell's very first precmd (before `_cwd` is ever known) is a bootstrap exception: it reports
wherever the shell happened to launch, not a real navigation, so it does not post `PathChanged`
unless it is itself the result of a user-submitted command (`owner` is not `None`).
Otherwise a slow-starting shell could report its launch directory after a navigation to a
different directory is already in flight, clobbering it.

### Watchdog and hook repair

If no precmd follows a `cd` within `_NAV_WATCHDOG_TIMEOUT`, the precmd hook was most likely removed by an rc file or plugin.
Nothing is written while the shell is not ready, as while the `cd` still runs; the interval then starts again, and after two such intervals the output is shown.
Here the check does not rely on reports (`report_overdue`), because the missing report may be the one that would end "a command runs".
On the first timeout in a session the driver's `init_code()` is re-sent (after another `set_aside_sequence()`) followed by the `cd`; the init line's own precmd reports the old directory, so the normal chaining rule re-sends the `cd` and the transaction completes.
On a second timeout the transaction gives up, restores what was set aside, ends draining, and resolves the future with the last known cwd.

While the shell does not look ready, the watchdog neither repairs nor gives up.
An Enter typed after the output was shown (two intervals) ends the wait: the future resolves with the last known cwd, the line stays set aside, and no later `cd` is awaited until a report arrives.

### Giving up on an unreachable target

A precmd can also arrive every time yet never report `_nav_target` as the cwd, because the `cd` itself keeps failing (the directory was deleted, is not accessible, and so on).
This does not trip the watchdog: a precmd *does* arrive, so `_cancel_watchdog()` disarms it before the mismatch is even checked.

`_handle_pre_cmd` tells the two cases apart by comparing `_nav_target` against `_nav_last_sent_target`, the target the most recent `_start_nav()` actually wrote:

- **Target changed** (a newer `request_cd()` replaced it while busy) — `_nav_same_target_attempts` resets to 1 and the chain proceeds as normal.
- **Same target repeated** — the counter increments; once it reaches `_NAV_MAX_SAME_TARGET_ATTEMPTS`, the transaction gives up exactly like a second watchdog timeout: `_finish_nav()` runs with the actually-reported cwd instead of resending the same `cd` again.

Without this bound, a target the shell can never reach would make `_handle_pre_cmd` resend the identical `cd` forever, one resend per precmd.

### Pane ownership

The host sets `Terminal.owner` to the active pane whenever it syncs the terminal.
When user input containing a newline is forwarded, the widget copies `owner` into `_command_owner`.
The next user-initiated `PathChanged` carries that owner, so the pane that submitted the command follows the shell even if the user switched panes before the command finished.

### Derived target on the host side

`MainScreen._sync_terminal_to_active_panel()` reads the active panel's path at call time and calls `request_cd` with it.
It is invoked on Tab, on panel focus, and on every `DirectoryBrowser.PathChanged`.
Because the target is derived rather than passed, a delayed handler can never move the terminal to a panel that is no longer active, and a path change in the inactive panel resolves to a no-op.

### Startup

`_start_backend()` enables draining and writes the init code.
The first precmd ends draining and marks the shell as at a prompt; a target stored before that is applied then, unless user input was sent before it (see [Input typed before the first hook report](#input-typed-before-the-first-hook-report)).
This holds for a hook report that arrives after the startup timeout as well (see [Startup Bootstrap](#startup-bootstrap)).
That first precmd does not post `PathChanged` (see [Precmd classification](#precmd-classification)).

### Awaitable Return Value

`set_terminal_directory` awaits the transaction future and returns the CWD reported by the shell.
If no transaction is required, it returns the last known CWD, or the requested path when none is known yet.

### History exclusion

Navigation `cd` commands are prefixed with a space.
The init code enables `HIST_IGNORE_SPACE` (zsh) or appends `ignorespace` to `HISTCONTROL` (bash).
Both settings are idempotent and have no effect on user-typed commands that do not start with a space.

---

## Running Commands (`run_command`)

`Terminal.run_command(line)` types *line* into the shell as if the user had typed it, then waits for it to finish.
It refuses with `TerminalBusyError` when the shell is not at a prompt, is running a command, is navigating, holds typed input on a shell without line editing, or does not read its line within one second (see [Readiness check](#readiness-check)).
The shell counts as not at a prompt from an entered line until its next prompt report, also when the Enter ran no line: it accepted an entry in zsh's completion menu, or ended a bash vi `/` search.
A folder change waits for that report too.
This is deliberate.
Nothing the shell prints tells such an Enter from a line that it has not started yet, and treating it as the former would let hidden text reach a program typed ahead.
A line-editing shell sets its line aside with the shared `_stash_input()` helper before the line is sent, also when it looks empty, and restores it with `_restore_input()` once the command's precmd fires; these are the same helpers the [Directory Navigation Flow](#directory-navigation-flow) uses to protect input around a `cd`.
The line is sent to the real shell, so it is echoed on screen and recorded in the shell's history exactly like a command the user typed.

Completion relies entirely on the shell's precmd hook and has no timeout, since a command may legitimately run for a long time.
If the command replaces the shell's hook (e.g. `exec zsh`), `run_command` never returns and the terminal stays busy until that shell process exits.
Cancelling the awaiting coroutine does not stop the shell command itself; the terminal remains busy until a precmd eventually arrives.

If the shell process itself goes away while a command is pending (backend closed, restarted), `_reset_shell_state()` resolves the pending `run_command()` future so the caller is not left waiting forever.

---

## Key and Mouse Event Flow

### Keyboard

1. Textual delivers a `Key` event to `on_key`.
2. Special keys (arrows, F-keys, etc.) are translated via `_CTRL_KEYS` to their VT escape sequences.
3. Printable characters use `event.character` directly.
4. `ctrl+f1` releases focus back to the application without sending to the shell.
5. `ctrl+shift+c` copies the current text selection to the clipboard instead of being sent to the shell.
6. The widget records user input via `_note_user_input`, which sets `_input_since_precmd` and, for Enter, clears `_at_prompt` and records the command owner.
7. The result is placed on `send_queue` as `["stdin", text]`.
8. `_run()` writes the encoded bytes to the PTY via `backend.write()`.

### Mouse (when `mouse_tracking` is enabled)

1. `on_click` / `on_mouse_scroll_up` / `on_mouse_scroll_down` place `["click", ...]` or `["scroll", ...]` on `send_queue`.
2. `_run()` encodes these as SGR mouse escape sequences via `_encode_mouse()` and writes them to the PTY.

Mouse tracking is active when the running application sends any of the DECSET enable sequences `?1000h`, `?1002h`, `?1003h`, or `?1006h`.
It is disabled by the corresponding `l` variants.

A middle-click always pastes the clipboard, regardless of `mouse_tracking`, the same as `ctrl+shift+v` in a regular terminal.
`on_click` checks for the middle button before the `mouse_tracking` gate and forwards `self.app.clipboard` through `_paste_text()`, the same helper `on_paste` uses.

---

## Text Selection and Copy

`Terminal` renders through a custom `TerminalDisplay` (a `ConsoleRenderable`), not `Text`/`Content`, so Textual's automatic selection support needed manual wiring at two separate levels:

1. **Starting/extending a selection on mouse drag.**
   Textual's `Screen._forward_event` decides whether a `MouseDown`/`MouseMove` extends a selection by calling `get_widget_and_offset_at()`, which requires the widget's rendered `Strip` segments to carry an `"offset"` style-meta entry (normally added automatically for `Content`/`Text`-based widgets by `rich_style_with_offset`).
   A widget whose `render()` returns a raw `ConsoleRenderable` never gets this metadata through the generic rendering path, so a click-drag would start `_selecting` but never actually populate `Screen.selections` — nothing appeared selected.
   `Terminal` fixes this by overriding `render_line(y)` directly (bypassing `render()`/the generic `Visual` pipeline for on-screen painting, mirroring Textual's own `Log` widget): it renders row `y` from `TerminalDisplay.render_row()`, converts it to a `Strip`, and calls `Strip.apply_offsets(0, y)` to tag every segment with the offset metadata the compositor needs.
2. **Extracting and highlighting the selected text.**
   `Terminal.get_selection()` builds the copyable text from the scrollback history and the current screen buffer, right-stripping each row's trailing padding spaces.
   `TerminalDisplay.render_row()` paints the `screen--selection` component style over the selected span of a row (alongside the existing cursor reverse-video highlight); `render_line()` reads the current selection from `self.text_selection` on every call, so highlighting stays in sync as the drag progresses.
   `Terminal.render()` (used only for direct calls, e.g. in tests) still returns the same `TerminalDisplay` but is no longer part of the on-screen paint path once `render_line` is overridden.

Selection is only available while `mouse_tracking` is off (see `allow_select`).
When a mouse-aware full-screen program is running in the shell (vim, htop, a nested `mc`, etc.), click-drag must reach that program instead of starting a text selection.

Double-clicking selects the word under the pointer instead of Textual's default double-click behaviour (select the whole widget).
`Terminal._on_click()` overrides the `event.chain == 2` case to call `_select_word_at()`, which finds the `\w+` match under the click's `x` position on the clicked row and sets that span as the selection.
Textual's message dispatch calls `_on_click` for every class in the MRO that defines it, not just the most-derived one, so without `event.prevent_default()` the base `Widget._on_click` would run right afterwards for the same event and overwrite the word selection with its own select-all behaviour.
`_on_click` calls `event.prevent_default()` whenever it handles a double- or triple-click itself, to suppress that base handler.

Copying happens two ways:

- **Automatically** — releasing the mouse button after a drag (`_on_mouse_up`) copies the selection to the clipboard via `_copy_selection()`.
- **Explicitly** — pressing `ctrl+shift+c` re-copies the current selection.
  `ctrl+c` is not used for this because it is always forwarded to the shell as SIGINT.

Selection, word selection and copy span scrollback and live rows.
The document rows run from the oldest scrollback row down to the live screen, and `get_selection()` joins `str(row)` for each history row and for the live lines.
Highlighting a scrollback row builds its `Text` on paint, as described in [Scrollback storage](#scrollback-storage).

---

## Color Mapping

pyte represents character colors as either:
- A named color: `"black"`, `"red"`, `"green"`, `"brown"`, `"blue"`, `"magenta"`, `"cyan"`, `"white"`, the bright forms `"brightblack"` to `"brightwhite"` (`"brightbrown"` for bright yellow), or `"default"`.
- A 6-digit hex string, uppercase or lowercase (e.g. `"ff6600"` for 256-color/truecolor).

`terminal/palette.py` (`PYTE_COLOR_KEYS`, `TerminalPalette.resolve`) maps these to Rich-compatible color strings:

| pyte value | Rendered as |
|------------|-------------|
| `black`, `red`, `green`, `blue`, `magenta`, `cyan`, `white` | `term-<name>` of the active theme |
| `brown` | `term-yellow` (pyte calls SGR 33 and 43 "brown") |
| `brightblack` to `brightwhite` | `term-bright-<name>` (`brightbrown` gives `term-bright-yellow`) |
| `default` | `term-foreground` for text, `term-background` for backgrounds |
| 6-digit hex | `#rrggbb`, unchanged in every theme |
| anything else | passed through as-is (may raise `ColorParseError` in `char_rich_style`, which logs a warning and falls back to `Style()`) |

Bold does not turn a dark color into its bright variant: pyte only sets the bold flag, and Rich keeps the color unchanged when bold is set.
256-color indices 0-15 arrive as hex and render as sent (pyte's fixed xterm values), not through the theme.
This is a known limit.

---

## Theme palette

The terminal takes its colors from the active theme, not from fixed values.
`TerminalPalette` in `terminal/palette.py` is a frozen snapshot of one theme, with no widget state: the default foreground and background, and the 16 named colors.
The module imports `nova_widgets.theme`, which imports Textual, so it needs Textual installed but no running app.
`Terminal` builds it with `TerminalPalette.from_variables(self.app.get_css_variables())` on mount and on every theme change.
A key missing from the variables falls back to the nova-dark value, so a palette can be built without an app.

The widget watches the app theme with `self.watch(self.app, "theme", ...)` in `on_mount` and removes that watcher in `on_unmount` through `stop_watching_app_theme` (`nova_widgets/theme_watch.py`).
Without the removal, a closed terminal would stay referenced by the App until the next theme change.

Scrollback stores each row as runs of pyte style keys (color names, not resolved colors), not as styled `Text` (see [Scrollback storage](#scrollback-storage)).
Rows are converted to `Text` when they are painted, so a theme switch recolors the scrollback on the next paint without feeding any output again.
Two caches hold resolved colors and are invalidated on a theme change: the `_styles` cache (`_style_for_key` resolves color names through the palette) is cleared, and the cached live rows are all converted again (`_live_screen` is reset before the rebuild).
The interned `_style_keys` table holds names only and stays.
`Terminal` CSS sets `background: $term-background` and `color: $term-foreground`, which paints the area outside the text rows.

---

## Message Protocol (Internal Queues)

Both queues carry `list[object]` messages with a string command as the first element.

### send_queue (widget → PTY writer)

| Message | Format | Purpose |
|---------|--------|---------|
| `stdin` | `["stdin", str]` | Text to write to the PTY |
| `set_size` | `["set_size", rows, cols]` | Resize the PTY window (held back for bash until its first hook report) |
| `click` | `["click", x, y, button]` | Mouse click event |
| `scroll` | `["scroll", "up"/"down", x, y]` | Mouse scroll event |

### recv_queue (PTY readers → display updater)

| Message | Format | Source | Purpose |
|---------|--------|--------|---------|
| `setup` | `["setup", {}]` | `_run()` | Initial setup signal after readers are attached |
| `stdout` | `["stdout", str]` | `_process_chunk` | Shell output (OSC sequences already stripped) |
| `pre_cmd` | `["pre_cmd", path, from_nn]` | `_process_chunk` | CWD from OSC 7; `from_nn` is True for NN hooks |
| `busy` | `["busy"]` | `_process_chunk` | The shell starts a command |
| `input` | `["input", sent]` | `post_after_output` | Mark of user input written to the shell |
| `disconnect` | `["disconnect", int]` | reader callback | Shell process exited or read error |

The `recv()` loop drains up to `_RECV_DRAIN_LIMIT` (100) messages per wakeup to batch processing.
The drain is also bounded in time: once `_FEED_BUDGET_S` (0.0015 s) of feeding is spent, it yields to the event loop and starts a new budget.
When `_draining` is True, `stdout` messages are silently discarded.

---

## TerminalPool

`TerminalPool` manages one `Terminal` widget per filesystem connection.
All terminals are mounted in the Textual DOM simultaneously.
Only the active terminal is visible (`display=True`); others are hidden but continue running.

The pool supports:
- A local terminal (always present).
- Remote terminals created on demand via registered factories (e.g. SSH).
- `switch_to(fs)` — show the terminal for a given filesystem, hiding the current one.

---

## Extending for New Backends

To add a new backend (e.g. a container-based PTY):

1. Subclass `PtyBackend`.
2. Implement all abstract methods: `open()`, `write()`, `resize()`, `resume()`, `attach_readers()`, `detach_readers()`, `teardown()`.
3. Pass the backend instance to `Terminal(command, backend=my_backend)`.

CWD tracking works automatically via in-band OSC 7 sequences parsed by `_process_chunk()`.
The `resume()` method can be a no-op for backends that don't support SIGCONT.
Override `hidden_write_ready()` when the backend can see more about the shell than its reports.

---

## Extending for New Shells

To add a new shell driver:

1. Subclass `ShellDriver`.
2. Implement `init_code()` — install a precmd hook that emits OSC 7 with the `panel=pid=<shell pid>;file:///path` format, and report `panel=busy;` when a command starts, if the shell can.
3. Implement `quote(arg)` — return a safely quoted string for that shell's syntax.
4. Pass `line_editing=True` to the base constructor if the shell has an emacs-style line editor.
5. Override `min_rows` with 0 only if the shell is known to handle a one-row terminal.
6. Update `detect_driver()` in `shell_driver.py` to recognise the shell name.

All drivers share the same draining mechanism.
No special synchronisation is needed.
