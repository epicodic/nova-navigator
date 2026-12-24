"""Shared fixtures of the layout tests: one sample directory and one layer store per session."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from tests.nova_navigator.layout.layers import LayerStore, locked_sample


@pytest.fixture(scope="session")
def layers(tmp_path_factory: pytest.TempPathFactory) -> Iterator[LayerStore]:
    """A layer store over the locked sample directory; the sample is removed when the session ends."""
    config_dir = tmp_path_factory.mktemp("layout") / "config"
    with locked_sample() as sample:
        yield LayerStore(sample, config_dir)
