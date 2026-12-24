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
Optional: `panel`, `border-blurred`, `on-fill`, `cursor`, `cursor-blurred`, `on-cursor`, `selected`, `dialog`, `response-background`, the error-box keys `error-box`, `on-error-box` and `dialog-error-frame`, the compare keys `compare-left-only`, `compare-right-only` and `compare-different`, and the dialog-scoped keys `dialog-border`, `dialog-title`, `dialog-edge`, `dialog-field-edge`, `dialog-primary`, `dialog-success`, `dialog-warning` and `dialog-error`, and the dialog button keys `dialog-button`, `on-dialog-button`, `dialog-button-edge`, `dialog-button-ring` and `on-dialog-button-ring`, the focus alpha `focus-fill-alpha`, and the collapsible and popup keys `collapsible`, `on-collapsible`, `popup`, `on-popup` and `popup-border`, and the dialog text `on-dialog`, and the ACT18 fix keys `popup-title`, `error-box-title`, `response-frame`, `dialog-button-default`, `dialog-button-default-edge`, `dialog-tab`, `dialog-tab-inactive`, `dialog-tab-inactive-alpha` and `icon-hover`, and the eight destructive keys `destructive-box`, `on-destructive-box`, `destructive-frame`, `destructive-title`, `destructive-button`, `on-destructive-button`, `destructive-button-focus` and `on-destructive-button-focus`.
The keys from `menu` to `pane-focus-tint` in the table below are optional too.
The optional set has 79 keys: the 54 counted by the earlier groups (the base, dialog-scoped, compare, `response-background`, dialog button, menu, pane-header, input, footer, hint bar and focus keys, `pane-focus-tint` and the error-box keys), plus `on-dialog-button-ring`, `focus-fill-alpha`, `collapsible`, `on-collapsible`, `popup`, `on-popup`, `popup-border` and `on-dialog`, plus the eight fix keys of DEC-99 (R2/R3) named above, plus `icon-hover`, plus the eight destructive keys (see "Destructive dialog keys").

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
| `on-dialog` | `$on-dialog`, the text of the dialog body, the dialog rule, tabs and collapsible rows, used as given (`oxygen` sets the Window `ForegroundNormal` `#221F1E`, which the best-readable rule would turn into black) | the best readable of `foreground`, `background`, `on-fill` on `dialog` (`foreground` without `dialog`) |
| `response-background` | `$response-background`, the fill of the response dialog | `error-darken-2` |
| `error-box` | `$error-box`, the fill of the error message box (`MessageBox(variant="error")`) | `error-darken-3` |
| `on-error-box` | `$on-error-box`, the text of the error message box, used as given | `$on-dialog`, the dialog's own text colour |
| `dialog-error-frame` | `$dialog-error-frame`, the frame and title of the error message box (only this box; the response dialog and the invalid input keep `dialog-error`) | `$dialog-frame-error` (the `dialog-error` key, else the 732fa39 frame) |
| `error-box-title` | `$error-box-title`, the title of the error message box, and `$response-title`, the title of the response (confirm) dialog | `$on-error-box` (the error box) and `$on-response-background` (the response dialog), the title colours before the key existed; `mc-classic` sets `#FDBC4B` (`[error]` `errdtitle`), `solarized-light` `#586E75` |
| `response-frame` | `$response-frame`, the frame of the response (confirm) dialog | `$accent`, the 732fa39 frame; the non-Nova themes set the frame of their original's confirm box (`mc-classic` `#FFFFFF`, Nord `#BF616A`, Solarized dark `#A92049`, Breeze `#DA4453`, Oxygen `#BF0303`, Solarized light `#DC322F`) |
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
| `field-selection` | `$field-selection-background`, the selected text of a dialog text field (`Input.dialog-field`), which is the whole initial value when the dialog opens | the `$input-selection-background` value |
| `on-field-selection` | `$field-selection-foreground`, the text colour of that selection | the `$input-selection-foreground` value |
| `footer-key` | `$footer-key-background`, the fill of a footer key cell | transparent (Textual's own default) |
| `on-footer-key` | `$footer-key-foreground`, the text of a footer key cell, used as given | the footer key derivation: `accent` when it reads on the panel, else `foreground` |
| `hintbar-label` | `$hintbar-label`, the text of the main footer (the hint bar) labels | `foreground` |
| `hintbar-key` | `$hintbar-key`, the fill of a hint bar key cell. Unlike `footer-key`, which colours only Textual's `Footer` (the dialog footer), this key and the two around it colour the main footer | `foreground` (the bar draws its keys as bold reverse video) |
| `on-hintbar-key` | `$on-hintbar-key`, the text of a hint bar key cell, used as given | the `panel` colour when `hintbar-key` is absent (reverse video); else the best readable candidate over `hintbar-key` |
| `list-cursor-blurred` | `$list-cursor-blurred`, the blurred cursor row of lists and trees (`$block-cursor-blurred-background`), decoupled from `selected` | `selected` when it is set, else `primary` at 30% |
| `focus-ring` | the focus colour F: a focused `Input` or `Select` is F at `focus-fill-alpha` % over its own fill (`$focus-fill`) and its edge is that fill (`$focus-edge`); no ring is drawn. `$focus-frame` is F, what the state check measures | absent: the focus fill `primary` at 25% (`$focus-fill`) and edge the same |
| `focus-fill-alpha` | the percentage 0..100 of F in `$focus-fill` and in the tint of a focused dialog field (`$input-focus-tint`, `<ring> <alpha>%`). Added because no existing key can carry a per-theme alpha (`pane-focus-tint` is the pane's and is `0` in the ring themes); the fallback of ACT18 Q2 | 25 (Nova's `primary` 25%); only read with a `focus-ring` |
| `pane-focus-tint` | `$pane-focus-tint`, the `background-tint` of the focused file pane (`DirectoryBrowser:focus` in `nn.tcss`); the value is a number from 0 to 100, the percentage of `foreground` laid over the pane, not a color (booleans, strings and values outside 0..100 are rejected); `0` draws no tint | absent: 5, the tint Nova dark draws. Eight shipped themes set `0` (the original draws no tint): `mc-classic`, `nord`, `solarized-dark`, `solarized-light`, `breeze-dark`, `breeze-classic`, `oxygen` and `oxygen-dark`; `nova-dark` and `nova-light` are Nova themes without an external original and leave it absent |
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
| `dialog-edge` | `$dialog-edge`, `$dialog-edge-primary`, `$dialog-edge-success`, `$dialog-edge-warning`, `$dialog-edge-error` | blurred edge of inputs, selects and lists, the dropdown frame, and of buttons without `dialog-button-edge`; the checkbox box uses `$on-dialog`; the four role variables are the edge of an unfocused role button | `$surface`; each role variable is the button's own fill, `<role>-muted` (`block $<role>-muted` as Textual draws it) |
| `dialog-field-edge` | `$dialog-field-edge` | blurred edge of a dialog text field (`Input.dialog-field`); a theme whose original draws no frame sets the field's own fill | `dialog-edge` |
| `dialog-primary` | `$dialog-primary`, `$dialog-primary-hover` | edge of a hovered default and primary button, and of a focused input, select or checkbox (a focused button's edge is `$dialog-button-focus-edge`: the `dialog-button-ring`, else this key) | `primary`; hover is `$primary-hover` |
| `dialog-success`, `dialog-warning`, `dialog-error` | `$dialog-success`, `$dialog-warning`, `$dialog-error` and their `-hover` variables | frame and title of a success, warning or error message box, the edge of the matching focused or hovered button; `dialog-error` also frames and titles the response dialog and the invalid input | the role color; hover is `$success-hover`, `$warning-hover`, `$error-hover` |

Textual's `$accent`, `$primary` and the other role variables pass the theme's color through `lighten(0)`, which can move a channel by one (`#FFA62B` is `#FEA62B`); an absent key draws that value, as `732fa39` did, not the raw `[ui]` color.

When a key is given, its `-hover` variable is the given color itself (the edge does not change on hover); when it is absent the hover edge is the role's derived hover shade, as before.

Only MC classic sets them, from the mc 4.8.30 default skin (`skins/default.ini`), with the colour names resolved in the Konsole Breeze palette in which mc is drawn (the dialog fill is white `#FCFCFC`, the skin's lightgray):

| Key | Value | Skin source |
|---|---|---|
| `dialog-border` | black `#232627` | `[dialog]` `_default_`, foreground black |
| `dialog-title` | blue `#1D99F3` | `[dialog]` `dtitle = blue;lightgray` |
| `dialog-edge` | black `#232627` | `[dialog]` `_default_`, foreground black |
| `dialog-button-edge` | lightgray `#FCFCFC` = the button fill | `[dialog]` `_default_ = black;lightgray` (default.ini:45): mc draws an unfocused button as plain text on the dialog, so the edge is the fill (DEC-99 R1) |
| `dialog-button` | lightgray `#FCFCFC` | `[dialog]` `_default_ = black;lightgray`: an unfocused button is drawn on the dialog fill |
| `on-dialog-button` | black `#232627` | `[dialog]` `_default_`, foreground black |
| `dialog-primary` | cyan `#1ABC9C` | `[dialog]` `dfocus = black;cyan` (default.ini:46): the edge of a focused dialog control (M4) |
| `dialog-error` | cyan `#1ABC9C` | `[dialog]` `dfocus` (M4): an mc dialog has no red button; the red is the error box fill `error-box` / `response-background` `#ED1515` (`[error]` `_default_ = white;red`) |
| `dialog-warning` | cyan `#1ABC9C` | `[dialog]` `dfocus` (M4): mc has one dialog look and no warning box |
| `dialog-success` | cyan `#1ABC9C` | `[dialog]` `dfocus` (M4): mc has one dialog look and no success box |

`mc-classic` sets `dialog-button-ring` `#1ABC9C` and `on-dialog-button-ring` `#232627`: its focused button is black on cyan (`dfocus = black;cyan`, default.ini:46), the fill of the focused button; no ring is drawn.

#### Dialog button keys

These four optional keys set the look of a button inside a dialog (`#dialog_box`); buttons outside a dialog keep Textual's look.
When they are absent the button draws what it drew before the keys existed: Textual's variant look (`$<role>-muted` fill, `$text-<role>` label; the default button `$surface` and `auto 90%`), and the role fill with its `$on-<role>` text when focused.
`derive.py` always defines the variables, so the CSS has no branches.

| Key | Variables | Meaning | Default when absent |
|---|---|---|---|
| `dialog-button` | `$dialog-button-fill`, `$dialog-button-fill-<role>` | fill of an unfocused button, every variant | the variant's muted fill (`$<role>-muted`; the default button `$surface`) |
| `on-dialog-button` | `$dialog-button-label`, `$dialog-button-label-<role>` | label of an unfocused button, every variant | `$text-<role>` (the default button `auto 90%`) |
| `dialog-button-edge` | `$dialog-button-edge`, `$dialog-button-edge-<role>` | frame of an unfocused button, every variant; buttons only | `dialog-edge` (`$dialog-edge`; each role variable `$dialog-edge-<role>`, the button's own muted fill without `dialog-edge`) |
| `dialog-button-default` | `$dialog-button-fill-primary` | the unfocused fill of the default (accepting, OK) button of a dialog, which is the `-primary` variant; Cancel keeps `dialog-button`. Breeze tints it: Highlight `#3DAEE9` at 20 % over the button fill (`breezehelper.cpp:700-702`) | `dialog-button` (the plain button) |
| `dialog-button-default-edge` | `$dialog-button-edge-primary` | the unfocused frame of that button | `dialog-button-edge` |
| `dialog-button-ring` | `$dialog-button-focus-fill` and `-focus-edge` (each also `-<role>`) | the fill of a focused button, and its edge (focus by fill: no ring is drawn; the key name is kept for user themes) | the role fill and `$dialog-<role>` (the focus look of before) |
| `on-dialog-button-ring` | `$dialog-button-focus-label` (also `-<role>`) | the label of a focused button when `dialog-button-ring` is set | the automatic text on the ring colour (`auto 87%`) |

The disabled label is dimmed (`auto 50%`) when `dialog-button` or `on-dialog-button` is set; `dialog-button-ring` and `dialog-button-edge` alone do not trigger it.

The unfocused frame is `dialog-button-edge`; a theme whose original draws no button frame sets it to the fill.
`dialog-edge` keeps framing the inputs, selects and lists of a dialog, so a button-only frame changes no other widget; without `dialog-button-edge` the button frame is `dialog-edge`, as before.
Nova dark and Nova light set none of the four keys (no original), so their buttons keep the variant look.
A disabled button of a theme that sets `dialog-button` or `on-dialog-button` has a label dimmed to 50% (`$dialog-button-label-disabled`, `-<role>`); without them it keeps Textual's disabled look.
The originals' disabled look (KDE `[ColorEffects:Disabled]`) is not modelled (named gap).
Focus is shown by fill in every theme: a focused Input, Select or Button in a dialog takes the focus colour of the original (`focus-ring` for the field tint, `dialog-button-ring` for buttons) as its fill. No ring or frame is drawn in a colour other than the fill; the Select keeps the `732fa39` `tall` border, and a `Checkbox` keeps Textual's own focus look.
`focus-ring` and `dialog-button-ring` keep working in user theme files under the same names; only what they paint changed (a fill instead of a ring or edge).

The KDE themes set the keys from their originals; every value has its source key:

| Theme | `dialog-button` | `on-dialog-button` | `dialog-button-edge` | `dialog-button-ring` |
|---|---|---|---|---|
| `breeze-dark` | `#292C30` (`[Colors:Button]` `BackgroundNormal`) | `#FCFCFC` (`[Colors:Button]` `ForegroundNormal`) | `#292C30` = fill (the `#535659` outline is a shape, B1, DEC-79) | `#2F5367`: Highlight `#3DAEE9` 30 % over the fill (`breezehelper.cpp:678-681`, `Blend_Value` `breezemetrics.h:176`) |
| `breeze-classic` | `#EFF0F1` (`[Colors:Button]` `BackgroundNormal`) | `#232627` (`[Colors:Button]` `ForegroundNormal`) | `#C6C8C9` computed | `#BADCEF`: Highlight `#3DAEE9` 30 % over the fill (`breezehelper.cpp:678-681`, `breezemetrics.h:176`) |
| `oxygen` | `#DFDCD9` (`[Colors:Button]` `BackgroundNormal`) | `#221F1E` (`[Colors:Button]` `ForegroundNormal`) | `#DFDCD9` = fill (DEC-99 R1) | `#3AA7DD` (View `DecorationFocus`) |
| `oxygen-dark` | `#393532` (`[Colors:Button]` `BackgroundNormal`) | `#FFEAE1` (`[Colors:Button]` `ForegroundNormal`) | `#393532` = fill (DEC-99 R1) | `#F0D5C2` (View `DecorationFocus`) |

The Breeze Classic frame is computed, not stated: `mix(Button, ButtonText, 0.2)` (`breezehelper.cpp:705-706`, the default `frameContrast` 0.2, because the `.colors` files have no key for it).
Breeze Dark has the same outline (`#535659`), but it is a shape of the original's button, so `breeze-dark` sets the edge to the fill.
The Oxygen unfocused button is the flat `Button` slab with edge = fill (DEC-99 R1; the `calcShadowColor(Button)` shadow edge of RES1, `oxygenhelper.cpp:319-336`, is not drawn); the focused button is the View `DecorationFocus` as a fill.
The labels of a focused button (`on-dialog-button-ring`) are `#FCFCFC` (`breeze-dark`), `#232627` (`breeze-classic`), `#FFFFFF` (`oxygen`, `[Colors:Selection]` `ForegroundNormal`) and `#262423` (`oxygen-dark`).
Named gaps: Oxygen draws the button as a gradient and the focus as a glow, so Nova draws the flat `Button` value and the glow as the focused fill (`mechanism gap`).
The Breeze default-button tint (`breezehelper.cpp:700-702`) and the hover shade are not drawn (`mechanism gap`).

The VS Code ports set the buttons from `button.background`, `button.foreground` and `focusBorder`, with the alpha stripped so the colour is solid (`original renders it so`, DEC-70.1).
Ports set no `button.border`, so the edge is the fill.
Where a port leaves `button.foreground` unset, the label is VS Code's default, `buttonForeground = Color.white` (`src/vs/platform/theme/common/colors/inputColors.ts` in microsoft/vscode at commit `a38db49981ec29c165b17698ddd30ff44a9e2912`, line 113).

| Theme | `dialog-button` | `on-dialog-button` | `dialog-button-edge` | `dialog-button-ring` |
|---|---|---|---|---|
| `nord` | `#434C5E` (`button.secondaryBackground`: OK and Cancel alike) | `#D8DEE9` (`button.secondaryForeground`) | `#434C5E` = fill | `#88C0D0` (`button.background`, alpha stripped: the focused fill; label `#2E3440`, `button.foreground`) |
| `solarized-dark` | `#196E6C` (`button.background` `#2AA19899` 60 % over the dialog fill `#00212B`) | `#FFFFFF` (`button.foreground` unset in the port: VS Code default `Color.white`, DEC-76 Q3) | `#196E6C` = fill | `#2AA198` (`focusBorder`, alpha dropped: the focused fill; label `#FFFFFF`) |
| `solarized-light` | `#AC9D57` (`button.background`) | `#FFFFFF` (VS Code default, DEC-76 Q3) | `#AC9D57` = fill | `#B58900` (`extensionButton.prominentBackground`, the focused fill, contrast 2.62 against the dialog fill `#EEE8D5` versus 2.22 for the unfocused fill; label `#FFFFFF`, VS Code default because `extensionButton.prominentForeground` is unset, DEC-76 Q3; DEC-99 R4) |

The Nova themes leave the keys unset in this release (no original).

Accepted findings on the dialog buttons and their frames (`nn --check-themes`):

| Theme | Findings | Reason |
|---|---|---|
| `solarized-light` | unfocused label of the five variants (`button.*.normal`: `#FFFFFF` on `#AC9D57`) | `original renders it so`: the port's fill with VS Code's default label (DEC-76 Q3) |
| `nova-light` | unfocused edge of the default button | `no original` |
| `mc-classic`, `nord`, `breeze-dark`, `breeze-classic`, `oxygen`, `oxygen-dark`, `solarized-dark` | none | |

#### Destructive dialog keys

A destructive dialog is a prompt that can lose data: the Delete confirmation, the overwrite and non-empty-directory prompts, and the two local-copy prompts (see `docs/dialog.md`, "Destructive Dialogs").
Eight optional `[ui]` keys give these dialogs their own look; all are colours.
A theme without the keys draws every dialog as it did before the keys existed, so leaving them out is the opt-out.
Hover is not themed by the destructive keys: a hovered button keeps the look of its variant.

| Key | Meaning |
|---|---|
| `destructive-box` | fill of the dialog box |
| `on-destructive-box` | text on that fill |
| `destructive-frame` | frame of the box |
| `destructive-title` | border title of the box |
| `destructive-button` | fill of an unfocused button, every variant; the edge is the same colour |
| `on-destructive-button` | label of an unfocused button |
| `destructive-button-focus` | fill of the focused button; the edge is the same colour |
| `on-destructive-button-focus` | label of the focused button |

The keys feed two families of variables: `$destructive-box`, `$on-destructive-box`, `$destructive-frame` and `$destructive-title` for a plain `Dialog` (Delete), and `$destructive-response-box`, `$on-destructive-response-box`, `$destructive-response-frame` and `$destructive-response-title` for the response dialog.
The buttons use `$destructive-button-fill`, `-label`, `-edge`, `-focus-fill`, `-focus-label` and `-focus-edge`, each with the suffixes `-primary`, `-success`, `-warning` and `-error` besides the default.
`derive.py` always defines them; a missing key gives the variable the dialog drew before (`$dialog*` and `$dialog-button-*` for a plain dialog, `$response-*` and `$dialog-button-*` for the response dialog).
The keys never read the error-box keys, and the error message box is unchanged.

Nova dark and Nova light set only `destructive-box`, `on-destructive-box` and `destructive-title`, equal to their response-dialog values: the overwrite prompt looks as before, and Delete takes that red.
They set no button keys, so their buttons keep the variant look.
The other themes set the box and the button keys from their original's error dialog; `mc-classic` takes the `[error]` section of `default.ini` (`_default_` white on red, `errdtitle` yellow, `errdfocus` black on light gray) for the box and the buttons.

#### Collapsible and popup keys

These keys colour the dialog-scoped collapsible and the popup panels (the Jobs, Bookmarks and theme picker popups, and the `PopupWidget` frame).
Every key is optional; absent keys give the colours drawn before they existed.

| Key | Variable | Meaning | Default when absent |
|---|---|---|---|
| `collapsible` | `$collapsible` | fill of a dialog-scoped `Collapsible` title | `$surface` |
| `on-collapsible` | `$on-collapsible` | text of a `Collapsible` title | `$block-cursor-blurred-foreground` |
| `popup` | `$popup` | fill of a popup panel (Textual's `$panel`) | `panel` when set, else Textual's generated panel |
| `on-popup` | `$on-popup` | text of a popup panel | `$foreground` |
| `popup-border` | `$popup-border` | frame of a popup panel | `$foreground` |
| `popup-title` | `$popup-title` | the border title of a popup panel (`PopupWidget` draws it in `border-title-color`; the stylesheet sets `$popup-title`) | `$popup-border`, the colour the title was drawn in before the key existed |

`$popup-lighten-1` and `$popup-lighten-2` are derived from the popup colour like Textual's `$panel-lighten-1` and `-2` (steps of `0.075` luminosity); without a `popup` key they equal the panel shades, so the Jobs rows, separator and "Clear all" button look as before.
`PopupWidget`'s own CSS uses Textual's `$panel` and `$foreground`, so the widget starts in any `App`; `textual_widgets.tcss` paints it with `$popup`, `$on-popup` and (class `-framed`, the default; `FRAMED = False` for the filter and go-to-path bars) `$popup-border`; the title is drawn in `$popup-title`.
The non-Nova themes set `popup-title` to their dialog title colour, because their frame colour is (nearly) the popup fill and the title was invisible in it.
The Bookmarks edit button keeps `$secondary` and `$accent`: no popup role equals them.

### Dialog tab keys

The tab labels of a dialog (`#dialog_box Tab`, Settings) read from `$dialog-tab` (active) and `$dialog-tab-inactive` (idle, written out as `<color> <percent>%`).

| Key | Variable | Meaning | Default when absent |
|---|---|---|---|
| `dialog-tab` | `$dialog-tab` | colour of the active tab label | `$on-dialog` |
| `dialog-tab-inactive` | `$dialog-tab-inactive` | colour of an idle tab label | `$on-dialog` |
| `dialog-tab-inactive-alpha` | `$dialog-tab-inactive` | the percentage 0..100 of that colour (a percentage like `focus-fill-alpha`) | `50` |
| `icon-hover` | `$icon-hover`, the fill of a hovered icon picker cell, used as given (a solid colour; `solarized-light` sets the port's `list.hoverBackground` `#DFCA8844` composited over the dialog fill, json:365/376) | `$accent 15%` |

Nord sets the alpha 40 (`tab.inactiveForeground #D8DEE966`); Solarized dark the tab colours `#D6DBDB` / `#93A1A1` at 100 %; Solarized light `#586E75` / `#586E75` at 50 % (design §3.10).

#### Derived variables

Every theme gets these variables, computed from its own `[ui]` colors; CSS uses them instead of Textual's automatic-contrast `$text*` colors.
The shipped CSS and `DEFAULT_CSS` use no lighten/darken shade except three deliberate uses: `$popup-lighten-2` for the jobs dialog separator (decorative, see `tests/nova_navigator/themes/contrast_ignore.py`), `$warning-darken-1` for the editor's read-only cursor fallback (`nova_editor/widget/_text_area.py`), and `$panel-lighten-1` in the `widget_tester` dev tool.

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
| `$hintbar-label`, `$hintbar-key`, `$on-hintbar-key` | the hint bar's label text, key fill and key text; with none of the keys set they are `foreground`, `foreground` and `panel`, and the bar draws its keys as bold reverse video as it always did |
| `$dialog`, `$on-dialog` | fill of the dialog box (transparent when the theme has no `dialog` key) and the text on it |
| `$on-menu` | text of an open menu: `foreground` (the inherited text colour of `732fa39`) when it reaches 3.0 on `primary`, else `$on-primary` |
| `$error-box`, `$on-error-box`, `$dialog-error-frame` | fill, text and frame of the error message box; with none of the keys set they are `error-darken-3`, `$on-dialog` and `$dialog-frame-error`, which is what the box drew before the keys existed |
| `$error-box-title`, `$response-title`, `$response-frame` | title of the error message box, title and frame of the response dialog (keys `error-box-title`, `response-frame`; defaults `$on-error-box`, `$on-response-background`, `$accent`) |
| `$popup-title`, `$dialog-tab`, `$dialog-tab-inactive` | border title of a popup, active and idle tab label of a dialog (see "Dialog tab keys") |
| `$destructive-*` | the box, frame, title and button variables of the destructive dialogs (the eight `destructive-*` keys; defaults are today's dialog and response variables, see "Destructive dialog keys") |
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

The loader reports these errors.
Each error has the shape `<file>: [section] key: message`; parts that do not apply are omitted.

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

The original themes are the reference: a theme reproduces its original, and a finding on an original is a fault of the check, not of the theme.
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
| FRAME | 1.45 | 1.47, Breeze Classic window frame `#C6C8C9` on `#EFF0F1` (Breeze Dark menu frame 1.98, mc menu frame `#FCFCFC` on `#1ABC9C` 2.35) | frames and borders of menus, dialogs, panes and the editor (ids containing `.border`) |
| BODY | 4.10 | 4.11, Solarized dark body text `#839496` on the cursor line `#073642` (Solarized light `#657B83` on `#FDF6E3` 4.13) | pane and editor body text on its own ground (default file colour, header row, editor text) |
| LABEL | 2.30 | 2.35 (2.348), mc menu label Konsole white `#FCFCFC` on cyan `#1ABC9C` (Breeze selection label `#FCFCFC` on `#3DAEE9` 2.43; the theme's pure white `#FFFFFF` on cyan measures 2.41) | text on a state fill: focused cursor row, focused button, menu highlight, pane titles, compare colours |
| MARK | 2.5 | 2.62, selected row text | marked rows, bold underlined selection |
| FAINT | 2.0 | 2.09, message box frame on the warning fill | faint decoration: shortcut column, editor line numbers and marker tokens, frames on variant fills |
| SEMANTIC | 2.4 | 2.51, error text on a panel | status colour used as text or edge on a panel |
| INACTIVE | 1.5 | 1.55, scrollbar thumb | disabled items and scrollbar thumbs |
| FIELD | 1.1 | 1.12, field edge in the fill tone | edges of fill-drawn fields and buttons |

The ratio is the WCAG 2 contrast ratio between the two colors of a pair.
The ANSI `black`, `bright-black`, `white` and `bright-white` colors are not checked when they act as the background tone: in a dark theme `black` and `bright-black` always, in a light one `white` and `bright-white` always, and in any theme a swatch whose contrast against `terminal.background` is below 1.5.
Dimmed text is modeled as the color 66% of the way from the background to the text color; terminals may draw it differently.

The original pairs that do not fit TEXT, DIM or GRAPHIC are checked under the kind that fits them, each with a fixture sample.
Compare colours drawn on the cursor row are not pairs: the original draws them unreadably, so the three compare-on-cursor pairs were dropped.

### State pairs

A state pair checks that a state (the focused or blurred cursor row, a menu highlight, a hovered side bar item) is distinguishable from the colour it sits on.
A state passes when one of three things holds: the WCAG ratio reaches the tier's ratio, the CIEDE2000 colour difference (delta E) reaches the tier's delta E, or a frame around the state reaches 3.0.
The tier `ACTIVE` needs a ratio of 1.20 or a delta E of 15; the tier `WEAK` needs a ratio of 1.10 or a delta E of 2.5.
`ACTIVE` applies to states the user must see at once (focused cursor row, menu highlight, active menu bar item, selected row).
`WEAK` applies to secondary states (blurred cursor row, blurred list cursor, menu bar hover, list hover, icon hover).
Both metrics are needed: the ratio misses hue-only differences on a pale fill, and delta E misses small luminance steps between two dark tones.
The two states that were once invisible, the Nord open-menu highlight (ratio 1.04) and the Solarized light open-menu highlight (ratio 1.00, identical colours), pass now.
Every state fill of the originals in the fixture passes.
The code is `nova_widgets/theme/contrast/state.py` (metric and tiers) and `nova_navigator/themes/state_pairs.py` (pairs).

### Cursor row and the mc blurred cursor

The text colour of the cursor row is a switch, the module constant `CURSOR_ROW_KEEPS_ITEM_COLOUR` in `directory_browser.py`.
Its default is `False`: the cursor row has one text colour (the one-colour rule for the cursor row), until the owner decides otherwise.
With `True`, a file-type or compare colour is kept on the cursor row, which is the look of `732fa39` for coloured types.
The mc classic skin draws no blurred cursor row, so `cursor-blurred` is the pane blue and the row is not drawn as in mc.
Its blurred list cursor is `list-cursor-blurred`, the cyan that mc's list box always draws.
The blurred cursor of the KDE themes is computed from the scheme, not measured: Breeze Dark and Breeze Classic set `ChangeSelectionColor` but disable the state effects, so the inactive selection is the window colour tinted 40 percent toward the selection colour; Oxygen and Oxygen Dark then apply the scheme's inactive colour effect to that tint.

### Status of a finding

Every finding of a shipped theme is listed in `tests/nova_navigator/themes/contrast_expected.py` with a status, a reason and the ratio.
`accepted` is an exception under the owner rule of [Accepted exceptions](#accepted-exceptions), with one of the named reasons given there.
`proposed` marks a finding that no named reason covers yet; the suite keeps the list of unresolved findings in `UNRESOLVED`, which must match the `proposed` entries.
No entry of a shipped theme is `proposed` in this release.
Nova dark has no entry.

### Control look

The control look of 732fa39 is the shared default: buttons, inputs and selects have no grey frame; a field's edge is the surface tone; a focused field is `$primary 25%`; a flat button fills with its variant and has a `$on-<role>` label when focused (the same `on-<role>` colour the check reads) and a `$text` label when hovered (`$<role>-lighten-2`).
With the `focus-ring` key, a focused `Input` or `Select` is filled with the ring colour at `focus-fill-alpha` % over its unfocused fill (`$focus-fill`); its edge is that fill (`$focus-edge`), so no frame in another colour is drawn, except that the name inputs (`Input.dialog-field`) and the `Select` keep `tall $dialog-primary` on focus, as at `732fa39`. In a dialog, the field fill and the Select overlay take `$input`, and the overlay edge is that fill.
A text field in a dialog that is a plain Textual `Input` (the name and user-menu input dialogs, class `dialog-field`, and the filter pattern of the copy and move dialog, which has the flat look of `nn.tcss` instead; the destination path of that dialog is a `Static` drawn in the same fill, text and edge) takes the same `$input` fill and `$on-input` text, and its focus tint is `$input-focus-tint`: the 5 % of `foreground` Textual draws, or the ring colour at `focus-fill-alpha` % when the theme sets `focus-ring` (a field fill the ring colour over it, no frame).
Its blurred edge is `$dialog-field-edge` and its selected text `$field-selection-background` / `$field-selection-foreground`; absent keys give `$dialog-edge` and the input selection, as before.
`mc-classic` sets them to what mc draws: no frame (the edge is the field's cyan) and the initial text as `inputunchanged` (`#7F8C8D` on cyan, the real render of `mc-real-c-dialog-mkdir` row 17; `inputmark` is only the text the user marks).
`mc-classic` (`dialog-primary` `#1ABC9C`) and `oxygen-dark` (`dialog-primary` `#F0D5C2`) draw the focus edge of a dialog control in the original's focus colour.
Named gap: `Checkbox`, and a `Button` outside a dialog or in a theme without `dialog-button-ring`, keep Textual's own focus look: a flat button's focus fill is its variant colour, not the field fill, so Nova paints no focus colour of the original on them.
A button in a dialog takes its fill, label and focus edge from the dialog button keys (see "Dialog button keys").
A message box frame and title use `$dialog-frame-<role>`: the `dialog-success`, `dialog-warning` or `dialog-error` key when the theme sets it, otherwise the 732fa39 frame `round $accent`. The error box uses `$dialog-error-frame` for it, which is that same value unless the theme sets `dialog-error-frame`; its fill is `$error-box`, its text `$on-error-box` and its title `$error-box-title`.
The response (confirm) dialog draws its frame in `$response-frame` and its title in `$response-title`; the default-variant `MessageBox` (About, Yes/No questions) has no error surface and keeps `$dialog-border`.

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
Every entry of this release is `accepted`; the counts are in [Counts per theme](#counts-per-theme).
The owner accepts such an exception under one rule:

- The colors are the best the scheme's published palette allows for that role.
  A role-valid color is one the scheme itself uses for that element (table below).
  A finding is accepted only when no role-valid color clears it; a role-valid color that clears it without creating another finding is applied to the theme instead.
  A color that would clear it but is shared with other pairs is named in the reason together with the findings it would create.
  A swap across roles (a red error drawn blue, a dialog fill drawn black) is never role-valid.
- Rows of hidden files keep `text-style: dim` and are accepted by their own rule: the dim blend fails the dim threshold for most accents.
- The 16 ANSI colors follow the scheme's published terminal palette, so `terminal.ansi.*` findings are accepted.

The reason of an entry starts with the kind, the ratio, the threshold and the two colors, then names the family of the reason (see [Reasons](#reasons)) and the role keys.
A new finding fails `test_no_unexpected_contrast_findings` until it is added with a reason, and an entry that no longer occurs fails `test_expected_findings_are_not_stale`.
An entry without status, reason or ratio fails `test_every_expected_entry_is_accepted_or_proposed_with_a_reason_and_ratio`.
A `temporary` entry fails `test_no_temporary_entries`.
Entries are removed when a finding stops occurring; the list does not grow by itself.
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

#### Reasons

Every accepted finding carries one of four reasons, and the reason of its entry names the family:

- `original renders it so`: both colours are values of the original's own role table, so the original has this contrast; the threshold, not the theme, is what must be corrected.
- `no original`: the element or state has no counterpart in the original: a Nova-only widget or state, or a theme without an external original (nova-light).
- `mechanism gap`: the original draws the element in a way the terminal cannot reproduce; the named gaps are listed below.
- hidden row drawn dim: a row of a hidden file keeps the dim style of the file list, which fails the dim threshold for most accents.

An `original renders it so` entry is checked by `test_original_renders_it_so_colours_are_the_originals_own_values`: both colours in its head must be values of the original's role table up to one level per channel. That tolerance is Textual's: `ColorSystem.generate()` builds `$primary`, `$warning`, `$error`, `$success` and `$accent` through `color.lighten(0).hex`, an HLS round trip that loses one level per channel in every theme. The Oxygen terminal's values are the Konsole BlackOnWhite.colorscheme values (Color0 to Color7 and their Intense variants, Foreground and Background), pinned as literals in `contrast_roles.py`.

#### Counts per theme

`nn --check-themes` reports the pairs below their threshold; the state findings (the focused and blurred cursor rows, the menu highlight and the input and select focus) are reported on their own lines.
The table counts both, and every row is `accepted`.

| Theme | Entries | original renders it so | hidden row drawn dim | mechanism gap | no original | proposed |
|-------|---------|------------------------|----------------------|---------------|-------------|----------|
| `nova-dark` | 0 | 0 | 0 | 0 | 0 | 0 |
| `nova-light` | 10 | 0 | 0 | 0 | 10 | 0 |
| `mc-classic` | 169 | 103 | 26 | 1 | 39 | 0 |
| `nord` | 23 | 13 | 2 | 1 | 7 | 0 |
| `breeze-dark` | 24 | 5 | 15 | 0 | 4 | 0 |
| `breeze-classic` | 41 | 7 | 19 | 0 | 15 | 0 |
| `oxygen` | 37 | 14 | 13 | 1 | 9 | 0 |
| `oxygen-dark` | 25 | 11 | 2 | 0 | 12 | 0 |
| `solarized-dark` | 62 | 5 | 22 | 1 | 34 | 0 |
| `solarized-light` | 161 | 62 | 26 | 1 | 72 | 0 |
| Total | 552 | 220 | 125 | 5 | 202 | 0 |

The state findings among the entries are two in `mc-classic`, one in `breeze-classic` (the focused default button against the 20 % default tint), one in `oxygen` and seven in `solarized-light` (the focused `state.button.{default,error,primary,success,warning}.focus`, `state.pane.selected`, `state.checkbox.focus`).
The popup title findings are original pairs: `popup.title` of `mc-classic`, `breeze-classic`, `oxygen` and `solarized-light` is the theme's dialog title on its popup fill (DEC-99 R2); the invisible titles of Nord, Breeze dark and Oxygen dark (1.00, 2.17, 1.10) are gone.

#### Test floors below the shared minimum

Two layout tests keep a per-theme floor below their shared minimum, held in a named dict that carries the measured ratio rounded down at four decimals, so any regression below it still fails.
Neither changes a threshold of the theme check (`contrast_pairs.py`, `contrast.py`).

| Test | Constant | Theme | Floor (shared minimum) | Source |
|---|---|---|---|---|
| `tests/nova_navigator/layout/test_focus_look.py` | `READABLE_FLOOR_EXCEPTIONS` | `solarized-light` | 2.9985 (3.0) | the focused checkbox glyph `#657B83` (the port's foreground, `solarized-light-color-theme.json:6`) on Nova's own `$primary 25%` fill (`#DCD4B6` as drawn over the dialog fill `#EEE8D5`, json:376) reads 2.99856; no original draws a checkbox focus, the matching accepted finding is `state.checkbox.focus` ("no original", REQ-21) |
| `tests/nova_widgets/test_dialog_chrome_roles.py` | `TITLE_FLOOR_EXCEPTIONS` | `mc-classic` | 2.6428 (3.0) | the error and confirm box title `errdtitle` yellow `#FDBC4B` on the `[error]` red `#ED1515` (`default.ini` `[error]`:51-57, DEC-99 R3.2) is what the original draws, 2.64:1; the theme check has no pair for this title, so no entry of `contrast_expected.py` carries it |

#### Named mechanism gaps

These are the places where the theme draws the original's role in a different way, or not at all, and the reason is the mechanism:

- Gradients (`oxygen`, `oxygen-dark`): the default menu highlight, the menu frame and the menu body are gradients in the original; the theme uses the derived defaults and a flat colour for the body.
- The highlight frame (`breeze-dark`, `breeze-classic`): the original outlines the whole highlighted row; the terminal draws only the left and right cells.
- The focus of `Checkbox` and of a `Button` outside a dialog or in a theme without `dialog-button-ring` (every theme that sets `focus-ring`, and the findings `checkbox.focus` of `mc-classic`, `solarized-dark` and `solarized-light` and `state.checkbox.focus` of `oxygen`): Nova paints no focus colour of the original on them, because a flat button's focus fill is its variant colour, not the field fill.
  A focused `Input` and `Select` take the fill instead (see [Control look](#control-look)).
- The focused pane title (`mc-classic`): mc draws it in reverse video; Nova draws it in the border colour.
- Dialog button frames: `dialog-button-edge` frames only the unfocused button; the input, select and list frames keep `dialog-edge`. mc draws an unfocused button as plain text on the dialog (`#FCFCFC`, edge = fill), Oxygen and Oxygen Dark draw the `Button` slab with edge = fill (DEC-99 R1), and Breeze Dark draws the fill (its outline is a shape).
- Oxygen focus glow (`oxygen`, `oxygen-dark`): the glow is drawn as the focused fill (`dialog-button-ring`), a flat colour instead of the original's gradient and glow (`mechanism gap`).
- The popup title (R2, fixed): `PopupWidget` now draws its title in `border-title-color` (`$popup-title`), no longer in the border colour; the `mechanism gap` entries of `nord`, `breeze-dark`, `breeze-classic` and `oxygen-dark` are gone.
- Hotkey letters: the separate colour of the hotkey letter is not drawn; it stays in the backlog.

The analogies kept where the original has no role for the key are these: `nord` `selected`, the menu shortcut and disabled text of `nord` and `solarized-dark` (Textual's defaults), and the editor selection colour that `solarized-light` uses for the pane selection.

#### Group B by widget group

Group B is the `no original` family.
Each pair is a Nova-only widget or state, or a row of a theme without an external original; the list names the themes that have the pair.
The rows and headers of the file pane and the terminal palette are not in Group B where both colours are the original's own values: the original draws them (the focused pane draws no tint in these themes, `pane-focus-tint = 0`), so they are `original renders it so`.

**Buttons and checkboxes** (1 entry)

- `button.default.normal.edge`: nova-light

**Dialogs and popups** (14 entries)

- `dialog.muted`: solarized-light
- `dialog.response.body`: mc-classic
- `dialog.success.border`: mc-classic, breeze-dark
- `dialog.success.title`: mc-classic, breeze-dark
- `dialog.warning.border`: mc-classic, nord, breeze-dark
- `dialog.warning.title`: mc-classic, nord, breeze-dark
- `popup.message`: mc-classic, solarized-light

**Inputs, selects and the filter bar** (27 entries)

- `input.edge`: nova-light
- `input.invalid.edge`: oxygen-dark
- `input.invalid.focus.edge`: oxygen-dark
- `input.focus.placeholder`: nord, solarized-dark, solarized-light
- `input.focus.text`: nord, solarized-dark, solarized-light
- `input.placeholder`: solarized-light
- `pane.filter.input`: nova-light, solarized-dark, solarized-light
- `pane.filter.input-edge`: nova-light
- `pane.filter.label`: nova-light, breeze-classic, oxygen, solarized-dark, solarized-light
- `select.edge`: nova-light
- `select.focus`: mc-classic, solarized-dark, solarized-light
- `select.overlay.edge`: nova-light
- `select.placeholder`: mc-classic, solarized-light
- `input.field.edge`: nova-light

**File pane rows, headers, titles and scrollbars** (23 entries)

- `pane.row.compare.different.cursor-blurred`: nord, oxygen-dark
- `pane.row.compare.different.focused`: mc-classic
- `pane.row.compare.left-only.cursor-blurred`: breeze-classic, oxygen
- `pane.row.compare.left-only.focused`: mc-classic
- `pane.row.compare.right-only.cursor-blurred`: breeze-classic, oxygen
- `pane.row.compare.right-only.focused`: mc-classic
- `pane.scrollbar.active`: mc-classic, breeze-classic, oxygen, solarized-light
- `pane.scrollbar.hover`: mc-classic, breeze-classic, oxygen, solarized-light
- `pane.scrollbar.thumb`: mc-classic, breeze-classic, oxygen, solarized-light
- `pane.title.sync-focused`: breeze-classic, solarized-light

**Lists, trees, tables and collapsibles** (25 entries)

- `collapsible.title.hover`: mc-classic, solarized-dark, solarized-light
- `datatable.even-row`: mc-classic, solarized-dark, solarized-light
- `datatable.fixed`: solarized-dark, solarized-light
- `datatable.header-cursor`: oxygen-dark, solarized-dark, solarized-light
- `datatable.header-hover`: mc-classic, nord, solarized-dark, solarized-light
- `list.hover`: mc-classic, solarized-dark, solarized-light
- `listing.edge`: nova-light
- `optionlist.hover`: mc-classic, solarized-dark, solarized-light
- `tree.hover`: mc-classic, solarized-dark, solarized-light

**Side bar and tabs** (9 entries)

- `sidebar.item`: mc-classic, solarized-dark, solarized-light
- `tab.disabled`: solarized-dark, solarized-light
- `tab.inactive`: breeze-classic, oxygen, solarized-light

**Editor** (56 entries)

- `editor.gutter.cursor-line`: mc-classic
- `editor.hex.offset`: mc-classic, solarized-light
- `editor.hex.separator`: mc-classic, solarized-light
- `editor.placeholder`: mc-classic, solarized-light
- `editor.suggestion`: mc-classic, solarized-light
- `editor.token.builtin-type.base`: solarized-light
- `editor.token.builtin-type.cursor-line`: solarized-dark, solarized-light
- `editor.token.class.base`: solarized-light
- `editor.token.class.cursor-line`: solarized-dark, solarized-light
- `editor.token.comment.cursor-line`: solarized-dark
- `editor.token.constant.base`: solarized-light
- `editor.token.constant.cursor-line`: breeze-classic, solarized-dark, solarized-light
- `editor.token.function.base`: solarized-light
- `editor.token.function.cursor-line`: solarized-dark, solarized-light
- `editor.token.heading.base`: solarized-light
- `editor.token.heading.cursor-line`: solarized-dark, solarized-light
- `editor.token.keyword-flow.base`: solarized-light
- `editor.token.keyword-flow.cursor-line`: solarized-dark, solarized-light
- `editor.token.keyword.base`: solarized-light
- `editor.token.keyword.cursor-line`: solarized-dark, solarized-light
- `editor.token.link.base`: solarized-light
- `editor.token.link.cursor-line`: solarized-dark, solarized-light
- `editor.token.marker.base`: mc-classic
- `editor.token.marker.cursor-line`: mc-classic
- `editor.token.number.base`: solarized-light
- `editor.token.number.cursor-line`: breeze-classic, solarized-dark, solarized-light
- `editor.token.operator.base`: solarized-light
- `editor.token.operator.cursor-line`: solarized-light
- `editor.token.property.base`: solarized-light
- `editor.token.property.cursor-line`: solarized-dark, solarized-light
- `editor.token.string.base`: solarized-light
- `editor.token.string.cursor-line`: solarized-dark, solarized-light
- `editor.token.tag.base`: solarized-light
- `editor.token.tag.cursor-line`: solarized-dark, solarized-light
- `editor.token.type.base`: solarized-light
- `editor.token.type.cursor-line`: solarized-dark, solarized-light
- `modeleditor.comment`: solarized-light

**Hint bar, footer and keybindings** (9 entries)

- `hintbar.chord`: mc-classic, breeze-classic, oxygen, oxygen-dark, solarized-light
- `hintbar.hint-dim`: mc-classic, solarized-light
- `keybindings.label`: solarized-light
- `footer.key`: nova-light

**Jobs, toasts, local copies and icons** (38 entries)

- `icon.cell.hover`: mc-classic, solarized-dark, solarized-light
- `jobs.row.action`: nord, solarized-dark, solarized-light
- `jobs.row.action.hover`: oxygen-dark, solarized-light
- `jobs.row.canceled.text`: solarized-light
- `jobs.row.completed.bar-complete`: mc-classic, breeze-classic, oxygen-dark, solarized-light
- `jobs.row.completed.skipped`: mc-classic, breeze-classic, oxygen, oxygen-dark, solarized-dark, solarized-light
- `jobs.row.completed.text`: solarized-dark, solarized-light
- `jobs.row.running.bar-fill`: solarized-light
- `jobs.row.failed.text`: solarized-light
- `localcopies.empty`: solarized-light
- `toast.body`: mc-classic, solarized-dark, solarized-light
- `toast.edge.information`: mc-classic, breeze-classic, oxygen-dark
- `toast.edge.warning`: mc-classic, breeze-classic, oxygen-dark
- `toast.title.error`: mc-classic
- `toast.title.information`: mc-classic, oxygen-dark
- `toast.title.warning`: mc-classic, oxygen-dark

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
Every allow-list entry names an owner: `permanent` entries are reasons a literal stays; temporary entries are deleted by their owner when the colors move to variables.
A stale entry fails the test whatever its owner: an entry that matches no literal, or a `*` entry when no literal lies under its path.
The exemption `nova_navigator/debug_analytics.py` is permanent: it prints crash reports to stderr outside the Textual app, where no theme exists.
The switch test `tests/nova_navigator/test_theme_switch_colors.py` switches a dark theme to a light one with each probed UI open and fails when a nova-dark-only color remains in the screenshot or a component style does not follow the theme.
Its exclusion constant lists the only colors allowed to survive, each with its owner.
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
`gruvbox` was removed in an earlier activity.
A user theme with `base = "gruvbox"` is reported as `unknown base 'gruvbox'` and the built-in fallback applies; copy the old values into the user theme file to keep them.
`nova-dark` mirrors the look of the application before themes existed.
`nova-light` uses darker `accent`, `warning`, `error` and `success` values than `nova-dark`, so they stay readable on its light background.
Its `accent` is the warm brown `#9A5B00` (DEC-95 NL2), deliberately in the same family as `warning`.

### Originals

Every theme reproduces its original: the colours that the named source draws for the same role.
Where a check finding falls on an original, the check is corrected or the finding is accepted; a theme value never changes to satisfy the check.

| Theme | Original | Source (name, commit or version) |
|-------|----------|----------------------------------|
| `nova-dark` | Nova dark, the look before themes existed | this repository, commit `732fa39`; an SVG hash test pins its look |
| `nova-light` | none external | Nova's own light variant; its values are pinned in the tests |
| `mc-classic` | Midnight Commander 4.8.30 default skin | the skin file `default.ini` of the mc package; file-type colours confirmed on a real mc render; terminal Konsole `Breeze` palette (commit `dc63dd85`) |
| `nord` | the Nord palette as its VS Code theme uses it | nordtheme/visual-studio-code, commit `8ead0982` |
| `breeze-dark` | KDE Breeze Dark | Breeze style commit `9c05e311`; `BreezeDark.colors` of kde-style-breeze 6.8.2; terminal Konsole `Breeze.colorscheme` (`dc63dd85`) |
| `breeze-classic` | KDE Breeze light | Breeze style commit `9c05e311`; `BreezeClassic.colors` of kde-style-breeze 6.8.2; terminal Konsole `Breeze.colorscheme` (`dc63dd85`) |
| `oxygen` | KDE Oxygen light | Oxygen commit `16a1f518` (style and liboxygen), kcolorscheme `6931d0ef`, kguiaddons `b85c26fc`; `Oxygen.colors` of kde-style-oxygen 6.8.2; terminal Konsole `BlackOnWhite` (`c8da8f3b`) |
| `oxygen-dark` | KDE Oxygen dark | as `oxygen`, with `OxygenDark.colors`; terminal Konsole `Breeze.colorscheme` (`dc63dd85`) |
| `solarized-dark` | Solarized dark | microsoft/vscode, `solarized-dark` theme, commit `ffa69f52` |
| `solarized-light` | Solarized light | microsoft/vscode, `solarized-light` theme, commit `ffa69f52` |

The terminal of each theme follows its Konsole scheme, with these substitutions.
Breeze Dark, Breeze Classic and Oxygen Dark use the normal red and magenta (`#ED1515`, `#9B59B6`) for bright red and bright magenta, because the Intense values fail the ANSI contrast pairs.
Oxygen uses the Intense green, yellow, magenta and cyan for their bright variants (`#54FF54`, `#FFFF54`, `#FF54FF`, `#54FFFF`), as the scheme does; they are pale on white, and the check accepts them as the original's own values (DEC-58).

### Role tables

The role of each key follows the original's role table; the following notes give the values that matter for the checks and the named gaps.

**nova-dark.** The reference.
Its `[ui]` keys are unchanged; the variables derived for the keys added in this release are pinned by the identity test with the values nova-dark already draws.

**nova-light.** No external original.
`cursor-blurred` is `#E3E3E3`, distinct from the surface; it was derived before as `#FFFFFF`, which gave 1.09 on the surface.
Its 15 findings are all "no original" (see the reasons below).

**mc-classic.** The mc 4.8.30 default skin on the Konsole Breeze palette.
The menu bar and the open menu are cyan with white text, and the highlighted row is black.
The panes are blue with white frames, and the button bar is black on cyan with white hotkeys.
`hintbar-label` `#232627` on the cyan `panel`, `hintbar-key` `#232627` and `on-hintbar-key` `#FFFFFF` draw it (mc `[buttonbar]`: `button black;cyan`, `hotkey white;black`); the main footer is the hint bar, which `footer-key` does not colour.
`error-box` `#ED1515`, `on-error-box` `#FFFFFF` and `dialog-error-frame` `#FFFFFF` draw the error message box as mc's `[error]` dialog (`_default_ = white;red`, red is Konsole Color1, white is Color7Intense); the frame is drawn in the text colour, and the title is `error-box-title` `#FDBC4B` (`errdtitle`, yellow = Konsole Color3Intense); the confirm (response) dialog takes the same frame (`response-frame` `#FFFFFF`) and title.
White on that red is 4.45, accepted as `dialog.error.body` ("original renders it so", DEC-58).
`focus-ring` is the skin's cyan with `focus-fill-alpha` 0, so a focused input keeps mc's colour (mc does not change the fill on focus).
`list-cursor-blurred` is the cyan that mc's list box always draws, and `cursor-blurred` is the pane blue, because mc does not draw a blurred row.
Dialogs use the skin's colours: a white fill, a black frame and a blue title.
Named gap: mc draws the focused pane title in reverse video; Nova draws it in the border colour.
The Nova-only warning box (yellow `#FDBC4B`) and the table's fixed columns (black `#232627`) use role-valid skin colours.

**nord.** The Nord palette.
The open menu body is `#3B4252`, its frame is the body colour, and the highlighted row is `#88C0D0` with `#2E3440` text (contrast 5.03 against the body).
The input is `#3B4252` with `#D8DEE9` text.
The idle dialog tab label is `#D8DEE9` at 40 % (`dialog-tab-inactive-alpha`, `tab.inactiveForeground #D8DEE966`).
The pane borders are the port's own values: `border-blurred` `#3B4252` (`panel.border`, also `focusBorder`) and `border-focused` `#88C0D0` (`button.background`, `#88C0D0EE` with its alpha dropped).
Kept, named analogy (no original role): `selected` `#4C566A`, the port has no marked-row role; the menu shortcut and disabled text use Textual's defaults; there is no focus colour of its own.

**breeze-dark.** KDE Breeze Dark, as the Breeze menu draws it.
The open menu body is `#1C1F22` (the window and view colours mixed), its frame `#4C4E51`, and the highlighted row fill `#264A5E` with outline `#5ABAEC`.
The menu bar is the window colour `#202326`; the focus colour of inputs and selects is `#3DAEE9`.
The blurred cursor is `#1B4155`: the inactive selection is the window colour tinted 40 percent toward the selection colour, computed from the scheme (see the blurred cursor paragraph above).
Named gaps: the highlight frame is drawn only on the row's left and right cells, not around the whole row; the blurred row has no text key of its own, so its text is the best readable colour.

**Error message box text (analogy, DEC-60).** Five themes drew the error box's text in a dark `$on-dialog` on the dark `error-darken-3` fill, which could not be read; they keep the fill (no `error-box`) and set only `on-error-box`, a colour already in their own palette, the light role nearest to the on-fill text (no original draws this box: "no original", REQ-21).
The ratio is against the fill the theme draws (`error-darken-3`); `nova-dark`, `nord`, `breeze-dark` and `oxygen-dark` read already (8.70, 6.97, 8.97 and 9.85) and set nothing.

| Theme | `on-error-box` | Source palette colour | Basis | Fill | Ratio |
|-------|----------------|-----------------------|-------|------|-------|
| `nova-light` | `#F5F5F5` | `surface` | analogy (DEC-60) | `#650008` | 12.37 (was 1.24) |
| `breeze-classic` | `#FCFCFC` | `on-fill` | analogy (DEC-60) | `#940021` | 8.97 (was 1.66) |
| `oxygen` | `#FFFFFF` | `surface` and `on-cursor` (`on-fill` is black) | analogy (DEC-60) | `#790000` | 11.58 (was 1.81) |
| `solarized-dark` | `#FDF6E3` | `on-fill` (base3) | analogy (DEC-60) | `#940000` | 8.62 (was 2.94) |
| `solarized-light` | `#FDF6E3` | `background` (base3; `on-fill` is dark) | analogy (DEC-60) | `#940000` | 8.62 (was 2.09) |

Every shipped error box reads at 3.0 or better (`tests/nova_widgets/test_error_box_colours.py`); the lowest is mc-classic's 4.45.

**breeze-classic.** KDE Breeze light, on the same mechanism as breeze-dark.
The open menu body is `#F3F4F4`, its frame `#C6C8C9`, and the highlighted row `#BCDFF1` with outline `#399ACC`; the menu bar is `#EFF0F1`.
The focus colour is `#3DAEE9`, and the blurred cursor is `#C2E0F5`, computed in the same way as breeze-dark.
The named gaps are the same as breeze-dark's.

**oxygen.** KDE Oxygen light.
The selection is `#43ACE8` with white text, the focus decoration `#3AA7DD` is the focus colour of inputs and selects, the menu bar is `#D6D2D0`, and the blurred cursor is `#77CDFF`.
The blurred cursor is computed from the scheme's inactive colour effect, not measured.
Named gaps, all of them gradients in the original: the default menu highlight mode is a gradient (`MM_DARK`), so the highlight and the active title use the derived accent and the frame uses the text colour; the menu body is drawn flat at the colour of the gradient's middle, `#D6D2D0`; `border-blurred` is derived; the glow of the Button and Checkbox focus is not drawn.

**oxygen-dark.** KDE Oxygen dark, on the same mechanism as oxygen.
The selection is `#F79F52` with `#262423` text, the focus colour is the decoration `#F0D5C2`, the menu bar and menu body are `#262423`, and the blurred cursor is `#5E3900` (computed).
The named gaps are the same gradients as oxygen's.

**solarized-dark.** The VS Code Solarized dark values, which follow the published palette.
The open menu body is `#00212B`, and the highlighted row and the cursor row are `#005A6F` (contrast 2.15 against the body).
The text of the focused cursor row is white, because VS Code draws white when the port leaves the active selection foreground unset; that is the original's rendering, so it is kept.
The blurred cursor is `#003846`, composited over the background, and the input is `#003847` with `#93A1A1` text.
The dialog body is `editorWidget.background` `#00212B` (`dialog`, with `on-dialog` `#839496`, the port's foreground), no longer the pane background `#002B36`; the dialog tabs are `#D6DBDB` active and `#93A1A1` idle (`tab.activeForeground` / `tab.inactiveForeground`, solid).
Kept analogies: there is no focus colour of its own beyond `focusBorder`, and the menu shortcut and disabled text use Textual's defaults.

**solarized-light.** The VS Code Solarized light values.
The open menu body is `#EEE8D5` with a `#D3AF86` frame, and the highlighted row and the cursor row are `#DFCA88` (contrast 1.32 against the body, so it is visible).
The input is `#DDD6C1` with `#586E75` text, and the blurred cursor is `#D1CBB8`.
The dialog body is `editorWidget.background` `#EEE8D5` (`dialog`, with `on-dialog` `#657B83`); the dialog tabs are `#586E75` (design §3.10: the port sets no `tab.activeForeground`; `tab.inactiveForeground` is `#586E75`) at 100 % active and 50 % idle.
The response dialog's title is `#586E75` (`error-box-title`), its frame `#DC322F`.
The pane selection is the port's editor selection colour `#EEE8D5` on the `#FDF6E3` row (contrast 1.13); it is the original's own value, accepted under "original renders it so".

### Corrections to earlier summaries

The following values replace the earlier summaries, which were checked again against the original files:

- Breeze Dark menu body: `#1C1F22` (the window and view colours mixed), not the window colour `#202326`.
- Breeze Dark menu frame: `#4C4E51` (the window and window text mixed at 20 percent), not a plain grey.
- Breeze Dark highlight: fill `#264A5E` with outline `#5ABAEC`, from the Breeze row focus rectangle.
- Breeze Classic menu: body `#F3F4F4`, frame `#C6C8C9`, highlight `#BCDFF1` with outline `#399ACC`; the earlier note gave the window colour and a formula only.
- Breeze inactive selection: the window colour tinted 40 percent toward the selection colour, as the scheme computes it when `ChangeSelectionColor` is set.
  The earlier note assumed the normal selection colour.
- Oxygen and Oxygen Dark menu highlight: the default mode is the gradient `MM_DARK`, not the flat subtle mode; no flat highlight value is taken from the subtle mode.
- mc classic file types: images use brightcyan (`#16A085`), documents brown (`#F67400`), and hidden files are not dimmed (confirmed on a real mc render).
- Oxygen and Oxygen Dark ground, selection and decoration values: unchanged, confirmed against the colour files.
- Solarized: the foreground and primary values are the VS Code port values given above, not the published guidance values of the earlier note.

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

`uv run theme_screenshots --out DIR` writes one SVG per shipped theme and view (`<view>-<theme>.svg`, 10 themes x 11 views).
The views are `main`, `dialog` (a confirmation box), `menu` (the gear menu open), `menu-input` (the gear menu with its second row highlighted, then a dialog with a focused input), `menu-highlight` (the first menu-bar menu open with its third row highlighted and nothing on top of it), `editor` (`hello.py` in the built-in editor), `input-blurred` (the same dialog with nothing focused), `marked` (`hello.py` marked), `response` (the response dialog), `error` (an error message box) and `terminal` (fixed ANSI, 256-color and truecolor content through a fake PTY, so no shell runs).
Textual exports only the top screen, so the highlighted menu row of `menu-input` is not visible under the dialog; the `menu` and `menu-highlight` views show the highlight.
Every view renders at a fixed 120x40 terminal size.
`tests/nova_navigator/themes/test_rendered_roles.py` renders these views for every theme and reads the colour of the cell that draws each role (`rendered_roles.py` says which cell), then compares it to the reference of the original (`rendered_reference.py`); the roles that differ stay listed with their cause in `rendered_differences.py`.
Options: `--root DIR` (sample and config directory, default `<tempdir>/nova-theme-shots`), `--themes a,b` and `--views a,b` to render a subset.

The output is deterministic on one host: the sample directory has fixed names and mtimes, the listing times are formatted in UTC, the terminal is fake, the config directory is recreated for each render, and the cwd is restored afterwards.
The test suite checks that two renders of the main view are identical; byte-identical output across hosts is not tested.
The code is in `src/tools/theme_screenshots.py`.

`--today` writes only `main-today.svg`, the main screen with no theme applied.
The generator is the one from the new tree, but it runs against the old tree's project and venv, so the app code it imports is the old tree's.
Run it from the new tree's script against the old tree's environment: `uv run --project <old-tree> python <new-tree>/src/tools/theme_screenshots.py --today --out DIR`.
If the script cannot be pointed at by path, copy `src/tools/theme_screenshots.py` into the old tree and run it there.

### Theme gallery

`uv run theme_gallery --out DIR [--themes a,b] [--scenes 01,02]` writes the scene gallery: 26 scenes (menus, copy and mkdir dialogs, settings, editor, terminal) per theme, as `<DIR>/<theme>/<NN-name>.svg`.
`--themes` takes theme names (default: all ten) and `--scenes` takes two-digit scene prefixes (default: all 26); `--root DIR` sets the work directory (default `DIR/.work`, removed after the run).
The code is in `src/tools/theme_gallery.py`.

## Layout tests

The layout tests compare the character layer of the key views: the text of every cell and the region of every widget, without colours.
A layer is built by `tools/_layout_layer.py`, and the views and states come from `tools/_layout_matrix.py`.
The tests are in `tests/nova_navigator/layout/`.

### Running the tests

```sh
uv run pytest tests/nova_navigator/layout/                          # all layout tests
uv run pytest tests/nova_navigator/layout/test_focus_look.py        # one file
uv run pytest tests/nova_navigator/layout/test_layout_golden.py::test_nova_dark_matches_base  # one test family
```

Every state is rendered with the real app at 120x40, on a sample directory with fixed names and mtimes.
The theme comparison renders a reduced set of states for the nine other themes, because the full matrix for all ten themes took over three minutes.
The sample directory is `nn-layout-sample` in the temporary directory.
Test workers and runs use it at the same time: each holds a shared `fcntl` lock on `nn-layout-sample.lock` next to it, and the sample is built and removed only while nobody holds it.
`tools.layout_dump` takes that lock exclusively for one state at a time.

### What the tests compare

| File | What it checks |
|---|---|
| `test_layout_themes.py` | Every shipped theme draws the same layer as nova-dark for the reduced states (`copy--`, `message--`, `settings--`, `main--menu-`). |
| `test_layout_focus.py` | A focused control keeps its region, and everything outside it (except the footer) is the same as in the unfocused view. |
| `test_layout_golden.py` | Nova dark draws the layer of commit `732fa39` for every matrix state, except the states listed in `ALLOWED_DIFFERENCES` and `OTHER_REGRESSIONS`. |
| `test_focus_look.py` | A focused Input is one field, a focused Checkbox stays one row with a readable label, and a focused Select keeps its `tall` border. |

`test_focus_look.py` uses test-local tolerances (a frame contrast of at most 1.15 against the interior, and a label contrast of at least 3.0), not the thresholds of `nn --check-themes`.
The Input check passes for all ten themes, the eight with a `focus-ring` included, see [Focus drawing rule](#focus-drawing-rule).

### Regenerating the golden fixtures

The fixtures in `tests/nova_navigator/layout/golden/732fa39/` come from commit `732fa39`, which has no `tools/layout_dump.py` of its own.
Regenerate them only when the reference fixtures are wrong, and follow these steps:

1. Create a detached checkout of `732fa39` in a scratch directory: `git worktree add --detach <scratch>/base-732fa39 732fa39`.
2. Copy `src/tools/layout_dump.py`, `src/tools/_layout_layer.py` and `src/tools/_layout_matrix.py` from the current tree into the checkout's `src/tools/`.
3. In the checkout, run `uv run --offline python -m tools.layout_dump --out <tree>/tests/nova_navigator/layout/golden/732fa39`.
   `--offline` keeps the run from downloading anything, and the checkout's `uv.lock` pins the same Textual version as the current tree.
4. Delete the three copied files from the checkout, and remove the checkout with `git worktree remove`.
5. Check `absent.txt`: it lists the states whose view does not exist at `732fa39` (`theme-picker` at the time of writing), and `test_layout_golden.py` skips them as "not at base".

The script writes one `<state>.txt` per matrix state and imports nothing from `tests` or `tools.theme_screenshots`, because neither exists at `732fa39`.
Regenerate the golden data against the base checkout only, never by running the script in the current tree, because the current tree is the one under test.
`tools/layout_dump.py` repeats the sample builder and the view code of `tools/theme_screenshots.py`, so the two must be kept in step; `tests/tools/test_layout_dump.py` fails when the sample or the terminal payload drift apart.

### Allowed differences

`ALLOWED_DIFFERENCES` in `tests/nova_navigator/layout/layers.py` maps a state to the cause of its difference from the golden fixture.
Add an entry only when a feature of this story or a Textual version change explains the difference, and write the cause in the entry.
The cause must cover every difference, and each entry is pinned in `PINNED_DIFFERENCES`: the numbers of the differing rows and the region lines that only one side has.
A listed fixture must still differ from its golden fixture, and exactly as pinned: `test_allowed_difference_really_differs` fails when the entry is stale or when the fixture differs anywhere else.
A difference that no feature explains goes to `OTHER_REGRESSIONS` as a strict expected failure, and the marker is removed when the difference is fixed.

### Focus drawing rule

The rules below apply to every shipped theme, except where a bullet names an exception; the test suite enforces the first two.

- Theme CSS never changes geometry.
  A theme sets colours only, so a theme never adds a row, a border cell or a moved region.
- Focus never changes the region of a control.
  A focused flat Input or Checkbox draws the same frame glyphs as unfocused, so focus shows by colour only.
  A dialog text field (`Input.dialog-field`, the name and user-menu inputs) and a Select go from the flat `inner` frame to Textual's `tall $dialog-primary` border on focus, as at `732fa39`.
  The Copy/Move filter field (`#filter_pattern`) is the exception: it has no `dialog-field` class (its rule is in `nn.tcss`, which owns the id) and keeps the flat `inner $focus-fill` frame when focused.
- A focused flat Input is one flat field.
  Its frame is `inner $focus-fill`, the colour of its interior, so frame and interior read as one field in every theme.
  A theme with a `focus-ring` (`mc-classic`, `nord`, `solarized-dark`, `solarized-light`, `breeze-dark`, `breeze-classic`, `oxygen` and `oxygen-dark`) does not paint a ring around an Input: its focus colour is the fill, and the edge of a focused Input or Select is that fill (`$focus-edge`).
  No colour value is changed for this: the rule picks an existing variable.
- App-level rules in `src/nova_widgets/theme/textual_widgets.tcss` beat the `DEFAULT_CSS` of a widget.
  A focus border written there therefore replaces the widget's own focus drawing, and it can change the region of a short control: a Checkbox with `height: 1` grew to two rows that way.
- Dialog-scoped blurred rules need matching focus rules.
  The rules under `#dialog_box` have id specificity, so `Input.dialog-field` (blurred `inner $dialog-field-edge`) and `Select > SelectCurrent` win over the widget's `:focus` rule unless the same scope has a focus rule.
  The focus rules are `Input.dialog-field:focus` and `Select:focus > SelectCurrent` in `textual_widgets.tcss`.
- Dialog text fields keep Textual's own focus border.
  `Input.dialog-field:focus` draws `tall $dialog-primary`, so a focused dialog text field (the filter pattern, the user-menu fields and the name input of `InputNameDialog`) has a frame in the primary colour that differs from its field.
  The Copy dialog's filename input is a flat Input and follows the flat rule.

## Extending

Adding a color key to `[filetype]`, `[terminal]` or `[syntax]` is a contract extension.
Today every key in these sections is required unless a `base` supplies it, so an older user theme that lacks the new key fails to load.
Keeping older user themes loading needs a loader default for the new key; the loader does not provide one yet.
Update `schema.py`, the loader, the tests in `tests/nova_widgets/theme/` and this page together.
