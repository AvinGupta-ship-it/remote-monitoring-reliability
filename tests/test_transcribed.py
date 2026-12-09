"""Double-entry reconciliation of transcribed tables (Section 2.4)."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TABLES = ["nureg_component_rates", "docket_provisions"]


@pytest.mark.parametrize("name", TABLES)
def test_entries_reconcile(name: str) -> None:
    rows = []
    for k in (1, 2):
        with (ROOT / "data" / "transcribed" / f"{name}_entry{k}.csv").open() as f:
            rows.append(list(csv.DictReader(f)))
    assert rows[0] == rows[1]
    assert len(rows[0]) > 0


def test_nureg_values_are_consistent_with_configuration(cfg) -> None:  # type: ignore[no-untyped-def]
    with (ROOT / "data" / "transcribed" / "nureg_component_rates_entry1.csv").open() as f:
        table = {r["component_code"]: r for r in csv.DictReader(f)}
    stp = float(table["STP"]["mean"])
    assert abs(cfg.components.surface_transmitter.failure_rate - stp) / stp < 1e-9
    hybrid = float(table["BCH"]["mean"]) + float(table["INV"]["mean"]) + float(table["BAT"]["mean"])
    assert abs(cfg.components.hybrid_power_unit.failure_rate - hybrid) / hybrid < 2e-3
    p_demand = float(table["PLP"]["mean"]) + float(table["AOV_FTC"]["mean"])
    assert abs(cfg.sis.p_demand - p_demand) / p_demand < 1e-3
