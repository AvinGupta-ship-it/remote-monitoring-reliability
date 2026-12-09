"""Configuration schema and hypothetical labelling."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from remotemon.config import AccessScenarioSpec, AccessStateSpec, RootConfig


def test_paper_and_quick_configs_load(cfg) -> None:  # type: ignore[no-untyped-def]
    assert cfg.name == "paper"
    assert set(cfg.architectures) == {f"A{i}" for i in range(1, 9)}
    for sc in cfg.access_scenarios.values():
        assert sc.hypothetical


def test_hypothetical_scenarios_must_be_labelled(cfg) -> None:  # type: ignore[no-untyped-def]
    bad = cfg.model_dump()
    bad["access_scenarios"]["unlabelled"] = AccessScenarioSpec(
        label="x", states=[AccessStateSpec(name="open", mean_sojourn=1.0, access_time=1.0)]
    ).model_dump()
    with pytest.raises(ValidationError):
        RootConfig.model_validate(bad)


def test_unknown_fields_rejected(cfg) -> None:  # type: ignore[no-untyped-def]
    bad = cfg.model_dump()
    bad["unexpected"] = 1
    with pytest.raises(ValidationError):
        RootConfig.model_validate(bad)
