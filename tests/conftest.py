"""Shared fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

from remotemon.config import RootConfig, load_config

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def cfg() -> RootConfig:
    return load_config(ROOT / "configs" / "paper.yaml")
