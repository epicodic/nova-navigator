# Text Editor Package (`nova_editor`)

This document describes the current architecture and behaviour of the `nova_editor` package, a standalone Textual-based text editor with a vendored TextArea widget.

---

## Overview

**Purpose:** Provide a Textual-based text editor widget and standalone application that handles large files and very long lines with minimal overhead.

The package is separate from `nova_navigator` and can be used independently.

**What it is:**
The widget is a vendored copy of Textual 8.2.8's `TextArea` (renamed `NovaTextArea`) with a lazy, editable document, long-row handling and windowed rendering.
The core layer scans large files in background threads and holds the edited document as a piece table over the original bytes.
The lazy document layer (`LazyDocument`, `LazyWrappedDocument`) uses the core to decode rows on demand.
Its capability methods never wait for a scan and return `None` or empty results beyond the scanned frontier.
Every document uses this one path: `text=`, `load_text` and files of every size all become a `LazyDocument` (see "Converged Document Model").
The widget is editable; undo, redo, cut, copy and paste work on piece references.
Saving picks one of two strategies at save time: a plain Save of an unchanged file whose length is unchanged and whose original bytes all stay at their offsets patches only the changed ranges into the file in place; every other save streams the document to a temporary file on a worker thread and replaces the target atomically (see "In-Place Save" and "Streaming Save").
After a save the document stands on the saved file, and undo still works (see "Rebase After a Save").
A change of the file on disk is detected and never overwritten silently (see "External Changes").
A literal search runs over the whole document on a worker thread (see "Search").
The document can also be shown as bytes in the hex view (F4), and a binary file opens in it (see "Hex View").
The standalone app `nova_edit` wraps the widget with a menu bar, a status line, a HintBar, popups, dialogs and a quit confirmation (see "nova_edit").

**Where to look:**

| Topic | Section |
|---|---|
| Structure and imports | "Layering" |
| Classes, properties, messages | "Public API" |
| The standalone app | "nova_edit" |
| The hex view (bytes, editing, budget) | "Hex View" |
| Numbers | "Performance (measured)" |
| What does not work, and what was not measured | "Known Limits" |
| Vendored code | "Vendoring Policy" and "Updating from Upstream" |

---

## Layering

The package is organized in four layers, with one-way dependencies: core, document, widget, app.

### Core Layer (`nova_editor/core/`)

Textual-free byte indexing, scanning and piece-table infrastructure.
The original file is immutable; edits live in the piece table above it.
No module in this package may import Textual; a boundary test enforces it.
A plain `import nova_editor.core` loads no Textual module, because the top-level exports are lazy (see "Public API").

**Modules and roles:**

`memory_source` — `BytesSource`, a `ByteSource` over bytes held in memory (small files and `text=`).

`pieces`, `piece_tree`, `add_store`, `original_source`, `piece_table`, `row_source` — the piece table and its parts (see "Piece Table").

`byte_source` — Random-access byte protocol, change detection, and `PreadSource` implementation.
`ByteSource` protocol defines `length()`, `read(offset, size, cache)`, and `close()`.
`SourceChanged` exception signals file mutation (size/mtime changed, short read, or OS error) and carries a `ChangeKind`.
`FileIdentity(dev, ino, size, mtime_ns)` is taken from `os.stat` or `os.fstat`.
`PreadSource.from_fd` adopts an open descriptor, `identity()` returns the recorded identity, `check()` runs the descriptor check without a read, and `unverified_reader()` returns a reader that skips the size and mtime check.

`row_scanner` — `RowScanner`, the row-boundary scan shared by `LineIndex` and the save thread (see "Row Scanner and the Stream Index").

`save`, `save_layout`, `rebase` — `SaveJob` and its types, `SaveLayout`, and `Rebaser` (see "Streaming Save" and "Rebase After a Save").
`save` re-exports `ChangeKind` and `FileIdentity` and imports only core modules.

`text_width` — Display-width calculations for tabs, wide characters and combining marks.
Cell widths come from `rich.cells`; the module does not import Textual.
Functions `advance_disp`, `locate_cover`, `safe_cut`, `resync`, `utf8_len` support the long-line index.
A long text with some non-ASCII characters is split into ASCII and non-ASCII runs, so the per-character width lookup runs only over the non-ASCII part.

`control_names` — The table of the ASCII control character names (`CONTROL_NAMES`) with `control_name` and `bracketed_control_name`.
The table is read-only and has 33 entries: the standard abbreviations of 0x00-0x1F (`NUL` to `US`) and of 0x7F (`DEL`).
The module does not import Textual, so other packages can reuse it.

`line_index` — Sparse background line index over the file.
`LineIndex` scans rows in a daemon thread, appending stride entries (every 64th row by default).
`RowRange` describes a row as a byte range: `(start, content_end, end)` where the terminator is bytes from `content_end` to `end`.
`LineSnapshot` gives `(count, complete, error, scanned_bytes)`: count is a lower bound until complete, and `scanned_bytes` is how far the scan has covered the file.
`LineIndex.row_at_offset(offset)` returns the row that holds a byte offset, or `None` when it is not indexed yet or the walk would exceed the read budget.
`LineIndex.scan_now()` runs the whole scan on the calling thread; the document layer uses it for sources up to 1 MiB.
`LineIndex.from_scan` builds a complete index from a `RowScanner` that saw every byte (see "Row Scanner and the Stream Index").

`long_line_index` — Lazy checkpoint index for one very long row.
`LongLineIndex` records character column, display column and byte offset checkpoints at most 65,536 characters apart by default.
`Frontier` shows how far the background scan has reached: chars, disp (display columns), byte_rel (bytes relative to row start), and complete flag.
Queries beyond the scanned frontier return `None` (non-blocking); blocking is opt-in via `wait_until_known`.
`LongLineIndex.spliced(old, new_source, edit)` builds the index of an edited row without rescanning it (see "Long Rows After Edits").
`LongLineIndex.rebased(old, new_source)` moves an index onto a source with identical bytes (see "Rebase After a Save").

`foreground` — The `Foreground` gate that lets the scans give way to the UI thread (see "Thread Model").
Both indexes accept it through a `foreground=` argument.

`casefold` — Simple one-to-one case folding and the table of case variants (see "Search").

`search` — The needle compiler, `Matcher`, `SearchJob` and their types (see "Search").

**I/O strategy:**

`PreadSource` uses `os.pread` behind a small LRU block cache: 64 KiB blocks, 128 blocks (8 MiB total).
One shared cache per source instance; scan reads bypass it via `cache=False`.
A memory map was rejected: it is faster for warm window reads, but it dies with SIGBUS when the file is truncated and `pread` does not.

**Change detection:**

`fstat` check on size and mtime_ns before each read, including scan reads.
Short-read rule: a pread result shorter than requested raises `SourceChanged` because the file shrank.
Short data is never cached; a failed source stays failed.
OSError during read becomes `SourceChanged`.
`SourceChanged.kind` is `TRUNCATED` for a short read or a smaller size, `UNREADABLE` for an `OSError` and `MODIFIED` otherwise.
`check_path(path, held)` in `core/save.py` compares the resolved path with a held `FileIdentity` (see "External Changes").

**Line semantics:**

Rows end at LF (`\n`), CRLF (`\r\n`), or lone CR (`\r`).
Terminator bytes belong to the row (included in the `RowRange`).
A file ending in a terminator has a final empty row; an empty file is one empty row.
U+2028 (line separator), U+2029 (paragraph separator), VT (U+000B), FF (U+000C), FS (U+001C), GS (U+001D), RS (U+001E), and NEL (U+0085) are ordinary content (differs from stock Document using `str.splitlines`).
BOM is content; line endings are never normalised.

**Sparse line index:**

Every 64th row start is stored in an array (default stride), so the index costs a small fraction of a full row array.
A background thread appends and publishes `(count, complete)` snapshots under one lock.
Count is a lower bound until complete; UI-path calls never wait.
Callbacks run on the scan thread, outside locks.
Each row also checks the long-row rule.
Files with CR bytes scan more slowly per byte than files with LF only, because they take the regular-expression path instead of the byte-search fast path.

**UI-path byte budget:**

Every `row_range` and `lines` call reads at most 4 MiB (hard rule).
Returns `None` or a shorter list when the budget is exceeded.
Rows longer than 16 KiB are recorded during scan in a side table (cap 524,288 entries) so walks jump over them.
`lines` returns at most 128 rows per call.
The walk reads windows of min(64 KiB, `long_line_threshold` + 2) bytes, which is 16,386 bytes with the defaults.
A recorded long row costs no walk read, but its terminator is found with a two-byte read of the row tail.

**Long-line index:**

Checkpoints (character column, display column, byte offset) are stored relative to the row start.
Their spacing is at most the `checkpoint_chars` argument, 65,536 characters by default; a lazy document passes 8192 (see "Document Layer").
Each scan block of 1 MiB adds a shorter tail piece when its length is not a multiple of the spacing.
The width helper uses the non-caching `rich.cells.cell_len`, because a caching width function would retain every checkpoint piece.
UTF-8 resync on block boundaries; surrogateescape for invalid bytes; tabs, wide chars and combining marks via `rich.cells`.
Non-blocking `try_*` queries return `None` beyond the scanned frontier (no waiting).
Blocking is opt-in via `wait_until_known` with timeout/cancel support.
Estimates (character count, display width) are available at any time and become exact when the scan completes.
`try_get_slice` returns at most one checkpoint interval of text per call and never text beyond the scanned frontier.

**Concurrency:**

Append-only publication under one lock per index (LineIndex uses a threading.Lock; LongLineIndex uses threading.Condition).
Callbacks registered via `subscribe()` run on the scan thread outside all locks.
No lock is held across I/O.
`subscribe()` on a scan that already completed or failed runs the callback once at subscription; a callback that raises is contained and logged at debug level.
`PreadSource.close()` waits for reads and descriptor stats in flight, and reads and checks that start after `close()` began raise `ValueError`.
Callers should `cancel()` and `join()` a scan before closing its source.

**Errors on the UI path:**

The UI-path methods (`LineIndex.row_range` and `lines`, and every decoding query of `LongLineIndex`) read the source themselves and can raise `SourceChanged`.
Their callers must handle it; it is not reported only through the scan error.
`None` or a short list from `row_range` and `lines` means either that the scan has not reached the row or that the read budget was exceeded; `snapshot()` and `long_overflow` tell them apart.

**Edit-awareness:**

The indexes describe the immutable original file bytes and are never rewritten.
The piece table answers row queries over the edited document from them (see "Piece Table").
A long-line index is kept across an edit by splicing its checkpoints (see "Long Rows After Edits").

### Document Layer (`nova_editor/document/`)

The layer holds the editable lazy documents built over the core piece table.
It also holds the documents and the edit history vendored from Textual 8.2.8.
The stock `Document` stays only as the base of `SyntaxAwareDocument`, the mirror that feeds syntax highlighting; the widget never uses it as its own document.
The package exports `EditsLocked`, `LazyDocument` and `RowUnavailable`.

**Lazy classes:**
- `LazyDocument` — editable document over a `PieceTable`; decodes rows on demand with capability methods that never wait.
  Its edit methods are `replace_range` (text), `splice` (piece references between locations; content with unknown pieces takes the `splice_bytes` path, because its row breaks are not known) and `splice_bytes` (piece references between byte offsets, used by undo and redo).
  `selection_content` returns the bytes of a selection as piece references without reading them.
  `content_of_bytes(data)` stores bytes in the add store and returns them as `Content`; `content_between(start, end)` returns the bytes of a byte range as piece references at any scan state, reading only the break-free tail, and returns exactly that range: half a CR LF pair is the lone CR or LF byte (both are used by the hex view).
  `search_plan(offset, limit)` returns a `SearchPlan` (revision, length and parts) in one lock hold, and `revision` counts the committed edits (see "Search").
  `newline` is the terminator of the first row (the one that new line breaks use).
- `LazyWrappedDocument` — wrapping layer over `LazyDocument`; manages grid wrap sections and a sparse vertical size estimate.
- `LazyConfig` — tunable thresholds and cache sizes with defaults; `sync_scan_limit` (1 MiB) is the largest source scanned on the constructing thread.

**Edit classes (vendored, changed):**
- `Edit` — one edit; after `do` it holds `start_byte`, `removed` and `inserted` (piece references) and `end_location`.
- `EditHistory` — undo and redo stacks of batches of edits (see "Undo and Redo").
- `LazyDocument.history` is the one `EditHistory` of the document; every view records into and undoes through it.
- `ByteEdit` (`document/_byte_edit.py`, native; the module itself imports no Textual) is the view-neutral entry; the vendored `Edit` subclasses it and adds locations and selections.
- `HexEdit` (`document/_hex_edit.py`, native, no Textual) is the entry of the hex view (`origin="hex"`); see "Hex View" > "Grouping and History".
- `LazyDocument.add_change_listener(callback)` announces every committed splice as a `DocumentChange(kind, start_byte, removed_length, inserted_length, revision)` on the committing thread, after the lock is released; `kind` is `edit`, `undo`, `redo` (set by `EditHistory.undo/redo` through `LazyDocument.change_kind`) or `save` (after `apply_rebase`).
- The text view's change listener ignores `save` and only sets its `_stale` flag.
  `refresh_if_changed` reads the flag when the text view is shown again after the hex view changed the document.

**Wrap helpers (vendored):**
`document/_wrap.py` holds `compute_wrap_offsets` and `cell_width_to_column_index`, copied from Textual (see "Vendoring Policy").

**Row classes (by content byte length):**
- Short: 0 to `word_wrap_limit` (default 64 KiB); stock word wrap, decoded whole.
- Medium: above `word_wrap_limit` up to `long_row_threshold` (default 1 MiB); grid wrap when soft wrap is on.
  A medium row is decoded whole and cached (an LRU of `text_cache_rows` rows), but it is drawn through a window like a long row.
- Long: above `long_row_threshold`; never decoded whole; windowed rendering and a byte-anchored cursor.

**Capability methods (on `DocumentBase`; lazy documents override):**
- `is_long(row)` — return whether the row must never be decoded as a whole.
- `line_length(row)` — return the character count, or `None` if not yet known.
- `row_byte_length(row)` — return the UTF-8 byte length of the row content.
- `column_slice(row, start, stop)` — return characters [start, stop), at most 8192 characters on a long row.
- `has_char_at(row, column)` — return whether the row has a character at column.
- `display_column(row, column, tab_width)` — return the display column of a character column, or `None` when unknown.
- `column_at_display(row, x, tab_width)` — return the character column covering display column x, or `None` when unknown.
- `byte_offset(row, column)` — return the byte offset from document start, or `None` when unknown.

**Checkpoint spacing:**
A lazy document creates its long-row indexes with `index_step(config)`, which is `min(checkpoint_chars, 8192)`.
With the defaults this is always 8192 characters, so every query decodes at most one window.

**Cursor state machine (`_cursor_anchor.CursorMachine`):**
The cursor on a long row is a byte position plus a column that is exact or estimated.
The machine accepts an `Op` (`LEFT`, `RIGHT`, `WORD_LEFT`, `WORD_RIGHT`, `HOME`, `END`, `UP`, `DOWN`, `PAGE_UP`, `PAGE_DOWN`, `SELECT_EXACT`, `GOTO_COLUMN`, `WRAP_TOGGLE`) and returns a `Verdict`: `DONE`, `PENDING` or `IGNORED`.
See "Cursor State Machine (Long Rows)" for the states and transitions.

### Widget Layer (`nova_editor/widget/`)

Textual widget and lazy rendering support.
The package exports `NovaTextArea`, `HexView`, `DEFAULT_HIGHLIGHT_LIMIT`, `ExternalCheck`, `TextAreaLanguage`, `ThemeDoesNotExist` and `LanguageDoesNotExist`.

**Core module:**
- `NovaTextArea` — the main editor widget (vendored from Textual 8.2.8, renamed from `TextArea`).
  It always uses a `LazyDocument`: rows are decoded on demand, medium and long rows are drawn through windows, and the cursor on a long row goes through the state machine.
  Bytes that are not valid UTF-8 are drawn as U+FFFD with the width of one cell; the document keeps the escaped character, so selection and delete act on the byte.

**Helper modules:**
- `_text_area_theme.py` — theme support for syntax highlighting (vendored).
- `_tree_sitter.py` — the optional tree-sitter loader (vendored).
- `_lazy_window.py` — windowed rendering for medium and long rows; decodes at most 8192 characters per window.
- `_long_row_cursor.py` — cursor machine integration and provisional window layout for long rows.
- `_search_run.py` — `SearchRun`, the state of one running search, and `run_search_thread`, the body of the `nova-search` thread.
- `hex_view.py` — `HexView`, `HexCursor` and `ByteSelection`: the byte view shown instead of the text widget (see "Hex View").
- `hex_layout.py` — `HexLayout`, `choose_layout`, `total_rows`, `format_row`, `char_text`: the pure layout of one hex row and the character rendering, without Textual.
- `hex_input.py` — `plan_digit`, `DigitPlan`, `format_hex_pairs`, `parse_hex_text`, `HexTextError`: the pure input rules of the hex view (nibble state machine and clipboard text), without Textual.

The widget's members and messages are listed in "Public API".

### Application Layer (`nova_editor/app.py`, `screen.py`, `status_line.py`, `goto_popup.py`, `find_popup.py`, `decisions.py`)

`app.py` holds the standalone Textual app `NovaEditApp` and the entry point `main()`.
`screen.py` holds `EditorScreen`: the actions, the menus, the keymap, the popups and the flows that ask through dialogs.
`status_line.py` holds `StatusLine`, `StatusState` and the pure function `format_status`.
`goto_popup.py` and `find_popup.py` hold the two inline popups.
`decisions.py` builds the `MessageBox` of every question of the screen.
`languages.py` holds `language_for_path`, which maps a file path to the highlight language.
`timed_text_area.py` holds `TimedNovaTextArea`.
All of them import the widget layer, `nova_widgets` and Textual, and nothing from `nova_navigator` or the VFS.
`EditorScreen.action_hex_mode` (F4) switches between the text widget and the hex view through `DocumentView.show_hex`.
The app is described in "nova_edit".

---

## Public API

### Package exports

`nova_editor/__init__.py` exports three names, loaded lazily on first access:
- `NovaTextArea` — the editor widget.
- `LazyConfig` — thresholds of the lazily opened document.
- `DEFAULT_HIGHLIGHT_LIMIT` — default highlight limit of `open()`.

The module defines `__getattr__` (PEP 562), `__dir__` and `__all__`, and carries the imports under `TYPE_CHECKING` so type checkers still resolve the names.
The first access imports the real module and caches the value in the module globals.
An unknown name raises `AttributeError`.
`dir(nova_editor)` lists the three names.
The tests are in `tests/nova_editor/test_lazy_exports.py` and `tests/nova_editor/core/test_core_boundary.py`.

`nova_editor.core` also exports the search types `SearchSpec`, `SearchJob`, `SearchSettings`, `SearchPlan`, `SearchPlanner`, `SearchResult`, `SearchProgress`, `SearchError`, `SearchCancelled` and `SearchStale`.

### Usage example

```python
from nova_editor import NovaTextArea
from textual.app import App, ComposeResult

class MyEditorApp(App):
    def compose(self) -> ComposeResult:
        yield NovaTextArea(text="Hello, world!")
```

### Constructing and opening

- `open(source, language, soft_wrap, config, highlight_limit, **kwargs)` — open a file; returns the widget ready to mount.
  A file of up to `SMALL_FILE_LIMIT` (1 MiB) is read into memory and scanned on the calling thread, so its counts are exact at once and no file stays open.
  A larger file is read on demand and scanned in the background.
- `NovaTextArea(text=...)`, `load_text(text)` and the `text` setter build a `LazyDocument` over the UTF-8 bytes of the text, scanned on the calling thread whatever the size.
- `close()` — cancel the scans and close the source (also called on unmount); a running save is cancelled and its terminal message is posted at once.

### Document and text

- `document` — the `LazyDocument`.
- `text` (property) — the decoded document up to `TEXT_LIMIT` (8 MiB); `""` above it (see "Known Limits").
- `read_only` — as in stock; a lazy document is no longer read-only.
- `file_path` — the file the document is bound to; set by `open(path)` and by every successful save.
- `find_matching_bracket` — returns `None` for a document above `BRACKET_SEARCH_LIMIT` (1 MiB), because a search would decode arbitrarily many rows.

### Indexing and line count

- `line_count` (read-only) — a lower bound on the row count; exact when indexing is complete.
- `line_count_exact` and `indexing_complete` (read-only) — true when the line count is final.
- `indexing_progress` (read-only) — the fraction of the document that the line scan has covered, from 0.0 to 1.0; exactly 1.0 when the scan is complete or the document is empty.
- `line_ending` (read-only) — `"LF"`, `"CRLF"` or `"CR"`: the terminator of the first row, which new line breaks use; `"LF"` for an empty document.

### Cursor and navigation

- `cursor_state` (read-only) — the `CursorState` of the cursor; always `RESOLVED` off long rows.
- `peek_cursor_state()` — the cursor state and the byte offset of its anchor within the row, without creating or advancing anything (the status line uses it).
- `cursor_byte_offset` (read-only) — the absolute byte offset of the cursor; `None` while it is unknown (the line scan has not resolved the cursor row yet).
- `column_exact` (read-only) — true when the cursor column is exact (`RESOLVED`).
- `cursor_location` — the row and column of the cursor; an estimate while `PROVISIONAL`.
- `pending_progress` — fraction in [0, 1) of a deferred jump; `None` when nothing is pending.
- `goto_line(line)` — go to a 1-based line; returns `None`, and a line the scan has not reached stays pending.
- `goto_document_start(select=False)`, `goto_document_end(select=False)` — the actions of Ctrl+Home and Ctrl+End; the end stays pending until the scan is complete.
  With `select=True` (Shift+Ctrl+Home and Shift+Ctrl+End) the selection runs from the selection start at the time of the key to the target.
  The selection stays unchanged while the jump is pending and is set once when the target is reached; Escape cancels the jump and keeps the old selection.
- Shift+PageUp and Shift+PageDown extend the selection by one page.
  Shift+Ctrl+Home and Shift+Ctrl+End reach the app only from a terminal that reports modified keys (kitty keyboard protocol or xterm `modifyOtherKeys`); other terminals send the same bytes as Ctrl+Home and Ctrl+End.
- `goto_byte(offset)` — go to an absolute byte offset; returns `None`, and an offset beyond the scanned frontier stays pending.
- `cancel_pending()` — cancel a pending jump or deferred cursor operation; the action is bound to Escape while one is pending or a search runs.
- `toggle_wrap()` — flip `soft_wrap`; `nova_edit` binds it to F10.
- `select_all` is bound to `ctrl+shift+a` and `f8`; the stock binding was `f7` only, and Ctrl+F belongs to the search of `nova_edit`.
  While the scan runs, `select_all` selects up to the last reachable row (`navigator.last_row()`); once the scan is complete it selects the whole document.

### Saving, reloading, external changes

- `modified` (read-only) — whether the text differs from the last saved state (see "Modified State").
- `saving` (read-only) — whether a save runs.
- `save(path=None, *, overwrite=False) -> bool` — start a save (see "Streaming Save" and "Save As and Confirmations").
- `cancel_save()` — ask a running save to stop; nothing happens when none runs.
- `reload() -> bool` — discard the edits and show the file as it is now (see "Reload").
- `check_external_change() -> ChangeKind` — synchronous check of the file on disk (see "External Changes").
- `begin_external_check()`, `ExternalCheck` and `apply_external_check()` — the three steps of the check that a poll runs off the UI thread.
- `refresh_after_rebase()` — re-point the cursor holders after a rebase; the widget calls it itself.
- `clipboard_cap` (class attribute) — largest selection in bytes that is also copied to the system clipboard (see "Clipboard").

### Search

- `search(needle, *, backward=False, case_sensitive=True, wrap=True, origin=None, place=None) -> bool` — start a literal search, or an exact byte search when `needle` is `bytes` (see "Search").
- `origin` is the byte offset the search starts from; `None` starts at the selection.
- `place(start, end, backward)` applies a match on the UI thread instead of selecting it in the widget, which the hex view uses.
- `cancel_search()` — ask a running search to stop; nothing happens when none runs.
- `searching` (read-only) — whether a search runs.
- `search_settings` (class attribute) — `SearchSettings` (chunk, progress interval, tier switch); tests lower it.
- `LazyDocument.search_plan` and `LazyDocument.revision` support the search.

### Messages (posted by the widget)

- `IndexProgress(count, complete)` — posted at most 10 times per second while the line scan grows, and once at completion.
- `IndexingComplete` — posted once when the line scan finishes.
- `SourceChanged(reason, kind)` — posted once if the file behind a lazy document changed or could not be read; `kind` is a `ChangeKind` (see "External Changes").
- `JumpProgress(fraction)` — posted when a deferred jump starts or advances, at most 10 times per second.
- `JumpCompleted(row, column)` — posted when a goto has moved the cursor; `column` is an estimate while `PROVISIONAL`.
- `JumpRejected(reason)` — posted when a goto target is out of range.
- `EditRefused(reason)` — posted when an edit, undo, redo or copy is refused because a position is not resolved yet (see "Known Limits") or because edits are locked (see "Edit Lock").
- `SaveProgress(phase, done, total)` — posted at most 10 times per second while a save runs.
- `Saved(path, length)`, `SaveFailed(error, stage, path)` and `SaveCancelled` — the terminal messages of a save; exactly one is posted per save.
- `SaveNeedsConfirmation(kind, path)` — posted instead of starting a save that needs consent.
- `Reloaded` and `ReloadFailed(error, path)` — the outcome of `reload`.
- `SearchProgress(done, total, phase)` — posted at most 10 times per second while a search runs.
- `SearchFound(start, end, row, column, wrapped)`, `SearchNotFound(needle)`, `SearchCancelled(reason)` and `SearchFailed(error)` — the terminal messages of a search; exactly one is posted per search.
- `row` and `column` of `SearchFound` are 0 when a `place` callback applied the match.

