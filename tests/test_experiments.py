"""Derived quantities of the experiment modules."""

from __future__ import annotations

from remotemon.experiments.e3_data_access import ratio_to_report_only
from remotemon.experiments.e4_inspection import closed_form_inspection_only


def test_ratio_uses_report_only_value_at_the_same_compliance() -> None:
    grid = [
        {"access_mode": "none", "report_compliance": 0.8, "exact": {"metrics": {"q95_reg_h": 2000.0}}},
        {"access_mode": "none", "report_compliance": 0.95, "exact": {"metrics": {"q95_reg_h": 500.0}}},
        {"access_mode": "realtime", "report_compliance": 0.8, "exact": {"metrics": {"q95_reg_h": 20.0}}},
        {"access_mode": "realtime", "report_compliance": 0.95, "exact": {"metrics": {"q95_reg_h": 25.0}}},
    ]
    ratio_to_report_only(grid, "q95_reg_h")
    by = {(g["access_mode"], g["report_compliance"]): g["q95_reg_h_ratio_to_report_only"] for g in grid}
    assert by[("none", 0.8)] == 1.0 and by[("none", 0.95)] == 1.0
    assert abs(by[("realtime", 0.8)] - 0.01) < 1e-12
    assert abs(by[("realtime", 0.95)] - 0.05) < 1e-12


def test_closed_form_inspection_only() -> None:
    c = closed_form_inspection_only(30 * 24.0)
    assert c["p_reg_30d"] == 1.0 and c["mean_reg_h"] == 360.0 and abs(c["q95_reg_h"] - 684.0) < 1e-9
    c = closed_form_inspection_only(365 * 24.0)
    assert abs(c["p_reg_6mo"] - 0.5) < 1e-12
