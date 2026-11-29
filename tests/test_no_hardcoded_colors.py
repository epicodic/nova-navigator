"""Guard: no hard-coded UI color literals outside the explicit allow-list (REQ-8).

Scans ``*.py`` and ``*.tcss`` of nova_navigator, nova_widgets and nova_editor. Theme TOML files are theme
definitions and are not scanned. Every allow-list entry has an owner; ACT5/ACT6/ACT7 must delete theirs when
they land (the stale-entry test forces it).
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

import pytest
from textual.color import COLOR_NAME_TO_RGB

SRC_ROOT = Path(__file__).resolve().parent.parent / "src"
PACKAGES = ("nova_navigator", "nova_widgets", "nova_editor")
OWNERS = {"permanent", "ACT4-temp", "ACT5", "ACT6", "ACT7"}


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    literal: str


@dataclass(frozen=True)
class Allowed:
    path: str
    literal: str
    owner: str
    reason: str


# --- detector ---

_NOT_COLORS = {"transparent", "auto", "ansi", "default"}
_COLOR_NAMES: set[str] = {name.lower() for name in COLOR_NAME_TO_RGB} - _NOT_COLORS
_COLOR_NAMES |= {f"{base}{n}" for base in ("grey", "gray") for n in range(101)}
_HEX = re.compile(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})")
_FUNC_COLOR = re.compile(r"(?:rgba?|hsla?|color)\(")
_STYLE_WORDS = {
    "bold", "dim", "italic", "underline", "underline2", "reverse", "strike", "blink", "blink2", "conceal",
    "overline", "on", "not", "link", "none",
}  # fmt: skip
_CSS_DECL = re.compile(r"(?<![\w$&#-])([a-z][a-z-]*)\s*:\s*([^;{}\n]+)")
_MARKUP = re.compile(r"\[([^\[\]]+)\]")
_COLOR_NAME_HINTS = ("color", "colour", "bright", "dim", "fg", "bg")


def _is_color_property(prop: str) -> bool:
    return prop.startswith(("border", "outline", "scrollbar", "link-", "background", "tint")) or prop.endswith(("color", "background"))


def _is_color_token(token: str) -> bool:
    token = token.strip().rstrip(",;")
    lower = token.lower()
    return lower in _COLOR_NAMES or _HEX.fullmatch(token) is not None or _FUNC_COLOR.match(lower) is not None


def _css_findings(text: str) -> list[tuple[int, str]]:
    """Return (offset, literal) for color tokens in color-property declarations."""
    found: list[tuple[int, str]] = []
    for match in _CSS_DECL.finditer(text):
        if not _is_color_property(match.group(1)):
            continue
        value = match.group(2)
        for token in re.findall(r"[^\s,]+(?:\([^)]*\))?", value):
            if token.startswith("$"):
                continue
            if _is_color_token(token):
                found.append((match.start(2) + value.find(token), token))
    return found


def _is_rich_style(text: str) -> bool:
    tokens = text.split()
    if not tokens:
        return False
    has_color = False
    for token in tokens:
        if token.lower() in _STYLE_WORDS:
            continue
        if _is_color_token(token):
            has_color = True
            continue
        return False
    return has_color


def _string_findings(text: str, *, check_css: bool) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    stripped = text.strip()
    if _is_rich_style(stripped):
        found.append((0, stripped))
    if check_css or "{" in text:
        found.extend(_css_findings(text))
    for match in _MARKUP.finditer(text):
        inner = match.group(1)
        if not inner.startswith("/") and _is_rich_style(inner):
            found.append((match.start(1), inner))
    return found


def _strip_tcss_comments(text: str) -> str:
    def blank(match: re.Match[str]) -> str:
        return re.sub(r"[^\n]", " ", match.group(0))

    return re.sub(r"/\*.*?\*/", blank, text, flags=re.DOTALL)


def _rgb_tuple(node: ast.expr) -> bool:
    if not isinstance(node, ast.Tuple) or len(node.elts) != 3:
        return False
    values: list[int] = []
    for element in node.elts:
        if not (isinstance(element, ast.Constant) and isinstance(element.value, int) and not isinstance(element.value, bool)):
            return False
        values.append(element.value)
    return all(0 <= v <= 255 for v in values) and max(values) >= 10


def _target_names(node: ast.Assign | ast.AnnAssign) -> list[str]:
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    return [t.id for t in targets if isinstance(t, ast.Name)]


class _Visitor(ast.NodeVisitor):
    def __init__(self, path: str, text: str) -> None:
        self.path = path
        self.findings: list[Finding] = []
        self._doc_nodes: set[int] = set()
        self._depth_scope: list[ast.AST] = []

    def add(self, line: int, literal: str) -> None:
        self.findings.append(Finding(self.path, line, literal))

    def _mark_docstring(self, node: ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        body = node.body
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
            self._doc_nodes.add(id(body[0].value))

    def visit_Module(self, node: ast.Module) -> None:
        self._mark_docstring(node)
        self._depth_scope.append(node)
        self.generic_visit(node)
        self._depth_scope.pop()

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._mark_docstring(node)
        self._depth_scope.append(node)
        self.generic_visit(node)
        self._depth_scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._mark_docstring(node)
        self._depth_scope.append(node)
        self.generic_visit(node)
        self._depth_scope.pop()

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._mark_docstring(node)
        self._depth_scope.append(node)
        self.generic_visit(node)
        self._depth_scope.pop()

    def _scan_string(self, text: str, line: int) -> None:
        for offset, literal in _string_findings(text, check_css=False):
            self.add(line + text[:offset].count("\n"), literal)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, str) and id(node) not in self._doc_nodes:
            self._scan_string(node.value, node.lineno)

    def visit_JoinedStr(self, node: ast.JoinedStr) -> None:
        parts: list[str] = []
        for value in node.values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                parts.append(value.value)
            else:
                parts.append("{}")
                self.visit(value)
        self._scan_string("".join(parts), node.lineno)

    def _is_module_or_class_level(self) -> bool:
        return isinstance(self._depth_scope[-1], (ast.Module, ast.ClassDef))

    def _check_assign(self, node: ast.Assign | ast.AnnAssign) -> None:
        value = node.value
        if value is None or not _rgb_tuple(value) or not self._is_module_or_class_level():
            return
        names = [n.lower() for n in _target_names(node)]
        annotated = isinstance(node, ast.AnnAssign) and "tuple[int, int, int]" in ast.unparse(node.annotation)
        if annotated or any(hint in name for name in names for hint in _COLOR_NAME_HINTS):
            self.add(node.lineno, ast.unparse(value))

    def visit_Assign(self, node: ast.Assign) -> None:
        self._check_assign(node)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self._check_assign(node)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        is_color_cls = isinstance(func, ast.Name) and func.id == "Color"
        is_color_ctor = isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == "Color" and func.attr in {"parse", "from_rgb", "from_hsl"}
        if is_color_cls or (is_color_ctor and self._has_literal_arg(node)):
            self.add(node.lineno, ast.unparse(node))
        if isinstance(func, ast.Name) and func.id == "Style":
            for keyword in node.keywords:
                if keyword.arg in {"color", "bgcolor"} and isinstance(keyword.value, ast.Constant):
                    self.add(node.lineno, f"Style({keyword.arg}={keyword.value.value!r})")
        for keyword in node.keywords:
            if keyword.arg in {"color", "bgcolor", "bright", "dim"} and _rgb_tuple(keyword.value):
                self.add(node.lineno, ast.unparse(keyword.value))
        self.generic_visit(node)

    @staticmethod
    def _has_literal_arg(node: ast.Call) -> bool:
        if not node.args:
            return False
        first = node.args[0]
        return isinstance(first, ast.Constant) or (isinstance(first, ast.Tuple) and _rgb_tuple(first))


def find_color_literals(path: str, text: str) -> list[Finding]:
    """Return every color literal found in ``text`` (a ``.py`` or ``.tcss`` file named ``path``)."""
    if path.endswith(".tcss"):
        cleaned = _strip_tcss_comments(text)
        return [Finding(path, cleaned[:offset].count("\n") + 1, literal) for offset, literal in _css_findings(cleaned)]
    tree = ast.parse(text)
    visitor = _Visitor(path, text)
    visitor.visit(tree)
    return sorted(set(visitor.findings), key=lambda f: (f.line, f.literal))


def scan_tree(src_root: Path) -> list[Finding]:
    findings: list[Finding] = []
    for package in PACKAGES:
        for file in sorted((src_root / package).rglob("*")):
            if file.suffix not in {".py", ".tcss"} or "__pycache__" in file.parts:
                continue
            relative = file.relative_to(src_root).as_posix()
            findings.extend(find_color_literals(relative, file.read_text(encoding="utf-8")))
    return findings


def _matches(entry: Allowed, finding: Finding) -> bool:
    in_path = finding.path.startswith(entry.path) if entry.path.endswith("/") else finding.path == entry.path
    return in_path and fnmatchcase(finding.literal, entry.literal)


def unlisted(findings: list[Finding], allowed: list[Allowed]) -> list[Finding]:
    return [f for f in findings if not any(_matches(entry, f) for entry in allowed)]


def stale(findings: list[Finding], allowed: list[Allowed]) -> list[Allowed]:
    return [e for e in allowed if e.literal != "*" and not any(_matches(e, f) for f in findings)]


# --- allow-list ---

_DEBUG_REASON = (
    "debug_analytics renders crash/debug reports to the console via rich on stderr, enabled by NN_DEBUG_ANALYTICS, "
    "outside the Textual app; no theme exists there and the colors express terminal severity (REQ-8 exemption)"
)

ALLOWED: list[Allowed] = [
    Allowed("nova_navigator/debug_analytics.py", "*", "permanent", _DEBUG_REASON),
    Allowed("nova_widgets/theme/", "*", "permanent", "theme definition support; values come from theme TOML"),
    Allowed("nova_widgets/icon.py", "rgb(*", "permanent", "markup format template, the value comes from the caller"),
    Allowed("nova_navigator/terminal/terminal.py", "#*", "ACT6", "_TERMINAL_COLORS; ACT6 moves it to $term-* variables"),
    Allowed("nova_editor/widget/_text_area_theme.py", "*", "ACT7", "vendored TextAreaTheme built-ins; ACT7 owns them"),
    Allowed("nova_navigator/terminal/terminal.py", "black", "ACT6", "_TERMINAL_COLORS ANSI names; ACT6 moves them to $term-*"),
    Allowed("nova_navigator/terminal/terminal.py", "red", "ACT6", "_TERMINAL_COLORS ANSI names; ACT6 moves them to $term-*"),
    Allowed("nova_navigator/terminal/terminal.py", "green", "ACT6", "_TERMINAL_COLORS ANSI names; ACT6 moves them to $term-*"),
    Allowed("nova_navigator/terminal/terminal.py", "yellow", "ACT6", "_TERMINAL_COLORS ANSI names; ACT6 moves them to $term-*"),
    Allowed("nova_navigator/terminal/terminal.py", "blue", "ACT6", "_TERMINAL_COLORS ANSI names; ACT6 moves them to $term-*"),
    Allowed("nova_navigator/terminal/terminal.py", "magenta", "ACT6", "_TERMINAL_COLORS ANSI names; ACT6 moves them to $term-*"),
    Allowed("nova_navigator/terminal/terminal.py", "cyan", "ACT6", "_TERMINAL_COLORS ANSI names; ACT6 moves them to $term-*"),
    Allowed("nova_navigator/terminal/terminal.py", "brown", "ACT6", "_TERMINAL_COLORS ANSI names; ACT6 moves them to $term-*"),
    Allowed("nova_navigator/terminal/terminal.py", "white", "ACT6", "_TERMINAL_COLORS ANSI names; ACT6 moves them to $term-*"),
    Allowed("nova_navigator/dialogs/edit_remotes_dialog.py", "azure", "permanent", "protocol id 'azure' (not a color; Textual color name collision)"),
    Allowed("nova_navigator/remotes/azure.py", "azure", "permanent", "scheme name 'azure' (not a color; Textual color name collision)"),
    Allowed("nova_navigator/remotes/remote.py", "azure", "permanent", "scheme name 'azure' (not a color; Textual color name collision)"),
    Allowed("nova_navigator/vfs/filesystems/azure.py", "azure", "permanent", "scheme name 'azure' (not a color; Textual color name collision)"),
    # ACT4-temp entries: one per MOVE item; each later task deletes its entries. Literals are the exact reported text.
    Allowed("nova_navigator/nn.tcss", "#88FF88", "ACT4-temp", "Task 2: -> $ft-executable"),
    Allowed("nova_navigator/nn.tcss", "#FF8888", "ACT4-temp", "Task 2: -> $ft-broken-symlink"),
    Allowed("nova_navigator/nn.tcss", "grey", "ACT4-temp", "Task 2: -> $border-blurred"),
    Allowed("nova_navigator/widgets/directory_browser.py", "grey", "ACT4-temp", "Task 2: -> $border-blurred"),
    Allowed("nova_navigator/dialogs/response_dialog.py", "darkred", "ACT4-temp", "Task 2: -> $error-darken-2"),
    Allowed("nova_widgets/popup_widget.py", "white", "ACT4-temp", "Task 2: -> $foreground"),
    Allowed("nova_widgets/keymap/hint_bar.py", "bold yellow", "ACT4-temp", "Task 3: -> hint-bar--chord"),
    Allowed("nova_widgets/keybindings_dialog.py", "bold white on grey30", "ACT4-temp", "Task 3: -> key-badge class"),
    Allowed("nova_navigator/filemanager/compare.py", "yellow", "ACT4-temp", "Task 3: -> highlight-left-only"),
    Allowed("nova_navigator/filemanager/compare.py", "cyan", "ACT4-temp", "Task 3: -> highlight-right-only"),
    Allowed("nova_navigator/filemanager/compare.py", "red", "ACT4-temp", "Task 3: -> highlight-different"),
    Allowed("nova_navigator/widgets/job_status_icon.py", "(255, 60, 60)", "ACT4-temp", "Task 4: -> $error"),
    Allowed("nova_navigator/widgets/job_status_icon.py", "(140, 10, 10)", "ACT4-temp", "Task 4: -> $error blend"),
    Allowed("nova_navigator/dialogs/jobs_dialog.py", "Color(255, 255, 255)", "ACT4-temp", "Task 4: -> $foreground"),
]


# --- tests: detector ---


@pytest.mark.parametrize(
    ("path", "text", "literal"),
    [
        ("a.tcss", "Foo {\n  color: #88FF88;\n}\n", "#88FF88"),
        ("a.tcss", "Foo { border: round grey; }\n", "grey"),
        ("a.py", 'class W:\n    DEFAULT_CSS = """\n    W { color: white; }\n    """\n', "white"),
        ("a.py", 'X = "bold red"\n', "bold red"),
        ("a.py", 'X = "#ABCDEF"\n', "#ABCDEF"),
        ("a.py", 'X = "[red]hi[/red]"\n', "red"),
        ("a.py", "from rich.color import Color\nX = Color(1, 2, 3)\n", "Color(1, 2, 3)"),
        ("a.py", 'from rich.style import Style\nX = Style(color="red")\n', "Style(color='red')"),
        ("a.py", 'X = "rgb(1,2,3)"\n', "rgb(1,2,3)"),
        ("a.py", 'X = "ansi_red"\n', "ansi_red"),
        ("a.py", "BRIGHT_COLOR = (255, 60, 60)\n", "(255, 60, 60)"),
        ("a.py", "def f() -> None:\n    g(bright=(200, 10, 10))\n", "(200, 10, 10)"),
    ],
)
def test_detector_flags_injected_literals(path: str, text: str, literal: str) -> None:
    literals = [f.literal for f in find_color_literals(path, text)]
    assert literal in literals


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("a.tcss", "#dialog_box { background: $panel; color: $error; }\n"),
        ("a.tcss", "Foo { background: transparent; border: inner transparent; }\n"),
        ("a.tcss", "/* color: red */\nFoo { text-style: reverse; }\n"),
        ("a.py", 'class W:\n    """The color: red docstring."""\n'),
        ("a.py", 'X = "Select a color: red or blue to continue"\n'),
        ("a.py", 'X = "#"\nY = "[0]"\nZ = "#dialog_box"\n'),
        ("a.py", "VERSION = (1, 2, 0)\nSIZE = (80, 24, 3)\n"),
        ("a.py", 'DEFAULT_CSS = "W { background: transparent; color: $text; }"\n'),
    ],
)
def test_detector_ignores_false_positives(path: str, text: str) -> None:
    assert find_color_literals(path, text) == []


def test_scan_fails_on_an_injected_file_in_a_scanned_package(tmp_path: Path) -> None:
    package = tmp_path / "nova_widgets"
    package.mkdir()
    (package / "bad.py").write_text('STYLE = "bold red"\n', encoding="utf-8")
    findings = scan_tree(tmp_path)
    assert [f.literal for f in unlisted(findings, ALLOWED)] == ["bold red"]


# --- tests: the repository ---


def test_scan_sees_the_repository() -> None:
    findings = scan_tree(SRC_ROOT)
    files = {f.path for f in findings}
    assert (SRC_ROOT / "nova_navigator" / "nn.tcss").exists()
    assert "nova_navigator/nn.tcss" in files, "nn.tcss was not scanned; wrong scan root?"
    assert len(files) > 5


def test_allow_list_entries_have_known_owners_and_reasons() -> None:
    for entry in ALLOWED:
        assert entry.owner in OWNERS, entry
        assert entry.reason.strip(), entry


def test_no_unlisted_color_literals() -> None:
    bad = unlisted(scan_tree(SRC_ROOT), ALLOWED)
    lines = "\n".join(f"  {f.path}:{f.line}  {f.literal}" for f in bad)
    assert not bad, f"hard-coded color literals found; use a theme variable or add a reasoned allow-list entry:\n{lines}"


def test_allow_list_has_no_stale_entries() -> None:
    old = stale(scan_tree(SRC_ROOT), ALLOWED)
    lines = "\n".join(f"  {e.path}  {e.literal}  ({e.owner})" for e in old)
    assert not old, f"allow-list entries that match nothing; delete them:\n{lines}"
