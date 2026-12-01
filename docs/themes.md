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
| `install.py` | Textual glue shared by the navigator and `nova_edit`: `install_themes`, `ordered_theme_names`, `SHIPPED_ORDER`, `FALLBACK_THEME`, `textual_widgets_css` |
| `textual_widgets.tcss` | Rules for Textual-owned widgets (`Toast`, `Tab`) that the navigator and `ned` both load |
| `themes/*.toml` | The ten shipped themes |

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
Optional: `panel`, `border-blurred`, `on-fill`, `cursor`, `cursor-blurred`, `on-cursor`, `selected`, `dialog`, `response-background`, the compare keys `compare-left-only`, `compare-right-only` and `compare-different`, and the dialog-scoped keys `dialog-border`, `dialog-title`, `dialog-edge`, `dialog-primary`, `dialog-success`, `dialog-warning` and `dialog-error`.

`panel` sets Textual's `panel` color; when absent, Textual derives it.
`border-blurred` sets the CSS variable `$border-blurred`, the border of an unfocused pane and the frame of inputs, buttons, selects and lists.
When absent it is derived: the first blend of `foreground` over `surface` that has a contrast of at least 4.6 against `surface`, `background` and the error tint.

The remaining optional keys override variables that `nova_widgets/theme/derive.py` computes from the other colors.
Absent keys follow Textual's own formulas, because `732fa39` (before themes existed) ran Textual's `textual-dark`.
Textual's `boost` (and so `$block-hover-background`) is computed only for a theme without `panel`, so the theme builder supplies that value to every theme.
A dark theme with a `panel` therefore lightens a hovered list, tree or option row, as `textual-dark` does.