### Thresholds (defaults, tunable via `LazyConfig`)

- `word_wrap_limit = 65536` — rows above this use grid wrap instead of word wrap.
- `long_row_threshold = 1048576` — rows above this are never decoded as a whole.
- `highlight_limit = 1048576` (argument of `open()`) — files larger than this are not syntax highlighted.
- `sync_scan_limit = 1048576` — sources up to this size are scanned on the constructing thread.
- `max_long_indexes = 8` — cached long-row indexes.

### The app class

`NovaEditApp(path=None, *, file_path=None, keybindings=None, file_provider=None, soft_wrap=False, config=None, editor_class=TimedNovaTextArea, start_hex=False, settings=None)`:
- `path` is the only positional parameter; `None` opens an empty buffer.
- `file_path` is an alias for `path` (for backward compatibility).
- `keybindings` user keybinding overrides; `None` for defaults.
- `file_provider` FileProvider for the file dialogs; defaults to the local file system provider.
- `soft_wrap` starts with soft wrapping.
- `config` is a `LazyConfig` (`None` means the defaults).
- `editor_class` is the editor widget class; a probe subclass can be passed in.
- `settings` is the `EditSettings` that holds the saved theme; `None` keeps the choice for this session only.
- `NovaEditApp.search(needle, *, backward=False, case_sensitive=None)` starts a search and remembers the needle for F3.

`build_app(argv: Sequence[str]) -> NovaEditApp` parses the command line and builds the app with the key file of the config directory loaded (a missing file means the defaults) and `EditSettings` of the same directory.

`default_config_dir(home: Path | None = None) -> Path` returns the directory of the nova_edit key file: `~/.config/nova-edit`.

---

## Running the Editor

```sh
uv run ned                    # Open editor with no file
uv run ned /path/to/file.txt  # Open a specific file
uv run ned --hex FILE         # Open a file in the hex view, whatever its content
uv run ned --config-dir DIR   # Use a custom directory for keybindings.toml and settings.toml
```

The key file is `~/.config/nova-edit/keybindings.toml` by default, and the theme is saved in `~/.config/nova-edit/settings.toml`; `--config-dir` moves both.
A path that exists but is not a regular file (a FIFO, a device, a directory) is refused: `main()` prints `ned: <path>: not a regular file` to stderr and exits with status 1.
A path that does not exist opens an empty buffer that the first save creates (see "EditorScreen").
Binary files open in the hex view; see "Hex View" for the rule.
Every file is opened through `NovaTextArea.open`; there is no eager path.
The environment variable `NOVA_EDIT_TIMING_FILE` makes `TimedNovaTextArea` write `FIRST_CONTENT <ns>` when content first renders (used by the benchmark harness).

---

## EditorScreen

### Overview

`EditorScreen` is a Textual `Screen` that provides a complete editing UI.
It can be used as a standalone app (`ned`) or embedded in other Textual applications.

The screen holds:
- **Per-screen action registry** (19 editor actions, built fresh per screen instance)
- **Per-screen MenuBar** (File, Edit, Search, View menus)
- **Per-screen KeymapRegistry and HintBar** (for action key binding and hint display)
- **DocumentView** (holds the NovaTextArea widget, the HexView and file metadata)
- **Popups** (the Go to and Find popups) and the modal dialogs of its flows (Open, Save As, the questions)
- **StatusLine** (shows editor progress and file status)

