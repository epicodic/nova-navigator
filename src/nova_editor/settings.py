"""The nova_edit settings file: ``<config dir>/settings.toml`` with ``[general] theme``."""

from __future__ import annotations

import copy
from pathlib import Path

import tomlkit
from tomlkit import TOMLDocument
from tomlkit.exceptions import TOMLKitError

_FILENAME = "settings.toml"


class EditSettings:
    """Reads and writes the settings of the standalone ``nova_edit``.

    A missing, empty or unparsable file means "nothing saved".
    Saving keeps unrelated keys of an existing readable file.
    """

    def __init__(self, config_dir: Path) -> None:
        self._config_dir = config_dir
        self._document = self._load()

    @property
    def theme(self) -> str:
        """The saved theme name, stripped; empty when none is saved."""
        general = self._document.get("general")
        value = general.get("theme") if isinstance(general, dict) else None
        return value.strip() if isinstance(value, str) else ""

    def save_theme(self, name: str) -> None:
        """Save ``name`` as the theme.

        Raises:
            OSError: The file or its directory cannot be written.
        """
        document = copy.deepcopy(self._document)
        general = document.get("general")
        if not isinstance(general, dict):
            general = tomlkit.table()
            document["general"] = general
        general["theme"] = name
        self._config_dir.mkdir(parents=True, exist_ok=True)
        (self._config_dir / _FILENAME).write_text(tomlkit.dumps(document))
        self._document = document

    def _load(self) -> TOMLDocument:
        try:
            return tomlkit.loads((self._config_dir / _FILENAME).read_text())
        except (OSError, TOMLKitError, ValueError):
            return tomlkit.document()
