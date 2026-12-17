"""Settings config for Nova Navigator."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import ClassVar

from nova_navigator.config.loader import ModelConfig
from nova_navigator.config.model import BaseModel, field_comment
from nova_widgets.keymap.key_sequence import KeyFormatStyle


class NerdFontMode(StrEnum):
    """NerdFont icon rendering mode."""

    YES = "yes"
    NO = "no"
    AUTO = "auto"


@dataclass
class GeneralSettings(BaseModel):
    """General application settings."""

    show_hidden_files: bool = field_comment(False, "Show hidden files in the file browser.")
    confirm_delete: bool = field_comment(True, "Ask for confirmation before deleting files.")
    use_binary_sizes: bool = field_comment(False, "Use binary (base-1024) size magnitudes instead of decimal (base-1000).")
    use_nerd_font: NerdFontMode = field(
        default=NerdFontMode.AUTO,
        metadata={"toml_comment": "NerdFont icon rendering: yes (always on), no (always off), auto (detect)."},
    )
    key_display_style: KeyFormatStyle = field(
        default=KeyFormatStyle.CLASSIC,
        metadata={"toml_comment": "Key display style: classic (Ctrl+V), emacs (C-v), caret (^V)."},
    )
    theme: str = field_comment(
        "nova-dark",
        "Color theme name (a shipped theme or a file in ~/.config/nova-navigator/themes).",
    )


@dataclass
class NetworkSettings(BaseModel):
    """Network settings."""

    ssh_timeout: int = field_comment(30, "SSH connection timeout in seconds.")


@dataclass
class TerminalSettings(BaseModel):
    """Embedded terminal panel settings."""

    scrollback_lines: int = field_comment(1000, "Number of scrollback lines kept per terminal panel. 0 disables scrollback.")


@dataclass
class CopyMoveSettings(BaseModel):
    """Copy and move settings."""

    follow_links: bool = field_comment(
        False,
        "Copy the target of a link instead of recreating the link. Saved when the Copy or Move dialog is confirmed.",
    )
    stable_symlinks: bool = field_comment(
        False,
        "Rewrite relative link targets leaving the copied item so the copy still resolves. Saved on Copy or Move OK.",
    )


@dataclass
class SelectionSettings(BaseModel):
    """Selection settings."""

    include_folders: bool = field_comment(
        False,
        "Include folders when selecting or unselecting by pattern. Saved when a By Pattern dialog is confirmed with OK.",
    )


@dataclass
class Settings(BaseModel, ModelConfig):
    """Application settings."""

    CONFIG_NAME: ClassVar[str] = "settings"
    general: GeneralSettings = field(default_factory=GeneralSettings)
    network: NetworkSettings = field(default_factory=NetworkSettings)
    terminal: TerminalSettings = field(default_factory=TerminalSettings)
    copy_move: CopyMoveSettings = field(default_factory=CopyMoveSettings)
    selection: SelectionSettings = field(default_factory=SelectionSettings)