The document itself is not stored in the screen; instead, EditorScreen holds a reference to a `DocumentView`.
A host forwards every `Key` event to `EditorScreen.press_key` from `App.on_event` (the keymap registry has to see a key before Textual's priority bindings), and calls `EditorScreen.poll()` when the terminal gets the focus back (`NovaEditApp` does both).

### Constructor

```python
EditorScreen(
    path: Path | None = None,
    *,
    keybindings: KeybindingsConfig | None = None,
    keyboard_shortcuts_item: bool = True,
    file_provider: FileProvider | None = None,
    soft_wrap: bool = False,
    config: LazyConfig | None = None,
    editor_class: type[TimedNovaTextArea] = TimedNovaTextArea,
    standalone: bool = False,
    poll_seconds: float = 2.0,
    quit_wait_seconds: float = 2.0,
    start_hex: bool = False,
    view_only: bool = False,
    theme_picker: Callable[[], Awaitable[None]] | None = None,
) -> None:
```

**Parameters:**
- `path` — File to open, or `None` for an empty buffer.
- `keybindings` — User keybinding overrides; `None` for defaults.
  The standalone host passes the `KeybindingsConfig` of `~/.config/nova-edit/keybindings.toml`.
  The navigator passes its own `KeybindingsConfig`, so the `editor.*` overrides live in `~/.config/nova-navigator/keybindings.toml`.
- `keyboard_shortcuts_item` — With a config, add View > "Keyboard Shortcuts…" (default `True`).
  A host that edits the key file itself passes `False`.
  The navigator does, because its own dialog lists the editor actions together with its own, and an editor-only save would drop the navigator's entries from the file.
- `file_provider` — FileProvider for the file dialogs of Open and Save As; defaults to the local file system provider (`default_file_provider()`). A host with another file system passes its own provider.
- `soft_wrap` — Start with soft wrapping enabled (default `False`).
- `config` — Tunable thresholds of the lazy document (`LazyConfig`); `None` for defaults.
- `editor_class` — The editor widget class (default `TimedNovaTextArea`, allows injection for testing).
- `standalone` — `True` for the standalone app (File menu has Quit), `False` for embedded (File menu has Close).
- `poll_seconds` — Interval of the check for a change of the file on disk (default 2.0).
- `quit_wait_seconds` — Longest wait for a cancelled save before the quit question (default 2.0).
- `start_hex` — Show the first document in the hex view whatever its content; Open uses the binary detection (default `False`).
- `view_only` — Show the file without any way to change or write it (default `False`); see "View-only screen".
- `theme_picker` — Async callable that runs the host's theme picker (default `None`).
  With it, View > Theme… (`editor.theme_picker`) is offered; without it the item does not exist.
  `nova_edit` passes `NovaEditApp.pick_theme`; the navigator's embedded editor passes none.

### View-only screen

`EditorScreen(view_only=True)` shows a file and never writes it; with the default nothing changes.

Three layers guard the file, each sufficient for the paths it covers:

1. The widget is `read_only`, and the hex view follows it.
2. The document is edit-locked, also after a reload, so undo, redo and programmatic edits are refused.
3. `NovaTextArea.save` returns `False` and writes nothing.

The screen does not build the actions `editor.open`, `editor.save`, `editor.save_as`, `editor.undo`, `editor.redo`, `editor.cut` and `editor.paste`, so they are absent from the menus, the hint bar and the keymap.
Reload, Copy, Select All, search, Go to and the View items remain.
The widget's own bindings for Ctrl+Z, Ctrl+Y, Ctrl+X and Ctrl+V still exist and are refused by the first two layers.

F10 closes the screen through a screen binding that is active only when `view_only`.
No action keeps a binding that starts with F10, neither a default nor a user override.
Wrap Mode therefore has no default key; it stays in the View menu and works with a user-assigned key.
Escape, Close and Quit work as in the embedded editor, and no question appears because the document is never modified.
Escape and F10 close a visible Find or Go to popup first, and Escape cancels a running search or a pending jump before that.

A change of the file on disk asks with Keep and Reload only; Save As and Overwrite are not offered.

### Architecture

The screen builds these components on construction:

1. **ACTIONS** — Fresh list of 19 `Action` objects (built by `build_editor_actions()`), plus Keyboard Shortcuts… when the screen has a key config.
2. **MenuBar** — Menu bar with File, Edit, Search, View menus (built by `build_menu_bar()`).
3. **HintBar** — Key hint display (one per screen).
4. **KeymapRegistry** — Manages keybindings and dispatches actions (one per screen).
5. **DocumentView** — Holder of the editor widget and file metadata.

Each screen instance has its own action registry, menu bar, and keybinding registry.
This allows multiple EditorScreen instances in different Textual screens to have independent key bindings and menu states.

### The 19 Editor Actions (20 with a config)

**File operations:**
| Action | ID | Key | Description |
|--------|-----|-----|---|
| Open | `editor.open` | Ctrl+O | Open a file |
| Save | `editor.save` | Ctrl+S | Save the document |
| Save As | `editor.save_as` | Ctrl+Shift+S | Save under another name |
| Reload | `editor.reload` | F5 | Reload from disk |
| Close | `editor.close` | Ctrl+W | Close the editor |
| Quit | `editor.quit` | Ctrl+Q | Quit (in standalone mode) |

**Edit operations:**
| Action | ID | Key | Description |
|--------|-----|-----|---|
| Undo | `editor.undo` | Ctrl+Z | Undo the last edit |
| Redo | `editor.redo` | Ctrl+Y | Redo the last undone edit |
| Cut | `editor.cut` | Ctrl+X | Cut the selection |
| Copy | `editor.copy` | Ctrl+C | Copy the selection |
| Paste | `editor.paste` | Ctrl+V | Paste from the clipboard |
| Select All | `editor.select_all` | Ctrl+A | Select the whole document |

**Search operations:**
| Action | ID | Key | Description |
|--------|-----|-----|---|
| Find | `editor.find` | Ctrl+F | Search the document |
| Find Next | `editor.find_next` | F3 | Repeat the search forward |
| Find Previous | `editor.find_previous` | Shift+F3 | Repeat the search backward |
| Go to | `editor.goto` | Ctrl+G | Go to a line or byte offset |

**View options:**
| Action | ID | Key | Description |
|--------|-----|-----|---|
| Line Numbers | `editor.line_numbers` | F11 | Show/hide line numbers (checkable) |
| Wrap Mode | `editor.wrap_mode` | F10 | Toggle soft wrap (checkable) |
| Hex Mode | `editor.hex_mode` | F4 | Show the document as bytes or as text (checkable) |

The line number gutter is shown when the editor screen starts.
`EditorScreen` passes `show_line_numbers=True` to `DocumentView.open()`; the reusable `NovaTextArea` still starts without a gutter.
A row whose number is not known yet is drawn blank, and so is every wrapped continuation row; a known row shows its own number.
Line Numbers (F11) and View > Line Numbers flip `NovaTextArea.show_line_numbers` for the current session only.
Nothing is written to a configuration file, and a new session starts with the gutter shown.

With a key config the screen has 20 actions, the 20th being Keyboard Shortcuts….
`nova_edit` also passes a theme picker, so it has 21 actions, the 21st being Theme… (`editor.theme_picker`).
`build_theme_action()` builds Theme… outside `build_editor_actions()`, so the 19 actions of that function and the tests that count them are unchanged.

Actions with `show=True` appear in the hint bar; checkable actions maintain state with the widget.

### Key Bindings and Overrides

**Default keys** are defined in `build_editor_actions()`.

**User overrides** come from the `KeybindingsConfig` the host passes in (hosts supply the config directory).

**The nova_edit key file** is `~/.config/nova-edit/keybindings.toml`; a missing file means the defaults; an empty string (`""`) in the `[bindings]` section unmaps the action.

Example file content:

```toml
[bindings]
editor.save = "ctrl+s"
editor.find = "ctrl+f"
editor.wrap_mode = ""   # Empty string unmaps the action
```

When `EditorScreen` is constructed with a `KeybindingsConfig`, it applies overrides to each action before building the menus; the defaults are the default key table.

**Unmapped actions (workaround):** `KeymapRegistry.reload()` puts the default key of an unmapped action back, so the menu and the hint bar would show it.
This is a known `nova_widgets` defect.
`EditorScreen._apply_keymap` works around it by calling `action.set_shortcut(None)` for every action that has no effective binding after `reload()`.

**Moved editing keys:** the editor widget binds Ctrl+Z, Ctrl+Y, Ctrl+X, Ctrl+C, Ctrl+V and Ctrl+A (to line start) itself.
When one of these actions is moved or unmapped, `press_key` swallows its old default key while the editor has the focus.

**Popup inputs:** while an `Input` of a popup has the focus, `press_key` leaves every key that the `Input` binds itself (Ctrl+A is home, Ctrl+W deletes a word, Ctrl+X/C/V cut, copy and paste) and the keys of the editing actions to the `Input`; the editing actions never run from a popup.
All other keys (Ctrl+F, Ctrl+G, F3, Shift+F3, Ctrl+S, F5, Ctrl+Q) reach the keymap first, so they work with a popup open.
Escape, Enter and Alt+C are not mapped to an action and reach the popup.

### Keyboard Shortcuts dialog

The dialog is opened from View > "Keyboard Shortcuts…" (`editor.keyboard_shortcuts` id, no default key).
It exists only when the screen has a `KeybindingsConfig` and `keyboard_shortcuts_item` is true, so the 19-action list, the default key table and a config-less host stay exactly as they are.
The dialog lists all 20 `editor.*` actions (the 19 editor actions and itself) and their effective bindings from the config.
After the dialog is dismissed (OK or Cancel), the flow calls `reload_keymap()`, which re-reads the file, runs `_apply_keymap()` and re-measures the menus, applying at once any changes to the key, the menu label, the hint bar, the swallowing of old editing keys and unmap handling.
The standalone host passes the nova-edit file.
The navigator passes its own file with `keyboard_shortcuts_item=False`; see "Embedding in the navigator".

### Menu Bar

The menu bar has four menus:

**File Menu:**
- Open… (Ctrl+O) — picks a file in the Open dialog; the document is replaced after the unsaved-changes question.
- Save (Ctrl+S)
- Save As… (Ctrl+Shift+S)
- Reload (F5)
- Quit (Ctrl+Q) in standalone mode, Close (Ctrl+W) when embedded (never both; both actions exist and keep their keys)

**Edit Menu:**
- Undo (Ctrl+Z)
- Redo (Ctrl+Y)
- Cut (Ctrl+X)
- Copy (Ctrl+C)
- Paste (Ctrl+V)
- Select All (Ctrl+A)

**Search Menu:**
- Find… (Ctrl+F)
- Find Next (F3)
- Find Previous (Shift+F3)
- Go to… (Ctrl+G)

**View Menu:**
- Line Numbers (F11, checkable)
- Wrap Mode (F10, checkable)
- Hex Mode (F4, checkable)
- Keyboard Shortcuts… (no default key; shown only when the screen has a key config)
- Theme… (no default key; shown only when the screen gets a `theme_picker`, which `nova_edit` passes)

Checkable menu items start with the state of the widget, which is checked for Line Numbers and unchecked for Wrap Mode and Hex Mode, and are kept in sync with the widget's reactive properties (`soft_wrap`, `show_line_numbers`); Hex Mode is checked exactly while `DocumentView.hex_mode` is true.
While the hex view is shown, Line Numbers and Wrap Mode are disabled and F10 and F11 do nothing; they show and keep the state they had.
Back in the text view the items and F10 and F11 work again.

The path label on the right of the menu bar is sized to the room left after the menu entries (truncated keeping its end behind an ellipsis, or hidden), so menus stay clickable at 80 columns.
Tests are in `tests/nova_editor/test_menu_path_label.py`.

### Popups and dialogs

**Go to popup** (`GotoPopup`, Ctrl+G) — Go to a line or a byte offset.
- Input: `N` for a line, `@N` for a decimal byte offset, `0xHEX` or `HEXh` for a hex byte offset (hex digits in either case).
- The text view takes the hex forms like `@N`.
- Enter jumps and closes the popup; Escape closes it and gives the focus back to the editor.
- Text that is no target shows `Not a line number or byte offset (for example 120, @4096, 0x1F00 or 1F00h)` in the popup.
- A target that the widget rejects (`line N is beyond the last line (COUNT)` and the other texts of "Goto messages") keeps the popup open with that reason and the input selected.
- A target beyond the scanned part closes the popup; the status line shows `Goto P%  Esc cancels`.
- In the hex view the popup takes a byte offset only (`0x1F00`, `1F00h` or `@7936`), and its message row shows `Byte offset: 0x1F00, 1F00h or @7936` while nothing is wrong.
- A plain number in the hex view is rejected with `Line numbers are not available in the hex view; use 0x…, …h or @offset` and the popup stays open, because the hex view has no lines.
- In the hex view an offset equal to the length is accepted and puts the cursor at the end-of-document position.
- In the hex view an offset beyond the length is rejected with `byte offset N is beyond the end of the file (L bytes)` and the popup stays open.
- The text view keeps `@N` as it was, so an offset equal to the length is rejected there.

**Find popup** (`FindPopup`, Ctrl+F) — a literal search.
- Controls: the needle, `Match case` (on by default, Alt+C), `Hex` (off by default, Alt+H), `Previous` and `Next`, and a status row.
- There is no replace, no regular expression and no whole word.
- With `Hex` on, the needle is hex byte pairs such as `DE AD BE EF`, and spaces are ignored, so `DEAD` is the same needle.
- A hex needle is checked in the popup first: an odd number of digits (`Odd number of hex digits (3)`) or a character that is no hex digit (`Not a hex digit: 'x'`, which includes a `0x` prefix) shows in the status row, and no search starts.
- `Match case` has no effect with `Hex` on, because a hex needle matches exact bytes.
- A hex needle works in both views: from the hex view it selects the bytes there, and from the text view it selects them in the text view.
- A hex needle searched in the text view selects the whole character or line break a matching byte lies in.
- A match that does not start on a character boundary collapses to a cursor in the text view.
- Reopening the popup prefills the last needle and sets the `Hex` box to the mode of that search, so the text and the box agree; without a last needle the box keeps its state.
- With `Hex` off, a search from the hex view runs the text search and selects the bytes of the match there.
- Enter and `Next` search forward and the popup stays open, so Enter repeats; `Previous` searches backward; F3 and Shift+F3 work with the popup open or closed.
- Escape cancels a running search first, then closes the popup and gives the focus back to the editor.
- The progress and the result of the search (`Searching 42% (2.1 of 5.0 GiB), Esc cancels`, `Found`, `Wrapped to the top`, `Not found: <needle>`, ...) appear in the status row while the popup is open, and as a note of the status line while it is closed.

**Dialogs** (`nova_widgets`) — the screen shows each as a modal screen from a worker (`run_worker` and `await dialog.run()`), one at a time (see "Flows").
- Open and Save As use `FileDialog` with the host's file provider; Save As starts in the directory of the file with its name (an unnamed buffer starts in the home of the provider).
- Every question is a `MessageBox` built in `decisions.py`: quit and close with edits, a save that still runs, open over edits, reload of a modified document, overwrite of a file that exists, and a change of the file on disk.
- The first button is the harmless one (Cancel or Keep): it holds the focus, Enter presses it and Escape answers it.
- Failures of a save, a reload and an open are acknowledged in an error box with one OK button.
- No new `Dialog` subclass exists, so `src/tools/dialog_tester.py` has no entry for them.

**Flows:** `EditorScreen._start_flow` runs a coroutine in a worker under one lock, so one question or dialog is open at a time and a later one waits.
A handler only starts a flow and never awaits one.
Quit and Close are ignored while a flow is open, so Ctrl+Q never discards the edits under an open dialog; `NovaEditApp.action_quit` finds the `EditorScreen` in the screen stack for that reason.
`SourceChanged` and `SaveNeedsConfirmation` for one change ask once (`DocumentView.change_question`), and a question that became moot while another dialog was open is checked again when its turn comes.
Open loads the new file first and replaces the document only on success; a file that cannot be read shows an error and leaves the old document.

### StatusLine

`StatusLine` displays the editor state on one row.
The `EditorScreen` builds a `StatusState` from the editor, and the pure function `format_status(state, width)` renders it.

Parts are added in order while text still fits the width; the tail is cut first on a narrow terminal:

| Order | Text | Meaning |
|---|---|---|
| 0 | `name` | The file name without its directory, `(unsaved)` for a buffer without a path; a name longer than half the width keeps its end behind `…` |
| 0 | `note` | A transient text right after the name: the progress or the result of a save, a search or a reload; set by `StatusLine.set_note`, a result clears itself after `StatusLine.NOTE_SECONDS` (4 s) |
| 1 | `Goto P%  Esc cancels` | Only while a goto waits for the scan |
| 2 | `Ln N  Col N` | Line and column (1-based); `Ln ?` while the line scan has not resolved the cursor row; `Col ~N` when the column is provisional, `Col ...` when it is pending |
| 3 | `Byte N (P%)`, `Byte N` or `Byte ?` | Byte offset of the cursor and its whole percent of the file size; the percent is left out when it is unknown; `?` while the widget does not know the offset |
| 4 | `Modified` | Only when `editor.modified` |
| 5 | `New file` | Only before the first save of a path that did not exist |
| 6 | `Wrap` or `No wrap` | Soft wrap or no wrap, the two modes of the editor; it changes when `soft_wrap` changes |
| 7 | `N lines` or `>= N lines (indexing P%)` | Exact count, or a lower bound while the scan runs; `1 line` is singular |
| 8 | `LF`, `CRLF` or `CR` | `editor.line_ending` |

A note keeps its place when the line is cut: the position parts drop first.

In the hex view the status line shows the parts of this table; the narrow rule differs from the text view: the name and the note keep their place, and the other parts drop in the order byte value, offset, `Hex`, size, `Modified`, mode (`HEX_DROP_ORDER` in `status_line.py`).

| # | Text | Rule |
|---|---|---|
| 0 | name | `_fit_name(file_name or "(unsaved)", width)`, always kept |
| 0 | note | as in `format_status` |
| 1 | `Off 0x{offset:0{n}X} ({offset}) {P}%` | `n = max(8, len(f"{length:X}"))` (the width of the offset column); decimal without thousands separators (as the example); `P = byte_percent(offset, length)`; the ` P%` is left out when the document is empty |
| 2 | `0x41 65 'A'` | `0x{b:02X} {b}` followed by `bracketed_control_name(b)` (`<BEL>`) for 0x00-0x1F and 0x7F, else `'{CHAR_TABLE[b]}'` (printable ASCII character in quotes, `'.'` for 0x80-0xFF); `EOF` when `offset == length`; `?` when `byte is None` below the end |
| 3 | `OVR` or `INS` | `insert` |
| 4 | `Modified` | only when modified |
| 5 | `64.0 GiB` | `format_size(length)`: `N B` below 1 KiB, else one decimal and the unit (`KiB`..`TiB`), the same unit rule as `format_sizes` |
| 6 | `Hex` | unless the width forces it out |

The byte part is up to two characters longer for a control character (`<ESC>`), and it drops whole under `HEX_DROP_ORDER` like any other part.
The name table names the 33 ASCII control characters only, and it has no names for C1 or Latin-1 bytes.
It is reusable through `from nova_editor.core.control_names import control_name`.
The character column of the hex rows (REQ-6) and the clipboard text are unchanged and still use `.`.

The status line reads from the editor on its own timer (0.05 s) to keep updates off the critical path.

### On Mount

When the screen mounts (`on_mount()`), it:
1. Sets up checkable actions (connects them to editor state).
2. Watches the reactive properties of the current editor (`pending_progress`, `soft_wrap`, `show_line_numbers`); `_watch_editor` registers them again after Open replaced the editor.
3. Updates action checked state when properties change.

### Document View

See the "DocumentView" section below.

### Embedding in the navigator

`nova_navigator` opens the screen from F4 and from the user menu entry "Edit User Menu File" (`NovaNavigator.open_editor`).
F3 and File > View open it view-only (`NovaNavigator.open_viewer`, see "Viewer session" below).
Enter on a file keeps running the configured filetype command.
The editor is a full-screen modal screen: only the screen on top receives keys, so the navigator's keys cannot fire while it is open, and equal default keys (Ctrl+O, Ctrl+G, Ctrl+Q) never collide.
`NovaNavigator.on_event` forwards raw `Key` events to `EditorScreen.press_key` while the editor is the active screen.
`NovaNavigator.on_app_focus` calls `poll()`, and `NovaNavigator.action_quit` asks the editor instead of exiting.

**Which file is edited.**
A local file is opened in place, with no copy.
A directory raises `IsADirectoryError`, and a missing or unreadable file raises the `OSError` of `open()`, before any screen is pushed; the navigator's global handler shows the error dialog.
Any other file (SSH, Azure, an archive member, an archive over SSH) is edited through its local copy (`docs/local_copies.md`).
The screen opens the copy's path, a save writes the copy, and the copy mechanism writes it back to the source.
The editor never touches the VFS; the host passes a path.
The navigator passes a local path, so detection, the hex view, hex edits and the in-place save work on a local copy; the copy mechanism writes the saved copy back.
The file provider of the dialogs stays the local one, so Open and Save As browse the local file system, starting in the directory of the file.
A Save As to another local path leaves the copy, and later saves are not written back.

**Viewer session.**
F3 on a file shows it with `EditorScreen(view_only=True)`; F3 on a directory, a link to a directory or `..` does nothing.
`open_viewer` follows `open_editor` and shares its session record, the busy guard, the key forwarding and `on_editor_screen_closed`; the session record names the function that ends the session.
A local file is viewed in place; any other file is downloaded into a private copy (`docs/local_copies.md`) and a notice names the source and says that it is read-only.
When the viewer closes, the private copy is removed and the panels are not reloaded.
Escape, F10 and the editor's Close and Quit keys close it without a question.
F3 and Shift+F3 are Find Next and Find Previous inside the viewer.
With the terminal focused, F3 goes to the shell.
The F1 help lists the closing keys in its Viewer group.

**Read-only copies.**
A copy that is never written back (JAR, WAR, EAR, APK, WHL, an archive on a read-only source) opens view-only.
The host sets `NovaTextArea.read_only` before the screen is pushed and shows a notice.
Typing, Cut, Paste and Ctrl+S change nothing; search, Go to, Copy, Save As and Open work.
The widget stays view-only after a Save As until another file is opened.

**Closing.**
The screen posts `EditorScreen.Closed` when nothing is left to ask.
`NovaNavigator.on_editor_screen_closed` starts a worker that waits until the editor is the active screen again (a question of a running sync may be on top), restores the title, pops the screen, reloads both panels and ends the copy session with `LocalCopyManager.release`.
A failed or conflicting final write-back is reported in a notice; the copy keeps the changes.
A second F4 is ignored while a session opens, is open or ends.

**Keys.**
The navigator's keybindings dialog lists the 19 `editor.*` actions after its own, labelled `Editor: <text>`, and stores them in its own `keybindings.toml`.
The `KeybindingsConfig` of the navigator is passed to every new `EditorScreen` with `keyboard_shortcuts_item=False`, so there is no second dialog that could overwrite the file.
The overrides are applied when the editor is opened; the dialog is not reachable while an editor is open, so no live reload is needed.
If `editor.quit` is moved or unmapped, Ctrl+Q still reaches the editor, because `NovaNavigator.action_quit` asks the screen instead of exiting.
F4 inside the editor screen is Hex Mode; the file list's F4 is not reachable until the editor closes.

**Closing with Esc.**
An embedded editor (`standalone=False`) also closes with Esc, through the `close_embedded` binding of `EditorScreen`; it runs the same flow as Close, so unsaved edits still ask first.
It is a screen binding, not a keymap action, because the keymap sees every key before the widgets.
A running save (Esc cancels it), a pending jump or search, a popup and a menu take Esc before the screen, so each Esc has one meaning.
The standalone editor does not close with Esc.

---

## DocumentView

### Purpose

`DocumentView` is a holder of per-document state: the `NovaTextArea` widget, the `HexView` over the same document, the file path, and the load outcome.

It is not part of `EditorScreen` directly; instead, `EditorScreen.document` holds a reference to one.

### Class

```python
@dataclass
class DocumentView:
    editor: NovaTextArea                  # The widget that shows the document
    file_path: Path | None = None         # The file the document is bound to (also when it was missing or unreadable)
    load_state: LoadState = "loaded"      # "loaded", "new" or "failed"
    needle: str | None = None             # Last needle searched (Find Next / Find Previous)
    last_backward: bool = False           # Direction of the last search (decides the wrap text)
    deferred_change: ChangeKind | None = None  # A change seen while a save ran, announced after it
    polling: bool = False                 # Whether a check of the file on disk runs on a worker thread
    change_question: bool = False  # A question about a change of the file is open or queued

    hex_view: HexView  # Not a field: created in __post_init__ over the document of `editor`, hidden at first
```

Members beyond the fields:
- `hex_view` — the `HexView` over `editor.document`; it follows a replaced document (reload) and never closes it.
- `hex_mode` — `True` while the hex view is shown (`hex_view.display`).
- `shown` — the widget the user sees (`hex_view` or `editor`); the target of the focus, the menu actions and the popup position.
- `focus_shown()` — gives the focus to `shown`.
- `show_hex(on)` — switches the view (see "Hex View").
- `needle_hex` — whether `needle` was searched as hex bytes; a plain attribute, not a field, so Find Next and Find Previous repeat it with the same Hex option.

The screen mounts both widgets (`editor` and `hex_view`) and replaces both when Open loads another document.
The mode belongs to the `DocumentView`: a document opened with Open starts in text mode, and the mode is not carried across Open.

### Construction

```python
DocumentView.open(
    path: Path | None,
    *,
    editor_class: type[TimedNovaTextArea],
    soft_wrap: bool,
    show_line_numbers: bool,
    config: LazyConfig | None,
    timing_file: str | None,
) -> tuple[DocumentView, str | None]
```

Returns a tuple of `(document_view, error_text)`.
- If `path` is `None` or the file opens, `error_text` is `None` and `load_state == "loaded"`.
- If the file does not exist, the view holds an empty editor, `load_state == "new"` and `error_text` is `"Error loading file: ..."`.
- If the file exists but cannot be read (or is not a regular file), `load_state == "failed"` and `error_text` is `"Error loading file: ..."`.

The screen shows `error_text` as an error notification when it mounts.

**Syntax highlighting:**
`open` picks the highlight language with `language_for_path(path)` (`nova_editor/languages.py`) and passes it to the widget's `open()`.
The function looks up the lowercased file name in a table of dotfile names (`.bashrc`, ...), then the suffix in a table of extensions.
It returns `None` for an unknown file, which stays unhighlighted.
Every language in the tables must be installed with `textual[syntax]`; `test_languages.py` checks this.
Both tables are hardcoded for now and are meant to become configurable.
Files above `highlight_limit` are not highlighted whatever the language.
Open shows it in an error box and keeps the old document.

### Load States

| `load_state` | Meaning |
|---|---|
| `"loaded"` | The editor shows the file, or an empty buffer without a path |
| `"new"` | The file did not exist at start; the first save creates it |
| `"failed"` | The file exists but could not be read; Save is refused (use Save As) |

A successful save sets the state to `"loaded"` and binds the document to the saved path.

The screen holds one view at a time; Open replaces it.

### Usage

`EditorScreen` gets the editor widget via `self.document.editor`:

```python
editor = self.document.editor
editor.save()
editor.reload()
editor.search(needle="foo")
```

The document reference is stable across the lifetime of the screen.
The screen uses `self.document.shown` and `focus_shown()` wherever it means the widget the user sees, for example after a dialog or a popup closes and in `_carry_out`.
Save, reload, search and the external-change check stay on `editor` in both modes.

---

## Hex View

F4 (Hex Mode, `editor.hex_mode`) shows the document as bytes instead of text.
`HexView` (`widget/hex_view.py`) is a `ScrollView` over the document of the text widget; the pure layout is in `widget/hex_layout.py`, which imports no Textual.

### Opening in hex

A file whose first 64 KiB (the whole file, if shorter) contain a NUL byte opens in the hex view.
`core/binary_detect.py` reads exactly once from offset 0 for at most 64 KiB, through the document of the text widget.
`DocumentView.open` runs it for `nova_edit`, for the navigator and for the Open flow; a failed read means text.
`ned --hex` (`EditorScreen(start_hex=True)`) opens the first document in the hex view whatever its content; Open uses the detection.
A reload and an external change do not detect again; the view the user chose stays.
A NUL byte at offset 65535 makes the file binary; the first NUL at offset 65536 does not.
An empty file opens in the text view.
`ned --help` lists `--hex`.

### Layout

A row is the offset, the hex pane and the character pane.

```
00000010  41 42 43 44 45 46 47 48  49 4A 4B 4C 4D 4E 4F 50  |ABCDEFGHIJKLMNOP|
```

- Hex digits are upper case, in groups of 8 bytes separated by one extra space.
- The character pane sits between two `|`: printable ASCII (0x20 to 0x7E) as itself, every other byte as `.`.
- Bytes per row is the largest power of two, at least 8, whose full row fits the width (80 columns give 16, 144 give 32).
- The offset has at least 8 hex digits, and as many as the start of the last row needs (9 from a 4 GiB document).
- The number of rows is `length // bytes_per_row + 1`.
  When the length is a multiple of the row size (and for the empty document) the last row has no bytes: it is the end-of-document row, where the cursor can stand and where a byte can be appended.
- Below 45 columns not even 8 bytes fit; the row is then cut at the right edge.
  The 45 columns hold for offsets of up to 8 digits; a file of 4 GiB or more needs a wider offset column (46 columns for the 50 GiB file).

### The Byte Window

The view keeps one window of bytes: the rows from one screen above the first visible row up to two screens below its start.
A miss refills the window with one `LazyDocument.read_bytes` call.
`byte_at_cursor` (the byte of the status line) uses the window only for a cursor on a visible row.
For a cursor outside the visible rows it reads that one byte and leaves the window in place, so a status refresh and a paint do not evict each other.
The view never asks for rows, lines or the line index, so it works while the scan runs and on a document of billions of rows (the virtual height is the row count; Textual's scrollbar maths holds at 8 GiB).
The window is dropped when the document is replaced, its revision changes or the row size changes.
A failed read keeps the old window and draws blanks.
A `SourceChanged` from a read is reported once, through `on_source_changed`, which `DocumentView` connects to `NovaTextArea.report_source_changed`: the text widget enters its failed state and posts `SourceChanged`, so the screen asks the usual question.

### Cursor and Selection

The active pane shows the cursor; the other pane marks the same byte.

- `HexCursor(offset, nibble, pane)`: `offset` is in `[0, length]` (`length` is the end-of-document position), `nibble` is 0 or 1 (always 0 in the character pane and at the end), `pane` is `"hex"` or `"char"`.
- `ByteSelection(start, end)`: whole bytes, half-open `[start, end)`, `start < end`.
  There is no partial-byte selection.
- Shift moves extend the selection by whole bytes in both panes; a plain move with a selection clears it and moves from the cursor.
- The selection is highlighted in both panes.
- The view posts `HexView.Moved(cursor, selection)` after every change; the screen refreshes the status line.
- The view has no cursor blink.

API: `set_cursor(offset, nibble=0, *, pane=None, select=False)`, `goto(offset, *, select=False)`, `select_all()`, `scroll_to_cursor(center=False)` and `follow_document()`.

### Keys

| Key | Action |
|---|---|
| Left, Right | One digit in the hex pane (high digit, low digit, next byte); one byte in the character pane |
| Up, Down | One row |
| Page Up, Page Down | One screen |
| Home, End | Start and end of the row (End on the low digit of the last byte in the hex pane; on a short last row, End goes to the end-of-document position instead) |
| Ctrl+Home, Ctrl+End | Start of the document, end of the document |
| Tab, Shift+Tab | Switch between the panes at the same offset |
| Ctrl+A | Select all (reads no bytes, however large the document) |
| Shift with any move key | The same move, extending the selection (Shift+Up, Shift+Down and Shift+End have limits, see Known Limits) |
| Insert | Switch between overwrite and insert mode |
| 0-9, A-F (hex pane) | Type a hex digit |
| Printable ASCII (character pane) | Type that character |
| Delete, Backspace | Delete the selection, or the byte under or before the cursor |
| Ctrl+Z, Ctrl+Y | Undo, redo (also `super+z` and `super+y`) |
| Ctrl+X, Ctrl+C, Ctrl+V | Cut, copy, paste (also `super+x` and `super+c`) |
| Escape | Cancel a running search (the key is active only while one runs) |

Ctrl+A, Ctrl+Z, Ctrl+Y, Ctrl+X, Ctrl+C and Ctrl+V are the keys of the editor actions; the widget declares them as bindings of its own, and a key that the user rebinds reaches the same action methods through the keymap (see `docs/keymap.md`, "Editing Actions and the Hex View").
Insert, Delete and Backspace are bindings of the widget; they are not editor actions and cannot be rebound.

Every move scrolls the cursor into view.
Moves stop at offset 0 and at the end-of-document position.

### Mouse

A click puts the cursor on the digit or character under the pointer; Shift+click extends the selection from the cursor.
A drag selects from the pressed byte to the byte under the pointer, both ends included, and stays in the pane where it started.
The drag does not scroll on its own: it follows only the move events, and a pointer above or below the view reaches one row beyond it.
The end of a drag stays where it was while the pointer is over the offset column, a gap or a `|` mark on a row that holds bytes or on the end row; below the last row the end-of-document position wins.
A click outside both panes on a row does nothing.
The mouse wheel scrolls the view.
A click or drag above the first row stays on the first row, and one below the last row goes to the end-of-document position.

### Editing

The hex view edits bytes in place of the cursor, in overwrite mode (the default) or insert mode.
Insert toggles the mode (`HexView.insert_mode`, message `ModeChanged`); every open of a document starts in overwrite mode, because `DocumentView` creates a new `HexView` per document.
Toggling sets a history checkpoint and forgets a half-typed byte, so a run of typing never spans a mode change; it also works in a read-only document, because it only flips a flag.

Every edit goes through one private method, `HexView._edit`, which runs on the UI thread:

:::{mermaid}
flowchart LR
    K[key or action] --> E["_edit(start, end, data)"]
    E --> S["document.splice_bytes"]
    S --> H["history.record(HexEdit)"]
    H --> A["_adopt_own_change"]
    A --> C[cursor, scroll, Edited]
:::

- `splice_bytes` accepts any offset at any scan state; at an offset the scan has not reached it takes the blind path.
  The view never asks for rows, so typing works while the scan runs, on a document of billions of rows and beyond the scanned part (REQ-12).
- The history entry is built from the `EditResult` (`start_byte`, `removed`, `inserted`), not from the typed range, so a splice that was widened by a neighbouring CR LF pair is recorded exactly and undoes exactly.
- `_adopt_own_change` takes over the new revision and length, drops the byte window and re-lays out the rows (the offset column may change width); it does not run the clamp-and-reveal path of `_sync`, so the view keeps the byte offset at the top.
  The next `_sync` sees an unchanged revision and does nothing.
- The text widget sees the splice through the document's change listener, flags itself stale and rebuilds when it is shown again; no cross-widget call is needed.
- After an edit the view clears the selection, places the cursor, scrolls to it and posts `HexView.Edited`; the screen refreshes the status line on `Edited` and `ModeChanged`.

**Read-only.**
`HexView.is_read_only` is a callable that `DocumentView` sets to `lambda: self.editor.read_only` (the navigator sets `read_only` on the text widget).
Typing, Delete, Backspace, Cut and Paste are silent no-ops then, as in the text view.
Copy, navigation, Select All and Insert still work.
Undo and redo are not guarded, as in the text view.

**Refusal.**
`RowUnavailable` (which includes `EditsLocked`, so a running save or a stale source) and `ValueError` ring the bell and show the warning `Edit refused: <reason>.`; nothing changes and no entry is recorded.
A `SourceChanged` is reported once through `on_source_changed`, like a failed read.

**Bell and silence.**
The bell rings only for a character that cannot be typed in the character pane, for a refusal and for a paste error.
A key that is not a hex digit in the hex pane, Delete at the end position, Backspace at offset 0, an empty copy or cut, and every read-only no-op are silent.

**Typing over a selection (I6).**
A digit or a character typed with a selection active first collapses it to its start (`min` of anchor and cursor, high digit) and types there in the current mode.
It does not replace the selection, because the nibble state machine has no clean meaning for that.

### Nibble State Machine

`plan_digit(digit, offset, nibble, length, insert, current, *, half=False)` in `widget/hex_input.py` is a pure function; it returns a `DigitPlan(start, end, data, cursor_offset, cursor_nibble, completes)`.
`current` is the document byte at `offset` (`None` only at the end position).

| Cursor | Mode | Splice `[start, end)` becomes | Cursor after | `completes` |
|---|---|---|---|---|
| End position (`offset == length`) | either | append `digit << 4` | same offset, low digit | no |
| High digit | overwrite | `digit << 4` plus the low digit of `current` | same byte, low digit | no |
| High digit | insert | insert `digit << 4` before the byte | the new byte, low digit | no |
| Low digit | either | high digit of `current` plus `digit` | next byte, high digit | `half` |

At the end position both modes append, so the new byte is created with its low digit still to type.
Overwrite changes the digit under the cursor; insert on a high digit inserts `X0` and the next digit sets its low digit.
The extra keyword `half` is true when the byte at `offset` was created by the previous high digit of the same run; it is the only input that does not come from the document and the cursor, and it becomes `completes` of a low-digit plan.

`HexView` keeps `_half = (offset, revision)` after an edit that leaves such a byte, and passes `half=True` only when the cursor is still on that offset and the document revision is the one after that edit.
Any other action clears it: cursor moves, a pane switch, mouse, selection, delete, paste, undo, redo, the Insert toggle and a reload.
Nothing in the document marks a half byte; `X0` is a real byte, and the high digit alone can be undone only when a checkpoint separated the two digits.

### Character Pane

In the character pane a printable ASCII key (0x20 to 0x7E) overwrites the byte under the cursor, or inserts before it in insert mode, or appends at the end position; the cursor moves to the next byte.
Any other key event that carries a character (`ä`, Enter, an unbound control character) changes nothing and rings the bell (REQ-10); events without a character, such as arrows, are not typing and are ignored.
Bound keys never reach the typing handler `_on_key`.

### Delete and Cut

- Delete removes the selection, or the byte under the cursor; at the end position nothing happens.
- Backspace removes the selection, or the byte before the cursor (whichever digit the cursor is on); at offset 0 nothing happens.
- The cursor goes to the start of the removed range; both panes and both modes behave the same.
- Cut needs a selection (without one nothing happens; unlike the text view it does not cut a line).
  It builds the clipboard text first, removes the selection as one history entry, and stores the clipboard only when the removal succeeded, so a refused cut leaves the clipboard alone.

### Clipboard

Copy and cut need a selection.
The content is taken with `LazyDocument.content_between`, so the internal copy is made of piece references and keeps the exact bytes.
The system clipboard text depends on the active pane:
- hex pane: upper-case pairs joined by single spaces (`DE AD BE EF`, `format_hex_pairs`);
- character pane: the character rendering of the layout, `A.B` for `41 00 42` (`char_text`).

The size of the text is computed before the text is built (`3 * N - 1` in the hex pane, `N` in the character pane).
When it is at most `NovaTextArea.clipboard_cap` the bytes are read and the text is written with `app.copy_to_clipboard`.
Above the cap nothing is built and a warning says that the selection is too large for the system clipboard (the cap is measured on the text, I10); the internal copy is kept in both cases.

**One shared record.**
The hex view does not keep a clipboard of its own.
`DocumentView` sets `HexView.clipboard_owner` to the text widget, and the view stores and reads the copy through two public methods of `NovaTextArea`: `store_clipboard_bytes(content, system_text, size)` and `internal_clipboard()`.
The record is therefore the one of the text view (`_clipboard_record`), and everything that the in-place save and the other sites do with it applies to hex copies without a change: the redirect and translation of the references, the drop on reload, on a history clear and on a failed rebase, and the rule that a copy during a save keeps no record.
A `HexView` without an owner (unit tests, a standalone host) keeps a private `(content, system_text, app_clipboard)` triple.

Effect (I12): a copy in either view is an internal paste source in the other, as exact bytes.
Copying `DE AD` in the hex pane and pasting in the text view inserts the bytes `DE AD`, not the text `DE AD`, as any internal paste does.

### Paste Parsing

Paste is refused silently in a read-only document.
It uses the internal content when `app.clipboard` still holds what the copy left there (the rule of the text view); otherwise it parses `app.clipboard`:
- **Hex pane** (`parse_hex_text`): split on whitespace (spaces, tabs, newlines); a token may start with `0x` or `0X`; the remaining characters must be hex digits, and their total count must be even.
  So `de ad be ef`, `DEADBEEF`, `0xDE 0xAD` and `de adbe ef` work, and `d e` is `DE` (I11).
  Commas, colons and `\x` are not accepted.
- **Character pane**: `text.encode("utf-8", "surrogateescape")`, without line-ending changes; escaped bytes round-trip.

A parse error rings the bell, shows a warning that names the problem, and pastes nothing:
- `Nothing to paste: the clipboard is empty.`
- `Cannot paste into the hex pane: "<ch>" at position <i> of the clipboard text is not a hex digit.` (1-based; control characters as `U+00XX`)
- `Cannot paste into the hex pane: the clipboard text holds an odd number of hex digits (<n>).`
- `Cannot paste into the hex pane: "0x" without digits at position <i>.`
- `Cannot paste into the character pane: the clipboard text cannot be encoded as UTF-8.`

Application: with a selection, the selection is replaced in both modes (I7: after Shift moves the cursor sits at the end of the selection, so an overwrite at the cursor would hit other bytes).
Without a selection, overwrite replaces `min(N, length - offset)` bytes, so a paste past the end extends the document, and insert inserts.
The cursor ends behind the pasted bytes.
A paste is one history entry with its own batch.

A hex copy of a range the line scan has not reached holds unknown pieces, and its row count is not known.
Pasted into the text view, it is spliced by byte offset (`splice_bytes`) and the cursor goes behind it by byte offset, as a pending jump until the scan arrives.
Until then the cursor and the selection ends are parked on the last resolved row, after the paste, undo and redo.
The record keeps the unknown pieces of the copy, so such a paste stays blind even when the scan has moved on.
A paste of such content is refused with `EditRefused` when the selection reaches the first row, at its lower end (a backward selection counts as well), because no resolved row is left to hold the cursor; copy the range again once indexing has reached it, or paste below the first row.
The rows from the edit row on cannot be resolved until the scan fills the pieces in, so the cursor navigation treats the open row as not there.
Down, page down, shift and word moves stop on the last resolved row (down goes to the end of that row, as on the last row of a document), and a click below it lands on it.
The same holds at the scan frontier of an unedited document, whose open row cannot be resolved either.
A hex paste or edit at offset 0 can leave no resolved row at all; undo and redo in the text view then park the cursor at (0, 0), keys and clicks are ignored (no edit, no movement) and nothing raises until the scan arrives.
No message is shown and no bell rings there: movement keys and clicks change nothing, and the cursor just stops.
Internal content with unknown pieces takes the blind path and works at any offset.

### Undo and Redo in Hex

Ctrl+Z and Ctrl+Y call `document.history.undo(document)` and `redo(document)`.
The default mover is exact for every entry type, so an entry made in the text view is undone in the hex view and the other way round (REQ-13).
After a step the view adopts the new revision, clears selection and half-typed byte, puts the cursor on the place of the edit (`step.byte`: the start for an undo, behind the inserted bytes for a redo), scrolls it into view (centred when it was more than a screen away) and posts `Edited`.
`RowUnavailable` (the edit lock) rings the bell and warns, and the history stays unchanged; `HistoryRolledBack` reports a failed source, like a changed file.

**Scroll after a foreign change.**
When `_sync` moves the cursor (a replaced document or a clamp after a shrink), it schedules one scroll to the cursor after the next refresh (`_reveal`), never inside a render.

### Grouping and History

A hex edit is a `HexEdit(ByteEdit)` with `origin="hex"`, a `kind` (`type`, `delete`, `paste`) and `completes`.
The history decides undo grouping by batch membership with the rules of the text view: a 2 s timer, 100 characters, a different origin, a newline, and replacement versus insertion; `HexEdit.coalesce` only saves entries.
- `characters` is `max(2, inserted)` for a paste, so a paste is its own batch with a checkpoint after it, and `max(inserted, removed)` otherwise, so the delete of a multi-byte selection is its own batch while single-byte Delete or Backspace joins a run.
- `shape()` reports typing as never a replacement (overwrite typing is typing, so a Delete after typing starts a new batch and a mode switch does not), a `completes` edit never as a replacement (the low digit joins the batch of its high digit), and delete and replacing paste as replacements.
- `coalesce` merges adjacent insertions, the low digit completing a one-byte insertion, adjacent equal-length overwrites, and forward or backward runs of single-byte deletes.
  It never merges when a content has a line break, an unknown piece or a non-ASCII byte, so the sum of tail characters stays exact.
- Cursor moves, mouse, pane switch, the Insert toggle and a view switch set a checkpoint.

Result: digits and characters typed within 2 s and 100 characters of each other, without a move or mode change between them, undo together.

### Interpretations

The requirements are silent or ambiguous on these points; the design settled them:
- I6: typing with a selection collapses it to its start (see "Editing").
- I7: paste with a selection replaces it in both modes.
- I8: a non-hex key in the hex pane is silent, without a bell.
- I9: Ctrl+End lands on the end-of-document position (REQ-7 to REQ-9), so a digit typed there appends a byte, which becomes the new last byte; the file's last byte changes without a refusal.
  The old last byte is overwritten with Ctrl+End, Left, Left, digit.
- I10: the clipboard cap is measured on the clipboard text.
- I11: hex paste concatenates the digits across whitespace and needs an even total.
- I12: the clipboard record is shared with the text view.
- Cut without a selection does nothing; Insert is allowed in a read-only document.

### Switching

`DocumentView.show_hex(on)` switches the views (REQ-2).
- It sets a history checkpoint first, so that an undo does not join edits across a switch.
- To hex: it cancels a pending jump and a running search, hides the text widget, shows the hex view, and after the next refresh puts the hex cursor on `cursor_byte_offset` and centers it; when that offset is unknown (`None`) the hex cursor keeps its previous offset.
- To text: it calls `refresh_if_changed()` on the text widget (the document may have changed in the hex view), swaps the displays, and after the next refresh puts the text cursor on the hex cursor's byte (`place_cursor_at_byte`).
  `place_cursor_at_byte` drops a text selection at once, also while the jump to an unscanned offset is pending.
- Either switch cancels a running search, because it would act on the hidden view; the switch to the hex view also cancels a pending jump.
- A switch before that refresh (two quick F4 presses, key repeat) does not read the cursor of the widget it leaves, which is not placed yet: the view keeps the scheduled offset (`_transfer`, valid while `_pending`) and carries it on, and only the finish step of the last switch runs.
  An unknown offset is carried on as unknown: the widget shown in the end keeps its cursor.
  The pending state is set only after every call that may raise, so a failed switch leaves no stale offset.
- A switch changes no edit, no modified flag and no undo or redo entry.
- The mapping is by byte offset.
  The selection is not carried over.
- Text to hex puts the hex cursor on the first byte of the character under the text cursor.
  The end-of-document position maps to the end-of-document position.
- Hex to text puts the text cursor on the character that contains the byte, so a byte inside a multi-byte character maps to that character.
- The focus goes to the widget that becomes visible (`focus_shown()`).

Edits made in either view show in the other, because both share the document and its history.
After an edit in the hex view the text view keeps working, and the line number and the line count that it cannot know show as unknown (`Ln ?`, `>= N lines`; see the table of "StatusLine").
Save, Save As, in-place save, reload and the external-change flow work in both modes because they act on the text widget, which owns the document.
A reload in hex mode repaints at once (`follow_document()`).
The action is ignored while the document closes or is replaced (one of its two widgets is no longer attached), and it is allowed while a save runs because it only swaps the displays.

### Search and Goto

The hex view has no lines, so its goto takes a byte offset only (see "Popups and dialogs").
`select_range(start, end, *, cursor_at_start=False)` selects the bytes `[start, end)`, puts the cursor on one end and scrolls it into view, centring a far target.
`search_origin(backward)` is the end of the selection for a forward search, its start for a backward one, and the cursor when nothing is selected.
`place_match(start, end, backward)` is the `place` callback of the search; it selects the match with `select_range`.
Escape calls `cancel_search`; the binding is active only while a search runs, so it never shadows another use of the key.
`DocumentView` points the view's `searching` and `cancel_search` hooks at the text widget's search.

### Budget (REQ-21)

`tests/nova_editor/widget/test_hex_view_budget.py` proves the view budget on a sparse 8 GiB file: the first page, each key and each mouse action read the window at most once, Page Down four times reads at most once per step, memory does not depend on the file size, a source change is reported once, and Select All reads nothing.
`test_hex_sources_do_not_use_whole_row_apis` fails if the hex sources use row, line or line index APIs.
`tests/nova_editor/widget/test_hex_edit_budget.py` proves the same for edits on the sparse 8 GiB file with the scan not started: appending at Ctrl+End, overwriting the last byte, inserting and deleting near the end each succeed without `EditsLocked`, read the window at most once per operation and use none of the row APIs.

`tests/nova_editor/widget/test_hex_search_budget.py` proves the same for goto and byte search on the sparse 8 GiB file: a goto to any offset, the length included, reads the window once at most; a goto beyond the length reads nothing; a forward search near the end reads at most two windows of chunks; a backward search from the end reads one unit; a cancel stops a running search after a bounded number of reads; and the hex search and goto sources use no row APIs.

**Measured on 2026-10-13**

Method:
A headless Textual Pilot drives the hex view in a fresh child process for every measurement.
Three rounds alternate between a 1 GiB file and a 50 GiB file (53,687,091,200 bytes); both are real, non-sparse files on ext4 over LVM and LUKS on NVMe.
The warm cache comes from a primer pass; the cold open drops the file from the page cache with `fadvise`.
Seven operations are timed: row scroll down and up, Page Down and Page Up, goto, Ctrl+End and a one-byte edit.
The time of the first page includes the binary detection.

The rule was fixed before the first measurement:
- Per operation, `|median(50 GiB) - median(1 GiB)| <= max(3 ms, IQR of the 1 GiB samples)`, and both medians stay below 100 ms.
- The first page appears in less than 0.5 s, cold and warm.
- With the scan off, the `RssAnon` difference between the two sizes is at most 2 MiB.
- The `tracemalloc` peak after the operations differs between the two sizes by at most 256 KiB.
- The bytes requested before the first page and per operation are at most 2 MiB.

Scan off (the line scan is not started):

| Operation | Median 1 GiB (ms) | Median 50 GiB (ms) | Difference (ms) | Limit (ms) | Result |
|-----------|------------------:|-------------------:|----------------:|-----------:|--------|
| Row scroll down | 1.98 | 1.92 | 0.06 | 6.98 | pass |
| Row scroll up | 1.92 | 1.88 | 0.04 | 3.00 | pass |
| Page Down | 2.13 | 2.03 | 0.10 | 6.97 | pass |
| Page Up | 2.09 | 2.04 | 0.04 | 6.63 | pass |
| Goto | 2.08 | 2.05 | 0.03 | 3.00 | pass |
| Ctrl+End | 2.13 | 2.29 | 0.16 | 9.24 | pass |
| One-byte edit | 1.81 | 1.80 | 0.01 | 3.00 | pass |

Scan on (the line scan runs from the open, as in the editor):

| Operation | Median 1 GiB (ms) | Median 50 GiB (ms) | Difference (ms) | Limit (ms) | Result |
|-----------|------------------:|-------------------:|----------------:|-----------:|--------|
| Row scroll down | 1.95 | 2.03 | 0.08 | 3.00 | pass |
| Row scroll up | 1.94 | 2.03 | 0.10 | 3.00 | pass |
| Page Down | 2.11 | 2.24 | 0.13 | 3.00 | pass |
| Page Up | 2.07 | 2.20 | 0.13 | 3.00 | pass |
| Goto | 2.09 | 2.22 | 0.13 | 3.00 | pass |
| Ctrl+End | 2.06 | 2.23 | 0.17 | 3.00 | pass |
| One-byte edit | 2.13 | 5.17 | 3.04 | 3.00 | **miss** |

Memory, first page and reads:

| Item | Result |
|------|--------|
| First page, scan off | cold 23 to 33 ms, warm 6 to 11 ms, on both sizes |
| First page, scan on | cold 74 to 87 ms, warm 8 to 21 ms, on both sizes |
| `RssAnon` after the operations, scan off | difference 0.17 MiB between 1 GiB and 50 GiB (33,452 and 33,624 KiB) |
| `tracemalloc` peak after the operations | difference 116,914 B between 1 GiB and 50 GiB (limit 256 KiB) |
| Bytes requested | at most 1,173 per operation and 66,306 before the first page (limit 2 MiB each); no full pass over the file |
| `RssAnon` after the operations, scan on | about 35 MiB on 1 GiB and about 54 MiB on 50 GiB; this is the line index of the running scan, not the hex view, and the memory rule was set for scan off |

With the scan on, six operations pass and the one-byte edit misses the rule by 0.04 ms: the median is 2.13 ms on 1 GiB and 5.17 ms on 50 GiB, a difference of 3.04 ms against a limit of 3.00 ms.
Not every pre-registered bound was met: the one-byte edit with the scan on is the only miss.
The likely cause is a confounder, not a dependence of the view on the file size.
The scan of the 1 GiB file probably finishes within the first seconds, while the scan of the 50 GiB file is still running during its operations.
The completion of the 1 GiB scan was not logged; it is inferred from the flat 1 GiB latency after the first seconds.
Why only the one-byte edit is affected was not investigated; a splice may contend with the running scan for the document, which was not checked.
The scan-off difference of 0.01 ms shows that the view alone does not depend on the size.
The absolute bounds of the requirement hold with a wide margin: the first page appears in 6 to 87 ms, all medians are at most 5.2 ms with the scan on, the operation samples with the scan on stay at or below 29.5 ms, the first visit of an operation reaches 32.6 ms (scan on, 50 GiB), and the 95th percentile on 50 GiB with the scan on is 15.7 to 23.8 ms.
The rule was not changed after the measurement.
Throttling the scan would be a new item, if it is wanted.

Caveats:
- The run is headless, so it does not include the cost of writing the terminal output.
- The warm cache comes from a primer pass, not from normal use.
- The load average was 2.67 at the start of the final run.
- The scan was not run to completion on the 50 GiB file.
- With the scan on, the operations start 2 s after the open (the measurement script waits 2 s).
- The operations were timed on the document view with the hex view, without status line, menu or app; only the open was also measured on `NovaEditApp`.
- The scan-off limits of 6.63 to 9.24 ms come from bimodal 1 GiB samples (IQR up to about 9 ms) and are looser than 3 ms.
- All rounds ran on one machine, one drive and one day.
- The cold runs dropped the file from the page cache with `fadvise`; the measured cold residency was 0.0 in every run.

### Known Limits

The drag does not auto-scroll, and rows are cut at widths below 45 columns (more for a file of 4 GiB or more, whose offset column is wider).
The other limits of the hex view are listed in the global "Known Limits" section (table and "Hex Editing").

---

## nova_edit

### Layout

From top to bottom:
- The menu bar (File, Edit, Search, View) with the path of the document on its right side (updated after a save); the app title is `nova_edit` and its sub-title is the path.
- The editor (`#editor`), which takes the remaining height.
- The Go to and Find popups, hidden until needed; they float over the first rows of the editor and take no layout space.
- `StatusLine`, always visible, one row.
- The `HintBar`, one row, which shows the keys of the actions that are shown in the bar.

The popups are not dialogs, and the dialogs are plain `MessageBox` and `FileDialog`, so they have no entry in `src/tools/dialog_tester.py`.

### Status line

`StatusLine` shows the state of the editor.
In the hex view the status line shows the parts listed under "StatusLine".
The `EditorScreen` builds a `StatusState` from the widget, and the pure function `format_status(state, width)` turns it into text.
Parts are added in the order below while the text still fits the width; the tail is cut first on a narrow terminal, and the file name is always kept.

| Order | Text | Meaning |
|---|---|---|
| 0 | `name` | The file name without its directory, `(unsaved)` for a buffer without a path; a name longer than half the width keeps its end behind `…` |
| 1 | `Goto P%  Esc cancels` | Only while a goto waits for the scan |
| 2 | `Ln N  Col N` | Line and column (1-based); `Ln ?` while the line scan has not resolved the cursor row; `Col ~N` when the column is provisional, `Col ...` when it is pending |
| 3 | `Byte N (P%)`, `Byte N` or `Byte ?` | Byte offset of the cursor and its whole percent of the file size; the percent is left out when it is unknown; `?` while the widget does not know the offset |
| 4 | `Modified` | Only when `editor.modified` |
| 5 | `New file` | Only before the first save of a path that did not exist |
| 6 | `Wrap` or `No wrap` | Soft wrap or no wrap, the two modes of the editor; it changes when `soft_wrap` changes |
| 7 | `N lines` or `>= N lines (indexing P%)` | Exact count, or a lower bound while the scan runs; `1 line` is singular |
| 8 | `LF`, `CRLF` or `CR` | `editor.line_ending` |

The row is unknown only while the cursor stands on the open row of the line scan, the last row of the lower-bound line count.
`row_is_known(row, line_count, complete)` in `status_line.py` decides it from one `snapshot()` of the line index.
The status computation reads cached state only: `cursor_location`, `peek_cursor_state()`, `snapshot()`, `cursor_byte_offset` and `document.length`.
It never starts a scan or builds an index (`test_a_status_refresh_neither_scans_nor_builds_an_index`).

**Refresh:**
The screen listens to `SelectionChanged`, `Changed`, `IndexProgress`, `IndexingComplete`, `JumpCompleted`, `Saved`, `Reloaded` and to the `pending_progress`, `soft_wrap` and `show_line_numbers` changes, and calls `StatusLine.request()`.
`request()` sets a dirty flag and starts a timer of `REFRESH_SECONDS` (0.05 s) when none is pending.
The timer reads the widget state once and updates the text.
At most 20 updates happen per second, the last state is always shown, and no work happens on the key's critical path.
`StatusLine.flushes` counts the updates.

The progress and the result of a save, a search or a reload are the note of the status line (the texts are `Saving  1.2 / 5.0 GiB  24 %  Esc cancels`, `Flushing`, `Preserving undo history`, `Finishing`, `Saved  <name>  <size>`, `Save cancelled`, `No changes to save`, `Reloaded`); failures are error boxes.

### HintBar and keys

The keys are the `editor.*` actions of the `EditorScreen`; the `KeymapRegistry` runs them, and `NovaEditApp.on_event` hands every raw key press to `EditorScreen.press_key` first.
The `HintBar` shows `Ctrl+S Save`, `Ctrl+Q Quit`, `Ctrl+F Find…`, `Ctrl+G Go to…`, `F5 Reload`, `Ctrl+Shift+S Save As…`, `F10 Wrap Mode`, `F3 Find Next` and `Shift+F3 Find Previous`.
Escape is bound by the screen but hidden, and is active only while a save runs.
When an editing action (Undo, Redo, Cut, Copy, Paste, Select All) is moved or unmapped, its old default key is swallowed by the screen while the editor has the focus, because the widget binds those keys itself.

| Key | Action |
|---|---|
| `Ctrl+S` | Save; without a file it opens the Save As dialog; an unmodified document shows "No changes to save" |
| `Ctrl+O` | Open: pick a file in the Open dialog |
| `Ctrl+Shift+S` | Save As dialog, prefilled with the current name; Enter saves and Escape cancels |
| `F5` | Reload; a modified document asks first; during a save it shows a warning |
| `Ctrl+W` | Close the editor |
| `Esc` | Close the editor (embedded only; a save, a pending jump or search, a popup and a menu take it first) |
| `Ctrl+Home` | Move the cursor to the start of the document |
| `Ctrl+End` | Move the cursor to the end of the document; stays pending until the scan reaches the end (Esc cancels) |
| `Shift+PageUp`, `Shift+PageDown` | Extend the selection by one page |
| `Shift+Ctrl+Home`, `Shift+Ctrl+End` | Select to the start or the end of the document; the end stays pending until the scan reaches it (Esc cancels) |
| `Ctrl+Q` | Quit (see "Quit flow") |
| `Ctrl+Z` | Undo the last edit |
| `Ctrl+Y` | Redo the last undone edit |
| `Ctrl+X` | Cut the selection |
| `Ctrl+C` | Copy the selection |
| `Ctrl+V` | Paste from the clipboard |
| `Ctrl+A` | Select the whole document |
| `Ctrl+F` | Find popup; Enter and Next search forward, Previous backward, Escape closes it |
| `F3` | Repeat the search forward, with the popup open or closed; without a needle it opens the popup |
| `Shift+F3` | Repeat the search backward, with the popup open or closed |
| `Ctrl+G` | Go to popup: `N` for a line, `@N` for a byte offset; in the hex view a byte offset only (`0x1F00`, `1F00h` or `@N`); Enter jumps and closes, Escape closes |
| `F11` | Show or hide the line numbers (checkable) |
| `F10` | Toggle soft wrap |
| `Alt+C` | In the Find popup: toggle between match case and ignore case |
| `Alt+H` | In the Find popup: toggle the `Hex` option, which reads the needle as hex byte pairs |
| `Escape` | Close the popup that has the focus; cancel a running search first, then a running save and a pending jump; in the hex view Escape also cancels a running search |

### Quit flow

`Ctrl+Q` works as follows. The `editor.quit` action and `NovaEditApp.action_quit` (reached by Textual's own Ctrl+Q binding when `editor.quit` is remapped) both run the same screen flow, `EditorScreen.action_quit_editor`; `action_quit` falls back to an immediate exit only when the current screen is not an `EditorScreen`.
- First, a running search is cancelled, and a pending jump is cancelled.
- Then a running save is cancelled, and the app waits without blocking the UI for its end, polling every 0.02 s for at most `QUIT_WAIT_SECONDS` (2 s).
- If the save is still running after the wait, a `MessageBox` asks the second question: `A save is still running. Quit anyway?` with `Cancel` and `Quit Anyway`.
- Otherwise, if the document is modified, a `MessageBox` asks the first question: `Discard the unsaved changes and quit?` with `Cancel` and `Discard & Quit`.
- Otherwise the app exits at once.

`Cancel` and Escape return to the editor with every edit intact, and the next `Ctrl+Q` asks again.
A second `Ctrl+Q` while the question is open is ignored, and so is `Ctrl+Q` while any other dialog is open.
(embedded hosts say `Close` instead of `Quit`.)

### A path that does not exist

`nova_edit <missing>` opens an empty buffer, and the status line shows `New file`.
The first `Ctrl+S` creates the file, even when it is empty, and the status line drops `New file`.
If the file appears on disk before that save, the save asks for confirmation (kind `CREATED`).
A missing parent directory makes the save fail visibly and creates nothing.
Typing then quitting asks the first quit question, and the file is not created.
A file that exists but cannot be read shows an error notification, refuses `Ctrl+S` ("Not saved: the file could not be loaded ...") and opens the Save As dialog.
The tests are in `tests/nova_editor/test_app_req16.py`.

### Goto messages

`Ctrl+G` opens the popup; Enter goes to the target and closes it.
The widget posts `JumpRejected`; the popup shows its reason (a toast when the popup is not waiting) while the cursor stays where it was:
- `line N is not a line number (lines start at 1)` for a line below 1.
- `line N is beyond the last line (COUNT)` for a line above the final count.
- `byte offset N is negative`.
- `byte offset N is beyond the end of the file (L bytes)`.
- `byte offset N cannot be resolved`.

A target beyond the scanned part stays pending: the status line shows `Goto P%  Esc cancels`, and Escape cancels it.

The hex view has its own messages, which the popup shows in the same way: `Line numbers are not available in the hex view; use 0x…, …h or @offset` for a line number, and `byte offset N is beyond the end of the file (L bytes)` for an offset greater than the length.
An offset equal to the length is accepted there, because it is the end-of-document position; the text view still rejects `@N` with N equal to the length.

### Search in nova_edit

`Ctrl+F` opens the Find popup, Enter and `Next` search forward, `Previous` searches backward, and Escape closes it (a running search is cancelled first).
`F3` and `Shift+F3` repeat the last needle forward and backward, with the popup open or closed.
`Alt+C` flips `Match case`, which is on by default.
`Alt+H` turns on the `Hex` option, which reads the needle as hex byte pairs; a hex search works in both views.
While the popup is open the texts appear in its status row, and while it is closed as a note of the status line.
The texts are `Searching 42% (2.1 of 5.0 GiB), Esc cancels` while it runs, then `Found`, `Wrapped to the top`, `Wrapped to the bottom`, `Not found: <needle>`, `Search cancelled` (with `: <reason>` unless the user cancelled) or `Search failed: <error>`.
A needle is shown at most 40 characters in `Not found`.

### Theme and settings

`nova_edit` starts in a Nova theme and lets the user change it from View > Theme….

- Only the shipped themes are loaded from `shipped_themes_dir()`.
  `~/.config/nova-navigator/themes/` is never read.
- The saved theme is `[general] theme` in `~/.config/nova-edit/settings.toml`, read and written by `EditSettings` (`nova_editor/settings.py`).
  The default is `nova-dark`.
  The file is separate from the navigator's `settings.toml`, so the two never change each other.
- `NovaEditApp.__init__` installs the themes through `nova_widgets.theme.install_themes` before the first frame.
  An empty, unparsable or non-string value counts as no saved theme.
  A name that is not available uses `nova-dark`, shows one warning notification on mount, and leaves the file unchanged.
- `NovaEditApp.CSS_PATH` is `[textual_widgets_css()]`, the shared stylesheet with the `Toast` and `Tab` rules that the navigator loads too (`docs/themes.md`).
- View > Theme… (`editor.theme_picker`) runs `NovaEditApp.pick_theme`, which uses `ThemePicker`.
  The highlighted theme is previewed.
  OK (Enter) saves the theme; Cancel (Escape) restores the previous theme and writes nothing.
  A write error shows an error notification, and the chosen theme stays active for the session.
- `NovaEditApp(settings=None)`, used by tests and embedding, keeps the choice for the session and writes nothing.
- `build_app` passes the `EditSettings` of the config directory, so `--config-dir` moves the settings file together with `keybindings.toml`.
- Theme… also appears as an unbound entry in the Editor rows of the Keyboard Shortcuts dialog; this is accepted.

### Other app behaviour

- The app polls the file every `POLL_SECONDS` (2 s) on a worker thread, and runs the same check when the terminal regains the focus (see "External Changes").
- `Ctrl+S` on a file whose last load failed does not overwrite it.
- `TimedNovaTextArea` is the editor subclass that writes the timing hook.

---

## Converged Document Model

There is one document path.
`NovaTextArea(text=...)`, `load_text` and every file opened with `NovaTextArea.open()` build a `LazyDocument`.
The stock `Document` is not the document of the widget, there is no eager branch, and the editor is not read-only.

**Sources:**
`text=` encodes the text as UTF-8 with `surrogateescape` and wraps the bytes in a `BytesSource`.
`open()` reads a file of up to 1 MiB into a `BytesSource`, so no file stays open.
A larger file uses a `PreadSource` and the background scan.
A source of up to 1 MiB, and every `text=` source whatever its size, is scanned on the calling thread (`LineIndex.scan_now()`), so counts are exact at once and tests are deterministic.

**Highlighting mirror:**
A document up to `highlight_limit` also feeds a `SyntaxAwareDocument` that holds its text.
`LazyDocument` forwards every edit to it with `replace_range`, so the parse tree follows the edits.
This is the only remaining use of the stock `Document` classes.

**Line terminators:**
Rows end at LF, CRLF or lone CR only, so the document differs from the stock widget, which split on `str.splitlines` separators.
The golden traces in `tests/nova_editor/golden/` pin the stock behaviour on small files.

---

## Piece Table

The document is the byte string that results from concatenating pieces in order.
Original bytes are never copied: a piece only names a range of a source.

**Piece:**
A `Piece` is `(src, a, b, breaks, row0, first_is_lf, last_is_cr, unknown)`.
`src` is `0` for the original file or `k >= 1` for add segment `k`, and `[a, b)` is a non-empty byte range of that source.
`breaks` counts the terminators of those bytes read on their own, and `row0` is the row, inside the source, that contains byte `a`.
The two flags tell whether the first byte is LF and whether the last byte is CR.
A piece of the original file beyond the scan frontier is *unknown*: its `breaks` and `row0` are not stored (both 0) and must not be read, but the two flags are always exact because they are single-byte reads. Only pieces of an original file can be unknown; add segments always know their breaks.

**Content:**
`Content` is an immutable tuple of pieces with its byte length, break count and `tail_chars`, the characters after its last break.
Undo records, the clipboard and `splice` exchange `Content`, so no text is copied.

**Counted tree (`PieceTree`):**
A B+ tree (fan-out 32) keeps the pieces in parallel `array` columns, 37 bytes per piece in the leaf columns.
That is the leaf slot only.
The total per piece, with the inner nodes and the `Piece` object, is about 99 bytes (see "Performance (measured)" and "Known Limits"); the design target of below 80 bytes was missed.
Every node carries the piece count and an aggregate `(length, breaks, first_is_lf, last_is_cr, unknown, lead_breaks, first_unknown, last_unknown)`.
`breaks` is a lower bound while `unknown > 0`; `lead_breaks` is the number of breaks before the first unknown piece, so rows `0 .. lead_breaks - 1` are exact. A CR|LF junction is subtracted only between two known pieces; the subtraction is applied when the scan fills the unknown piece in.
The aggregates combine associatively, so offsets and breaks are found in O(log n).
`splice(start, end, content)` replaces a byte range, returns the removed `Content`, merges adjacent pieces that are contiguous in one source, and rebalances.
Typing therefore extends one piece instead of adding one piece per key.

**Bulk delete:**
`PieceTree.splice` removes the pieces of a range in one pass (`_delete_pieces`, `_delete_range`).
It slices the column arrays inside a boundary leaf, drops whole leaves and inner nodes between the boundaries, and refreshes and rebalances each cut node once.
The earlier form removed pieces one at a time, which made a delete cost linear in the number of pieces it spans.
The correctness is protected by `check_invariants(deep=True)` and by the tests `test_bulk_delete_matches_a_plain_bytes_reference`, `test_bulk_delete_shapes` and `test_a_wide_delete_does_not_delete_piece_by_piece` in `tests/nova_editor/core/test_piece_tree.py`.
The speed of the bulk delete is not measured (see "Unverified claims").

**Add store (`AddStore`):**
All added bytes live in numbered segments that are never rewritten.
A small append extends the tail segment, a `bytearray` of at most 64 KiB; then the tail is sealed into `bytes` and a new tail starts.
An append of 64 KiB or more becomes its own sealed segment, so a pasted text is held once.
Every segment keeps the start of every 32nd row, so a row query walks at most 32 rows inside memory.
One lock guards reads and appends.

**Row oracle (`PieceSource`):**
The original file and each add segment answer the same small protocol: `row_of(offset)`, `row_start(row)`, `breaks_between(a, b)` and `read(a, b)`.
The adapter for the original file (`OriginalSource`) sits on the `LineIndex`, so editing never starts a new scan.
It raises `RowNotIndexed` when the index cannot answer yet.

**Row queries (`PieceTable`):**
`PieceTable` offers `snapshot`, `row_range`, `lines` (at most 128 rows) and `row_at_offset` in document coordinates.
The start of row `r` is the end of the `r`-th break: the tree descends by break count, picks the piece, and asks its source for the row start.
The terminator length of a row is read from at most two bytes before its end.
Each answer keeps the per-call read budget of 4 MiB.
While the document is exactly the original (one original piece), every query goes straight to the `LineIndex`, so an unedited document costs what the index costs. A document edited beyond the scan frontier answers rows below the first unknown piece only.

**Unknown pieces and the fill:**
The document is the pieces of the tree; there is no separate tail. At open the tree holds one unknown piece for the whole original file. A byte splice is accepted at any offset in `[0, length]`, scanned or not, and never waits for the scan; `length` and `read` never consult the scan. `PieceTable._fill` runs on every call: it takes the first unknown piece in document order, and when that piece lies below the scan frontier it cuts it at the frontier and replaces the lower part by a known piece (at most 64 pieces per call). Unknown pieces behind the first one wait until it is filled, because only the first unknown piece limits which rows can be answered. Row queries answer only rows before the first unknown piece (`lead_breaks`); the open row and everything after it return `None`/unavailable, and the row count is a lower bound. `snapshot().complete` is true only when no unknown piece is left and the scan has finished. Pieces of an old original that was replaced by a save (a retained generation) are never filled; rows through them stay unavailable (see "Known Limits").

**Junction rules:**
A boundary between a CR and an LF is rejected by the tree with `ValueError`.
The aggregate counts breaks over junctions between sources exactly, so the row count always equals a split of the joined bytes on `\r\n|\n|\r`.
A deletion can join a CR and an LF into one CRLF; the aggregate then reports one break fewer, and the document rebuilds its row caches from the row above the edit.
Undo and redo take the other half of a CRLF along when a recorded boundary falls inside one.
Next to an unknown piece the CR or LF half is counted once on the known side; the junction subtraction is applied when the scan fills the unknown piece in. Deleting bytes so that a CR meets an LF inside an unknown region changes no known count.

**Merge guard:**
Decoding is defined over the whole row, not per piece, so an edit can merge bytes into other characters (a truncated UTF-8 lead byte followed by inserted continuation bytes).
After every edit the document decodes at most three bytes on each side of each junction and compares the result with decoding the parts alone.
When they differ, it recomputes the end location from the table and does not splice the long index of that row.

**Newline rule:**
Text from the keyboard, the system clipboard and the API is normalised: every LF, CRLF and CR in it becomes one terminator `T`.
`T` is the terminator of the row that holds the insertion point, or the document newline when that row has none.
If the byte before the insertion point is CR, `T` must not start with LF, and if the byte after it is LF, `T` must not end with CR.
The candidates in order are the row terminator, LF, CRLF and CR, and the first valid one wins.
Bytes the user did not edit are never touched, so mixed line endings stay as they are.
A paste of internal clipboard content is not normalised.

**Invalid bytes:**
Invalid UTF-8 bytes are the characters U+DC80 to U+DCFF.
They are ordinary characters for cursor, selection and delete, and they encode back to the exact byte.

---

## Long Rows After Edits

A long-line index never sees the piece table.
`LazyDocument.long_index(row)` builds one over a `RowSource`, a `ByteSource` over the pieces of that row with offsets relative to the row start.
The original file and sealed add segments are immutable, and the tail segment only grows past the bytes a piece names, so a scan thread can read a `RowSource` while the UI thread keeps editing.

**Splice instead of rescan:**
An edit inside one long row, without a line break, builds the new index from the old one with `LongLineIndex.spliced(old, new_source, edit)`.
Checkpoints at or before the edit are kept, checkpoints inside the removed range are dropped, and checkpoints behind it are kept with their byte, character and display positions shifted by the deltas.
Exact checkpoints are added at the edit and at the end of the inserted text.
Inserted text longer than one checkpoint step gets interior checkpoints from a scan of the inserted bytes, on the calling thread, up to 1 MiB.
The cost is proportional to the number of checkpoints behind the edit.
When the old scan had not reached the edit, only the prefix is kept and the scan resumes from the old frontier.

**Rebuilt instead of spliced:**
The index of a row is rebuilt from the row start in the background when an edit adds or removes a line break, spans rows, inserts more than 1 MiB, or leaves the row at or below the long-row threshold.
It is also not spliced when the edit merged UTF-8 characters.
Columns beyond the scanned part are unknown (`None`) until the scan passes them.

**Re-keying:**
`LazyDocument` keeps its long indexes in an LRU keyed by row.
After an edit the indexes of rows above the edit keep their key, and the indexes of rows below keep their object under the key shifted by the row delta.
The index of the edited row is replaced by the spliced one, or retired when none was built.
A retired index is cancelled and listed until its scan thread has returned.
An index whose scan thread has ended is dropped from the list at the next edit or lookup, because it holds checkpoint arrays and a snapshot of its pieces.
The list holds at most 64 entries; the oldest ones beyond that are joined on a daemon reaper thread.

---

## Undo and Redo

An `Edit` records byte positions and piece references, not text.
After `do` it holds `start_byte`, `removed` and `inserted` (both `Content`) and the `end_location`.
Undo replaces `[start_byte, start_byte + inserted.length)` by `removed`, and redo replaces `[start_byte, start_byte + removed.length)` by `inserted`.
The byte offsets are exact because undo and redo are strictly last in, first out; locations only serve the selection and the wrap update.
After a deletion, undo needs no text: the removed pieces are put back, so a 1 GB delete costs one piece in the record.

**Typing coalescing:**
Within one batch, an insertion that starts where the previous insertion ended extends the previous `Edit`.
A backspace run and a delete run merge in the same way.
Edits with line breaks, or with escaped invalid bytes in the inserted text, are never merged.
A run of typing within one batch therefore leaves one record.
A batch holds at most `checkpoint_max_characters` (100) characters, so a million keystrokes leave about 10,000 batches of one coalesced `Edit` each.

**Batching and limits:**
The stock batching rules stay: a timer (2 s), a character limit (100), a newline, a paste and replacement versus insertion all start a new batch.
`EditHistory.max_checkpoints` defaults to `None`, which keeps every batch; the stock default of 50 is gone.
An undo or redo that needs an unresolved position is refused as a whole, and an applied part is rolled back so that the document is unchanged.

**Shared history:**
Byte entries (`ByteEdit`) are shared by both views, because the history belongs to the document.
`EditHistory.undo(document, mover)` and `redo` return a `HistoryStep` (`byte`, `low`, `high_old`, `high_new`), or `None` when there is nothing to move.
An entry that fails (`RowUnavailable` or any other exception) reverses the entries applied so far and leaves the history unchanged (all-or-nothing for any exception, which is re-raised); an undo or redo whose reversal is refused too raises `HistoryRolledBack`.
Entries of different origins (`text`, `hex`) never share a batch.
The hex view records `HexEdit` entries (see "Hex View" > "Grouping and History") and undoes through the same `EditHistory`, so a text edit, a hex edit and their undo steps interleave freely.
An entry whose removed or inserted content holds unknown pieces may contain a break, so it ends its batch and is never coalesced.
Closed in S0003 ACT2 (R5): unknown content counts as possibly containing a break; tests `test_byte_edit.py`.
The text view places the cursor of a hex-origin entry with the byte jump (`_place_cursor_at_byte`): an offset equal to the length is accepted, and an offset the scan has not reached waits.
The text view passes a mover to `undo` and `redo`, so `Edit.do` and `Edit.undo` keep the selection logic.

---

## Clipboard

**Internal clipboard:**
Copy and cut build a `Content` for the selection from piece references; no bytes are read.
The internal clipboard holds that content, its length and the text written to the system clipboard.
There is no size limit inside the editor, and invalid bytes stay exact.
A paste uses the internal content when `app.clipboard` still holds what the copy left there, otherwise it inserts `app.clipboard` as text.
A paste of internal content is a splice of piece references: a 1 GB paste copies nothing and adds only pieces.
A paste of outside text is held once in the add store, which is the only permitted growth.

**System clipboard:**
The system clipboard is written through `app.copy_to_clipboard` only when the selection is at most `NovaTextArea.clipboard_cap` bytes.
`clipboard_cap` is 2 MiB (2,097,152 bytes).
The system text is the decoded selection with U+DC80 to U+DCFF replaced by U+FFFD, so the system copy is lossy for invalid bytes and the internal copy is exact.
Above the cap, `notify` shows a warning: the system clipboard was not updated, and pasting inside the editor still works.

**Hex view:**
The hex view copies and pastes through the same internal record, through `NovaTextArea.store_clipboard_bytes` and `internal_clipboard`; the system text is hex pairs or the character rendering instead of decoded text, and the cap is measured on that text (see "Hex View" > "Clipboard").

**How the cap was chosen:**
The rule is the largest measured size whose copy plus terminal write stays clearly under 20 ms at p95 on the development machine.
The p95 of 2 MiB was at most 14.1 ms over three runs; 3 MiB peaked at 19.8 ms and 4 MiB at 32.1 ms, so they are not used.

---

## Streaming Save

A save writes the document from its pieces to a temporary file and replaces the target with `os.replace`.
`NovaTextArea.save` starts a `SaveJob` on a daemon thread named `nova-save`; the document is never loaded as a whole.

**Steps of `SaveJob.run`:**
1. The target is resolved with `os.path.realpath`.
   A target that exists and is not a regular file fails at stage `prepare`, and so does a file without write permission ("read-only file").
2. The mode is that of the target, or `0o666 & ~umask` for a new file.
3. `mkstemp` creates `.<name>.<random>.tmp` in the directory of the target; the name part is cut to 100 bytes.
   The name goes into a module set that an `atexit` hook unlinks.
4. `posix_fallocate` reserves the expected length; `ENOTSUP`, `EOPNOTSUPP`, `EINVAL` and `ENOSYS` are ignored and other errors fail at stage `prepare`.
5. The job writes chunks until the document length is reached.
   For each chunk it checks the cancel flag, asks the document for the parts (`LazyDocument.plan`), reads them, writes them (partial writes are looped), feeds the bytes to a `RowScanner` and records the parts in a `SaveLayout`.
6. A short read fails the save at stage `write`.
7. After the loop the job calls `fsync` and `fchmod`, takes `fstat` and opens the temp file read only as the future source.
8. The last cancel check comes next, then `os.replace(temp, target)`; after it a cancel is ignored.
9. A best-effort `fsync` of the directory follows, and its errors are ignored.
10. The result is a `SaveResult` with the target, length, source, line index, layout and mode.

**Constants (`SaveSettings`):**
- Chunk of 1 MiB (`CHUNK`).
- `fsync` every 256 MiB (`FSYNC_EVERY`) and once more at the end.
- `preallocate` and `build_index` are on by default; `build_index=False` exists for the measurement baseline and makes the save end as `SaveFailed` with stage `internal` after the file was written, because the rebase needs an index.
- Measured numbers: see "Performance (measured)".

**Plan:**
`LazyDocument.plan(offset, limit, unverified)` takes the document lock, asks `PieceTable.layout_range` for the runs `(src, a, b)` and returns `PlanPart(src, source, a, b)` items.
No byte is read under the lock, so the plan cannot raise `SourceChanged`.
Parts of the original are read with `cache=False`.

**Progress:**
The job reports `writing` (at most 20 times per second), `flushing` and `finishing`; the save thread then reports `history` while it translates the records.
The widget keeps the latest report, posts at most one callback to the UI thread at a time, and turns it into `SaveProgress` at most 10 times per second.
The job accepts a `Foreground` gate (`PauseGate`) and sleeps `pause_seconds()` after every chunk.
The widget passes no gate (see "Known Limits").

**Cancel:**
`cancel_save()` sets the flag of the job.
The job stops at the next chunk or before the replace; the latency is one chunk plus, in the worst case, one `fsync`.
A cancel before the replace leaves the target byte for byte unchanged and removes the temp file.

**Failure:**
Every failure raises `SaveFailed` with a `stage` (`prepare`, `write`, `flush`, `replace` or `internal`) and the `errno` of the cause.
`ENOSPC` and `EDQUOT` from the write or from `fallocate` fail at once.
A failed `fchmod` fails the save at stage `flush`, except `ENOTSUP` and `EOPNOTSUPP`.
An unexpected exception becomes `SaveFailed` with stage `internal`.
The `finally` closes the descriptors and unlinks the temp file.

**Terminal message:**
Exactly one of `Saved`, `SaveFailed` and `SaveCancelled` is posted per save, and the handler on the UI thread posts it.
If the file was written but the switch to it fails, the outcome is `SaveFailed` with stage `internal` and `committed` set (on the core exception and on the widget message), although the target already holds the new bytes.
That covers a failure of the save thread after the replace, of the translation of the history, and of any step of the finish on the UI thread (`_finish_save`): whatever it raises, the lock is lifted and exactly one message is posted.
A committed failure leaves the document on the old file: `apply_rebase` builds the new table and the rebased long indexes before it assigns any state, and closes the saved file itself when it fails.
Only a failure after the swap (the translation of the history) clears the history, because a half-translated history must not survive; the document is then on the new file.
`nova_edit` tells the user that the file was written and that F5 reloads it.
Closing the widget during a save posts `SaveCancelled` at once, or `SaveFailed` with `committed` when the replace already happened (`SaveJob.committed`); a refused post while unmounting is ignored.
The document registers the save thread with its closer, so the source is closed only after the writer returned.

**Special targets:**
- A symlink is followed: the target is replaced and the link stays; a dangling link creates the file it names.
- A directory that is not writable fails at `prepare` with "cannot create a temporary file in <dir>; use Save As", and so does a read-only file system.
  A plain Save that qualifies is done in place instead (see "In-Place Save"); this section describes every other save.
- A new file is created with the mode `0o666 & ~umask`, and the document continues on it.

---

## In-Place Save

A plain Save of an unchanged file can patch the changed bytes into the file itself instead of writing a new file.
`NovaTextArea.save` starts the save on the `nova-save` thread as usual; the thread builds an `InPlaceJob` when the document has a plan, and a streaming job otherwise.

**Decision rule:**
A save is in place only when all of these hold:
- It is a plain `save()` without a path and without `overwrite=True`, so a Save As and a save after an external-change confirmation stream.
- The document is modified and the file still matches the identity the editor holds.
- The original is a file read with `pread` or in-memory bytes, and the length of the document equals the length of the original.
- Every run of the original sits at its own offset and outside the ranges that earlier in-place saves patched (`inplace_ranges` in `core/inplace_layout.py`).

A range whose bytes were overwritten and then undone to the original bytes is not written.
The rules are the same whether the save is started from the hex view or the text view.

A moved original streams even when the length is restored, and so does any length change.

**Steps of `InPlaceJob.run`:**
1. The plan is taken (`plan_in_place`), the target is resolved with `os.path.realpath`, `refuse_unsuitable` checks that it is a regular file, and `check_path` must report no change.
   A file that changed on disk since the open or the last save is seen before the job starts: nothing is written and the existing change question (`SaveNeedsConfirmation`) is asked.
   A file that cannot be opened for writing fails at stage `prepare` with the message `read-only file` before any byte is written.
2. The file is opened with `O_WRONLY` and without truncation, and the identity of the descriptor is compared with the held one.
3. `prepare_patch` copies the old bytes of each range that no earlier in-place save patched into the add store, in pieces of at most `SaveSettings.chunk` (1 MiB); a cancel is checked before each piece.
4. The parts of every range to write are taken from the document, then `begin_patch` installs the read overlay and marks the ranges as patched.
5. The descriptor is compared with the held identity once more, so that a same-size change since the open fails the save before the first byte; then the job is committed (the last cancel point).
6. The job `pwrite`s the ranges in ascending order, one chunk at a time, with the new bytes read from the parts of step 4, so it does not need the document to stay open; short writes are looped.
7. `fsync` follows, the size must still equal the held size, and `end_patch` adopts the identity of the file.

No temp file is created, no `os.replace` happens and the target keeps its inode.

**Read overlay:**
Reads of the original keep returning the pre-patch bytes of the patched ranges, so the line index and the scan stay valid.
The overlay lives until a streaming save, a reload or the close.
While a patch runs, the change check of the source compares the size only, because the own `pwrite` changes the mtime; after `end_patch` the full check applies again.

**Reference redirect:**
The history and the clipboard record hold piece references to the original bytes, and an overwritten range would otherwise change under them.
The save thread computes the translation that moves every reference inside a copied range onto the copy in the add store (`Redirect`, built by `redirect_for`).
The UI thread applies it with one `map_references` call after the write, so the history changes all or nothing.
If the redirect fails, nothing is rewritten and the failure is logged; the overlay still serves the old bytes, so the references stay readable.

**After the save:**
No rebase happens: the pieces, the line index and the caches stay, nothing is rescanned, and the saved state is marked in the history, so `modified` clears.
Undo, redo and paste keep working, and no `save` change is announced to the change listeners.

**Failure:**
Before the job is committed, a failure or a cancel changes nothing: the file, the document and the patched ranges stay as they were.
A first write call that raises is a plain failure, not a partial one: `partial` is false, but the call may have written bytes, so the patched ranges stay and the identity of the file is adopted, and a retry rewrites them.
After the first write call returned, a failure is partial: `SaveFailed` carries `partial`, the file may hold some of the new bytes, the overlay and the patched ranges stay, the edits and the history are kept, and the document stays modified.
The identity of the file as the failed save left it is adopted, so the next save does not take its own write for a change from outside, and a second Save rewrites the whole write set.

**Messages:**
A partial failure shows `Save failed (<stage>): <reason>` followed by `<name> may now be partially patched. Your edits are kept; save again to finish.`
After the first write the status line drops the hint `Esc cancels`, and a cancel (Esc or Ctrl+Q) is ignored; closing the widget then posts `SaveFailed` with `partial`, and the writer still completes the patch.

**Preserved:**
The inode, the owner, the group, the mode, the hard links, the ACLs and the extended attributes of the target stay, because the file is written in place.
No temp file and no free space for a copy of the file are needed; the copies of the old bytes stay in memory, in the add store.

---

## Edit Lock

`LazyDocument.lock_edits(reason)` and `unlock_edits(reason)` refuse `replace_range`, `splice` and `splice_bytes` with `EditsLocked`, a subclass of `RowUnavailable`.
The widget treats it like any refusal: bell, warning, `EditRefused(reason)`, nothing changes and the history batch is restored.
The locks are a list of reasons; the latest one is reported, and `unlock_edits` lifts one reason, or all when none is given.
The reasons are `"saving"` and `"file changed on disk"`.
A save holds `"saving"` from its start until the terminal handler runs on the UI thread, so the lock cannot stay set.
The hex view refuses its edits, undo and redo in the same way, with the bell and the warning `Edit refused: <reason>.`.
Cursor, selection, scrolling and goto stay live during a save.
`load_text`, `reload`, `open` and replacing the document raise `RuntimeError` while a save runs.
A copy during a save updates the system clipboard but keeps no internal clipboard record, so a later paste inserts text.

---

## Rebase After a Save

After the replace the document must stand on the saved file, so that the old original and the add store can be released.
`prepare_rebase` runs on the save thread and does the heavy work; `apply_rebase` runs on the UI thread under the document lock and does bounded work.

**`apply_rebase`:**
1. Build a new `PieceTable` over the saved file, its complete line index and a fresh add store.
2. Carry the legacy generations of the old table, plus the old files when the plan keeps them.
3. Replace the source, line index and table, and clear the row and text caches.
4. Rebase every cached long-row index with `LongLineIndex.rebased`; an index that cannot be rebased is dropped and rebuilt on demand.
5. Cancel the old indexes and close the old source on a closer thread, unless a legacy generation keeps it.
   A closed document closes the new source instead.
6. The widget then writes the translated contents back into the history and the clipboard record, marks the state as saved, sets `file_path` and the held identity, lifts the stale state and repaints.

`LongLineIndex.rebased` is `spliced` with an identity edit at the end of the row.
Checkpoints are kept, an unfinished scan resumes from its frontier, and row numbers, columns and cached measurements stay valid.
`apply_rebase` raises `ValueError` when the document changed since the save started; the widget then closes the new source and reports `SaveFailed` with stage `internal`.
An orphan part of an old original whose rows were not scanned yet is kept as an unknown piece of the retained generation instead of falling back to retaining everything.

A document opened with `text=` or from a small file stands on an adopted file descriptor after its first save.

### Undo Across Saves

Undo records and the internal clipboard hold piece references, and after a save those would name the old original and the old add store.
`Rebaser` rewrites them, so undo after a save restores the pre-save content without copying text that is already in the file.

**Collection:**
When the save starts, the widget collects every `Content` of the undo and redo stacks (`Edit.contents`) and of the clipboard record.
`Edit.rewrite` takes the translated contents back in the same order.

**Layout:**
The writer records every run `(src, a, b, out)` in compact arrays, 32 bytes per run, while the save runs.
`SaveLayout.intervals(src)` returns disjoint ascending intervals; a source range that occurs several times keeps its first occurrence.

**Translation:**
A generation 0 piece is split against the intervals of its source.
A present part becomes a piece of the new original at the translated offset, and adjacent parts merge, so no text is copied.
An absent part is an orphan: text that was deleted or replaced before the save, or typed and deleted again.
The aggregate, `breaks` and `tail_chars` of a rewritten `Content` are copied from the old one, because the bytes are identical.
Pieces of legacy generations stay as they are.

**Orphans:**
- Up to `UNDO_COPY_LIMIT` (8 MiB, in `core/rebase.py`) of orphan bytes in total are read from the old sources and copied into the new add store, and the old files are released.
- Above it, the old original with its line index and the old add store become a legacy generation `g` of the new table.
  Orphan pieces keep their ranges and get `src = (g << 24) | k`, where `k = 0` is the generation's original and `k >= 1` an add segment.
  `Piece.src` is a `uint32` column: 8 bits of generation and 24 bits of segment.
- At most 255 generations exist (`MAX_GENERATION`).
  A save that needs a 256th clears the history and the clipboard record, and the widget shows "Undo history cleared: too many saves with large deletions."
- An `OSError`, `LookupError`, `ValueError` or `SourceChanged` in the translation falls back to `RebasePlan.retain_all`: every old reference is kept under the next generation.
  This is always correct and only wasteful.

Redo records are translated the same way, so undo, save and redo works.
Present parts never need a generation, so repeated saves with small deletions retain nothing.

**Reference API:**
`EditHistory.references()` lists every `Content` the history holds, `rewrite_references(iterator)` writes them back in the same order, `map_references(fn)` replaces each by `fn(content)` (all or nothing), and `original_ranges()` yields the byte ranges of the original file that the history still references.
The in-place save redirects references with `map_references` (see "In-Place Save") and applies the same function to the clipboard record, which lives in the widget.

---

## Modified State

`EditHistory` keeps a revision counter and a branch id.
Every batch stores the revision before and after it, and undo and redo move the revision with the batch.
A record after an undo opens a new branch, so the revision counter alone cannot reach a state of the old branch.
`modified` is `(revision, branch) != saved`, so undo back to the saved state reads unmodified, and so does the undo of typing after a save.
A save forces a new batch (`checkpoint()` at its start and in `mark_saved()`), so coalesced typing never spans a save.
`EditHistory.clear` resets the saved state to the current one, so `modified` is false afterwards.
The saved state lives in the shared history, so `NovaTextArea.modified` and every other view of the document read the same value; undo back to the saved state reads unmodified in either view.

---

## Row Scanner and the Stream Index

`RowScanner(stride, threshold)` is the row-boundary scan that `LineIndex` and the save thread share.
`feed(block, base, final)` scans a block, `take()` returns the stride entries and long rows found since the last call, and `finish(length)` returns the last row when it is long.
A CR at a block edge is carried, so a CRLF split between two blocks is one terminator.
`LineIndex._scan` calls it.

The save thread feeds the scanner with the bytes it writes, so the index of the saved file costs no extra read.
`LineIndex.from_scan` creates a complete index over the saved file from the entries and long rows; it refuses `start()` and `scan_now()`.
The document switches to this index, so after a save there is no rescan and no blank view.
A test compares it with a fresh scan of the saved bytes.

---

## External Changes

The file behind a document can change while it is open.
`ChangeKind` names what differs:
- `UNCHANGED`.
- `MODIFIED`: the same inode with another mtime, and a size that is equal or larger.
- `TRUNCATED`: a smaller size, or a short read.
- `REPLACED`: the path names another inode.
- `DELETED`, and `CREATED` for a file expected to be new that exists.
- `EXISTS` for a save as onto an existing file, and `UNREADABLE`.

**Detection points:**
- Every read of uncached content of a large original checks the descriptor, and the `SourceChanged` carries a kind.
  Cached blocks are served until the next miss.
- `save` compares the resolved path with the held identity before it starts.
  The held identity is that of the descriptor for a `PreadSource`, and the `stat` taken around the read for a small file held in memory.
- `NovaTextArea.check_external_change()` is public and synchronous: the descriptor check plus `check_path`.
  While a save runs it reports `UNCHANGED`, because the replace of the save would look like a change.
- The poll of `nova_edit` splits the check so that no widget state is touched off the UI thread.
  `begin_external_check()` (UI thread) captures the document, the path, the held identity and the save epoch; `ExternalCheck.run()` does only the `stat` calls and runs on a worker thread every 2 seconds; `apply_external_check()` (UI thread) applies the result.
  The poll is skipped while a save runs or while the previous check still runs.
  A result is dropped when a save began or ended since the check began (the save epoch counts both), so the replace of the app's own save is never reported as `REPLACED`.
- When the terminal gets the focus back (the Textual `AppFocus` event), `nova_edit` runs the same check at once.

A small document held in memory has no read-time detection; the poll and the save cover it.
Truncating a displayed file never ends the process, because the editor uses `pread` and no memory map.

**Stale view policy:**
After a detection the widget posts `SourceChanged` once and enters the failed state.
Rows that are cached keep showing, possibly stale, and uncached rows render blank.
The edit lock `"file changed on disk"` is set, so edits, undo and redo are refused with that reason.
Nothing is discarded: the pieces, the add store and the history stay, `modified` stays true, and selection and scrolling keep working.
The state ends by `reload`, by a successful save, or by `close`.
Later calls of `check_external_change` return the same kind without posting again.
A later report during the stale state keeps the more severe kind (`TRUNCATED`, `DELETED` and `REPLACED` over `MODIFIED`) and posts nothing.
`nova_edit` does not ask while a save runs: it remembers the `SourceChanged`, and when the save ends with a failure that did not commit, or with a cancel, it re-runs the check and announces what it finds.
A save that commits lifts the state itself, so the remembered change is dropped.

---

## Reload

`reload()` discards the edits and builds a new document the way `open` does; the language, highlight limit and configuration are remembered.
It replaces the document first and only then clears the history and the clipboard record, ends the stale state, keeps the cursor row when it still exists (else it goes to the last row) and posts `Reloaded`.
When the file cannot be read, it posts `ReloadFailed`, returns False and leaves the old document, the history and the stale state; whatever the failed attempt opened (the source or the new document) is closed on every failure path.
The UI thread waits for row 0 of the new document (`LazyDocument.wait_first_row`), bounded by `_FIRST_ROW_WAIT` (1 second), because the cursor, the scrollbar and the layout watchers cannot cope with an unresolved first row; the restore of the old cursor row is a pending jump.
It returns False without a file, and raises `RuntimeError` while a save runs.
In `nova_edit`, F5 on a modified document asks first, and F5 during a save shows a warning.

---

## Save As and Confirmations

`save(path=None, *, overwrite=False)` returns True when a save started.
It returns False, and posts nothing, when a save runs, the widget is closed, there is no target, or a plain save finds the document unmodified.
A save as writes even when nothing changed, and afterwards the document is bound to the new file.

| State of the file | Plain save (Ctrl+S) | Save as (Ctrl+Shift+S) |
|---|---|---|
| `UNCHANGED` | Writes | Writes; an existing target needs confirmation (`EXISTS`) |
| `MODIFIED`, `TRUNCATED`, `REPLACED`, `DELETED`, `CREATED` | Posts `SaveNeedsConfirmation(kind, path)`; with `overwrite=True` it writes | Writes |

A save that needs consent posts `SaveNeedsConfirmation` and starts nothing.
After `MODIFIED` or `TRUNCATED` the job reads the original with `unverified=True`: only a short read fails, so the unchanged parts come from the file as it is now.
A truncation that removed bytes the document still needs fails with "the file was truncated; the unchanged parts cannot be read", and the target stays untouched.
After `REPLACED` or `DELETED` the held descriptor still names the original inode, so the save is exact.

**`nova_edit` guards:**
- A file that existed but could not be read refuses Ctrl+S and opens the Save As dialog.
- A file expected to be new that exists at save time is `CREATED`, which asks for confirmation.
- Ctrl+S without a file opens the Save As dialog.
  The first save of a new file creates it even when it is empty.
- Ctrl+S on an unmodified document that has a file shows "No changes to save".
- `nova_edit` refuses to open a file that is not regular, because opening a FIFO blocks.

---

## Search

`NovaTextArea.search` finds literal text in the whole document, forward or backward, in the original bytes and in the edited ones.
It runs on a worker thread with progress and cancellation, and the UI keeps answering while it runs.
The layers are `core/casefold.py` and `core/search.py` (Textual-free), `LazyDocument.search_plan`, `widget/_search_run.py` with the glue in `_text_area.py`, and `find_popup.py` in the app.

### The Key Move

Ctrl+F opens the search (it was F7, as in Midnight Commander, before the editor got a menu bar).
The stock binding of `select_all` was `f7` only; it is now `ctrl+shift+a,f8`, and `ctrl+shift+a` is a new key.
`Ctrl+F` stays the stock cursor-right binding.

### Needle Model

The needle is a `str`, encoded as UTF-8 with `surrogateescape`.
An escaped byte (U+DC80 to U+DCFF) in the needle matches that raw byte, so invalid bytes are searchable.
A match is a byte range `[start, end)` that starts and ends on a character boundary of the decoding.
A raw byte such as 0xA9 therefore does not match inside a valid `é`.
A line break in the needle (`\n`, `\r\n` or `\r`) counts as one character and matches exactly one document terminator.
`compile_matcher` raises `SearchError` for an empty needle, a lone surrogate outside U+DC80 to U+DCFF, and a needle over the limits (see "Known Limits").
A byte needle (`bytes`) is matched as exact bytes: it has no character boundary, line break or case rule, and `SearchNotFound` shows it as spaced upper-case hex.
Only the empty and the over-long checks apply to it, and `ByteMatcher` serves it behind the `NeedleMatcher` protocol.
`parse_hex_needle` turns the hex text of the Find popup into those bytes; whitespace anywhere is ignored, and a fault raises `HexNeedleError` with the message the popup shows.

### Case Folding

Case-insensitive search folds each character on its own, one to one (`fold1`).
`fold1(c)` is `c.casefold()` when that is one character, else `c.lower()` when that is one character, else `c`.
The variants of a character are every code point with the same `fold1`, so `k` also matches the Kelvin sign and `s` also matches the long s.
ASCII letters use a static table; any other character builds the full table once, on first use, under a lock.
A test proves that the static table equals the one derived from the full scan.

### Tiers

The matcher works on one contiguous window of bytes and picks a tier per window.

| Tier | When | How |
|---|---|---|
| find | case-sensitive, no line break in the needle | `bytes.find` and `bytes.rfind` |
| ascii | case-insensitive, the folded needle is ASCII, the window is ASCII | `window.lower()`, then `find` or `rfind` |
| pattern | case-insensitive on a window with a non-ASCII byte, or any needle with a line break | a compiled byte pattern |

A case-insensitive needle with a non-ASCII class cannot match an ASCII window, so that window is skipped.
One non-ASCII window costs only that window; the rest of the file stays on the fast path.

The pattern is built from escaped bytes only: alternations of the encoded variants and fixed lookarounds for line breaks.
No user text is read as pattern syntax, and no pattern feature is exposed.

A backward window runs the reversed pattern on the reversed window, because `re` has no reverse search.
All matches of one needle have the same number of characters, so the match with the greatest end is also the one with the greatest start.

### Boundary Rules of the Matcher

A candidate is checked after the byte search, with the context bytes of the window.
A needle that starts or ends with an escaped byte rejects a candidate that begins or ends inside a valid multi-byte character.
A needle with two or more adjacent escaped bytes rejects a candidate whose bytes decode to fewer characters than the needle has (a line break counts as one).
Without that rule the bytes of one valid character would match two escaped bytes.
A rejected candidate continues one byte later.

### Throughput Depends on the Needle

The throughput of the pattern tier depends on the needle.
A needle that starts with a literal prefix is fast, because `re` skips to the prefix.
A needle that starts with a character that has case variants is much slower (see "Performance (measured)").

### Windows and Overlap

The document is never planned whole.
Each unit asks `search_plan(offset, limit)` for the parts of one window (no I/O under the lock) and reads them outside the lock.
Parts of the original are read with `cache=False`, so a search never evicts the blocks of the UI.
A window owns `CHUNK` (256 KiB) bytes of match starts (forward) or match ends (backward).
A forward window reads 3 bytes of head context, `Lmax - 1` bytes of overlap and 3 bytes of tail context.
`Lmax` is the sum over the needle characters of the longest encoding (a line break counts 2).
A backward window reads `Lmax - 1` bytes and 3 bytes of context before its range, and 3 bytes of context after it.
A match belongs to the window that owns its start (forward) or its end (backward), so none is found twice and none is lost.
Piece boundaries and chunk boundaries are the same case, because the matcher sees one contiguous buffer.

### Regions and Wrap

The origin is a byte offset on a character boundary.
Forward, region 1 is `[origin, length)` by match start, and region 2 is `[0, origin)`.
Backward, region 1 holds the matches that end at or before the origin, and region 2 holds the matches that end after it.
Region 2 runs only when `wrap` is true, which is the default.
A match found in region 2 is reported with `wrapped=True`.
`total` is the document length with wrap, and the size of region 1 without it.

### Repeat Rule

A forward search starts at the end of the selection (the cursor when empty), and a backward one at its start.
A match is selected with the cursor at its end (forward) or at its start (backward).
A repeat therefore continues from the match and never overlaps it in the search direction.
A needle `aa` finds `aaaa` twice, not three times.
When the only match is the current selection, the search finds it again after wrapping.
The default is case-sensitive, which is the fast path.
The same rule holds for a byte needle.
A repeat uses the Hex option of the search it repeats (`DocumentView.needle_hex`).

### Placing the Match

In the text view the match is placed through the jump machinery (`_Jump` with `select_to`), so the selection is always exact.
When both ends are below the frontier of the line index and in rows that are not long, the selection is set at once and the view scrolls to it.
An end beyond the frontier keeps the jump pending, with `JumpProgress`, until the scan reaches it.
A match in a long row waits until the long index has resolved both ends, then selects.
Until then the cursor does not move, and Escape cancels.
`SearchFound` is posted when the selection is set.
In the hex view the search passes a `place` callback, which `NovaTextArea` calls on the UI thread with the match.
`HexView.place_match` then selects the bytes and scrolls them into view, so a match in an unscanned file is selected without waiting for the line scan.

### Progress and Cancel

The core reports at most 20 times per second (`progress_interval` 0.05 s).
The widget keeps the latest report, posts at most one callback to the UI thread at a time, and turns it into `SearchProgress` at most 10 times per second, never after the terminal message.
`SearchJob.cancel()` sets an event that is checked before every unit, so the latency is one unit plus one read.
The `Foreground` gate of the document is asked before every unit, and the job sleeps `pause_seconds()` while the UI is busy.
`Escape` cancels a running search: `check_action` keeps `cancel_pending` active while a jump is pending or a search runs.

### Messages

Exactly one terminal message is posted per search, by the handler on the UI thread: `SearchFound`, `SearchNotFound`, `SearchCancelled` or `SearchFailed`.
The thread posts its outcome from a `finally`, so no defect leaves the widget in the searching state.
`SearchCancelled.reason` is `cancelled`, `replaced`, `text changed` or `reloaded`.
A hex-view edit does not go through the text widget, so the running job sees a changed document as `SearchStale`, and the screen shows `Search cancelled: text changed` rather than `Search failed`.
A second `search` replaces the running one and posts `SearchCancelled` with the reason `replaced` for it.
A needle that cannot be searched posts `SearchFailed`, and `search` returns False.
A change of the source during a read ends the search with `SearchFailed` and the stale view policy (see "External Changes").
When a result arrives for a document whose `revision` changed, it is dropped as `SearchCancelled("text changed")`.
Without a match, the cursor and the selection stay unchanged.

### API

`search(needle, *, backward=False, case_sensitive=True, wrap=True) -> bool` returns whether a search started.
`cancel_search()`, `searching` and `search_settings` complete the widget API (see "Public API").
`SearchSettings(chunk, progress_interval, tier)` is for tests and the harness; `tier` forces a tier.

---

## Memory While Editing

Memory is bounded by the structures, not by the document size.

**Pieces:**
The piece table costs about 99 bytes per piece (see "Performance (measured)").
Typing extends one piece, so a piece is added by an edit that splits or separates text, not by a keystroke.
An edit at any offset of a file that is still being scanned adds at most two pieces and the added bytes; nothing allocates in proportion to the file size.

**Undo records:**
A record holds piece references, so its size does not depend on the size of the edit.
Coalesced typing costs a few bytes per keystroke.

**Add store:**
Typed and pasted bytes stay in the add store until the next save, even after undo or delete (see "Known Limits").

**Save and search:**
A save adds a stream index and the translated history while it runs.
A search adds almost nothing, because it reads outside the block cache.

---

## Wrap Semantics

Wrapping applies only when `soft_wrap` is on; it is off by default in `open()`, in `nova_edit` and in the constructor.
With soft wrap off, no row wraps and wide rows scroll horizontally.
With soft wrap on, the row class decides how a row wraps.

**Short rows (0 to 64 KiB):**
Stock word wrap (`compute_wrap_offsets`, vendored in `document/_wrap.py`); fast because the row is decoded once.

**Medium rows (64 KiB to 1 MiB):**
Grid wrap: each section holds a fixed number of display columns.
The row is decoded whole and cached for measuring its width, and it is drawn through a window of at most 8192 characters.

**Long rows (above 1 MiB):**
Grid wrap too, but the row is never decoded whole.
Its width comes from the long-row index, and sections are known only up to the scanned frontier.

**Wrap measurement budget:**
One call that measures wrapped heights (`height`, `y_of_row`, `row_of_y`) decodes at most `MEASURE_MAX_BYTES` (4 MiB) of row bytes.
The same call measures at most `MEASURE_MAX_ROWS` (128) medium or long rows exactly.
Rows beyond the budget get a provisional height, and the estimate timer of the widget finishes them on later ticks.
Blocks of `BLOCK_ROWS` (64) rows are measured and kept in `_blocks`; they are never evicted (see "Known Limits").

**Estimates after an edit:**
The y of a block that is not measured is estimated from the mean extra height of the measured blocks.
An edit drops the measured blocks from the edit on, and the mean is pinned to its value before the edit while a block above the edit is still unmeasured.
Without the pin, measuring the blocks again would change the mean and move the estimated y of every unmeasured block above the edit, and the view would jump.
The pin is released when a block above the edit is measured, and it is not set when something was never measured or when every block above the edit is measured.
Until it is released, the estimate of the unmeasured blocks below the edit uses the mean from before the edit.

**Stale height in `scroll_cursor_visible`:**
The estimated height of an unmeasured region is `rows x running mean`, and the mean changes every time a block is measured.
`_refresh_size()`, which sets `virtual_size`, runs at open and on the estimate timer, but not when the cursor moves.
A first move far into a huge wrapped document (`ctrl+end` at the end of a 5 GB file) computed a cursor y from the new mean while Textual still clamped the scroll offset to the stale virtual height.
The first render then asked for y values that map to blocks that are not measured, measuring moved the mean again, and the layout chased the mean through many blocks.
`scroll_cursor_visible` now refreshes the size first: after `_recompute_cursor_offset()` and before `scroll_to_region`, when soft wrap is on and the cursor y is not above `virtual_size.height`, it reads `wrapped_document.height` and, when that is larger than `virtual_size.height`, calls `_refresh_size()`.
A cursor inside the current virtual height scrolls correctly without a refresh, so the height is not read at all in that case, and `_refresh_size()` never calls `scroll_cursor_visible` back.
The virtual height then covers the cursor y before Textual clamps the scroll offset.
The same call covers goto and search placement at the end, and `pagedown` onto the last page.
With wrap off nothing changes.
The tests are in `tests/nova_editor/test_wrapped_cursor_end.py` (`test_move_cursor_to_the_last_row_measures_few_blocks`, `test_goto_the_last_line_measures_few_blocks`, `test_search_placement_at_the_last_row_measures_few_blocks`, `test_wrap_off_scroll_cursor_visible_does_not_refresh_the_size` and the tests that count reads of the height).
The time of this step on the 5 GB file with the final code is not measured (see "Unverified claims").

**Wrap toggle (F10 in `nova_edit`):**
`toggle_wrap()` flips `soft_wrap` and re-wraps the wrapped document for every row class.
A cursor on a long row keeps its byte: when wrap turns on, a provisional cursor becomes pending until the scan reaches it.

---

## Cursor State Machine (Long Rows)

A cursor on a long row is a byte position plus a column, and the byte is the truth.

**RESOLVED:**
The byte and the column are both exact.

**PROVISIONAL:**
The byte is exact, but the column is an estimate because the scan has not reached it.
The cursor still moves with left, right, word, home and end.
In no-wrap mode the row is drawn from a byte anchor until the column is exact.

**PENDING:**
A deferred operation or a wrap-mode jump waits for the scan.
The widget shows `JumpProgress` and Escape cancels.
While pending, every new operation is `IGNORED`; only a jump to a byte retargets.

**Start state:**
A machine starts `RESOLVED` when the column of its byte is exact, else `PROVISIONAL` at that byte.

**Transitions:**
- A jump to a byte with an exact column gives `RESOLVED`.
- A `RESOLVED` jump beyond the frontier gives `PROVISIONAL` without wrap and `PENDING` with wrap.
- Left, right, word, home and end move a `PROVISIONAL` cursor and stay `PROVISIONAL` unless the target column is exact.
- Up, down, page, select-exact, goto-column and wrap-toggle on a `PROVISIONAL` cursor defer: the machine becomes `PENDING` and the widget replays the operation after the cursor resolves.
- On a `RESOLVED` cursor these operations return `DONE` and the widget handles them exactly.
- `PENDING` becomes `RESOLVED` when the scan passes the target byte; a `PROVISIONAL` cursor resolves the same way.
- Turning wrap on makes a `PROVISIONAL` cursor `PENDING` on the same byte.

**Cancel:**
Cancelling a deferred operation keeps the provisional position.
Only a pending wrap jump to another byte restores the previous resolved anchor.

---

## Thread Model

Background scanning runs in daemon threads managed by `LineIndex` and `LongLineIndex`.

**Foreground gate (`nova_editor/core/foreground.py`):**
The widget calls `Foreground.touch()` on every key and mouse event.
A scan thread asks `pause_seconds()` between work pieces; if the UI was busy within the last 50 ms, the scan sleeps 1 ms before the next piece.
This hands the GIL to the UI without waiting for the 5 ms switch interval.

**Publishing to the UI:**
Scan callbacks run on the scan thread and call `post_message(events.Callback(...))`, not `call_from_thread`.
At most one such callback is outstanding; further progress is coalesced until the UI thread has handled it.
The UI thread then reconciles the cursor, refreshes sizes and posts `IndexProgress`, which is rate limited to 10 Hz.

**Shutdown:**
The UI thread never joins a scan.
`LazyDocument.close()` cancels every scan on the calling thread and starts a daemon closer thread.
The closer joins the scans and then closes the source; `wait_closed()` waits for it.
Cancelled long-row scans beyond the retired-list limit are joined on a daemon reaper thread.

**Save thread:**
A save runs on one daemon thread, `nova-save` (see "Streaming Save").
The `nova-save` thread also runs the in-place job; the redirect is computed there and applied on the UI thread (see "In-Place Save").
It reads and writes outside every lock and takes the document lock only for the plan of each chunk.
It posts its outcome with `post_message(events.Callback(...))`, like the scans, and the UI thread runs the terminal handler.
`LazyDocument.close()` waits for the save thread through its closer before it closes the source.

**Search thread:**
A search runs on one daemon thread per search, `nova-search` (see "Search").
It reads outside every lock and takes the document lock only for the plan of each window.
It reports progress and posts its outcome with `post_message(events.Callback(...))`, and the UI thread runs the terminal handler.
It is registered with `LazyDocument.join_on_close`, so `close` waits for it before the source is closed.
Unlike the save, it passes the `Foreground` gate and sleeps while the UI is busy.

**Poll thread:**
The external-change poll of `nova_edit` runs the `stat` calls on a worker thread and applies the result on the UI thread (see "External Changes").

---

## Performance (measured)

All numbers in this section were measured earlier in the project, on earlier code: before the status line, the footer, the quit flow and the wrap-on `ctrl+end` fix existed.
They describe the widget and the core on the reference files, not the final app.
Machine: Intel Core i5-14600K, 62 GiB RAM, Linux 7.0.0-28-generic, Python 3.12, Textual 8.2.8, rich 14.2.0.
Files: `normal-5g.txt` (5,368,709,120 bytes) and `longline-200m.txt` (209,715,200 bytes, one row), generated by the harness `uv run python -m tools.measure_view ...`.
Unless a line says otherwise the cache is warm and the test used the widget without the app.
The numbers that were not measured on the final code are listed in "Unverified claims".

**First screen (open):**
Warm median 148.8 ms for the 5 GB file and 211.1 ms for the 200 MB line (7 runs); cold median 163.3 ms and 274.9 ms (5 runs).
The first screen appears before indexing finishes.

**Memory while viewing:**
Maximum `RssAnon` of a scripted session (open, wait for indexing, 300 page downs, jump to the end, 50 page ups), median of 3 runs: 44.2 MiB (5 GB, wrap off), 51.6 MiB (5 GB, wrap on), 43.0 MiB (200 MB line, wrap off), 47.5 MiB (200 MB line, wrap on).

**Step latency while viewing (direct key injection, 450 steps per cell):**
- 5 GB file, during and after indexing, wrap off and on: median 15 to 16 ms (the 60 Hz render cadence), 2 ms for home and end after indexing; maximum 44.6 ms; 0 steps over 50 ms out of about 12,000.
- 200 MB line at column 100,000,000, wrap off: maximum 39.1 ms; 0 steps over 50 ms out of about 5,800.
- 200 MB line, wrap on: median 16 ms; 6 of about 6,500 steps were over 50 ms (52, 51, 64, 61, 52 and 58 ms); see "Unverified claims".
- A jump to column 100,000,000 before the long scan completes: median 2.8 ms (maximum 8.8 ms) with wrap off and 13.8 ms (maximum 31.2 ms) with wrap on.

**Thresholds:**

| Threshold | Measurement | Value chosen |
|---|---|---|
| Syntax highlighting limit | First screen with tree-sitter highlighting: 97.6 ms (64 KiB), 221 ms (256 KiB), 790 ms (1 MiB), 3.12 s (4 MiB), 13.4 s (16 MiB) | 1 MiB (`highlight_limit`) |
| Word-wrap limit | Word wrap of one row at width 113: 0.22 ms (4 KiB), 0.90 ms (16 KiB), 3.55 ms (64 KiB), 15.4 ms (256 KiB), 61.6 ms (1 MiB) | 64 KiB (`word_wrap_limit`) |
| Long-row threshold | Render with whole-row decode: 5.7 ms (256 KiB), 21.4 ms (1 MiB), 74 ms (4 MiB); windowed render: 2.4 ms, 6.2 ms, 21.5 ms | 1 MiB (`long_row_threshold`) |
| Small-file limit | First screen of the former eager path against the lazy path: 18 and 34 ms (64 KiB), 45 and 36 ms (256 KiB), 139 and 37 ms (1 MiB), 680 and 44 ms (4 MiB) | 1 MiB (`SMALL_FILE_LIMIT`) |

The eager path of the small-file row no longer exists.

**Editing memory:**
Maximum `RssAnon` over the session select, delete of 1,000,000,000 bytes, undo, redo, copy, paste, undo with window verification: 40.0 MiB (5 GB, wrap off), 40.7 MiB (5 GB, wrap on), 48.0 MiB (200 MB line, wrap off), 48.4 MiB (200 MB line, wrap on).
1,000 scattered edits in the 200 MB row peaked at 112.7 MiB (after Enter at column 100,000,000) and left 57 MiB; the 5 GB file stayed at 53.1 MiB.
The delete of 1,000,000,000 bytes took 7.8 to 14.6 ms with wrap off and 11.8 to 12.7 ms with wrap on, on the earlier per-piece delete over a document with few pieces; the bulk delete is not measured.

**Pieces and records (synthetic document, 10^6 pieces):**
- A piece costs 98.2 bytes by `tracemalloc` and 99.4 bytes by `RssAnon`.
- One splice takes 0.250 ms (insert) and 0.190 ms (delete) at the median, and 0.341 ms and 0.271 ms at p95.
  From 1,000 to 1,000,000 pieces the insert grew from 0.130 to 0.250 ms.
- One `row_range` takes 0.115 ms at the median.
- An undo record costs about 1.0 to 2.3 KB: 15.2 bytes per coalesced keystroke (1,515.8 bytes per record of 100 keystrokes), 977.1 bytes for a paste, 1,306.2 bytes for a delete and 2,256.0 bytes for a backspace run.

**Edit latency (direct injection, 450 steps per cell):**
- 5 GB file after indexing, at the end: median 3.9 to 6.8 ms, maximum 37.6 ms (typing, wrap on); 0 steps over 50 ms out of 8,100.
- 200 MB line after the long-row scan, column 100,000,000: median 5.8 to 14.4 ms, maximum 46.6 ms (Enter); 0 steps over 50 ms.
- While indexing, on rows the scan already covered: 1 step over 50 ms out of 7,200 (54.4 ms, Backspace, wrap on, 200 MB line, 10.2 ms of it a garbage collection).
- After 1,000 scattered edits: 0 steps over 50 ms; maximum 44.0 ms (5 GB file) and 46.4 ms (200 MB line).
- Undo took 2.6 to 16.1 ms and redo 5.2 to 11.6 ms.

**Clipboard cap:**
Copy plus terminal write, p95 over three runs: 2 MiB at most 14.1 ms, 3 MiB up to 19.8 ms, 4 MiB up to 32.1 ms.

**Save (5 GB file with 1,000 scattered edits, a 1,000,000,003-byte delete and a 100,000,114-byte paste, saved length 4,468,710,231 bytes):**
- Save time 7.4 to 7.5 s on the final measured code (7,402, 7,543 and 7,501 ms), 595 to 600 MiB/s, 66 to 67 progress messages.
- Session `RssAnon` 88.2 MiB maximum.
- `apply_rebase` 0.22 to 0.32 ms; windows verified before and after the rebase with no mismatch.
- Building the stream index costs about 70 percent of the write throughput (about 560 MiB/s against 1,750 to 2,000 MiB/s without it), and no step latency.
- Steps during the save: 1,352 steps (wrap on and off), 0 over 50 ms, maximum 30.2 ms; 8,659 idle steps, 0 over 50 ms.
- Cancel at 50 percent: about 3 ms from the request to the terminal message, target unchanged, no temp file left.
- A save of the 200 MB line over a copy took 128 ms, with `apply_rebase` 2.29 ms; the cursor stayed `RESOLVED`, and typing one character after the save took 6.99 ms.
- `apply_rebase` with 8 cached long indexes: 1.13 to 1.75 ms for 1 to 10,000 undo records.
  `prepare_rebase` on the save thread took 213 ms for 1,000 records and 1,619 ms for 10,000 records (first matrix).
- The defaults of 1 MiB chunk and `fsync` every 256 MiB were chosen from a sweep: 4 MiB chunks were slower and used more memory.

**Search (5 GB file, full-circle miss, warm cache):**

| Case | Result |
|---|---|
| Case-sensitive (find tier) | Median 1.37 s, about 3.9 GB/s, 12 to 14 progress messages |
| Ignore case, needle with a literal prefix | 1.6 s, 3.3 GB/s; backward 2.7 s, 2.0 GB/s |
| Ignore case, first character with variants (pattern tier) | 12.8 s, 419 MB/s |
| Generated ASCII 1 GiB (stand-in), ignore case (ascii tier) | Median 0.514 s, about 2.1 GB/s |
| Generated non-ASCII 1 GiB (stand-in), pattern tier | 430 to 435 MB/s; with a line break in the needle 400 MB/s |
| Match in the first block, to the terminal message | 1.4 to 2.0 ms |
| Match in the last block | 1.87 to 2.0 s (it scans the file) |
| Cancel at 50 percent, to the terminal message | 0.33 to 0.51 ms |
| Memory, 5 GB search | `RssAnon` maximum 40.1 MiB, increase over the baseline at most 0.027 MiB |
| 5 GB edited text (1,000 edits, 100 MB paste, needle across a piece boundary) | Found at the right offsets, 1.49 s and 0.79 s, `RssAnon` maximum 50.4 MiB |
| 200 MB line, marker at column 100,000,000 | Selected exactly, 1.87 and 2.05 ms from result to selection (wrap on and off) |
| Long index resolves byte 100,000,000 / 199,000,000 | 1.09 s / 2.19 s |

The real 5 GB file is not pure ASCII (41 of 41 sampled windows contain a byte above 0x7F), so case-insensitive search of it runs the pattern tier in every window; the ascii tier is measured on the generated stand-in only.
UI steps during a search on the 5 GB file stayed under 50 ms with wrap off: maximum 36.6 ms case-sensitive, 22.96 ms for the default needle ignoring case and 30.19 ms for the pattern tier.
On the 200 MB line the steps during the search peaked at 28.8 ms.
The chunk sweep (one run each) measured 2.9, 3.6 and 4.4 GB/s for the find tier and 404, 425 and 422 MB/s for the pattern tier at 64 KiB, 256 KiB and 1 MiB.
The longest UI step was 12.6 to 18.5 ms, and the constant stays 256 KiB.
The fold table has 1,424 classes and 2,878 entries, the largest class has 4 members, and the first non-ASCII use builds it in 89 to 98 ms and about 268 KiB.

**Wrap measurements:**
The wrap-off numbers above hold for wrap off.
With wrap on, the earlier code measured 360 to 480 ms for the first `ctrl+end` of a process on the 5 GB file (359 to 378 ms with no search at all, and 2 to 5 ms for the second); that is the step that the stale-height refresh targets (see "Wrap Semantics").

**Harness:**
`uv run python -m tools.measure_view` has the subcommands `first-screen`, `memory`, `latency`, `jump`, `oracle`, `calllog`, `sweep-yield`, `thresholds`, `summarise`, `edit-memory`, `verify`, `edit-latency`, `edit-scatter`, `segments`, `pieces`, `undo-record` and `clipboard`.
Four more subcommands exist: `first-end` (the first `ctrl+end`, `ctrl+home`, a second `ctrl+end` and two gotos in a fresh process), `app-latency` (the step latency in the real `nova_edit` app with its status line and footer), `wrap-blocks` (the time of `wrap_range` and `RssAnon` for a number of measured blocks) and `reload` (the time of `reload()`, warm and after dropping the page cache).
Some subcommands take options: `pieces --delete-pieces` (pieces removed by one splice) and `pieces --checkpoints` (checkpoints of a long-row index whose splice and adopt are timed), `save-fulldisk --real-error efbig` (a real `EFBIG` through `RLIMIT_FSIZE`), and `latency --instrument` and `latency --no-pilot` (per-step garbage collection and segment times, and no Pilot phase).
These scenarios exist and are covered by smoke tests, and no results from them are quoted in this page (they are not part of any number here).
The search subcommands are `search-5g`, `search-latency`, `search-cancel`, `search-edited`, `search-longline`, `search-sweep`, `search-gen` and `search-fold`.
The save subcommands are `save-5g`, `save-latency`, `save-sweep`, `save-longline`, `save-retention`, `save-records`, `save-cancel` and `save-fulldisk`.
See `src/tools/measure_view.py` for usage.

---

## Known Limits

| Limit | Cause | Bound | Where measured |
|---|---|---|---|
| Text edits refused at unresolved rows | The text API needs a row and column; the scan has not reached the position | Until the scan covers it; byte edits (`LazyDocument.splice_bytes`, undo and redo) are accepted at any offset | Tests |
| Rows after a blind byte edit | The first unknown piece limits the answerable rows | Row count is a lower bound and line numbers after the edit are unavailable until the scan fills the piece in | Tests (`test_lazy_byte_edit.py`) |
| Syntax highlighting after a blind byte edit | The syntax mirror cannot follow an edit without rows | The mirror is dropped by every blind byte edit, so any attached mirror is lost (a document has a mirror only up to `highlight_limit` bytes, default 1 MiB) | Test `test_blind_edit_detaches_the_syntax_mirror` (R7) |
| Unknown pieces of a replaced original are never filled | A save replaces the original; the old index is not continued | Rows through those pieces stay unavailable; bytes are exact | Test in `test_rebase_unknown.py` (R4) |
| Cursor after a blind paste | The pasted unscanned bytes make the rows from the edit row on unresolved | The cursor is parked on the last resolved row and the byte jump completes when the scan arrives; navigation stops on the last resolved row; a paste of such content whose selection reaches row 0 is refused; with no resolved row at all (a hex edit at offset 0) the cursor waits at (0, 0) and keys are ignored | Tests (`test_hex_clipboard_unscanned.py`) |
| `EditResult.end_location` of a byte edit | A blind edit has no row | Meaningless for `splice_bytes` offsets the index cannot resolve; callers in byte mode ignore it (R6) | Not tested |
| `complete` lags after the scan ends | The fill handles 64 pieces per call | `complete` stays false for a few calls until the fill finishes | Test `test_fill_is_batched` |
| Tab stops in edited rows over 1 MiB | Splice shifts checkpoints by the width delta only | `abs(stale - exact) < tab width` | Test `test_tab_alignment_behind_an_edit_is_kept_from_before_the_edit` |
| Mixed line endings show the first style | No per-row counting in the scan | Display only; bytes are never changed | Unmeasured by design |
| `text` above 8 MiB is `""` | Reading costs O(size) | `TEXT_LIMIT` = 8 MiB | Not applicable |
| Memory per piece | `Piece` object and tree nodes | About 99 bytes against the 80-byte design target | Measured on earlier code (98.2 and 99.4 bytes) |
| `wrap_range` is O(measured blocks) | Measured blocks are never evicted | Grows with the number of blocks scrolled through | Unmeasured |
| `LongLineIndex` adopt and splice copy the checkpoints | Both copy the checkpoint arrays of the row | Grows with the number of checkpoints | Not measured at scale; only the 200 MB line was measured |
| `apply_rebase` lock time grows with cached long indexes | It rebases every cached long-row index under the document lock | Grows with the number of cached long-row indexes | 1.13 to 1.75 ms with 8 cached indexes, 2.29 ms on the 200 MB line, measured on earlier code |
| Widget save has no `Foreground` gate | The save thread does not give way to the UI | No step over 50 ms during a measured 5 GB save | Measured on earlier code |
| `reload()` waits on the UI thread | It waits for row 0 of the new document | At most 1 s (`_FIRST_ROW_WAIT`) | Unmeasured |
| ENOSPC proven by injection | No privileges for a real full disk | Fault injection plus a real EFBIG error | Tests |
| 255 generations | `Piece.src` has 8 generation bits | A save that needs a 256th clears the undo history | Test with `MAX_GENERATION` lowered |
| Add store shrinks only at a save | Undo and clipboard may reference added bytes | Grows with typed and pasted text | Not applicable |
| Hard links, owner, group, ACLs, xattrs | A save creates a new inode | Only permission bits are restored | Not applicable |
| Retained generation keeps disk space | The old file stays open for undo | Until close or history clear | Measured on earlier code |
| Edits locked during a save | Pieces name the file being replaced | For the length of the save | Not applicable |
| `kill -9` leaves a temp file | `atexit` cannot run | One `.name.xxxx.tmp` file | Not applicable |
| `stat` on a hung mount | `save` checks the path on the UI thread | Until the mount answers | Not applicable |
| Search needle size | Pattern tier cost | 1 MiB plain, 4,096 characters for the pattern tier | Not applicable |
| Search is literal | By design | No regular expressions, whole word or replace | Not applicable |
| Hex view drag and narrow layout | The drag has no auto-scroll and the row layout needs 45 columns for offsets of up to 8 digits | A drag does not auto-scroll, rows are cut below 45 columns (a file of 4 GiB or more has a wider offset column: 46 columns for the 50 GiB file) | Tests `widget/test_hex_view.py::test_wider_and_narrower_terminals_change_the_byte_count` and `test_drag_forward_and_backward_selects_the_inclusive_range`; the missing auto-scroll and the 45-column cut are not tested explicitly |
| Hex drag over the offset column, a gap or a `\|` mark | `_hit` returns no byte there | The end of a drag freezes while the pointer is over such a cell on a row that holds bytes or on the end row, and follows again on the next byte; below the last row the end-of-document position wins | Not tested |
| Hex Shift+Up, Shift+Down and Shift+End stop at the row | The target is clamped to the row: with no selection, Shift+Up on the first row and Shift+Down on the last row do nothing; with a selection the cursor keeps its column on that row; Shift+End on a full row stops the cursor on its last byte, and the half-open selection does not include it | The selection does not reach the edge of the document; use Shift+Ctrl+Home and Shift+Ctrl+End | The row-wise moves are tested (`test_shift_down_end_pagedown_and_ctrl_shift_end`); the cases at the first and last row are not |
| A failing first write is reported as a plain failure | The first `pwrite` that raises may already have written bytes | `partial` is false and the message does not say "partially patched"; the patched ranges stay and a second Save rewrites them | Test `test_first_pwrite_error_is_plain` (`tests/nova_editor/core/test_inplace_job.py`) |
| A hex, text, hex switch before the scan arrives loses a pending text goto | The switch to the hex view cancels a pending jump (see "Switching") | The goto is lost; repeat it | The cancel on the first switch is tested (`test_toggle_during_a_pending_goto_leaves_no_pending_progress`); the three-step sequence is not |
| A same-size external change during an in-place write is not detected | The own `pwrite` changes the mtime, so the change check compares the size only while the patch window is open | A change that keeps the size and happens in the write window goes unnoticed | The patch window is tested at source level (`core/test_source_overlay.py`, `core/test_source_patch_race.py`); a same-size foreign change in the window is not |
| The read overlay and the patched ranges stay after a failed in-place save | The overlay serves the pre-patch bytes of the ranges and is not removed on a rollback | They stay until a streaming save, a reload or the close | Test `test_abort_patch_keeps_the_overlay_and_restores_the_full_check` (`core/test_source_overlay.py`); the view after a failed save is not tested |
| Hex on non-local files is tested only against a stub | The editor works on a local copy of the remote file | Not tested against real SSH servers, Azure, nested archives, huge remote files or change detection on a slow file system | The local-copy path is tested with local files and mocks, and `tests/integration/ssh/test_ssh_editor_hex.py` runs against a local stub SFTP server |
| Hex typing beyond the scanned part | An edit whose removed or inserted content holds unknown pieces may contain a break, so it always ends its batch | One undo step per digit there; bytes are exact | Tests `document/test_hex_edit.py::test_unknown_content_blocks_merging` and `widget/test_hex_edit.py::test_typing_works_before_the_scan_has_reached_the_position` |
| Huge selection copy, cut and delete in hex | `content_between` and the edit read the break-free tail of the range (`tail_chars_of`) on the UI thread | Unbounded for a huge selection without line breaks; Select All alone reads nothing | Not measured |
| Hex copy during a save | A copy during a save keeps no internal record (as in the text view) | A later paste parses the system text | Test `test_a_copy_made_during_an_in_place_save_is_not_recorded` (`test_hex_clipboard_inplace.py`) |
| Text view gives no sign of a stranded cursor (no message is shown) | A hex edit or paste at offset 0 leaves no resolved row in the text view | No message is shown and no bell rings; movement keys and clicks in the text view change nothing until the line scan reaches the first rows; the bytes are exact | Test `test_keys_and_clicks_with_no_resolved_row_change_nothing_and_do_not_raise` |
| The open row cannot be reached in the text view | The row at the end of the scanned part cannot be read | The text cursor stays on the row before it until the scan passes it | Tests `test_open_row_is_unavailable_but_earlier_rows_resolve` and `test_navigation_at_the_scan_frontier_of_an_unedited_document_stays_on_resolved_rows` |
| A hex needle can cut a character or a CR LF pair | A hex needle matches bytes | By design; the hex view selects the bytes exactly, the text view maps each end to a character | Matcher level: `test_a_needle_that_splits_a_utf8_character_or_crlf_matches` (`tests/nova_editor/core/test_search_bytes.py`); the text-view mapping of the ends is not tested |
| A plain number is rejected in the hex Go to | A plain number is a line number and the hex view has no lines | By design; `@N` takes a decimal offset | Test `test_a_plain_number_in_the_hex_view_is_rejected_with_the_line_message` |
| The hint bar lists Wrap Mode in the hex view | `HintBar` does not follow `Action.enabled` | Cosmetic; `F10 Wrap Mode` stays in the bar and does nothing | The menu state only (`test_the_two_items_are_disabled_in_hex_and_enabled_in_text`) |
| The line scan runs under the hex view | A huge binary file starts its scan at open, because the text view may be opened later | The index grows with the number of rows found; the hex view never waits for it | Measured on 2026-10-13: with the scan on, operation samples stay at or below 29.5 ms and first-visit samples reach 32.6 ms (50 GiB); the scan costs on 50 GiB a 95th percentile of 15.7 to 23.8 ms and a one-byte-edit median of 5.2 ms against about 2 ms on 1 GiB; see "Budget (REQ-21)" |
| The in-place save is not atomic | The write patches the file in place | A crash, a power loss or a full disk can leave the file partially patched; save again or use Save As | Tests `test_write_error_after_first_range_is_partial` and `test_save_after_partial_failure_succeeds_and_file_equals_document` |
| The in-place save cannot open busy files | The kernel refuses to open the file for writing | `ETXTBSY`, `EACCES`, `EPERM` and `EROFS` fail at stage `prepare`; Save As works | Tests `test_etxtbsy_is_plain_failure_with_errno_text` and `test_unwritable_file_fails_before_any_write_with_read_only_message` (both `core/test_inplace_job.py`); `EPERM` and `EROFS` are not tested separately |
| Repeat saves rewrite earlier patches | No tracker of clean ranges | Proportional to the bytes edited or patched so far, never to the file size | The rewrite of a patched range is tested by `test_second_save_after_undo_restores_original_bytes`; the cost bound (proportional to the bytes edited) is not tested |
| Unverified claims | The final benchmarks were skipped | Five items | Unmeasured on the final code |

### Hex Editing

- **One undo step per digit beyond the scan.**
  Typing over bytes that the scan has not reached removes unknown pieces; such an entry may contain a break and never joins a batch.
  The result is correct, only finer than the 2 s grouping.
- **Huge selections.**
  Copy, cut and Delete of a selection read the break-free tail of the range on the UI thread (`tail_chars_of`); a break-free selection of tens of gigabytes reads all of it.
  REQ-14, REQ-15 and REQ-21 do not bound this.
  Select All reads nothing.
- **Copy during a save.**
  The record is dropped while a save runs, as in the text view; the internal copy is lost and a paste parses the system text.
- **Stranded text view.**
  When a hex edit or paste at offset 0 leaves no resolved row in the text view, movement keys and clicks in the text view change nothing until the line scan reaches the first rows.
  No message or bell is shown; the cursor just stops.
  The bytes are exact.
- **The open row.**
  In a partially scanned document the last scanned row is the open row.
  The text cursor cannot be moved onto it and stays on the row before it until the scan passes it.
  No message or bell is shown; the keys and clicks change nothing and the cursor just stops.
- **A hex needle can cut a character or a CR LF pair.**
  A hex search needle matches bytes, so a match may start or end inside a multi-byte character or between CR and LF.
  The hex view selects the bytes exactly.
  The text view maps each end of the match to the character that holds its byte, and an end inside a line break lands at the end of the row, so a match that covers only part of a character or line break may select less than the bytes or nothing.
  Found is still shown.
- **A plain number is rejected in the hex Go to.**
  A plain number is a line number and the hex view has no lines, so the popup rejects it with a message instead of reading it as a decimal offset.
  Use `@N` for a decimal offset.
- **The hint bar lists Wrap Mode in the hex view.**
  `HintBar` does not follow `Action.enabled`, so `F10 Wrap Mode` stays in the bar while the hex view is shown and does nothing.
- **The line scan runs under the hex view.**
  A huge binary file starts its line scan in the background at open, because the text view may be opened later.
  The hex view never waits for it, but the scan reads the whole file and its index grows with the number of rows it finds.
- **The in-place save.**
  It is not atomic, cannot open busy files and rewrites earlier patches on a repeat save; see "The In-Place Save Is Not Atomic", "In-Place Save Cannot Open Busy Files" and "Repeat Saves Rewrite Earlier Patches".
- **REQ-12 reading.**
  A digit after Ctrl+End appends a byte (I9), it does not overwrite the old last byte.

### Unverified claims

The final performance benchmarks were skipped by owner decision.
No step-latency measurement exists for the final code of the app.
The hex view is the exception: it is measured on the final code, see "Budget (REQ-21)".
The open of `NovaEditApp` on a hex file was measured on the final code too: 31 to 64 ms on 1 GiB and 50 GiB, cold and warm.
The following five items are UNMEASURED on the final code and must not be read as met:

1. **The wrap-on first `ctrl+end` fix.**
   A design probe took the step from 398 ms to about 10 ms, and a hermetic test passes (see "Wrap Semantics").
   It was not measured on the 5 GB file with the final code.
2. **The `RssAnon` rise with wrap on.**
   An earlier wrap-on latency matrix rose by about 9.2 MiB, above the 8 MiB search budget of the design.
   The rise was neither attributed nor measured again.
   It was seen only in runs that contained the slow first `ctrl+end`.
   The 200 MB limit holds with a wide margin in every case that was measured.
3. **The isolated 50 to 60 ms steps.**
   Isolated steps of 50 to 64 ms appeared with wrap on in earlier latency matrices (a 53.6 ms `up` during a search, a 54.4 ms Backspace, and the six steps on the 200 MB line listed above).
   Garbage collection explained part of one of them.
   They were not measured again and not attributed.
4. **The app-level latency of `nova_edit`.**
   Every latency number above was measured on the widget without the status line and the footer.
   The step latency of the real app with both, in both wrap modes, is not measured.
   The design target that `cursor_byte_offset`, which the status line reads on its timer, stays under 2 ms is not measured either.
5. **The bulk-delete target.**
   The design target is 10,000 pieces deleted in under 20 ms.
   The bulk delete is implemented and tested for correctness and call count only.
   The bulk form exists because the earlier delete removed pieces one at a time, so its cost grew with the number of pieces in the range.

Every number in "Performance (measured)" not named here is measured, on earlier code.

### Edits Refused at Unresolved Positions

An edit, undo, redo, cut or copy that needs a position that is not exactly resolved is refused and changes nothing.
Unresolved means that the cursor of a long row is provisional or pending, that a selection end lies beyond the scanned part of a long row, or that the row is not scanned yet.
The user hears the terminal bell and sees a warning notification.
Its text is `Edit refused: <reason>. It works once indexing reaches the position.`
The reason names the cause, for example "the cursor position in this long line is not indexed yet" or "column N of long row R is not resolved yet".
The widget also posts `EditRefused(reason)`.
The wait lasts until the scan covers the position: after the line index for a row that is not scanned yet, and after the long-row scan for a column inside a long row.
After that the same key works.
An edit at a position that the scan has already passed is not refused for this reason.
The edit requirements were measured at resolved positions: after indexing on the 5 GB file and after the long-row scan on the 200 MB line.

### Long Rows Before the Scan Has Finished

A provisional window assumes tab phase 0 at its left edge, so tabs may shift when the cursor resolves.
Word moves on an unresolved row are a fixed 8 characters.
`select_line` does nothing while the row length is unknown.
`select_all` selects up to the last reachable row while the scan runs, because the open row cannot be read, and the whole document once the scan is complete; the partly scanned case is pinned by `test_select_all_on_a_partly_scanned_document`.
Mouse clicks on a long row beyond the scanned frontier are ignored, and so are clicks on a provisional row without wrap.

### Tab Stops in Edited Rows Over 1 MiB

After an edit inside a long row (above `long_row_threshold`, 1 MiB), the display columns of the text behind the edit keep the tab alignment they had before the edit.
When the edit changes the display width by an amount that is not a multiple of the tab width, and tabs follow the edit, those columns can be off by less than the tab width until the file is reopened.
The bound is `abs(stale - exact) < tab width`, and the test `test_tab_alignment_behind_an_edit_is_kept_from_before_the_edit` in `tests/nova_editor/document/test_lazy_long_edit.py` pins it: columns up to the edit are exact, columns behind it differ from the exact value by less than a tab, and a reopened document is exact.
A width change by a multiple of the tab width keeps tabs exact (`test_a_width_change_by_a_multiple_of_the_tab_width_keeps_tabs_exact`).
Short and medium rows are always exact.
An edit that rebuilds the index of the row (see "Long Rows After Edits") measures the row again and is exact once the scan has passed it.
Bytes, saved content and cursor byte offsets are exact.

### Mixed Line Endings Show the First Style

`line_ending` and the status line show the style of the first terminator of the document.
A file with mixed endings is shown with one style, and new line breaks use the terminator of the row that holds the insertion point.
No mixed-ending detection exists, because it needs a counter in the scan loop.
The bytes are never changed.

### Memory per Piece

A piece costs about 99 bytes in a tree of 10^6 pieces, against a design target of below 80 bytes.
The tree stores 37 bytes per leaf slot; the rest is the `Piece` object and the tree nodes.
10^6 pieces cost about 99 MB, inside the 200 MB limit but not negligible.
The earlier evidence matrices never exceeded 2,006 pieces.

### `wrap_range` Is O(Measured Blocks)

`LazyWrappedDocument.wrap_range` runs after every edit and walks the measured blocks (it sums over all of them and drops those from the edit on).
Blocks are measured as the user scrolls and are never evicted, so the cost grows with the number of blocks scrolled through.
The cost and the memory slope per block are not measured.

### `LongLineIndex` Adopt and Splice Grow with the Checkpoints

`LongLineIndex.spliced` and the adopt step copy the checkpoint arrays of the row, so their cost is proportional to the number of checkpoints behind the edit.
A longer row or a smaller checkpoint step means more checkpoints.
Only the 200 MB line was measured, and the cost at a much larger number of checkpoints is not measured.

### `apply_rebase` Lock Time Grows with the Cached Long Indexes

`apply_rebase` rebases every cached long-row index while it holds the document lock on the UI thread.
The measured time was 1.13 to 1.75 ms with 8 cached indexes for 1 to 10,000 records requested, and 2.29 ms on the 200 MB line.
Those numbers are from earlier code, and the time grows with the number of cached long-row indexes.

### The Widget Save Has No `Foreground` Gate

`SaveJob` accepts a `Foreground` gate, but the widget passes none.
The measured step latency during a 5 GB save was at most 30.2 ms, so the UI thread was not starved on the earlier code.
That matrix was not repeated after the last small save fixes.
If a step over 50 ms is traced to the save thread, the gate exists in `core/foreground.py`.

### `reload()` Can Wait on the UI Thread

`reload()` blocks the UI thread until the scan has resolved row 0 of the new document, bounded by `_FIRST_ROW_WAIT` (1 second).
In practice the first block resolves in milliseconds, but a cold cache or a hung mount can use the whole second.
The time of `reload()` on the reference files is not measured.
A deferred swap would remove the wait and needs a larger rework.

### Full Disk Is Proven by Injection and a Real EFBIG

A real `ENOSPC` cannot be produced here without privileges (an unprivileged mount namespace is not permitted).
The full-disk path is proven by fault injection: `ENOSPC` through `SaveIo.write` at 50 percent of a 5 GB edited save fails with stage `write` and errno 28, the target is unchanged and the temp file is removed.
Failure-injection tests cover every write call, `fallocate`, `fsync`, `fchmod`, `replace` and `mkstemp`.
A real kernel write error is tested too: `test_a_real_efbig_leaves_the_original_removes_the_temp_file_and_shows_the_error` in `tests/nova_editor/test_widget_save_efbig.py` runs a child process with `RLIMIT_FSIZE` below the output size and `SIGXFSZ` ignored, so the write fails with `EFBIG` through the real widget save.
It asserts that the original is unchanged, the temp file is gone and the error is shown.
The injection tests are in `tests/nova_editor/core/test_save_failure.py`.

### 255 Generations

At most 255 legacy generations exist per document (`MAX_GENERATION`).
A save that needs another one clears the undo history and the clipboard record, and shows "Undo history cleared: too many saves with large deletions."
This is the only case where a save drops undo.
255 saves of a large file are not practical, so the path is tested with the constant lowered: `test_at_the_last_generation_the_history_is_cleared_and_the_old_files_are_released` in `tests/nova_editor/document/test_save_rebase.py` sets `MAX_GENERATION` to 1 (and `UNDO_COPY_LIMIT` to 0) through `monkeypatch`.
`tests/nova_editor/core/test_rebase.py` asserts that the real constant is 255.

### Approximate End Column After a UTF-8 Merge

When an edit joins bytes into new characters (for example an inserted continuation byte next to a lead byte), `LazyDocument._relocate` decodes the row up to the end of the edit to find the end location.
It does so only when that stretch is at most `RELOCATE_LIMIT` (256 KiB), or when the long index of the edited row gives a character boundary close to the edit.
In other cases the end column is approximate and can be off by the characters that merged with the neighbours.
The text itself is exact; only the cursor column after such an edit is affected.

### The Add Store Shrinks Only at a Save

Bytes that were typed or pasted stay in the add store until the next save, even after undo or delete.
The history and the internal clipboard may still reference them.
A save rebases the add store: typed text that is in the file becomes part of the file, and only orphans are copied into the fresh store (see "Undo Across Saves").
Between saves memory grows with typed and pasted text, and with the copies of overwritten original bytes that an in-place save keeps.
Those copies stay in the add store and in the read overlay until a streaming save, a reload or the close.

### `text` Above 8 MiB

`NovaTextArea.text` returns `""` for a document above `TEXT_LIMIT` (8 MiB), and `LazyDocument.read_all(limit)` raises `WholeLineAccess` there.
Reading `text` costs O(size), so the property never decodes a large document.
Code that needs a part of a large document uses `get_text_range` or the capability methods.
The streaming save does not use `text` and has no size limit.

### Hard Links, Owner, Group, ACLs and Xattrs

A streaming save creates a new inode and replaces the target, so a second hard link keeps the old content.
The owner, the group, ACLs and extended attributes of the target are not copied to the new file.
Only the permission bits are restored, with `fchmod`.
These statements hold for the streaming save; the in-place save writes into the same inode and keeps all of them.

### The Retained Generation Keeps Disk Space

When a save has more than `UNDO_COPY_LIMIT` (8 MiB) of orphan bytes, the old file stays open as a legacy generation.
Its disk space stays allocated, although the file is unlinked, until the document closes or the history is cleared.
A save that needs more than 255 generations clears the history instead.
Typical sessions never reach either case.

### Edits Are Locked During a Save

Typing, deleting, pasting, undo and redo are refused for the length of a save, with the reason `saving`.
The notification text is the generic one of an edit refusal.
Cursor, selection, scrolling and goto keep working, and the lock is lifted on every outcome.

### `kill -9` Can Leave a Temp File

A killed process cannot run the `atexit` hook, so a `.name.xxxx.tmp` file can stay next to the target.
The original is intact, because the replace has not happened.
A normal exit, a failure and a cancel remove the temp file.

### A Save After an In-Place Change

When the file was changed in place (`MODIFIED` or `TRUNCATED`) and the user confirms the overwrite, the unchanged parts of the document are read from the file as it is now.
Bytes that were rewritten in place therefore appear in the saved file.
A truncation that removed needed bytes fails the save.

### The In-Place Save Is Not Atomic

The in-place write is non-atomic: a crash, a power loss or a full disk during the write can leave the file partially patched.
The editor reports that the file may now be partially patched, keeps the edits and stays modified.
If the first write call itself raises, the failure is plain and the message does not say so (see "Closing During an In-Place Save" and the Known Limits).
A save again rewrites the write set, and Save As writes a safe copy.

### In-Place Save Cannot Open Busy Files

A file that the kernel refuses to open for writing fails the in-place save at stage `prepare` with the errno text: `ETXTBSY` for a running executable, and `EACCES`, `EPERM` or `EROFS` (reported as "read-only file") for a file that refuses `O_WRONLY`.
Save As works there.
The streaming save replaces the file instead of opening it, so it would have worked for `ETXTBSY`; a file without write permission fails there too.

### Repeat Saves Rewrite Earlier Patches

A repeat save writes every dirty range again, including the ranges that an earlier in-place save patched, because the file holds other bytes there than the original did.
The cost is proportional to the bytes edited or patched so far, never to the file size; a tracker of clean ranges is not built.

### Closing During an In-Place Save

An in-place save is cancelled by a cancel or a close only up to its commit, which comes after the overlay is installed and the descriptor was checked, right before the first `pwrite`.
After the commit a close posts `SaveFailed` with `partial` at once, and the writer completes the patch on its thread, because it holds the parts of its ranges; the source closes after it.
A first `pwrite` that raises may have written bytes: its ranges stay patched, so that a retry or a save of restored text rewrites them.
The streaming path has a short window between its last cancel check and the replace.

### `stat` on a Hung Mount

`save` checks the path on the UI thread before it starts the job, with one or two `stat` calls.
On a hung network mount this blocks the UI until the mount answers.
The periodic check of `nova_edit` runs on a worker thread and does not block.

### Non-Regular Files

`nova_edit` refuses to open a FIFO, a device or a directory, because opening a FIFO blocks.
A save refuses such a target at stage `prepare`.

### File Systems Without `fchmod`

`fchmod` that fails with `ENOTSUP` or `EOPNOTSUPP` is ignored, and the file keeps the mode `mkstemp` gave it (`0o600`).
Any other `fchmod` error fails the save at stage `flush`.
`posix_fallocate` is best effort and is skipped on file systems that do not support it.

### Search Limits

- **Case folding** is simple and one to one, so `ß` does not match `ss`, and `ẞ` matches only `ß` and itself.
  `İ` matches only itself, and `ı` matches only itself.
  There is no Unicode normalisation, so the NFC and NFD forms of a letter are different text.
  The tables follow the Unicode version of the running Python.
- **Edits cancel a search.**
  Any edit cancels a running search: typing, delete, paste, undo and redo.
  The edit is accepted at once, and `SearchCancelled` has the reason `text changed`.
  A save does not cancel a search, because the bytes and their offsets stay the same.
  `reload` and `load_text` cancel it with the reason `reloaded`, and `close` cancels it without a message.
  A result that arrives after an edit is dropped and never moves the cursor.
  An edit in the hex view cancels a running search too, and the message is `Search cancelled: text changed`.
- **The search is literal.**
  The needle is literal text.
  The byte pattern that the pattern tier compiles is an implementation detail built from escaped bytes.
  There are no regular expressions, no whole-word option and no replace.
- **Needle size.**
  A plain needle is limited to 1 MiB of bytes (`MAX_NEEDLE_BYTES`).
  A needle that needs the pattern tier (case-insensitive, or with a line break) is limited to 4,096 characters (`MAX_PATTERN_CHARS`).
  A longer needle raises `SearchError` before any thread starts, and the widget posts `SearchFailed`.
- **Pattern tier cap.**
  A unit that may use the pattern tier owns at most `PATTERN_WORK_BUDGET // token_count` bytes (budget 4,000,000, minimum 256 bytes), where `token_count` is the number of needle characters.
  The cap keeps a repetitive needle from holding the GIL for long in one `re.search` call.
  A long needle therefore reads smaller windows than `CHUNK`, and its throughput is not measured on the 5 GB file.
  A case-sensitive needle without a line break uses the plain `find` tier and is not cut.
- **Validation and compilation.**
  `SearchJob` validates the needle in its constructor, which the widget calls on the UI thread, so a needle that cannot be searched fails at once with `SearchFailed`.
  The compilation (the fold table and the regexes) runs on the search thread, at the start of `run`.
- **Search start in an unindexed long row.**
  In a long row whose index does not yet resolve the column, the exact byte of the column is unknown.
  The cursor end of the selection uses the anchor of the long cursor.
  A search whose start is the other end of the selection starts at column 0 of that row, because the exact byte needs the long-index scan.
- **A pending placement and a failing source.**
  A match that waits to be placed (beyond the frontier or in a long row) keeps the jump pending.
  When the source fails in that time, the pending search placement ends with `SearchFailed`, and the cursor and the selection stay unchanged.
- **Search in an unresolved long row.**
  A match in an unresolved part of a long row is selected only when the long index has resolved both ends.
  Until then the selection does not change, `JumpProgress` reports the long-index frontier, and Escape cancels.
  A goto shows a provisional cursor instead, but a selection with estimated columns would highlight the wrong characters.
- **Case-insensitive search of non-ASCII files** runs at the pattern-tier throughput: 419 MB/s on the 5 GB reference file when the needle starts with a character that has case variants.
- **Line breaks in a needle.**
  A line break in a needle matches exactly one document terminator (`\r\n`, `\n` or `\r`).
  A needle `\n` never selects half of a CRLF, and a needle `\r\n` also matches a lone LF or a lone CR.
  The Find popup of `nova_edit` takes one line, so a line break reaches the search only through the API.

---

## Testing

Tests are located under `tests/nova_editor/` and `tests/tools/`.

**Core layer:**
- `core/test_inplace_layout.py`, `core/test_piece_table_layout_iter.py` — the layout rule of the in-place save against a per-byte model, and the run iterator of the piece table.
- `core/test_source_overlay.py` — the read overlay of `PreadSource`, the size-only change check during a patch and the identity adopted at the end.
- `core/test_redirect.py` — `Redirect` and `map_references`: bytes and break facts unchanged, references moved off the copied ranges.
- `core/test_inplace_job.py` — `InPlaceJob` with failure injection through `SaveIo`: the order of the steps, cancel before and after the first write, partial failures, and `ETXTBSY`.
- `core/test_inplace_sparse.py` — a patch of a sparse file; it skips when the file system has no sparse files.
- `core/test_byte_source.py`, `core/test_line_index.py`, `core/test_line_index_budget.py`, `core/test_long_line_index.py` — sources and indexes, including property tests against reference implementations.
- `core/test_foreground.py`, `core/test_row_at_offset.py`, `core/test_text_width.py` — the foreground gate, `row_at_offset` and the width helpers.
- `core/test_piece_tree.py`, `core/test_add_store.py`, `core/test_piece_table.py`, `core/test_original_source.py`, `core/test_row_source.py`, `core/test_scan_now.py` — the piece table and its parts, fuzzed against plain `bytes` and a regular-expression split (`core/reference.py` holds the reference and the seeded `Rng`).
- `core/test_long_line_splice.py` — `LongLineIndex.spliced`, `resume` and `byte_to_char` against a fresh scan.
- `core/test_truncation.py`, `core/test_change_detection.py` — truncation in a subprocess and the change kinds.
- `core/test_row_scanner.py`, `core/test_line_index_from_scan.py` — `RowScanner` and `LineIndex.from_scan` against a fresh scan.
- `core/test_save_roundtrip.py`, `core/test_save_failure.py`, `core/test_save_cancel.py`, `core/test_save_targets.py`, `core/test_save_committed.py`, `core/test_save_order.py` — `SaveJob` output, failure injection through `SaveIo`, cancel, special targets and the committed state.
- `core/test_save_layout.py`, `core/test_rebase.py`, `core/test_piece_table_layout.py`, `core/test_long_line_rebased.py` — the layout, the translation, `layout_range` and `LongLineIndex.rebased`.
- `core/test_core_boundary.py` — the Textual import boundary (a plain subprocess import plus an AST scan).
- `core/test_casefold.py` — the fold, the variant classes and the static ASCII table against the full scan.
- `core/test_search_matcher.py`, `core/test_search_job.py`, `core/test_search_properties.py`, `core/test_search_context.py` — the matcher, the job (cancel, gate, stale, retry, progress), hypothesis properties and the context bytes.
- `core/search_reference.py`, `core/test_search_reference.py`, `core/fake_planner.py` — the brute-force reference model, its own tests, and the fake planner with a revision.
- `core/test_search_bytes.py`, `core/test_hex_needle.py` — the byte needle in the matcher and the job, and `parse_hex_needle`.

**Document layer (`document/`):**
- `document/test_plan_in_place.py`, `document/test_inplace_document.py` — `plan_in_place`, the patched ranges and the rollback of a patch on `LazyDocument`, and the redirected history surviving a job.
- `test_lazy_document.py`, `test_lazy_wrapped_document.py`, `test_lazy_window.py` — lazy documents, wrapping and windows.
- `test_lazy_edit.py`, `test_lazy_long_edit.py`, `test_lazy_bounded_edit.py`, `test_lazy_from_text.py` — document edits against a `str` reference (`reference_text.py`), long-row edits with lowered thresholds, and `text=` sources.
- `test_edit_history.py`, `test_history_modified.py` — byte-based undo and redo records, typing coalescing, and the modified state.
- `test_byte_edit.py`, `test_shared_history.py`, `test_document_changes.py` — the view-neutral `ByteEdit` and the unknown-piece rule, the shared undo and redo loop with its reference API, and `LazyDocument.history` with the change listeners.
- `test_edit_lock.py`, `test_lock_audit.py`, `test_lazy_document_locking.py` — the edit lock and the table accesses under the document lock.
- `test_search_plan.py`, `test_search_document_properties.py` — `search_plan`, `revision` and search properties over the real document.
- `test_save_rebase.py`, `test_save_rebase_fuzz.py`, `test_rebase_holders.py` — the rebase and its seeded fuzz, and the holders that are re-pointed at the swap.
- `test_cursor_anchor.py`, `test_long_row_anchor.py` — the cursor machine and its index adapter.
- `test_capabilities.py`, `test_navigator_capabilities.py`, `test_navigator_long_rows.py` — capability methods and navigation.
- `test_wrap_parity.py` — the drift test of the vendored wrap code (see "Vendoring Policy").

**Widget:**
- `test_widget_inplace.py` — the in-place save of `NovaTextArea`: the strategy choice, the edits refused while patching, undo and redo after a save, cancel and close before and after the first write, and the failures.
- `test_widget.py`, `test_widget_capabilities.py` — widget behaviour on small documents, including `line_ending` and `indexing_progress`.
- `test_stock_characterization.py`, `test_lazy_characterization.py` — golden traces (`golden/`) that the converged widget and the unedited lazy path must still match.
- `test_convergence.py` — `text=`, `load_text` and small files on the lazy document, and the removal of the stock widget path.
- `test_lazy_widget.py`, `test_lazy_cursor.py`, `test_jump.py`, `test_highlight_limit.py` — lazy rendering, cursor, goto and highlighting.
- `test_languages.py` — the path to highlight language mapping.
- `test_escape_and_document_keys.py` — Esc closing the embedded editor, Ctrl+Home and Ctrl+End.
- `test_keyboard_selection.py` — Shift+PageUp, Shift+PageDown, Shift+Ctrl+Home and Shift+Ctrl+End, including the pending case.
- `test_wrapped_cursor_end.py` — the stale-height refresh in `scroll_cursor_visible`.
- `test_lazy_edit_widget.py`, `test_lazy_clipboard.py`, `test_lazy_edit_long_row_memory.py` — editing, refusal, undo, redo, clipboard and memory on long rows through the widget.
- `test_shared_history_widget.py` — the text view working through the history that belongs to the document.
- `test_widget_save.py`, `test_widget_save_rebase.py`, `test_widget_save_efbig.py`, `test_widget_external_change.py`, `test_save_long_row_cursor.py` — the widget API of saving, the rebase of the widget, a real write error, external changes and the cursor on a long row across a save.
- `test_widget_search.py`, `test_widget_search_events.py`, `test_widget_search_long_row.py` — the widget search: selection, wrap, repeat, cancel, edits, reload, save, truncation, close, and long rows with lowered thresholds.
- `test_widget_search_bytes.py`, `widget/test_hex_search_glue.py` — the byte needle through the widget, and the hex view glue (`select_range`, `place_match`, the search origin).
- `test_hex_find.py`, `test_hex_goto.py` — the Hex option of the Find popup and the byte goto through the screen, in both views.
- `widget/test_hex_search_budget.py` — the REQ-21 budget of hex goto and byte search on the sparse file.
- `test_lazy_exports.py` — the lazy exports.
  `tests/test_package_independence.py` guards that `nova_editor` and `nova_widgets` do not depend on `nova_navigator`, and that `nova_editor` does not use the VFS.

**App:**
- `test_app_inplace.py` — the in-place save in `nova_edit`: the saved note, the partial-failure text and the progress hint `Esc cancels` before and after the first write.
- `test_app.py`, `test_app_lazy.py`, `test_app_save.py`, `test_bindings.py` — the app, opening files, the save status and key bindings (including key collisions).
- `test_app_status.py` — the status line text, its fields, its states and its coalescing.
- `test_line_numbers.py` — the gutter at the start, F11 and the View item, the check marks, the session only rule, no config file and the wrap indicator.
- `test_gutter_rows.py` — the gutter cells of rows that are not known yet and of wrapped continuation rows.
- `test_menu_path_label.py` — the path label on the menu bar sized to the available width and truncated keeping its end behind an ellipsis.
- `test_app_footer.py` — the HintBar keys.
- `test_app_quit.py` — the quit flow and its two questions.
- `test_app_search.py`, `test_find_popup.py`, `test_goto_popup.py`, `test_popups.py` — the Find and Go to popups, their keys, texts and options.
- `test_decisions.py`, `test_decision_races.py` — every question as a `MessageBox` (texts, buttons, answers), Ctrl+Q with a dialog open, the single question for one change, changes while a dialog is open.
- `test_open_flow.py`, `test_save_as_flow.py`, `test_menu_flows.py`, `test_default_provider.py` — Open and Save As through the file dialog, the menu items, the default local provider.
- `test_status_note.py` — the note of the status line.
- `test_app_req16.py` — a missing path, goto messages, search through Ctrl+F and the wrap toggle.

**Search reference model:**
`core/search_reference.py` is written independently of the production matcher.
It decodes the bytes to `str` with `surrogateescape`, compares character by character with its own fold, and treats a line break as one unit.
It implements direction, origin, wrap and the owned-range rules by brute force.
The properties compare the job with it over random piece layouts, random needles (also substrings of the document), both case modes, both directions, wrap on and off, and chunk sizes from 1 to 17 bytes and large.
Further properties check that the tiers return the same result on ASCII data and that the reversed pattern agrees with the forward scan.

**Hex view:**
- `widget/test_hex_layout.py` — the pure layout.
- `widget/test_hex_view.py`, `widget/test_hex_view_budget.py` — rendering, cursor, selection, keys and mouse, and the view budget (REQ-21) on an 8 GiB sparse file; `widget/hex_helpers.py` holds the helpers.
- `test_document_view_hex.py`, `test_editor_screen_hex.py` — `DocumentView.show_hex` and the F4 action, menu item, focus, save and reload in hex mode. The guards of hex mode (Line Numbers and Wrap Mode do nothing while the hex view is shown) are in `test_hex_view_menu.py`.
- `test_hex_mapping.py`, `test_text_area_view_switch.py` — the byte-offset mapping between the views and the three `NovaTextArea` methods of the switch.
- `document/test_hex_edit.py`, `document/test_lazy_byte_content.py` — `HexEdit` (shape, characters, coalescing, grouping in a real `EditHistory` with a fake clock) and `content_of_bytes` / `content_between`.
- `widget/test_hex_input.py` — `plan_digit`, `format_hex_pairs`, `char_text` and `parse_hex_text` without Pilot.
- `widget/test_hex_edit.py`, `widget/test_hex_history.py` — typing, delete, Insert, read-only, the edit lock, grouping, undo and redo (including the text and hex cross-view acceptance), and the cursor and scroll after a step.
- `widget/test_hex_edit_budget.py` — hex edits on the 8 GiB sparse file.
- `widget/test_hex_clipboard.py`, `test_hex_clipboard_inplace.py` — copy, cut and paste forms and errors, and the shared record across an in-place save (the paste yields the original bytes) and across a copy during a save.
- `test_editor_screen_hex_edit.py` — the six editing actions through menu and key (also a rebound key) on the hex view.
- `core/test_binary_detect.py` — the NUL-byte check of the first 64 KiB.
- `core/test_control_names.py` — all 33 entries, the bracketed form and the immutability of the table.
- `test_app_hex_flag.py` — the `--hex` flag of `ned`.
- `test_open_binary.py` — binary detection at open in `DocumentView.open`, the screen start and the Open flow.
- `test_hex_status.py`, `widget/test_hex_cursor_byte.py` — the hex status line and `HexView.byte_at_cursor`.
- `test_hex_view_menu.py` — the View menu while the hex view is shown.
- `tests/integration/test_editor_hex_integration.py`, `tests/integration/ssh/test_ssh_editor_hex.py` — the hex view in the navigator-hosted editor and on non-local files (the SSH test runs against a local stub SFTP server).

**Themes (`nova_edit`):**
- `test_settings.py` — `EditSettings`: a missing, unparsable or non-string file reads as no saved theme, saving keeps the other keys, and a write error raises `OSError`.
- `test_app_themes.py` — `NovaEditApp` with the shipped themes only: the ten themes, navigator user themes not loaded, preview then Escape restores and writes nothing, Enter saves and persists across two app instances, an unknown saved name falls back and keeps the file, and `build_app` reads the saved theme from `--config-dir`.
- `test_editor_screen_theme_item.py` — View > Theme… exists only when a picker callable is passed, and the action runs that callable.
- `tests/nova_widgets/theme/test_install.py` — `ordered_theme_names`, `SHIPPED_ORDER` and `install_themes` (built-ins replaced, initial theme active).
- `tests/nova_navigator/themes/test_nova_edit_independence.py` — the navigator and `nova_edit` settings do not affect each other.

**Helpers and benchmarks:**
- `helpers_view.py`, `test_helpers_view.py` — synthetic file builder and oracle.
- `view_menu.py` — helper for opening and inspecting any menu in tests.
- `tests/tools/test_measure_view.py` and `tests/tools/test_measure_core.py` — smoke tests of the harnesses.

Run all tests:
```sh
uv run pytest tests/nova_editor tests/tools -q
```

---

## Theming

The editor's syntax, gutter, cursor, selection and base colors come from the active Nova theme.
`build_textual_theme` publishes one `syntax-<key>` variable per `[syntax]` key of a theme (see `docs/themes.md`).
`text_area_theme_from_variables` rebuilds Textual's stock `TextAreaTheme` from `app.current_theme.variables`, and `TextAreaTheme.from_textual` copies it field by field into the vendored class.

**The built-in name `"css"` follows the app theme.**
It is the default of `NovaTextArea` and of `code_editor`.
When the widget resolves `"css"` and the app theme has every `syntax-*` variable, the palette is built from them.
When a theme lacks them, `"css"` is the vendored fallback `TextAreaTheme(name="css")`, which has no syntax styles, so the text is drawn plain.
Its base color is read from the app's `foreground` variable in `apply_css`, not from a literal.

Any other name is looked up in the widget's own registry first.
`NovaTextArea.register_theme` with a `TextAreaTheme` and `theme = "<name>"` pins a custom palette that does not follow the app.

**Switching themes.**
`NovaTextArea` watches `app.theme` when it mounts.
`_app_theme_changed` re-applies `self.theme`, the name the widget was given, not the resolved palette name.
It then clears the render line cache and refreshes.
The line cache key contains the theme name, which does not change on an app switch, so the handler clears the cache to redraw lines with the new palette.
`_on_mount` applies the theme once more: before mount `_app_text_area_theme` returns `None`, because the widget has no app yet.
On unmount, `_on_unmount` calls `stop_watching_app_theme(self)` from `nova_widgets.theme_watch`, so Textual does not keep the handler on the app until the next theme change.

**No syntax-theme setting.**
The navigator has no setting, menu entry or keymap entry that chooses an editor syntax theme (REQ-9).
The editor shows the active app theme, and `EditorScreen` takes no `theme` argument.
`nova_edit` installs its shipped themes through the same `install_themes` path, so `ned` highlights with the Nova syntax colors of the active theme (see "Theme and settings").

---

## Vendoring Policy

Rather than subclassing Textual's `TextArea`, we vendor (copy) the implementation and its dependencies.

| Reason | Benefit |
|--------|---------|
| **Heavy modifications** | Large-file support is deep and pervasive; vendoring avoids subclass fragility. |
| **Minimize Textual coupling** | Textual's internals may change; vendoring gives us control over API stability. |
| **Performance optimization** | We can optimize for Nova Navigator's specific use cases. |
| **Version independence** | We pin the vendored code, not Textual. |

**Upstream-derived files:**
Every file that is derived from Textual 8.2.8 is listed with its upstream path in `src/nova_editor/UPSTREAM.md`.
They are:
- `widget/_text_area.py` and `widget/_text_area_theme.py`.
- `widget/_tree_sitter.py` — the optional tree-sitter loader, from `textual/_tree_sitter.py`.
- `document/_document.py`, `_document_navigator.py`, `_edit.py`, `_history.py`, `_syntax_aware_document.py` and `_wrapped_document.py`.
- `document/_wrap.py` — `compute_wrap_offsets` from `textual/_wrap.py`, `cell_width_to_column_index` from `textual/_cells.py` and the `loop_last` helper from `textual/_loop.py`; `cell_len` comes from `rich.cells`.
- ACT2 changed vendored code: `widget/_text_area.py` (history is a property of the document; undo/redo loops use `EditHistory.undo/redo`; `_Jump.allow_end`; change listener), `document/_edit.py` (`Edit(ByteEdit)`, `shape()`, unknown rule) and `document/_history.py` (`record` via `shape()`, origin rule, step API, reference API).

- S0003 ACT4 added three additive methods to `widget/_text_area.py` for the view switch: `place_cursor_at_byte`, `refresh_if_changed` and `report_source_changed`.
- S0003 ACT3 added the in-place save members to `widget/_text_area.py`; `src/nova_editor/UPSTREAM.md` lists them under "(S0003 ACT3, in-place save)".
- S0003 ACT5 added three additive items to `widget/_text_area.py` for the hex clipboard: `store_clipboard_bytes`, `internal_clipboard` and the private `_set_clipboard_record`, which holds the last lines of `_store_clipboard` unchanged; the text view behaves as before (`test_lazy_clipboard.py` and the save tests guard it).
- ACT7 divergence: the `monokai`, `dracula`, `vscode_dark` and `github_light` palettes were deleted from `widget/_text_area_theme.py`, because REQ-9 makes the app theme the single source of editor colors.
The drift test does not cover this file.
`css` stays as the plain fallback, and `apply_css` takes its base color from the app's `foreground` variable.

Everything else in the package is native to `nova_editor`.

**No private Textual import remains.**
The package imports only public Textual modules.
The proving command prints nothing:

```sh
git grep -nE "^\s*(from|import) +textual\.(_|document|widgets\._text_area)" -- src/nova_editor src/tools
```

Docstring cross-references to `textual.widgets._text_area` are text, not imports.
Vendoring the three private modules removed the risk that a Textual release (the dependency has no upper bound) renames or removes them and breaks `import nova_editor.widget` for every embedding app.

**Drift test:**
`tests/nova_editor/document/test_wrap_parity.py` compares the vendored code with the installed Textual:
- `test_compute_wrap_offsets_matches_upstream` on generated strings, widths and tab sizes.
- `test_cell_width_to_column_index_matches_upstream`.
- `test_get_language_agrees_with_upstream` for the tree-sitter loader.

The test looks at upstream; the shipped code does not.
It is skipped when upstream removes the module (`pytest.importorskip`).

---

## Updating from Upstream

When Textual releases a new version and we want to update our vendored code, follow the procedure in `src/nova_editor/UPSTREAM.md`.
After the update run the drift test and the proving command above:

```sh
uv run pytest tests/nova_editor/document/test_wrap_parity.py -q
git grep -nE "^\s*(from|import) +textual\.(_|document|widgets\._text_area)" -- src/nova_editor src/tools
```

A failing drift test means that the upstream wrap code changed and the vendored copy must be updated.
A non-empty grep means that a private import came back.
Do not restore the deleted palettes after an update; re-apply `TextAreaTheme.from_textual`, the `"css"` handling in `_set_theme`, `_app_theme_changed` and the unmount unwatch (see "Theming").
