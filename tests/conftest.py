from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from workctl.render import init_vault

EXAMPLE_VAULT = Path(__file__).parent.parent / "examples" / "vault"


@pytest.fixture(autouse=True)
def _isolate_user_config(tmp_path, monkeypatch):
    """Never touch the developer's real ~/.config/workctl/config.toml."""
    monkeypatch.setattr("workctl.config.USER_CONFIG", tmp_path / "user-config.toml")


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    """A writable copy of the fabricated example vault."""
    dst = tmp_path / "vault"
    shutil.copytree(EXAMPLE_VAULT, dst)
    return dst


@pytest.fixture
def fresh_vault(tmp_path: Path) -> Path:
    """An empty vault straight from `work init`."""
    return init_vault(str(tmp_path / "fresh"), register=False)
