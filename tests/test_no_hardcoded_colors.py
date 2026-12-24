"""Guard: no hard-coded UI color literals outside the explicit allow-list (REQ-8).

Scans ``*.py`` and ``*.tcss`` of nova_navigator, nova_widgets and nova_editor. Theme TOML files are theme
definitions and are not scanned. Every allow-list entry has an owner. An entry is stale when it matches no finding;
a ``*`` entry is stale when no finding lies under its path. The stale-entry test fails on any stale entry, whatever
its owner, so ACT5/ACT6/ACT7 delete theirs when the colors move to theme variables.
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
# A name is a color hint when it contains one of these substrings (case-insensitive): ``BGCOLOR``, ``Colour``, ``BRIGHT_RED``.
_COLOR_NAME_SUBSTRINGS = ("color", "colour", "bright")
# Other hints are matched against the ``_``-separated tokens of an assigned name, so ``CONFIG_DIMENSIONS`` is not a color.
_COLOR_NAME_TOKENS = frozenset({"dim", "fg", "bg", "accent", "primary", "secondary", "border", "fill"})
_COLOR_KEYWORDS = frozenset({"style", "color", "bgcolor"})


def _is_color_property(prop: str) -> bool:
    return prop.startswith(("border", "outline", "scrollbar", "link-", "background", "tint")) or prop.endswith(("color", "background"))


def _is_color_name(token: str) -> bool:
    return token.strip().lower() in _COLOR_NAMES


def _is_bare_word(token: str) -> bool:
    """A color name that is an ordinary word (``gold``, ``tan``); ``ansi_*`` names are not words."""
    return _is_color_name(token) and not token.strip().lower().startswith("ansi_")


def _names_a_color(name: str) -> bool:
    lower = name.lower()
    return any(hint in lower for hint in _COLOR_NAME_SUBSTRINGS) or bool(set(lower.split("_")) & _COLOR_NAME_TOKENS)


def _is_style_literal(text: str) -> bool:
    """A string in a style position: a bare color name (``red``) or a Rich style string (``bold red``)."""
    return _is_color_name(text) or _is_rich_style(text, bare_names_count=True)


def _style_argument(node: ast.Call) -> ast.expr | None:
    """Return the positional argument that carries a Rich style, or None when the call takes no positional style."""
    func = node.func
    name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
    positional = node.args
    if name in {"Style", "Text"} or (isinstance(func, ast.Attribute) and name in {"stylize", "append"}):
        # Style(color, ...); Text(text, style, ...); Text.append(text, style); obj.stylize(style, start, end)
        index = 0 if name in {"Style", "stylize"} else 1
        return positional[index] if len(positional) > index else None
    return None


def _is_color_token(token: str) -> bool:
    token = token.strip().rstrip(",;")
    lower = token.lower()
    return _is_color_name(lower) or lower.startswith("ansi_") or _HEX.fullmatch(token) is not None or _FUNC_COLOR.match(lower) is not None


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


def _is_rich_style(text: str, *, bare_names_count: bool) -> bool:
    """Return True for a Rich style string: style words and colors only, with at least one color.

    A bare color name (``gold``) is a style only when ``bare_names_count`` (inside markup) or when a style word or a
    non-name color (``bold gold``, ``#ffd700``, ``ansi_red``) makes the string unmistakably a style.
    """
    tokens = text.split()
    if not tokens:
        return False
    has_color = False
    has_strong_token = False
    for token in tokens:
        if token.lower() in _STYLE_WORDS:
            has_strong_token = True
            continue
        if not _is_color_token(token):
            return False
        has_color = True
        if not _is_bare_word(token):
            has_strong_token = True
    return has_color and (bare_names_count or has_strong_token)


def _string_findings(text: str, *, check_css: bool) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    stripped = text.strip()
    if _is_rich_style(stripped, bare_names_count=False):
        found.append((0, stripped))
    if check_css or "{" in text:
        found.extend(_css_findings(text))
    for match in _MARKUP.finditer(text):
        inner = match.group(1)
        if not inner.startswith("/") and _is_rich_style(inner, bare_names_count=True):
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
        named = any(_names_a_color(name) for name in _target_names(node))
        annotated = isinstance(node, ast.AnnAssign) and "tuple[int, int, int]" in ast.unparse(node.annotation)
        if annotated or named:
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
            # A bare color name is only a color in a color-taking keyword: Text(style="white"), Rule(style="red").
            value = keyword.value
            if keyword.arg in _COLOR_KEYWORDS and isinstance(value, ast.Constant) and isinstance(value.value, str) and _is_style_literal(value.value):
                self.add(node.lineno, value.value)
        # A positional style: Style("red"), obj.stylize("gold", 0, 4), Text.append(text, "red"), Text("hi", "red").
        style_arg = _style_argument(node)
        if isinstance(style_arg, ast.Constant) and isinstance(style_arg.value, str) and _is_style_literal(style_arg.value):
            self.add(node.lineno, style_arg.value)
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


def scanned_files(src_root: Path) -> list[Path]:
    return [file for package in PACKAGES for file in sorted((src_root / package).rglob("*")) if file.suffix in {".py", ".tcss"} and "__pycache__" not in file.parts]


def scan_tree(src_root: Path) -> list[Finding]:
    findings: list[Finding] = []
    for file in scanned_files(src_root):
        relative = file.relative_to(src_root).as_posix()
        findings.extend(find_color_literals(relative, file.read_text(encoding="utf-8")))
    return findings


def _matches(entry: Allowed, finding: Finding) -> bool:
    in_path = finding.path.startswith(entry.path) if entry.path.endswith("/") else finding.path == entry.path
    return in_path and fnmatchcase(finding.literal, entry.literal)


def unlisted(findings: list[Finding], allowed: list[Allowed]) -> list[Finding]:
    return [f for f in findings if not any(_matches(entry, f) for entry in allowed)]


def stale(findings: list[Finding], allowed: list[Allowed]) -> list[Allowed]:
    """Return the entries that match no finding; a ``*`` entry matches every literal under its path."""
    return [e for e in allowed if not any(_matches(e, f) for f in findings)]


# --- allow-list ---

_DEBUG_REASON = (
    "debug_analytics renders crash/debug reports to the console via rich on stderr, enabled by NN_DEBUG_ANALYTICS, "
    "outside the Textual app; no theme exists there and the colors express terminal severity (REQ-8 exemption)"
)

_CONTRAST_REASON = "contrast engine: computed from resolved theme colours by blend/composite; defines no colour (REQ-8)"

ALLOWED: list[Allowed] = [
    Allowed("nova_navigator/debug_analytics.py", "*", "permanent", _DEBUG_REASON),
    Allowed("nova_widgets/icon.py", "rgb(*", "permanent", "markup format template, the value comes from the caller"),
    Allowed("nova_navigator/remotes/remote.py", "azure", "permanent", "scheme name 'azure' (not a color; Textual color name collision)"),
    Allowed("nova_navigator/profiling.py", "azure", "permanent", "extra name in 'nova-navigator[azure]' (not a color; Textual color name collision)"),
    Allowed("nova_navigator/vfs/filesystems/azure.py", "azure", "permanent", "extra name in 'nova-navigator[azure]' (not a color; Textual color name collision)"),
    Allowed("nova_widgets/theme/contrast/check.py", "Color(*background.blend(foreground, DIM_BLEND).rgb)", "permanent", _CONTRAST_REASON),
    Allowed("nova_widgets/theme/contrast/resolve.py", "Color(*(backdrop + color).rgb)", "permanent", _CONTRAST_REASON),
    Allowed("nova_widgets/theme/contrast/resolve.py", "Color(*background.rgb)", "permanent", _CONTRAST_REASON),
    Allowed("nova_widgets/theme/contrast/resolve.py", "Color(*result.rgb)", "permanent", _CONTRAST_REASON),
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
        ("a.py", "ACCENT = (200, 100, 50)\n", "(200, 100, 50)"),
        ("a.py", 'from rich.text import Text\nX = Text("hi", style="white")\n', "white"),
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
        ("a.py", "CONFIG_DIMENSIONS = (80, 24, 10)\n"),
        ("a.py", 'GOLD = "Gold"\nTEAL = "Teal"\nSILVER = "Silver"\nTAN = "Tan"\n'),
        ("a.py", 'DEFAULT_CSS = "W { background: transparent; color: $text; }"\n'),
    ],
)
def test_detector_ignores_false_positives(path: str, text: str) -> None:
    assert find_color_literals(path, text) == []


@pytest.mark.parametrize(
    "name",
    ["BGCOLOR", "bgColor", "Colour_Main", "HIGHLIGHT_COLOUR", "BRIGHT_RED", "MyColorRGB", "bright"],
)
def test_detector_flags_color_hint_substrings_in_any_case(name: str) -> None:
    findings = find_color_literals("a.py", f"{name} = (200, 100, 50)\n")
    assert [f.literal for f in findings] == ["(200, 100, 50)"]


@pytest.mark.parametrize(
    ("path", "text", "literal"),
    [
        ("a.py", 'from rich.style import Style\nX = Style("red")\n', "red"),
        ("a.py", 'from rich.style import Style\nX = Style("bold red")\n', "bold red"),
        ("a.py", 'X = text.stylize("gold", 0, 4)\n', "gold"),
        ("a.py", 'X = text.stylize("#ffd700 bold")\n', "#ffd700 bold"),
        ("a.py", 'text.append("hi", "red")\n', "red"),
        ("a.py", 'text.append("hi", style="red")\n', "red"),
        ("a.py", 'from rich.text import Text\nX = Text("hi", "red")\n', "red"),
        ("a.py", 'from rich.text import Text\nX = Text("hi", style="red")\n', "red"),
    ],
)
def test_detector_flags_positional_style_strings(path: str, text: str, literal: str) -> None:
    assert literal in [f.literal for f in find_color_literals(path, text)]


@pytest.mark.parametrize(
    "text",
    [
        'from rich.style import Style\nX = Style("bold")\n',
        'X = text.stylize("bold", 0, 2)\n',
        'text.append("red")\n',
        'from rich.text import Text\nX = Text("red")\nY = Text("hi", "bold")\n',
        'items.append("name", "x")\nlabels.append(name="Tan")\n',
    ],
)
def test_detector_ignores_non_color_positional_strings(text: str) -> None:
    assert find_color_literals("a.py", text) == []


def test_stale_reports_a_wildcard_entry_with_no_finding_under_its_path() -> None:
    findings = [Finding("nova_widgets/theme/schema.py", 1, "#123456"), Finding("nova_editor/a.py", 2, "red")]
    allowed = [
        Allowed("nova_widgets/theme/", "*", "permanent", "reason"),
        Allowed("nova_editor/a.py", "*", "ACT7", "reason"),
        Allowed("nova_navigator/gone.py", "*", "ACT7", "reason"),
        Allowed("nova_navigator/", "*", "ACT5", "reason"),
        Allowed("nova_widgets/theme/schema.py", "#123456", "ACT6", "reason"),
        Allowed("nova_widgets/theme/schema.py", "#654321", "ACT6", "reason"),
    ]
    assert [(e.path, e.literal) for e in stale(findings, allowed)] == [
        ("nova_navigator/gone.py", "*"),
        ("nova_navigator/", "*"),
        ("nova_widgets/theme/schema.py", "#654321"),
    ]


def test_scan_fails_on_an_injected_file_in_a_scanned_package(tmp_path: Path) -> None:
    package = tmp_path / "nova_widgets"
    package.mkdir()
    (package / "bad.py").write_text('STYLE = "bold red"\n', encoding="utf-8")
    findings = scan_tree(tmp_path)
    assert [f.literal for f in unlisted(findings, ALLOWED)] == ["bold red"]


# --- tests: the repository ---


def test_scan_sees_the_repository() -> None:
    files = {f.relative_to(SRC_ROOT).as_posix() for f in scanned_files(SRC_ROOT)}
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


def test_no_temporary_entries_remain() -> None:
    assert [e for e in ALLOWED if e.owner == "ACT4-temp"] == []
