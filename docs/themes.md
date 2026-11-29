# Themes

A theme sets the UI colors, the file-type colors, the terminal palette and the syntax colors of Nova Navigator.
Shipped and user themes use one TOML format.
The reusable code lives in `nova_widgets/theme/` and has no dependency on `nova_navigator`.

## Overview

A theme is one TOML file with four color sections: `[ui]`, `[filetype]`, `[terminal]` and `[syntax]`.
The loader turns each file into a `ResolvedTheme` that holds only validated `#RRGGBB` colors.
Builders turn a `ResolvedTheme` into Textual's `Theme` and `TextAreaTheme`.
The file-type and terminal colors become extra CSS variables through `Theme.variables`.

Package layout of `src/nova_widgets/theme/`:

| Module | Contents |
|--------|----------|
| `colors.py` | `parse_color`, `ColorError` |
| `schema.py` | Key sets, `SYNTAX_TOKENS`, `FIXED_TOKEN_STYLES` |
| `model.py` | `ResolvedTheme`, `ThemeError`, `ThemeLoadResult` |
| `loader.py` | TOML parsing, `base` resolution, `load_themes`, `shipped_themes_dir` |
| `build.py` | Textual builders and CSS variable helpers |
| `themes/*.toml` | The seven shipped themes |

## File format

A theme is a file `<name>.toml`.
The theme name is the file stem.
Any non-empty stem is a valid name; there is no naming pattern.

Top-level keys:

| Key | Type | Meaning |
|-----|------|---------|
| `base` | string | Name of another theme to inherit from (optional) |
| `dark` | bool | Dark or light theme; required after inheritance |

### `[ui]`

Required: `primary`, `secondary`, `accent`, `warning`, `error`, `success`, `foreground`, `background`, `surface`.
Optional: `panel`.

### `[filetype]`

All 13 keys are required: `default`, `video`, `image`, `python`, `archive`, `pdf`, `deb`, `audio`, `cpp`, `text`, `model`, `executable`, `broken-symlink`.

### `[terminal]`

All 18 keys are required: `foreground`, `background`, `black`, `red`, `green`, `yellow`, `blue`, `magenta`, `cyan`, `white`, and the same eight names prefixed with `bright-`.

### `[syntax]`

All 24 keys are required: 8 chrome keys and 16 token groups.

Chrome keys: `foreground`, `background`, `gutter-foreground`, `cursor-foreground`, `cursor-background`, `cursor-line-background`, `selection-background`, `bracket-match-background`.

Token groups (the keys of `SYNTAX_TOKENS`): `comment`, `string`, `keyword`, `keyword-flow`, `number`, `constant`, `function`, `class`, `type`, `builtin-type`, `tag`, `property`, `operator`, `link`, `heading`, `marker`.
Each group sets the color of one or more tree-sitter tokens.
The token mapping is defined in `schema.py`.
Three styles carry no color of their own: `bold`, `italic` and `strikethrough`.

### Color values

A color is a string in one of these forms: `#RGB`, `#RRGGBB`, a CSS color name, or `rgb(...)`.
Alpha channels and ANSI or automatic colors are rejected.
Accepted colors are normalised to uppercase `#RRGGBB`.

## Inheritance

`base` merges key by key: keys of the derived theme override the keys of its base.
`dark` is inherited when the derived theme does not set it.
A theme without `base` must be complete on its own.
A base may be any loaded theme, including a user theme.

A base cycle, including a theme that names itself as base, invalidates every member of the cycle.
A theme that depends on an invalid theme is reported as `base 'x' is not available`.

## Errors

The loader reports these error classes:

- TOML syntax errors
- unknown key or section
- unparsable color
- unknown base
- missing required color (or missing `dark`)
- base cycle

Each error has the shape `<file>: [section] key: message`; parts that do not apply are omitted.

```text
/path/to/mytheme.toml: [ui] primary: cannot parse color 'blu'
```

Themes are loaded from several directories in order, and a later source replaces an earlier theme with the same name.
If the replacement is invalid, the error is reported and the earlier definition stays active.

## File-type colors

The keys in `[filetype]` are the names users write in `filetypes.toml`, for example `color = "$archive"`.
The CSS variable generated for each key is `ft-<key>` (for example `$ft-archive`), because an unprefixed `$text` would collide with Textual's own `$text` variable.
Terminal palette colors follow the same rule: `[terminal]` key `red` becomes `$term-red`.
This page defines the contract only.
The `filetypes.toml` support that makes `$archive` work is a separate change.

## API

All functions live in `nova_widgets.theme`.

```python
def load_themes(sources: Sequence[Traversable | Path]) -> ThemeLoadResult
def shipped_themes_dir() -> Traversable
def build_textual_theme(theme: ResolvedTheme) -> textual.theme.Theme
def build_text_area_theme(theme: ResolvedTheme) -> textual.widgets.text_area.TextAreaTheme
def theme_variables(theme: ResolvedTheme) -> dict[str, str]
def variable_defaults() -> dict[str, str]
def filetype_variable(key: str) -> str
def terminal_variable(key: str) -> str
def parse_color(value: object) -> str  # raises ColorError
```

- `load_themes` returns a `ThemeLoadResult` with `themes` (name to `ResolvedTheme`, first source first) and `errors`.
- `build_textual_theme` returns Textual's `Theme`; the file-type and terminal colors are passed through its `variables`.
- `build_text_area_theme` returns Textual's stock `TextAreaTheme`.
  `nova_editor` has its own vendored `TextAreaTheme` class; converting field by field is the consumer's job.
- `theme_variables` returns the extra CSS variables (`ft-*`, `term-*`) of a theme.
- `variable_defaults` returns the `ft-*` and `term-*` variables of `nova-dark`.
  The app must return it from `App.get_theme_variable_defaults`.
  Custom variables resolve only if they are known when the stylesheet first parses.
  Without these defaults, switching to another theme later would raise `UnresolvedVariableError`.

## Shipped themes

The seven shipped themes are `nova-dark`, `nova-light`, `mc-classic`, `gruvbox`, `nord`, `solarized-dark` and `solarized-light`.
`nova-dark` mirrors the look of the application before themes existed.

The theme files live in `src/nova_widgets/theme/themes/` as package data and are read through `importlib.resources` (`shipped_themes_dir()`).
The built wheel currently includes only `nova_navigator`; the packaging fix (story 006) is needed before `nova_widgets/theme/themes/` ships in the wheel.

## Extending

Adding a color key to `[filetype]`, `[terminal]` or `[syntax]` is a contract extension.
Today every key in these sections is required unless a `base` supplies it, so an older user theme that lacks the new key fails to load.
Keeping older user themes loading needs a loader default for the new key; the loader does not provide one yet.
Update `schema.py`, the loader, the tests in `tests/nova_widgets/theme/` and this page together.