| Key | Overrides | Default when absent |
|---|---|---|
| `on-fill` | adds a candidate for text on role-colored fills (`$on-primary`, `$on-accent`, ...) and switches those variables to the best readable candidate | Textual's `$text` (`auto 87%`) evaluated over the fill |
| `cursor` | `$cursor`, the fill of the focused cursor row; `$on-cursor` is then the best readable candidate | `accent-darken-3`; `$on-cursor` is `auto 87%` over it |
| `on-cursor` | `$on-cursor`, the text colour of the focused cursor row, used as given | the best readable candidate over `cursor`, or `auto 87%` over it when `cursor` is absent |
| `cursor-blurred` | `$cursor-blurred`, the cursor row of an unfocused pane; `$on-cursor-blurred` is then the best readable candidate | `background-lighten-2`; `$on-cursor-blurred` is `foreground` |
| `selected` | `$selected`, the fill of selected rows and marked bytes; `$on-selected` is then the best readable candidate, and the selection colours of inputs and blurred block cursors follow it | `primary-darken-1`; `$on-selected` is `primary-lighten-3`; the selection colours are Textual's own |
| `dialog` | `$dialog`, the fill of the dialog box, and `$on-dialog`, the best readable of `foreground`, `background`, `on-fill` on it | transparent (the box stays see-through) and `$on-dialog` = `foreground` |
| `response-background` | `$response-background`, the fill of the response dialog | `error-darken-2` |
| `compare-left-only`, `compare-right-only`, `compare-different` | `$compare-left-only`, `$compare-right-only`, `$compare-different`, the text colors of a compared file that exists on one side only or differs | `warning`, `accent`, `error` |
| `menu` | `$menu`, the fill of an open menu | `primary` |
| `on-menu` | `$on-menu`, the text of an open menu, used as given | the foreground when it reads on the menu fill, else the text on the fill |
| `menu-frame` | `$menu-frame`, the border glyphs and separators of an open menu | `on-menu` |
| `menu-shortcut` | `$menu-shortcut`, the shortcut column of an open menu | `auto 60%` (Textual's `$text-muted`) |
| `menu-disabled` | `$menu-disabled`, disabled items of an open menu | `auto 38%` (Textual's `$text-disabled`) |
| `menu-highlight` | `$menu-highlight`, the fill of the highlighted row of an open menu | `accent` |
| `on-menu-highlight` | `$on-menu-highlight`, the text of the highlighted row | `on-accent` |
| `input` | `$input`, the fill of a text field (`Input`) | `surface` |
| `on-input` | `$on-input`, the text of a text field, used as given | `foreground` |
| `footer-key` | `$footer-key-background`, the fill of a footer key cell | transparent (Textual's own default) |
| `on-footer-key` | `$footer-key-foreground`, the text of a footer key cell, used as given | the footer key derivation: `accent` when it reads on the panel, else `foreground` |
| `list-cursor-blurred` | `$list-cursor-blurred`, the blurred cursor row of lists and trees (`$block-cursor-blurred-background`), decoupled from `selected` | `selected` when it is set, else `primary` at 30% |
| `focus-ring` | `$focus-edge`, the border colour of a focused `Input` or `Select` (drawn as the edge, the fill stays as unfocused); `$focus-frame` is what the state check measures | absent: the focus fill `primary` at 25% (`$focus-fill`) and edge the same |
| `menu-highlight-frame` | `$menu-highlight-frame`, the side borders of the highlighted row | `menu-frame` |
| `menubar` | `$menubar`, the fill of the menu bar | the `panel` key; without it Textual's generated panel |
| `on-menubar` | `$on-menubar`, the text of the menu bar titles | the foreground |
| `menubar-active` | `$menubar-active`, the fill of the open menu title | `primary` |
| `on-menubar-active` | `$on-menubar-active`, the text of the open menu title | `on-primary` |
| `pane-header` | `$pane-header`, the column header row of a file pane | the foreground |
| `border-focused` | `$border-focused`, the border of the focused file pane | `accent` |
| `on-selected` | `$on-selected`, the text of selected rows, used as given | the best readable candidate over `selected`, or `primary-lighten-3` when `selected` is absent |

`on-cursor` overrides the text colour of the focused cursor row.
Nova dark sets it to `#FFFFFF`, because `732fa39` drew Textual's `auto 87%` as pure white, since Rich drops the alpha.

#### Dialog-scoped keys

These keys colour only what is drawn on the dialog fill (the frame and title of a dialog and the edges of buttons, inputs, selects, checkboxes and lists inside it), so a theme whose dialog fill differs from its panes can give the dialog its own colors.
Every key is optional; when it is absent the variable equals the color the dialog used before the key existed, so a theme without the keys renders exactly as before.
The rules are in `Dialog`, `MessageBox`, `ResponseDialog`, the dialogs' list rules and the `#dialog_box` block of `textual_widgets.tcss`, so `ned` gets them too.

| Key | Variable | Meaning | Default when absent |
|---|---|---|---|
| `dialog-border` | `$dialog-border` | frame of the dialog box | Textual's `$accent` |
| `dialog-title` | `$dialog-title` | title in the frame (`border-title-color`) | Textual's `$accent` |
| `dialog-edge` | `$dialog-edge`, `$dialog-edge-primary`, `$dialog-edge-success`, `$dialog-edge-warning`, `$dialog-edge-error` | blurred edge of buttons, inputs, selects and lists, the dropdown frame; the checkbox box uses `$on-dialog`; the four role variables are the edge of an unfocused role button | `$surface`; each role variable is the button's own fill, `<role>-muted` (`block $<role>-muted` as Textual draws it) |
| `dialog-primary` | `$dialog-primary`, `$dialog-primary-hover` | edge of a focused or hovered default and primary button, and of a focused input, select or checkbox | `primary`; hover is `$primary-hover` |
| `dialog-success`, `dialog-warning`, `dialog-error` | `$dialog-success`, `$dialog-warning`, `$dialog-error` and their `-hover` variables | frame and title of a success, warning or error message box, the edge of the matching focused or hovered button; `dialog-error` also frames and titles the response dialog and the invalid input | the role color; hover is `$success-hover`, `$warning-hover`, `$error-hover` |

Textual's `$accent`, `$primary` and the other role variables pass the theme's color through `lighten(0)`, which can move a channel by one (`#FFA62B` is `#FEA62B`); an absent key draws that value, as `732fa39` did, not the raw `[ui]` color.

When a key is given, its `-hover` variable is the given color itself (the edge does not change on hover); when it is absent the hover edge is the role's derived hover shade, as before.

Only MC classic sets them, from the mc 4.8.30 default skin (`skins/default.ini`):

| Key | Value | Skin source |
|---|---|---|
| `dialog-border` | black `#000000` | `[dialog]` `_default_`, foreground black |
| `dialog-title` | blue `#0000AA` | `[dialog]` `dtitle = blue;lightgray` |
| `dialog-edge` | black `#000000` | `[dialog]` `_default_`, foreground black |
| `dialog-primary` | blue `#0000AA` | `[dialog]` `dhotfocus = blue;cyan` (and `dhotnormal`) |
| `dialog-error` | red `#AA0000` | `[error]` `_default_ = white;red`, the red of the error dialog |
| `dialog-warning` | brown `#AA5500` | no skin entry; the best published warning color on lightgray (yellow is 2.17) |
| `dialog-success` | brightgreen `#55FF55` | no skin entry; the best published success color on lightgray (green is 1.33) |

The other themes leave the keys unset: Nord, Solarized, Breeze Dark and the Nova themes name no dialog role in their published guidance.

#### Derived variables

Every theme gets these variables, computed from its own `[ui]` colors; CSS uses them instead of Textual's automatic-contrast `$text*` colors.
The shipped CSS and `DEFAULT_CSS` use no lighten/darken shade except three deliberate uses: `$panel-lighten-2` for the jobs dialog separator (decorative, see `tests/nova_navigator/themes/contrast_ignore.py`), `$warning-darken-1` for the editor's read-only cursor fallback (`nova_editor/widget/_text_area.py`), and `$panel-lighten-1` in the `widget_tester` dev tool.

| Variable | Meaning |
|---|---|
| `$on-primary`, `$on-secondary`, `$on-accent`, `$on-success`, `$on-warning`, `$on-error` | Textual's `$text` (`auto 87%`) over that fill; with an `on-fill` key, the candidate (`foreground`, `background`, `on-fill`) with the highest contrast on it |
| `$primary-hover`, ... | the role color lightened twice (`<role>-lighten-2`), as Textual's own buttons and lists do |
| `$cursor`, `$cursor-blurred`, `$on-cursor`, `$on-cursor-blurred` | cursor row fills and the text on them (defaults in the key table above) |
| `$selected`, `$on-selected` | selected row fill and text |
| `$primary-tint`, `$secondary-tint`, `$success-tint`, `$warning-tint`, `$error-tint` | the role color blended 12 % into `background`, a fill that keeps `foreground` readable |
| `$success-strong` | `success` blended 25 % toward `foreground`, the border of the focused pane in sync mode |
| `$border-blurred` | frame color of unfocused panes and fields; the scrollbar colors are Textual's own |
| `$footer-key-foreground` | `accent` when it reaches 4.5 on `panel`, else `foreground` |
| `$dialog`, `$on-dialog` | fill of the dialog box (transparent when the theme has no `dialog` key) and the text on it |
| `$on-menu` | text of an open menu: `foreground` (the inherited text colour of `732fa39`) when it reaches 3.0 on `primary`, else `$on-primary` |
| `$response-background`, `$on-response-background` | fill of the response dialog (`response-background`, default `error-darken-2`) and its text: `foreground` when it reaches 4.5 on the fill, else Textual's `$text` |
| `$input-selection-*`, `$block-cursor-foreground`, `$block-cursor-blurred-*` | the Textual variables of the same names; with a `selected` key they use `$selected` / `$on-selected`, without it they keep Textual's own values, and `$block-cursor-foreground` is `$on-primary` |

### `[filetype]`

All 13 keys are required: `default`, `video`, `image`, `python`, `archive`, `pdf`, `deb`, `audio`, `cpp`, `text`, `model`, `executable`, `broken-symlink`.

### `[terminal]`

All 18 keys are required: `foreground`, `background`, `black`, `red`, `green`, `yellow`, `blue`, `magenta`, `cyan`, `white`, and the same eight names prefixed with `bright-`.

### `[syntax]`

All 24 keys are required: 8 chrome keys and 16 token groups.

Chrome keys: `foreground`, `background`, `gutter-foreground`, `cursor-foreground`, `cursor-background`, `cursor-line-background`, `selection-background`, `bracket-match-background`.

`gutter-foreground` colours the line numbers; the number of the line the cursor is on is not a key but `foreground` at 60 % over `cursor-line-background`, Textual's own `text-area--cursor-gutter`.

Token groups (the keys of `SYNTAX_TOKENS`): `comment`, `string`, `keyword`, `keyword-flow`, `number`, `constant`, `function`, `class`, `type`, `builtin-type`, `tag`, `property`, `operator`, `link`, `heading`, `marker`.
Each group sets the color of one or more tree-sitter tokens.
The token mapping is defined in `schema.py`.
Three styles carry no color of their own: `bold`, `italic` and `strikethrough`.

### Color values

A color is a string in one of these forms:

- `#RGB` or `#RRGGBB`
- `#RGBA` or `#RRGGBBAA`, only with an opaque alpha (`F` or `FF`)
- `rgb(r, g, b)` or `rgba(r, g, b, 1)`; components outside 0-255 are clamped; percentages are not accepted
- `hsl(h, s%, l%)` or `hsla(h, s%, l%, 1)`
- a CSS color name, such as `red`

Alpha below 1 (for example `#RRGGBB80`, `rgba(...0.5)` or `transparent`) is rejected.
ANSI colors (`ansi_red`) and `auto` are rejected.
Accepted colors are normalised to uppercase `#RRGGBB`.

## Inheritance

`base` merges key by key: keys of the derived theme override the keys of its base.
`dark` is inherited when the derived theme does not set it.
A theme without `base` must be complete on its own.
A base may be any loaded theme, including a user theme.

A base cycle, including a theme that names itself as base, invalidates every member of the cycle.
A theme that depends on an invalid theme is reported as `base 'x' is not available`.
The same message applies when the base has a file in the source directories that fails to parse.
`unknown base 'x'` is reported only when no file of that name exists in any source.

## Errors

The loader reports these errors. Each error has the shape `<file>: [section] key: message`; parts that do not apply are omitted.

| Problem | Message |
|---------|---------|
| File is not valid TOML | `TOML syntax error: <parser detail>` |
| File cannot be read | `cannot read file: <OS or decode error>` |
| Source directory cannot be read | `cannot read theme directory: <OS error>` (the file is the directory) |
| Unknown top-level key | `unknown key or section` |
| Unknown key in a section | `unknown key` |
| Section given as a non-table | `[<section>] must be a table` |
| `base` not a non-empty string | `base must be a non-empty string` |
| `dark` not a boolean | `dark must be true or false` |
| Color not a string | `expected a color string, got <type> <value>` |
| Color not parsable | `cannot parse color '<value>'` |
| ANSI color (e.g. `ansi_red`) | `ANSI or automatic color '<value>' is not allowed` |
| `auto` | `cannot parse color 'auto'` (rejected by the color parser before the ANSI/automatic check) |
| Color with alpha below 1 | `color '<value>' must not have an alpha channel` |
| Unknown base | `unknown base '<name>'` |
| Base not available | `base '<name>' is not available` |
| Base cycle | `base cycle: a -> b -> a` |
| Missing required color | `missing required color '<section>.<key>'` |
| Missing `dark` | `missing required key 'dark'` |

```text
/path/to/mytheme.toml: [ui] primary: cannot parse color 'blu'
```

Themes are loaded from several directories in order, and a later source replaces an earlier theme with the same name.
If the replacement is invalid, the error is reported and the earlier definition stays active.

## Checking contrast

`nn --check-themes` checks the color contrast of themes without starting the app.
It resolves each theme to the colors the app uses, including the variables Textual derives (such as `$text-muted`).
It then tests a fixed list of element pairs (text on its background, frames and edges, the 16 terminal colors) and a second family, the state pairs (see [State pairs](#state-pairs)).

### Reference set

The original themes are the reference: a theme reproduces its original, and a finding on an original is a fault of the check, not of the theme (DEC-58).
The originals are Nova dark at commit `732fa39`, the mc `default.ini` skin for MC classic, the published KDE, Nord and Solarized colors for the others.
`tests/nova_navigator/themes/originals_fixture.py` holds the colour pairs those originals draw.
Tests recompute every threshold from that fixture, so a threshold that drifts above an original fails the suite.
The theme values are never changed to satisfy the check.

### Kinds and thresholds

A pair's kind selects its minimum ratio.
Each minimum sits just below the weakest original of its kind, so every original passes and the known bad states still fail.

| Kind | Minimum | Weakest original in the fixture | Used for |
|------|---------|--------------------------------|----------|
| TEXT | 4.5 | none below 4.5 (WCAG AA) | normal text, status text on panels, editor text, key badges |
| DIM | 3.0 | none below 3.0 (WCAG large text) | secondary text, dimmed hidden files |
| GRAPHIC | 3.0 | none below 3.0 (WCAG non-text) | focus frames, scrollbars, the 16 terminal colors, edges that are not frames of a menu, dialog, pane or editor |
| FRAME | 1.45 | 1.47, Breeze Classic window frame `#C6C8C9` on `#EFF0F1` (Breeze Dark menu frame 1.98, mc menu frame 2.35) | frames and borders of menus, dialogs, panes and the editor (ids containing `.border`) |
| BODY | 4.10 | 4.11, Solarized dark body text `#839496` on the cursor line `#073642` (Solarized light `#657B83` on `#FDF6E3` 4.13) | pane and editor body text on its own ground (default file colour, header row, editor text) |
| LABEL | 2.30 | 2.35, mc menu label white `#FCFCFC` on cyan `#1ABC9C` (Breeze selection label 2.43) | text on a state fill: focused cursor row, focused button, menu highlight, pane titles, compare colours |
| MARK | 2.5 | 2.62, selected row text | marked rows, bold underlined selection |
| FAINT | 2.0 | 2.09, message box frame on the warning fill | faint decoration: shortcut column, editor line numbers and marker tokens, frames on variant fills |
| SEMANTIC | 2.4 | 2.51, error text on a panel | status colour used as text or edge on a panel |
| INACTIVE | 1.5 | 1.55, scrollbar thumb | disabled items and scrollbar thumbs |
| FIELD | 1.1 | 1.12, field edge in the fill tone | edges of fill-drawn fields and buttons |

The ratio is the WCAG 2 contrast ratio between the two colors of a pair.
The ANSI `black`, `bright-black`, `white` and `bright-white` colors are not checked when they act as the background tone: in a dark theme `black` and `bright-black` always, in a light one `white` and `bright-white` always, and in any theme a swatch whose contrast against `terminal.background` is below 1.5.
Dimmed text is modeled as the color 66% of the way from the background to the text color; terminals may draw it differently.

The original pairs that do not fit TEXT, DIM or GRAPHIC are checked under the kind that fits them, each with a fixture sample.
Compare colours drawn on the cursor row are not pairs: the original draws them unreadably, so the three compare-on-cursor pairs were dropped (DEC-60, R2).

### State pairs

A state pair checks that a state (the focused or blurred cursor row, a menu highlight, a hovered side bar item) is distinguishable from the colour it sits on.
A state passes when one of three things holds: the WCAG ratio reaches the tier's ratio, the CIEDE2000 colour difference (delta E) reaches the tier's delta E, or a frame around the state reaches 3.0.
The tier `ACTIVE` needs a ratio of 1.20 or a delta E of 15; the tier `WEAK` needs a ratio of 1.10 or a delta E of 2.5.
`ACTIVE` applies to states the user must see at once (focused cursor row, menu highlight, active menu bar item, selected row).
`WEAK` applies to secondary states (blurred cursor row, blurred list cursor, menu bar hover, list hover, icon hover).
Both metrics are needed: the ratio misses hue-only differences on a pale fill, and delta E misses small luminance steps between two dark tones.
The two shipped states that the owner saw as invisible fail: the Nord open-menu highlight (ratio 1.04) and the Solarized light open-menu highlight (ratio 1.00, identical colours).
Every state fill of the originals in the fixture passes.
The code is `nova_widgets/theme/contrast/state.py` (metric and tiers) and `nova_navigator/themes/state_pairs.py` (pairs).

### Cursor row and the mc blurred cursor

The text colour of the cursor row is a switch, the module constant `CURSOR_ROW_KEEPS_ITEM_COLOUR` in `directory_browser.py`.
Its default is `False`: the cursor row has one text colour (DEC-40 rule 2), until the owner decides otherwise.
With `True`, a file-type or compare colour is kept on the cursor row, which is the look of `732fa39` for coloured types.
The mc classic skin draws no blurred cursor; its `cursor-blurred` value is a theme choice that ACT15 decides.

### Status of a finding

Every finding of a shipped theme is listed in `tests/nova_navigator/themes/contrast_expected.py` with a status, a reason and the ratio.
`accepted` is an exception under the owner rule below.
`proposed` is a finding that ACT14 has found and that ACT15 decides role by role against the reference set; its reason starts with `ACT15`.
A `proposed` entry does not mean the theme is accepted, and no palette value is changed to remove it in ACT14.
Nova dark has no entry.

### Control look

The control look of 732fa39 is the shared default: buttons, inputs and selects have no grey frame; a field's edge is the surface tone; a focused field is `$primary 25%`; a flat button fills with its variant and has a `$text` label when focused or hovered (`$<role>-lighten-2`).
With the `focus-ring` key, a focused `Input` or `Select` keeps its unfocused fill and draws its edge in the ring colour (`$focus-fill` and `$focus-edge`).
Named gap (DEC-67(3)): `Button` and `Checkbox` keep their focus fill; the ring is not drawn on them, because a flat button's focus fill is its variant colour, not the field fill.
A message box frame and title use `$dialog-frame-<role>`: the `dialog-success`, `dialog-warning` or `dialog-error` key when the theme sets it (DEC-46), otherwise the 732fa39 frame `round $accent`.

### Running the check

```sh
uv run nn --check-themes                 # every available theme, shipped and yours
uv run nn --check-themes nord my-blue    # named themes
uv run nn --check-themes ./my-blue.toml  # a theme file, checked in addition to the themes directory
```

A name is looked up in the shipped themes and in your themes directory.
An argument that contains `/` or ends in `.toml` is a file.
The file is loaded on top of the other themes, and its name without `.toml` is the theme name, so a file named like a shipped theme is checked in place of that theme.
Without arguments, every available theme is checked.
Two file arguments with the same name (for example `a/mine.toml` and `b/mine.toml`) are an error, because both would name the same theme; check them in separate runs.

The exit status is:

- `0`: no pair is below its threshold.
- `1`: at least one theme has findings.
- `2`: a theme cannot be checked, which covers an unknown name, a missing file, two files with the same name, a load error in a theme file and a pair that cannot be evaluated.
  With no arguments, any load error in a theme file gives `2`; with names or files, only errors for those themes do.
  `2` takes precedence over `1`.

The output has one block per theme, followed by a summary line:

```text
nord  FAIL  20 of 346 pairs below threshold
  TEXT >= 4.50   2.70  #BF616A on #363C48  pane.row.broken-symlink.focused (pane row, file type broken-symlink, focused)
                       keys: filetype.broken-symlink, ui.surface, ui.foreground
                       source: nova_navigator/widgets/directory_browser.py:943-974,1026-1055; nova_navigator/nn.tcss:17-34
```

The first line of a finding gives the kind, its threshold, the ratio, the two colors (text on background), the pair id and the element.
The ratio is truncated, never rounded up, so a value shown as `4.50` is at least 4.5.
`keys` names the theme keys the two colors come from, and `source` names the code that sets them.
Colors that Textual computes are traced back to the key you can change: `primary-darken-1` is reported as `ui.primary`.
`also` lists the other pairs that share this row's colors, kind, keys and source, each with its element name, so identical findings appear as one row.
Pairs whose colors match but whose keys differ keep their own row.

When a theme in your themes directory is new or replaces a shipped theme and has findings, the app still loads it.
At start-up the navigator then shows one warning per such theme, titled "Theme contrast", which names the theme, gives the number of low-contrast pairs and the command to run.
Shipped themes do not get this warning; the test suite checks them instead.

The check does not cover colors outside the theme, such as literals in your `filetypes.toml`, colors that programs running in the terminal choose, or the 256-color and truecolor samples.
It also does not cover hover, focus and other transient states that are not in the table.

### Accepted exceptions

The shipped themes are checked by `tests/nova_navigator/themes/test_contrast_shipped.py` against `tests/nova_navigator/themes/contrast_expected.py`.
Nova dark has no entry.
Every finding of the other nine themes is listed there with a status, a reason and the ratio.
The status is `accepted` (the owner rule below) or `proposed` (the reason starts with `ACT15`, see [Status of a finding](#status-of-a-finding)).
The owner accepts such an exception under one rule (DEC-40, DEC-45):

- The colors are the best the scheme's published palette allows for that role (DEC-36).
  A role-valid color is one the scheme itself uses for that element (table below).
  A finding is accepted only when no role-valid color clears it; a role-valid color that clears it without creating another finding is applied to the theme instead.
  A color that would clear it but is shared with other pairs (for example the one `error` color of MC classic, drawn on blue panes and on the light gray dialogs) is named in the reason together with the findings it would create.
  A swap across roles (a red error drawn blue, the MC dialog fill drawn black) is never role-valid.
- Rows of hidden files keep `text-style: dim` and are accepted by their own rule (DEC-40 rule 1): the dim blend fails the dim threshold for most accents.
- The 16 ANSI colors follow the scheme's published terminal palette, so `terminal.ansi.*` findings are accepted.

The reason of an entry starts with the kind, ratio, threshold and the two colors, then names the role keys and the best role-valid ratio.
A new finding fails `test_no_unexpected_contrast_findings`, and an entry that no longer occurs fails `test_expected_findings_are_not_stale`.
An entry without status `accepted` or `proposed`, reason or ratio fails `test_every_expected_entry_is_accepted_or_proposed_with_a_reason_and_ratio`; so does a `proposed` entry whose reason does not start with `ACT15`.
A `temporary` entry fails `test_no_temporary_entries`.
The list grew once, in ACT14, by the `proposed` findings of the corrected check; ACT15 may only shrink it.
Changing a threshold or the pair table is a change of requirements, not an exception.

The role-valid colors are data in `tests/nova_navigator/themes/contrast_roles.py` (`ROLE_CANDIDATES`: theme key to published colors with their source); `test_contrast_roles.py` checks that every entry is a published palette color of a real theme key.
A key that is not listed has no alternative: the grounds (`background`, `surface`, `panel`, `cursor`, `dialog`, the editor cursor line) and the ANSI colors are fixed by the scheme.

| Theme | Role | Role-valid colors |
|-------|------|-------------------|
| Nord | text (`foreground`) | Snow Storm nord4, nord5, nord6 |
| Nord | `primary`, `secondary`, `accent`, borders | Frost nord7 to nord10 (borders also Snow Storm) |
| Nord | `error`, broken symlink | nord11 only |
| Nord | `warning`, `success` | nord13 and nord12; nord14 |
| Nord | file types, tokens | Frost, Aurora and Snow Storm; comments nord3 bright and nord9 |
| Solarized | text (`foreground`) | dark: base0, base1, base2, base3; light: base00, base01, base02, base03 |
| Solarized | text on fills (`on-fill`) | base3, base2, base03, base02 |
| Solarized | `primary`, `secondary`, `accent`, file types, tokens | the eight accents |
| Solarized | `error`, `warning`, `success` | red; yellow and orange; green |
| Solarized | comments | dark: base01, base00; light: base1, base0 |
| MC classic | text, frames (`foreground`, `border-blurred`) | lightgray (skin `core`), white; black (skin `dialog`) |
| MC classic | `primary`, `accent` | cyan (skin `selected`, `menu`), yellow (`header`, `menuhot`); blue and black (skin `dialog`: `dtitle`, `dhotnormal`, `dhotfocus`) |
| MC classic | `error`, `warning`, `success` | brightred (`stalelink`) and red (`diffviewer` error); yellow and brown (`doc`); brightgreen (`executable`) and green (`media`) |
| MC classic | `on-fill` | black, white (skin `menu`) |
| MC classic | file types | the `filehighlight` class color: media green, graph brightcyan, source cyan, archive brightmagenta, doc brown, executable brightgreen, stalelink brightred, default lightgray |
| MC classic | editor tokens | the colors of the mc syntax files: comments brown, green, brightgreen, gray; strings green, brightgreen; marker brightblue (skin `editwhitespace`) |
| Breeze Dark | text (`foreground`) | Breeze ForegroundNormal, ForegroundInactive and ColorEffects:Inactive; Konsole ForegroundFaint and Color7Intense |
| Breeze Dark | `primary`, `secondary`, audio, C++ | Breeze DecorationFocus and ForegroundLink; Konsole Color4Faint |
| Breeze Dark | `accent`, archive, constant | Selection ForegroundLink, Breeze ForegroundNeutral and ForegroundVisited; Konsole Color5Intense |
| Breeze Dark | `error`, broken symlink | Breeze ForegroundNegative and the Selection variant; Konsole Color1, Color1Intense and Color1Faint |
| Breeze Dark | `warning`, PDF, deb, number | Breeze ForegroundNeutral and its Selection variant; Konsole Color3Intense and Color3Faint |
| Breeze Dark | `success`, Python, executable, string | Breeze ForegroundPositive and its Selection variant; Konsole Color2, Color2Intense and Color2Faint |
| Breeze Dark | video, image, class and type tokens | Konsole Color6, Color6Intense, Color2Intense and Color6Faint |
| Breeze Classic | text (`foreground`), dim text | Breeze ForegroundNormal, ForegroundInactive, View and Tooltip BackgroundNormal or BackgroundAlternate, ColorEffects:Inactive; Konsole Color7Faint |
| Breeze Classic | `primary`, `secondary`, audio, C++, keyword, tag and function tokens | Breeze ForegroundLink, DecorationFocus and the Selection BackgroundAlternate; Konsole Color4 and Color4Faint |
| Breeze Classic | `error`, broken symlink | Breeze ForegroundNegative (Selection, View and Complementary); Konsole Color1, Color1Intense and Color1Faint |
| Breeze Classic | `warning`, PDF, deb, archive, number, constant | Breeze ForegroundNeutral (Button and View); Konsole Color3, Color3Intense and Color3Faint |
| Breeze Classic | `success`, video, Python, executable, string, class and type tokens | Breeze ForegroundPositive (Selection, View and Complementary); Konsole Color2, Color2Intense and Color2Faint |
| Breeze Classic | image, teal tokens | Konsole Color6, Color6Intense and Color6Faint |
| Oxygen | text (`foreground`) | Oxygen View and Window ForegroundNormal, ForegroundInactive, WM inactiveForeground, ColorEffects:Inactive; Konsole Color0, Color0Intense and Color7 |
| Oxygen | `primary`, `secondary`, PDF, audio, C++, keyword, tag, function and link tokens | Oxygen ForegroundLink (View, Selection and Complementary), DecorationFocus, Selection BackgroundNormal, BackgroundAlternate and Complementary BackgroundAlternate; Konsole Color4, Color4Intense and Color4Faint |
| Oxygen | `accent`, archive, deb, video, image, number, constant, class and type tokens | Oxygen ForegroundActive and ForegroundVisited (View, Selection and Complementary); Konsole Color5 |
| Oxygen | `error`, broken symlink | Oxygen ForegroundNegative (View and Selection) |
| Oxygen | `warning` | Oxygen ForegroundNeutral (View and Selection); Konsole Color3, Color3Intense and Color3Faint |
| Oxygen | `success`, Python, executable, string | Oxygen ForegroundPositive (View and Selection); Konsole Color2, Color2Intense and Color2Faint |
| Oxygen Dark | text (`foreground`) | Oxygen ForegroundNormal (View, Window, Button, Tooltip, Complementary), WM inactiveForeground, ForegroundInactive; Konsole Foreground |
| Oxygen Dark | `primary` (orange and blue), PDF, deb, keyword, keyword-flow, tag, heading | Oxygen Selection BackgroundNormal (orange `#F79F52`); the blue set below |
| Oxygen Dark | `secondary`, audio, C++, image, type, builtin-type, function, property, link tokens | Oxygen ForegroundLink, DecorationFocus, DecorationHover and BackgroundAlternate; Konsole Color4, Color4Intense and Color4Faint |
| Oxygen Dark | `accent`, video, class tokens | Oxygen ForegroundActive (View and Complementary) and ForegroundVisited (Complementary); Konsole Color5. The shipped `accent` `#F0D5C2` (DecorationFocus) is a borrowed value outside these candidates, which are violets only |
| Oxygen Dark | `error`, broken symlink | Oxygen ForegroundNegative (View and Selection); Konsole Color1, Color1Intense and Color1Faint |
| Oxygen Dark | `warning`, archive, number, constant | Oxygen ForegroundNeutral (Selection and View); Konsole Color3, Color3Intense and Color3Faint |
| Oxygen Dark | `success`, Python, executable, string | Oxygen ForegroundPositive (Selection and View); Konsole Color2, Color2Intense and Color2Faint |

The message-box and response-dialog colors of MC classic on the lightgray dialog (success, warning and error frames and titles, and the matching focused buttons) are limited by the palette: the semantic colors reach 1.75, 2.25 and 3.33 there, which the reasons name.
The skin itself draws error dialogs with a red fill, which is a different surface than the `dialog` fill.

## File-type colors

`color` and `background_color` in `filetypes.toml` accept `$<key>` with one of the 13 file-type keys.
`color = "$archive"` uses the `ft-archive` color.
The 13 keys are `default`, `video`, `image`, `python`, `archive`, `pdf`, `deb`, `audio`, `cpp`, `text`, `model`, `executable` and `broken-symlink`.
The CSS variable generated for each key is `ft-<key>` (for example `$ft-archive`), because an unprefixed `$text` would collide with Textual's own `$text` variable.
Other theme colors are accepted as well, such as `$accent`, `$error` or any theme variable; file-type keys are looked up first.
Any other value, such as `#FF0000`, is used unchanged in every theme.
An unknown name uses the default file color (`ft-default`) and shows one warning notification per section and name per start.
Colors are resolved at render time, so a theme switch recolors the file list without reloading the directory.
The shipped defaults live in `FileTypeConfig.default_items` (`config/filetypes.py`) and use names only.
Existing user files written earlier have no colors and must add `color = "$…"` entries.
Terminal palette colors follow the same rule: `[terminal]` key `red` becomes `$term-red`.

`build_textual_theme` also publishes one `syntax-<key>` variable per `[syntax]` key (for example `syntax-string`).
These variables are derived data, not user-facing keys, and no stylesheet references them.
They let any `App` consumer, such as the editor, rebuild the text-area theme from `app.current_theme.variables`; `theme_variables` and `variable_defaults` do not include them.

## Colors in widgets

No color literal may appear in `nova_navigator`, `nova_widgets` or `nova_editor`, except the exceptions on the allow-list in `tests/test_no_hardcoded_colors.py`.
Each exception is a `*`, `#*` or specific-literal entry with an owner and a reason: the crash-report renderer in `debug_analytics.py` (permanent) and the rgb format template in `icon.py` (permanent).
Use theme variables (`$accent`, `$on-dialog`, `$ft-executable`, ...) in `nn.tcss` and in `DEFAULT_CSS`.
A color that a widget needs in Python comes from a component class, read at render time with `get_component_rich_style(name, partial=True)`.
Component classes are declared in `COMPONENT_CLASSES` and styled in CSS, for example `hint-bar--chord`, `keybindings-dialog--key-badge` and `highlight-left-only` / `highlight-right-only` / `highlight-different`.
Because the style is read at render time, a theme switch needs no refresh call for these.

Text that sits on the dialog fill uses `$on-dialog`; the fill itself is `$dialog`.
The colour-literal allow-list `ALLOWED` in `tests/test_no_hardcoded_colors.py` holds only the contrast engine's and the theme package's computed colours; widgets and `derive.py` use theme variables and `with_alpha`, never `Color(*rgb)` blends.
Rules for Textual-owned widgets that the editor also shows (`Toast`, `Tab`) live in `src/nova_widgets/theme/textual_widgets.tcss`, which `NovaNavigator`, `NovaEditApp` and the dialog tester apps load through `textual_widgets_css()`.

Key badges (`keybindings-dialog--key-badge`, the key chips of the keybindings dialog) set their text color to `$foreground`, not `$text`.
`$text` is Textual's automatic-contrast color, which resolved to white on the light badge surface of a light theme, so the badge text was white on white.
`$foreground` is the theme's own text color, dark in `nova-light` and light in `nova-dark`, so a badge stays readable in every shipped theme.
`test_keybindings_dialog_badge_switch` guards this by checking that the badge text and background differ in every shipped theme.
The badge background is `$panel`; the contrast check holds the pair `keybindings.badge` to TEXT 4.5, and the switch test checks the same 4.5 floor at runtime (`_MIN_BADGE_CONTRAST`).
New key badges use `$foreground` for their text.

Two Python caches hold colors across renders and need an explicit refresh on theme change:

- `JobStatusIcon` keeps its pulse frames. It watches the app theme and rebuilds the frames when the failed state is shown: `self.watch(self.app, "theme", self._on_theme_changed, init=False)`.
- `JobListView` (in `JobsDialog`) caches its resolved styles and compares `app.theme` with the name it cached, so it rebuilds on the next render after a switch.

`CustomBorderMixin` needs no refresh: its border cache is not stale after a switch.
Any new Python-side cache of a color must follow one of these two patterns.

The guard `tests/test_no_hardcoded_colors.py` scans `.py` and `.tcss` files of the three packages for color literals.
Every allow-list entry names an owner: `permanent` entries are reasons a literal stays; `ACT5` and `ACT6` entries are deleted by their owner when the colors move to variables.
A stale entry fails the test whatever its owner: an entry that matches no literal, or a `*` entry when no literal lies under its path.
The exemption `nova_navigator/debug_analytics.py` is permanent: it prints crash reports to stderr outside the Textual app, where no theme exists.
The switch test `tests/nova_navigator/test_theme_switch_colors.py` switches a dark theme to a light one with each probed UI open and fails when a nova-dark-only color remains in the screenshot or a component style does not follow the theme.
Its exclusion constant (`_ACT5_FILETYPE_EXCLUDED`) lists the only colors allowed to survive, each with its owner.
Each excluded color must be nova-dark-only; `test_exclusions_are_dark_only_colors` fails on a stale exclusion.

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
def syntax_variable(key: str) -> str
def syntax_variables(theme: ResolvedTheme) -> dict[str, str]
def text_area_theme_from_variables(name: str, variables: Mapping[str, str]) -> TextAreaTheme | None
def parse_color(value: object) -> str  # raises ColorError
```

- `load_themes` returns a `ThemeLoadResult` with `themes` (name to `ResolvedTheme`, first source first) and `errors`.
- `build_textual_theme` returns Textual's `Theme`; the file-type and terminal colors are passed through its `variables`.
- `build_text_area_theme` returns Textual's stock `TextAreaTheme`.
  `nova_editor` has its own vendored `TextAreaTheme` class; converting field by field is the consumer's job (`TextAreaTheme.from_textual` does it for the editor).
- `theme_variables` returns the extra CSS variables (`ft-*`, `term-*`) of a theme.
- `variable_defaults` returns the `ft-*` and `term-*` variables of `nova-dark`.
  The app must return it from `App.get_theme_variable_defaults`.
  Custom variables resolve only if they are known when the stylesheet first parses.
  Without these defaults, switching to another theme later would raise `UnresolvedVariableError`.

## Shipped themes

The ten shipped themes are `nova-dark`, `nova-light`, `mc-classic`, `nord`, `breeze-dark`, `breeze-classic`, `oxygen`, `oxygen-dark`, `solarized-dark` and `solarized-light`.
`gruvbox` was removed in ACT11.
A user theme with `base = "gruvbox"` is reported as `unknown base 'gruvbox'` and the built-in fallback applies; copy the old values into the user theme file to keep them.
`nova-dark` mirrors the look of the application before themes existed.
`nova-light` uses darker `accent`, `warning`, `error` and `success` values than `nova-dark`, so they stay readable on its light background.
Its `accent` is a purple (`#6A3FA0`), distinct from the brown `warning` (`#9A5B00`).

Nord uses the published Nord palette (nord0 to nord15, plus nord3 bright for comments): Polar Night grounds, Snow Storm text, Frost for `primary`, `secondary` and `accent`, Aurora for the semantic colors and most file types.
Solarized dark and Solarized light use the published Solarized palette; the light theme uses the official light terminal mapping (swapped `black`, `white` and the bright pair).
They differ from Solarized's published guidance in these keys: the foreground is base1 (dark) and base02 (light) instead of base0 and base00, which leaves room for the 70 to 75 percent muted and disabled variants (base00 is 4.13 on base3); Solarized light uses base01 and base02 for the chrome fills (`primary`, `secondary`, `accent`) because no accent reaches 4.5 on base3, with base03 as the text on fills (`on-fill`).
MC classic follows the mc 4.8.30 default skin (`/usr/share/mc/skins/default.ini`), `filehighlight.ini` and the syntax files in the 16-color VGA palette.
It differs from the skin where the skin fails the check: menus and selections are black on cyan (the skin's white on cyan is 3.1), dialogs are black text on a lightgray fill (`dialog = "#AAAAAA"`, skin section `dialog`), and editor comments are green (as in `b.syntax`) and strings brightgreen (as in `toml.syntax`) because the brown comments and green strings of `python.syntax` fail on blue.
Every value of these four palette themes, Breeze Dark included, is a published palette entry; `tests/nova_widgets/theme/test_palettes.py` checks it.
The findings that remain are the accepted exceptions of [Accepted exceptions](#accepted-exceptions) and the ACT15 proposals, counted per theme below.

Breeze Dark uses the published KDE Breeze Dark colors.
Its `ui` and `filetype` values come from the `BreezeDark.colors` scheme of the `kde-style-breeze` package, version 6.8.2 (the Window, View, Button, Header, Selection and focus roles), and its `[terminal]` values come from the Konsole `Breeze.colorscheme` file at <https://invent.kde.org/utilities/konsole/-/raw/master/data/color-schemes/Breeze.colorscheme> (last commit touching it: `dc63dd85`, 2023-11-13).
`syntax` uses the scheme's semantic colors, because the allowed sources have no Breeze syntax file.
Some roles borrow a value from another role of the scheme: `cursor` is the Button background, `accent` is the Selection link color, `on-fill` is Konsole's intense background (black), and `constant` and `bracket-match-background` borrow values in the same way.
The terminal follows Konsole's mapping with two substitutions: bright red and bright magenta use the normal `Color1` and `Color5` values (`#ED1515` and `#9B59B6`), because the Intense values fail the ANSI contrast pairs (2.80 and 2.59).
The terminal background keeps Konsole's own `#232627`, which differs from the darker pane color `#141618`.
Breeze Dark sets no `dialog*` keys: the scheme names no dialog role, and dialogs are drawn with the Window colors.
The contrast check reports 9 of 346 pairs below threshold and one state finding: 10 entries in all, 4 accepted and 6 proposed.
The four accepted are the red broken-symlink rows (text 3.79 and 4.26 against 4.50, and the two dimmed hidden rows at 2.32 and 2.46 against 3.00).
The five proposed pairs are the error button label (4.40), the success button label (2.51), the compare-different cursor row (2.33), the skipped text (3.64) and the row action hover (2.42).
No published red reaches 4.5 on these dark grounds, so the red findings are accepted under the rule of [Accepted exceptions](#accepted-exceptions).
The state check adds one proposed finding, the focused cursor row at a ratio of 1.15.
They are listed in the `breeze-dark` block of `tests/nova_navigator/themes/contrast_expected.py`.

Breeze Classic uses the published KDE Breeze light colors.
Its `ui` and `filetype` values come from the `BreezeClassic.colors` scheme of the `kde-style-breeze` package, version `4:6.8.2-0zneon+24.04+noble+release+build82` (the View, Window, Button, Selection and Complementary roles), and its `[terminal]` values come from the Konsole `Breeze.colorscheme` file at <https://invent.kde.org/utilities/konsole/-/raw/master/data/color-schemes/Breeze.colorscheme> (last commit touching it: `dc63dd85`, 2023-11-13).
`syntax` uses the scheme's semantic colors, because the allowed sources have no Breeze syntax file.
The theme is light, but its terminal is Konsole's dark `Breeze` scheme (background `#232627`), because the light `BlackOnWhite` scheme fails the green and cyan terminal pairs on white (2.83 and 2.60).
The scheme's dark Complementary areas (`#31363B`, `#3B4045`, Tooltip `#232627`) are not mapped to a key: as `panel` they give 92 findings, as `panel` with a light foreground 209, as `cursor` 65 to 78 and as `selected` 62, against a baseline of 61, so only `accent` (`#475057`, the window manager's title bar) uses one of them.
UI roles use Konsole values where the scheme's `.colors` values reach 4.2 at best: `primary` `#1B668F` (Color4Faint), `warning` `#B65619` (Color3Faint) and `image` `#186C60` (Color6Faint).
The hue family stays the role's.
The terminal follows Konsole's mapping with two substitutions: bright red and bright magenta use `Color1` `#ED1515` and `Color5` `#9B59B6`, because the Intense values fail the ANSI contrast pairs (2.80 and 2.59).
Borrowed values with no scheme role are `accent`, `border-blurred` (Tooltip BackgroundAlternate), `model`, the gutter and marker colors (`#4D4D4D`), and the `constant` orange (the warning orange, kept to stay in the hue family).
Breeze Classic sets `panel`, `cursor`, `selected`, `on-fill` (`#FCFCFC`) and `border-blurred`; it sets no `dialog*` keys, because the scheme names no dialog role and dialogs are drawn with the Window colors.
The contrast check reports 31 of 345 pairs below threshold, 14 accepted and 17 proposed.
They are ten hidden rows drawn dim at 2.53 to 2.95 against 3.00 (DEC-40 rule 1), eight text pairs at 1.44 to 4.28 against 4.50 (the warning orange on the light grounds, the archive, PDF and deb rows, the hint bar and the cursor-line numbers, the skipped text and the filter label), the filter input label (2.37) and edge (1.03), the dialog frames and titles (1.27 to 1.77), the table header cursor (1.39), the row action hover (2.42) and the dimmed inactive tab (2.99).
The state check adds two proposed findings, the focused and blurred cursor rows at ratios 1.01 and 1.02.
They are listed in the `breeze-classic` block of `tests/nova_navigator/themes/contrast_expected.py`.

Oxygen uses the published Oxygen light colors.
Its `ui` and `filetype` values come from the `Oxygen.colors` scheme of the `kde-style-oxygen` package, version `4:6.8.2-0zneon+24.04+noble+release+build61`.
Oxygen has no Konsole scheme of its own, so its `[terminal]` values come from the Konsole `BlackOnWhite.colorscheme` file at <https://invent.kde.org/utilities/konsole/-/raw/master/data/color-schemes/BlackOnWhite.colorscheme> (last commit touching it: `c8da8f3b`, 2016-07-16).
`warning` is the scheme's amber, `Color3` `#B26818`, because the `.colors` value `#B08000` reaches only 2.5 on the `#DAD9D8` window ground.
`error` is the Selection negative red `#9C0E0E`; the broken symlink keeps `#BF0303`.
`on-fill` is black (`#000000`, Konsole Color0), the only candidate that gives the warning button label 4.5 (white gives 4.3).
The terminal follows Konsole's mapping with substitutions: bright green, bright yellow, bright magenta and bright cyan use the normal colors (`#18B218`, `#B26818`, `#B218B2` and `#18B2B2`), because the Intense values are 1.33, 1.06, 2.63 and 1.22 on white.
Bright red and bright blue keep their Intense values (`#FF5454` and `#5454FF`), which pass.
Borrowed values with no scheme role are `secondary` (`#00316E`), `model` (`#4B4743`, WM inactiveForeground), the gutter and marker colors (`#706F6E`), and the file-type and syntax pairings: only dark published colors pass the dim threshold for hidden rows on white.
Oxygen sets `panel`, `cursor`, `selected` and `on-fill`; it sets neither `cursor-blurred`, `border-blurred` nor any `dialog*` key.
The contrast check reports 20 of 346 pairs below threshold, 7 accepted and 13 proposed.
They are four ANSI green and cyan pairs at 2.60 to 2.83 against 3.00, four text pairs of the amber on light grounds at 2.96 to 4.20 against 4.50 (the warning button, the hint bar and the skipped text), the filter bar (label 1.35, input 1.87, edge 1.01), the dialog frames and titles (1.00 to 1.50), the response dialog border and title (1.28), the table header cursor (1.33) and the row action hover (2.39).
No Konsole light scheme clears 3.00 for the green and cyan colors on white, so the terminal pairs are structural.
The state check adds three proposed findings: the blurred cursor row, the menu bar hover (1.06) and the focused cursor row (1.19).
They are listed in the `oxygen` block of `tests/nova_navigator/themes/contrast_expected.py`.

Oxygen Dark uses the published Oxygen dark colors: `OxygenDark.colors` of the `kde-style-oxygen` package, version `4:6.8.2-0zneon+24.04+noble+release+build61`.
Oxygen has no Konsole scheme of its own, so its `[terminal]` values come from the Konsole `Breeze.colorscheme` file at <https://invent.kde.org/utilities/konsole/-/raw/master/data/color-schemes/Breeze.colorscheme> (last commit touching it: `dc63dd85`, 2023-11-13), with the same two substitutions (bright red `Color1` `#ED1515`, bright magenta `Color5` `#9B59B6`).
The UI roles use these Oxygen Dark choices: `error` is `#ED1515` (Konsole Color1, the same red as the terminal), because the `.colors` negative `#BF0303` gives 2.38 to 2.59 on the grounds; `selected` is `#0057AE` (the link blue), because the scheme's light selection fill makes Textual choose dark text and breaks 12 pairs; `primary` is the Oxygen orange `#F79F52` (Selection BackgroundNormal); `warning` `#FFDD00` and `success` `#80FF80` are Selection-set values, which pass on the dark grounds where the View-set values fail.
`on-fill` is black (`#000000`, OxygenDark `[WM] activeBlend`, also Konsole BackgroundIntense), which gives the error button label 4.71; white `#FFFFFF` gives 4.45 and `#FCFCFC` 4.33.
Borrowed values with no scheme role are `accent` (`#F0D5C2`, DecorationFocus), the panel and cursor greys (`#262423` is the window ground; cursor `#323130`), `model` (`#DACEC3`, WM inactiveForeground; `#898887` gives 2.7 for the dimmed rows), the bracket-match color and the file-type and syntax pairings.
The terminal is Breeze's cool `#232627` beside the warm Oxygen greys.
Oxygen Dark sets `panel`, `cursor`, `selected` and `on-fill`; it sets neither `cursor-blurred`, `border-blurred` nor any `dialog*` key.
The contrast check reports 17 of 346 pairs below threshold, 4 accepted and 13 proposed.
They are the red error and broken-symlink rows (text 3.34 to 3.95 against 4.50, and the two dimmed hidden broken-symlink rows at 2.03 and 2.20 against 3.00), five field edges at 1.08 against 1.10, the dialog frames and titles (1.74 to 1.87), the compare-different cursor row (2.16), the row action hover (1.78) and the table header cursor (1.47).
No published red reaches 4.5 on these dark grounds, so the red findings are accepted under the rule of [Accepted exceptions](#accepted-exceptions).
The state check adds one proposed finding, the focused cursor row at a ratio of 1.14.
They are listed in the `oxygen-dark` block of `tests/nova_navigator/themes/contrast_expected.py`.

Run `uv run nn --check-themes` to see the contrast of every shipped theme (see [Checking contrast](#checking-contrast)).

The theme files live in `src/nova_widgets/theme/themes/` as package data and are read through `importlib.resources` (`shipped_themes_dir()`).
The built wheel currently includes only `nova_navigator`; the packaging fix (story 006) is needed before `nova_widgets/theme/themes/` ships in the wheel.

## Navigator integration

The navigator wires the theme package in `src/nova_navigator/themes/`.

- **Setting.** `[general] theme = "<name>"` in `settings.toml`; default `nova-dark`. Settings › General shows it as a choice field listing `theme_names`; confirming with OK applies the theme at once, Cancel changes nothing. A saved name that is not available stays in the list so OK leaves it unchanged.
- **User themes.** `~/.config/nova-navigator/themes/*.toml` (the app's config directory plus `themes`) are loaded once at start. A missing directory is not an error; files that are not `.toml` are ignored. A user file named like a shipped theme replaces it; if that file is invalid the shipped theme stays.
- **Start-up choice.** The saved theme is active from the first frame (it is assigned in `NovaNavigator.__init__`, before the app runs). If the saved name is empty it counts as not saved. If it is not available (for example a deleted user theme), `nova-dark` is used, a warning notification says so, and `settings.toml` is left unchanged, so restoring the file selects the theme again at the next start.
- **Notifications.** One warning per invalid theme file, naming the file and each error, plus the fallback notice; shown once per start after the main screen is mounted.
- **Contrast.** At start-up the navigator warns once per user theme that has low-contrast pairs (see [Checking contrast](#checking-contrast)).
- **Only Nova themes.** `install_themes` unregisters Textual's built-in themes and registers the Nova themes, so `App.available_themes` holds exactly the Nova set. It uses only public `App` API (`available_themes`, `unregister_theme`, `register_theme`, `theme`). If a Textual upgrade registers built-ins differently, the test `test_available_themes_are_exactly_the_nova_set` fails. `NovaNavigator.get_theme_variable_defaults()` returns `variable_defaults()` so every theme resolves all Nova CSS variables.
  `nova_navigator.themes.install.install_themes(app, service)` keeps the `(app, service)` signature and calls the shared `nova_widgets.theme.install_themes(app, themes, initial)` with the service's themes and initial name.
- **API for the picker.** `NovaNavigator.apply_theme(name)` previews without saving, `save_theme(name)` applies and writes `settings.toml`, `theme_names` lists the selectable names, `selected_theme_name` is the saved value while `app.theme` is the active one (they differ after a fallback). Unknown names raise `KeyError`. `nova_widgets.theme_picker.ThemePicker(names, current, on_preview)` is the reusable picker dialog (menu entry Theme… in the gear menu): `on_preview` is called as the cursor moves; the caller applies the confirmed name with `save_theme` or restores the original with `apply_theme`. Names are whitespace-stripped everywhere, and `save_theme` shows an error notification instead of raising when `settings.toml` cannot be written (`save_settings`).
- **Not supported.** `toggle_dark` is not available (it targets Textual's built-in themes); reloading user themes while the app runs is not supported.

The editor's syntax, gutter, cursor and selection colors follow the active theme and update on a switch; see [Theming in the editor](editor.md#theming).

## nova_edit integration

The standalone `nova_edit` (`ned`) uses the same theme package with its own settings.

- **Shipped themes only.** `NovaEditApp` loads only `shipped_themes_dir()`.
  It never reads `~/.config/nova-navigator/themes/`, so navigator user themes are not offered in `ned`.
- **Setting.** `[general] theme = "<name>"` in `~/.config/nova-edit/settings.toml`; default `nova-dark`.
  The file is separate from the navigator's `settings.toml`.
  Other keys in an existing file are kept when the theme is saved.
  The settings file is rewritten in place, not atomically.
  An unparsable file is treated as having no saved theme and is overwritten on the next save.
- **Start-up choice.** `NovaEditApp.__init__` installs the themes with `install_themes`, so the saved theme is active from the first frame and the built-in Textual themes are hidden.
  An empty, unparsable or non-string value counts as no saved theme.
  A name that is not available uses `nova-dark`, shows one warning notification on mount, and leaves the file unchanged.
- **Picker.** View > Theme… (`editor.theme_picker`, no default key) runs `NovaEditApp.pick_theme` with the same `ThemePicker` as the navigator.
  The highlighted theme is previewed; OK (Enter) saves it, and Cancel (Escape) restores the previous theme and writes nothing.
  A write error shows an error notification, and the chosen theme stays active for the session.
- **Directory.** `--config-dir` moves the settings file together with `keybindings.toml`.
- **Without settings.** `NovaEditApp(settings=None)`, used by tests and embedding, keeps the choice for the session only and writes nothing.

## Screenshots for review

`uv run theme_screenshots --out DIR` writes one SVG per shipped theme and view (`<view>-<theme>.svg`, 10 themes x 6 views).
The views are `main`, `dialog` (a confirmation box), `menu` (the gear menu open), `menu-input` (the gear menu with its second row highlighted, then a dialog with a focused input), `editor` (`hello.py` in the built-in editor) and `terminal` (fixed ANSI, 256-color and truecolor content through a fake PTY, so no shell runs).
Textual exports only the top screen, so the highlighted menu row of `menu-input` is not visible under the dialog; the `menu` view shows the highlight.
Every view renders at a fixed 120x40 terminal size.
Options: `--root DIR` (sample and config directory, default `<tempdir>/nova-theme-shots`), `--themes a,b` and `--views a,b` to render a subset.

The output is deterministic on one host: the sample directory has fixed names and mtimes, the listing times are formatted in UTC, the terminal is fake, the config directory is recreated for each render, and the cwd is restored afterwards.
The test suite checks that two renders of the main view are identical; byte-identical output across hosts is not tested.
The code is in `src/tools/theme_screenshots.py`.

`--today` writes only `main-today.svg`, the main screen with no theme applied.
The generator is the one from the new tree, but it runs against the old tree's project and venv, so the app code it imports is the old tree's.
Run it from the new tree's script against the old tree's environment: `uv run --project <old-tree> python <new-tree>/src/tools/theme_screenshots.py --today --out DIR`.
If the script cannot be pointed at by path, copy `src/tools/theme_screenshots.py` into the old tree and run it there.

## Extending

Adding a color key to `[filetype]`, `[terminal]` or `[syntax]` is a contract extension.
Today every key in these sections is required unless a `base` supplies it, so an older user theme that lacks the new key fails to load.
Keeping older user themes loading needs a loader default for the new key; the loader does not provide one yet.
Update `schema.py`, the loader, the tests in `tests/nova_widgets/theme/` and this page together.
