"""Build the regulatory comment and the technical attachment from saved results.

Usage: python scripts/build_comment.py --config configs/paper.yaml [--date YYYY-MM-DD]

Reads results/<config>/experiments/*.json and tables, renders the Jinja2 templates
comment/comment.md.j2 and comment/attachment_technical.md.j2 to Markdown, and converts
them with pandoc to DOCX and PDF (XeLaTeX). Every number in the documents is taken from
the results files, so prose and results cannot drift apart.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

import jinja2
import numpy as np
import yaml
from scipy.stats import poisson

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from remotemon.config import RootConfig, load_config  # noqa: E402
from remotemon.oversight import residual_mixture_max_error  # noqa: E402
from remotemon.provenance import git_commit  # noqa: E402

AUTHOR = {
    "name": "Avin Gupta",
    "affiliation": "Independent researcher (no institutional affiliation)",
    "email": "iamavingupta@gmail.com",
    "funding": "This work received no funding.",
    "competing": "The author declares no competing interests.",
}

# Readable names for identifiers that appear in result files and configuration.
COMPONENT_NAMES = {
    "downhole_gauge": "Downhole gauge",
    "surface_transmitter": "Surface transmitter set",
    "data_logger": "Data logger",
    "grid_power": "Grid power supply",
    "hybrid_power_unit": "Hybrid power unit (one train)",
    "telemetry_path": "Telemetry path",
}
SOURCE_NAMES = {"inl_ext_21_65055": "INL/EXT-21-65055"}
ANOMALY_NAMES = {
    "injection_pressure": "injection pressure",
    "annulus_pressure": "annulus pressure",
    "monitoring_zone": "monitoring zone",
    "transient_pressure_24h": "24-hour transient",
}
ACCESS_NAMES = {"realtime": "portal", "periodic": "submission", "none": "report only"}
ACCESS_LONG = {"realtime": "real-time portal", "periodic": "periodic submission", "none": "reports only"}
OUTPUT_NAMES = {
    "p_op_24h": "P(operator aware within 24 h)",
    "p_reg_30d": "P(regulator aware within 30 d)",
    "mean_op_h": "mean operator latency",
    "mean_reg_h": "mean regulator latency",
}
GROUP_NAMES = {
    "design": "design",
    "operator": "operator alarm handling and reporting",
    "regulator": "regulator data access, review and inspection",
    "environment": "environment",
    "component": "component",
}
SENSOR_NAMES = {"spt": "surface transmitters", "dpg": "downhole gauge"}
PARAM_NAMES = {
    "field_rate_multiplier": "transferred failure-rate multiplier",
    "logger_failure_rate": "logger failure rate",
    "telemetry_equipment_rate": "telemetry equipment failure rate",
    "telemetry_outage_mean_h": "telemetry outage duration",
    "grid_restore_h": "grid restoration time",
    "visit_mobilize_h": "mobilization time",
    "closure_fraction": "closure fraction",
    "buffer_h": "buffer size",
    "telemetry_paths": "telemetry paths",
    "spt_units": "transmitter redundancy",
    "ccf_beta": "common-cause factor",
    "operator_review_h": "operator review period",
    "p_missed_alarm": "missed-alarm probability",
    "report_compliance": "report compliance",
    "access_mode": "access mode (portal or submission)",
    "regulator_review_h": "review or submission period",
    "submission_review_h": "submission review delay",
    "inspection_h": "inspection period",
}
MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def load_results(cfg: RootConfig) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in ("e1", "e2", "e3", "e4", "e5", "e6", "e7"):
        p = ROOT / cfg.results_dir / "experiments" / f"{name}.json"
        if p.exists():
            out[name] = json.loads(p.read_text())
    return out


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open() as f:
        return list(csv.DictReader(f))


# ------------------------------------------------------------------ formatting
def fmt_h(h: float | None) -> str:
    """Duration in hours for tables and axes: 45 min, 22.3 h, 4.4 d, 3.0 mo."""
    if h is None or (isinstance(h, float) and not math.isfinite(h)):
        return "n/a"
    if h < 1:
        return f"{h * 60:.0f} min"
    if h < 48:
        return f"{h:.1f} h"
    if h < 24 * 60:
        return f"{h / 24:.1f} d"
    return f"{h / 24 / 30.4375:.1f} mo"


def _strip0(x: float, digits: int) -> str:
    s = f"{x:.{digits}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def fmt_h_prose(h: float | None) -> str:
    """Duration in hours for prose: 45 minutes, 22 hours, 4.4 days, 3 months."""
    if h is None or (isinstance(h, float) and not math.isfinite(h)):
        return "not reached"
    if h < 1:
        v = round(h * 60)
        return f"{v} minute" + ("" if v == 1 else "s")
    if h < 48:
        s = _strip0(h, 0 if h >= 10 else 1)
        return f"{s} hour" + ("" if s == "1" else "s")
    if h < 24 * 60:
        s = _strip0(h / 24, 1 if h / 24 < 10 else 0)
        return f"{s} day" + ("" if s == "1" else "s")
    s = _strip0(h / 24 / 30.4375, 1)
    return f"{s} month" + ("" if s == "1" else "s")


def fmt_dur(h: float | None) -> str:
    """Exact duration for tables: 30 min, 1 h, 3 d, 30 d (no spurious decimals)."""
    if h is None or (isinstance(h, float) and not math.isfinite(h)):
        return "n/a"
    if h < 1:
        return f"{h * 60:.0f} min"
    if h < 48:
        return f"{_strip0(h, 1)} h"
    return f"{_strip0(h / 24, 1)} d"


def short_label(name: str) -> str:
    return ANOMALY_NAMES.get(name, name.replace("_", " "))


VERY_SHORT = {"injection_pressure": "injection", "annulus_pressure": "annulus", "monitoring_zone": "mon. zone"}


def very_short_label(name: str) -> str:
    return VERY_SHORT.get(name, short_label(name))


def pct(x: float | None, digits: int = 1) -> str:
    return "n/a" if x is None else f"{100 * x:.{digits}f}%"


def sci(x: float | None, digits: int = 2) -> str:
    """Scientific notation in Markdown, e.g. 4.7 × 10^−3^ (pandoc superscript)."""
    if x is None or not math.isfinite(x) or x == 0:
        return "0" if x == 0 else "n/a"
    exp = int(math.floor(math.log10(abs(x))))
    mant = x / 10**exp
    if round(mant, digits - 1) >= 10:
        mant /= 10
        exp += 1
    e = str(exp).replace("-", "−")
    return f"{mant:.{digits - 1}f} × 10^{e}^"


def days(p: float) -> str:
    """'every day' / 'every 7 days' style period text."""
    p = float(p)
    if p == 1:
        return "day"
    return f"{p:g} days"


def thousands(x: Any) -> str:
    return f"{int(round(float(x))):,}"


def yesno(v: Any) -> str:
    s = str(v).strip().lower()
    return "yes" if s in {"true", "1", "yes"} else "no"


def arch_desc(label: str) -> str:
    """Strip the 'A7: ' / 'A1 baseline: ' prefix from an architecture label."""
    return re.sub(r"^A\d+( baseline)?:\s*", "", label)


def long_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"


def pm(x: float | None, se: float | None, digits: int = 4) -> str:
    if x is None or se is None:
        return "n/a"
    return f"{x:.{digits}f} ± {se:.{digits}f}"


# --------------------------------------------------------------- derived values
def derive_values(cfg: RootConfig, res: dict[str, Any]) -> dict[str, Any]:
    """Extract every number quoted in the documents."""
    v: dict[str, Any] = {"cfg_name": cfg.name, "seed": cfg.seed}
    ov = cfg.oversight
    v["k_sched"] = ov.schedule_phases
    v["k_insp"] = ov.inspection_phases
    v["sched_err"] = residual_mixture_max_error(ov.schedule_phases)
    v["insp_err"] = residual_mixture_max_error(ov.inspection_phases)
    v["k_report"] = ov.report_phases
    v["report_mass_beyond_24h"] = float(
        poisson.cdf(ov.report_phases - 1, ov.report_phases * 24.0 / ov.report_delay_mean)
    )
    v["e6_k_sched"] = cfg.experiments.e6.schedule_phases
    v["e6_k_buffer"] = cfg.experiments.e6.buffer_phases
    # ---- E1
    e1 = res["e1"]
    by = {(r["architecture"], r["anomaly"]): r["exact"]["metrics"] for r in e1["results"]}
    v["e1_scenario"] = e1["access_scenario"].replace("scenario_hypothetical_", "")
    archs = list(dict.fromkeys(r["architecture"] for r in e1["results"]))
    anomalies = list(dict.fromkeys(r["anomaly"] for r in e1["results"]))
    v["archs"], v["anomalies"] = archs, anomalies
    v["arch_labels"] = {a: cfg.architectures[a].label for a in archs}
    v["arch_desc"] = {a: arch_desc(spec.label) for a, spec in cfg.architectures.items()}
    v["anomaly_labels"] = {a: cfg.anomalies[a].label for a in anomalies}
    persistent = [a for a in anomalies if cfg.anomalies[a].persistent]
    transient = [a for a in anomalies if not cfg.anomalies[a].persistent]
    v["e1_rows_persistent"] = [{"arch": a, "anomaly": an, **by[(a, an)]} for (a, an) in by if an in persistent]
    v["e1_rows_transient"] = [{"arch": a, "anomaly": an, **by[(a, an)]} for (a, an) in by if an in transient]
    key_an = "annulus_pressure" if "annulus_pressure" in anomalies else anomalies[0]
    v["key_anomaly"] = key_an
    first, last = archs[0], archs[-1]
    v["first_arch"], v["last_arch"] = first, last
    v["first"], v["last"] = by[(first, key_an)], by[(last, key_an)]
    gains = {a: by[(a, key_an)]["p_op_24h"] - by[(first, key_an)]["p_op_24h"] for a in archs[1:]}
    v["gains"] = gains
    v["best_single"] = max(gains, key=lambda a: gains[a]) if gains else first
    v["best_single_gain"] = gains.get(v["best_single"], 0.0)
    v["min_p_op_24h"] = min(by[(a, key_an)]["p_op_24h"] for a in archs)
    v["max_p_op_24h"] = max(by[(a, key_an)]["p_op_24h"] for a in archs)
    v["range_pp_key"] = 100 * (v["max_p_op_24h"] - v["min_p_op_24h"])
    additions = [a for a in archs if cfg.architectures[a].power == cfg.architectures[first].power]
    v["additions"] = additions
    v["substitutions"] = [a for a in archs if a not in additions]
    v["hybrid_lowers_24h"] = any(
        by[(a, key_an)]["p_op_24h"] < by[(first, key_an)]["p_op_24h"] - 1e-9 for a in v["substitutions"]
    )
    if "monitoring_zone" in anomalies:
        v["mz_first"] = by[(first, "monitoring_zone")]
        v["mz_last"] = by[(last, "monitoring_zone")]
        v["mz_dual"] = by[("A5", "monitoring_zone")] if ("A5", "monitoring_zone") in by else None
        v["mz_range_pp"] = 100 * (
            max(by[(a, "monitoring_zone")]["p_op_24h"] for a in archs)
            - min(by[(a, "monitoring_zone")]["p_op_24h"] for a in archs)
        )
    # verification
    ver = e1["verification"]
    v["ver_max_z"] = max(max(x["max_z_op"], x["max_z_reg"]) for x in ver)
    v["ver_max_abs"] = max(max(x["max_abs_diff_op"], x["max_abs_diff_reg"]) for x in ver)
    v["ver_n"] = ver[0]["des"]["n_anomalies"]
    v["ver_traj"] = ver[0]["des"]["n_trajectories"]
    v["ver_rows"] = [
        {
            "arch": x["architecture"],
            "anomaly": x["anomaly"],
            "exact_24": x["exact"]["metrics"]["p_op_24h"],
            "des_24": x["des"]["metrics"]["p_op_24h"],
            "se_24": x["des"]["se"]["p_op_24h"],
            "exact_r30": x["exact"]["metrics"]["p_reg_30d"],
            "des_r30": x["des"]["metrics"]["p_reg_30d"],
            "se_r30": x["des"]["se"]["p_reg_30d"],
            "max_z": max(x["max_z_op"], x["max_z_reg"]),
        }
        for x in ver
    ]
    n_grid = 0
    worst = (0.0, "", "", "", 0.0, 0.0, 0.0)
    worst_30d = 0.0
    for x in ver:
        t = np.asarray(x["des"]["t_grid"], dtype=float)
        for curve, label in (("op", "operator"), ("reg", "regulator")):
            d = np.asarray(x["des"][f"f_{curve}"], dtype=float)
            e = np.asarray(x["exact"][f"f_{curve}"], dtype=float)
            se = np.asarray(x["des"][f"se_f_{curve}"], dtype=float)
            ok = se > 0
            n_grid += int(ok.sum())
            z = np.where(ok, np.abs(d - e) / np.where(ok, se, 1.0), 0.0)
            i = int(np.argmax(z))
            if z[i] > worst[0]:
                worst = (float(z[i]), x["architecture"], x["anomaly"], label, float(t[i]), float(e[i]), float(d[i]))
            m = ok & (t <= 720.0)
            if m.any():
                worst_30d = max(worst_30d, float(z[m].max()))
    v["ver_grid_points"] = n_grid
    v["ver_max_z_30d"] = worst_30d
    v["ver_worst"] = {
        "z": worst[0],
        "arch": worst[1],
        "anomaly": worst[2],
        "curve": worst[3],
        "t_h": worst[4],
        "exact": worst[5],
        "sim": worst[6],
    }
    v["ver_max_rel_se"] = max(
        max(r["se_24"] / r["des_24"], r["se_r30"] / r["des_r30"]) for r in v["ver_rows"] if r["des_24"] > 0
    )
    # ---- E2
    e2 = res["e2"]
    v["e2_anomaly"] = e2["anomaly"]
    v["e2_scen"] = [
        {
            "arch": s["architecture"],
            "scenario": s["scenario"].replace("scenario_hypothetical_", ""),
            "label": s["label"],
            **s["exact"]["metrics"],
        }
        for s in e2["scenarios"]
    ]
    surf = e2["surface"]
    a0 = surf[0]["architecture"]
    s0 = [s for s in surf if s["architecture"] == a0]
    v["e2_surface_arch"] = a0
    v["e2_min_p24"] = min(s["exact"]["metrics"]["p_op_24h"] for s in s0)
    v["e2_max_p24"] = max(s["exact"]["metrics"]["p_op_24h"] for s in s0)
    v["e2_min_q95"] = min(s["exact"]["metrics"]["q95_op_h"] for s in s0)
    v["e2_max_q95"] = max(s["exact"]["metrics"]["q95_op_h"] for s in s0)
    v["e2_fracs"] = sorted({s["closure_fraction"] for s in surf})
    v["e2_durs"] = sorted({s["closure_duration_days"] for s in surf})
    worst = max(s0, key=lambda s: s["exact"]["metrics"]["q95_op_h"])
    v["e2_worst"] = {"f": worst["closure_fraction"], "d": worst["closure_duration_days"], **worst["exact"]["metrics"]}
    seasonal = next((r for r in v["e2_scen"] if r["arch"] == a0 and r["scenario"] == "seasonal"), v["e2_scen"][0])
    v["e2_seasonal"] = seasonal
    # ---- E3
    e3 = res["e3"]
    v["e3_arch"], v["e3_anomaly"] = e3["architecture"], e3["anomaly"]
    grid = e3["grid"]
    pcs = sorted({g["report_compliance"] for g in grid})
    periods = sorted({g["review_period_days"] for g in grid})
    v["e3_pcs"], v["e3_periods"] = pcs, periods
    rows3 = []
    for g in grid:
        m = g["exact"]["metrics"]
        nr = g["exact_no_report"]["metrics"]
        d = g["des"]["metrics"]
        rows3.append(
            {
                "mode": g["access_mode"],
                "mode_label": ACCESS_NAMES.get(g["access_mode"], g["access_mode"]),
                "mode_long": ACCESS_LONG.get(g["access_mode"], g["access_mode"]),
                "period": g["review_period_days"],
                "pc": g["report_compliance"],
                "p24": m["p_reg_24h"],
                "p7": m["p_reg_7d"],
                "p30": m["p_reg_30d"],
                "p6": m["p_reg_6mo"],
                "mean": m["mean_reg_h"],
                "q90": m["q90_reg_h"],
                "q95": m["q95_reg_h"],
                "q99": m["q99_reg_h"],
                "des_p7": d["p_reg_7d"],
                "des_se_p7": g["des"]["se"]["p_reg_7d"],
                "des_p30": d["p_reg_30d"],
                "des_se_p30": g["des"]["se"]["p_reg_30d"],
                "des_q95": d["q95_reg_h"],
                "nr_p7": nr["p_reg_7d"],
                "nr_p30": nr["p_reg_30d"],
                "nr_q90": nr["q90_reg_h"],
                "nr_mean": nr["mean_reg_h"],
                "ratio": g["q95_reg_h_ratio_to_report_only"],
            }
        )
    # report-only rows do not depend on the period: keep one
    v["e3_rows"] = [r for r in rows3 if not (r["mode"] == "none" and r["period"] != periods[0])]
    # the conditional (no report) values do not depend on compliance: one row per mode and period
    v["e3_rows_no_report"] = [r for r in v["e3_rows"] if r["pc"] == pcs[0]]
    pc_mid = pcs[len(pcs) // 2]
    v["e3_pc_mid"] = pc_mid

    def pick(mode: str, period: float, pc: float) -> dict[str, Any]:
        return next(r for r in rows3 if r["mode"] == mode and r["period"] == period and r["pc"] == pc)

    modes = list(dict.fromkeys(g["access_mode"] for g in grid))
    v["e3_modes"] = modes
    v["e3_none"] = pick("none", periods[0], pc_mid)
    v["e3_rt_short"] = pick("realtime", periods[0], pc_mid)
    v["e3_rt_long"] = pick("realtime", periods[-1], pc_mid)
    v["e3_periodic_short"] = pick("periodic", periods[0], pc_mid)
    v["e3_periodic_long"] = pick("periodic", periods[-1], pc_mid)
    v["e3_none_lowpc"] = pick("none", periods[0], pcs[0])
    v["e3_none_highpc"] = pick("none", periods[0], pcs[-1])
    v["e3_rt_lowpc"] = pick("realtime", periods[0], pcs[0])
    v["e3_rt_highpc"] = pick("realtime", periods[0], pcs[-1])
    full = [pick(m, p, pcs[-1]) for m in modes for p in periods]
    v["e3_full_q95_min"] = min(r["q95"] for r in full)
    v["e3_full_q95_max"] = max(r["q95"] for r in full)
    v["e3_full_p7_min"] = min(r["p7"] for r in full)
    v["e3_full_p7_max"] = max(r["p7"] for r in full)
    v["e3_max_se_p30"] = max(r["des_se_p30"] for r in rows3)
    v["e3_max_rel_se_p30"] = max(r["des_se_p30"] / r["des_p30"] for r in rows3 if r["des_p30"] > 0)
    v["e3_max_abs_diff_p7"] = max(abs(r["des_p7"] - r["p7"]) for r in rows3)
    v["e3_max_abs_diff_p30"] = max(abs(r["des_p30"] - r["p30"]) for r in rows3)
    # ---- E4
    e4 = res["e4"]
    v["e4_rows"] = [
        {
            "period": r["inspection_period_days"],
            "anomaly": r["anomaly"],
            "full_p30": r["exact_full_chain"]["metrics"]["p_reg_30d"],
            "full_p6": r["exact_full_chain"]["metrics"]["p_reg_6mo"],
            "full_q95": r["exact_full_chain"]["metrics"]["q95_reg_h"],
            "full_mean": r["exact_full_chain"]["metrics"]["mean_reg_h"],
            "insp_p30": r["exact_inspection_only"]["metrics"]["p_reg_30d"],
            "insp_q95": r["exact_inspection_only"]["metrics"]["q95_reg_h"],
            "insp_mean": r["exact_inspection_only"]["metrics"]["mean_reg_h"],
            "insp_p6": r["exact_inspection_only"]["metrics"]["p_reg_6mo"],
            "cf": r.get("closed_form_inspection_only"),
            "des_p30": r["des_full_chain"]["metrics"]["p_reg_30d"],
            "des_se_p30": r["des_full_chain"]["se"]["p_reg_30d"],
        }
        for r in e4["rows"]
    ]
    e4_an = e4["rows"][0]["anomaly"]
    v["e4_anomaly"] = e4_an
    e4_main = [r for r in v["e4_rows"] if r["anomaly"] == e4_an]
    v["e4_main"] = e4_main
    v["e4_transient"] = [r for r in v["e4_rows"] if r["anomaly"] != e4_an]
    v["e4_periods"] = [r["period"] for r in e4_main]
    v["e4_full_p30_max"] = max(r["full_p30"] for r in e4_main)
    v["e4_full_p30_min"] = min(r["full_p30"] for r in e4_main)
    v["e4_range_pp"] = 100 * (v["e4_full_p30_max"] - v["e4_full_p30_min"])
    v["e4_annual"] = next((r for r in e4_main if r["period"] == 365), e4_main[-1])
    v["e4_shortest"] = e4_main[0]
    v["e4_max_se_p30"] = max(r["des_se_p30"] for r in v["e4_rows"])
    v["e4_max_rel_se_p30"] = max(r["des_se_p30"] / r["des_p30"] for r in v["e4_rows"] if r["des_p30"] > 0)
    v["e4_max_abs_diff_p30"] = max(abs(r["des_p30"] - r["full_p30"]) for r in v["e4_rows"])
    # ---- E5
    e5 = res["e5"]
    v["e5_lambda_du"] = e5["lambda_du"]
    v["e5_p_demand"] = e5["p_demand"]
    v["e5_curves"] = e5["curves"]
    v["e5_checks"] = e5["checks"]
    twelve = next((c for c in e5["curves"] if c["proof_test_months"] == 12), e5["curves"][-1])
    v["e5_12"] = twelve
    v["e5_betas"] = list(twelve["pfd_1oo2"].keys())
    header = ["Proof-test interval (months)", "PFD 1oo1"] + [
        f"PFD 1oo2, $\\beta$ = {float(b):g}" for b in v["e5_betas"]
    ]
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    for c in e5["curves"]:
        cells = [f"{c['proof_test_months']:g}", sci(c["pfd_1oo1"], 3)] + [
            sci(c["pfd_1oo2"][b], 3) for b in v["e5_betas"]
        ]
        lines.append("| " + " | ".join(cells) + " |")
    v["e5_table_md"] = "\n".join(lines)
    chk_header = ["Interval (months)", "Architecture", "Formula", "Simulated ± SE", "Failures", "Demands"]
    lines = ["| " + " | ".join(chk_header) + " |", "|---|---|---|---|---|---|"]
    for c in e5["checks"]:
        cells = [
            f"{c['proof_test_months']:g}",
            f"1oo{c['channels']}",
            sci(c["pfd_formula"], 3),
            f"{sci(c['pfd_simulated'], 3)} ± {sci(c['se'], 2)}",
            thousands(c["failures"]),
            thousands(c["demands"]),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    v["e5_checks_md"] = "\n".join(lines)
    v["e5_max_z"] = max(abs(c["pfd_simulated"] - c["pfd_formula"]) / c["se"] for c in e5["checks"] if c["se"] > 0)
    v["e5_max_rel_se"] = max(c["se"] / c["pfd_simulated"] for c in e5["checks"] if c["pfd_simulated"] > 0)
    # ---- E6
    e6 = res["e6"]
    v["e6_n"] = e6["n_samples"]
    v["e6_evals"] = e6["n_evaluations"]
    v["e6_outputs"] = {}
    for name, o in e6["outputs"].items():
        rows = [
            {"group": g, "group_name": GROUP_NAMES.get(g, g), "S1": s1, "S1c": s1c, "ST": st, "STc": stc}
            for g, s1, s1c, st, stc in zip(o["group_names"], o["S1"], o["S1_conf"], o["ST"], o["ST_conf"], strict=True)
        ]
        rows.sort(key=lambda r: -r["ST"])
        v["e6_outputs"][name] = rows
    v["e6_top"] = {name: rows[0] for name, rows in v["e6_outputs"].items()}
    v["e6_by"] = {name: {r["group"]: r for r in rows} for name, rows in v["e6_outputs"].items()}
    v["e6_output_names"] = OUTPUT_NAMES
    v["e6_group_names"] = GROUP_NAMES
    v["e6_groups"] = {}
    for p in e6.get("parameters", []):
        v["e6_groups"].setdefault(p["group"], []).append(PARAM_NAMES.get(p["name"], p["name"].replace("_", " ")))
    v["e6_params"] = e6.get("parameters", [])
    v["e6_param_names"] = PARAM_NAMES
    # ---- E7
    e7 = res["e7"]
    v["e7_rows"] = []
    for r in e7["rows"]:
        row = {"arch": r["architecture"], "d": r["duration_h"], **r["exact"]["metrics"]}
        if "des_verification" in r:
            row["ver_missed"] = r["des_verification"]["metrics"]["p_missed_detection"]
            row["ver_se"] = r["des_verification"]["se"]["p_missed_detection"]
            row["fix_missed"] = r["des_fixed_duration"]["metrics"]["p_missed_detection"]
            row["fix_se"] = r["des_fixed_duration"]["se"]["p_missed_detection"]
        v["e7_rows"].append(row)
    e7_arch0 = e7["rows"][0]["architecture"]
    r0 = [r for r in v["e7_rows"] if r["arch"] == e7_arch0 and r["d"] is not None]
    v["e7_arch0"] = e7_arch0
    v["e7_short"] = r0[0]
    v["e7_long"] = r0[-1]
    v["e7_t_max_h"] = e7.get("t_max_h", cfg.numerics.t_max)
    v["e7_sensors"] = e7["sensors"]
    v["e7_sensor_names"] = ", ".join(SENSOR_NAMES.get(s, s) for s in e7["sensors"])
    a2 = [r for r in v["e7_rows"] if r["arch"] == "A2" and r["d"] == r0[0]["d"]]
    if a2:
        v["e7_a2_short"] = a2[0]
    ver_rows = [r for r in v["e7_rows"] if "ver_missed" in r and r["ver_missed"]]
    v["e7_ver_max_z"] = max(
        (abs(r["ver_missed"] - r["p_missed_detection"]) / r["ver_se"] for r in ver_rows), default=0.0
    )
    v["e7_fix_max_z"] = max(
        (abs(r["fix_missed"] - r["p_missed_detection"]) / r["fix_se"] for r in ver_rows), default=0.0
    )
    v["e7_ver_max_rel_se"] = max((r["ver_se"] / r["ver_missed"] for r in ver_rows), default=0.0)
    v["e7_ver_max_abs_se"] = max((r["ver_se"] for r in ver_rows), default=0.0)
    v["e7_archs"] = list(dict.fromkeys(r["architecture"] for r in e7["rows"]))
    first7 = e7["rows"][0]
    v["e7_n"] = first7["des_verification"]["n_anomalies"] if "des_verification" in first7 else 0
    # ---- tables and configuration
    tdir = ROOT / cfg.results_dir / "tables"
    v["table1"] = []
    for r in read_csv(tdir / "table1_component_parameters.csv"):
        hyp = yesno(r["hypothetical"]) == "yes"
        v["table1"].append(
            {
                **r,
                "name": COMPONENT_NAMES.get(r["component"], r["component"].replace("_", " ")),
                "rate_source": "hypothetical (no source)" if hyp else SOURCE_NAMES.get(r["source_id"], r["source_id"]),
                "repair_source": "hypothetical (no source)",
            }
        )
    v["table2"] = read_csv(tdir / "table2_architecture_catalog.csv")
    v["provisions"] = read_csv(ROOT / "data" / "transcribed" / "docket_provisions_entry1.csv")
    nureg = read_csv(ROOT / "data" / "transcribed" / "nureg_component_rates_entry1.csv")
    v["nureg"] = nureg
    nmap = {n["component_code"]: n for n in nureg}
    v["nureg_hybrid"] = [nmap[c] for c in ("BCH", "INV", "BAT") if c in nmap]
    v["nureg_hybrid_sum"] = sum(float(n["mean"]) for n in v["nureg_hybrid"])
    v["nureg_unused"] = [nmap[c] for c in ("BUS_AC", "EDG_FTS", "EDG_FTR", "SOV_FTOC", "STT", "STL") if c in nmap]
    v["nureg_demand"] = [nmap[c] for c in ("PLP", "AOV_FTC") if c in nmap]
    v["nureg_demand_sum"] = sum(float(n["mean"]) for n in v["nureg_demand"])
    v["git_commit"] = git_commit()
    cff = yaml.safe_load((ROOT / "CITATION.cff").read_text())
    v["release"] = f"v{cff['version']}"
    v["doi"] = str(cff["doi"])
    v["doi_url"] = f"https://doi.org/{v['doi']}"
    v["ov"] = ov.model_dump()
    v["sis"] = cfg.sis.model_dump()
    v["numerics"] = cfg.numerics.model_dump()
    v["des_e1"] = cfg.experiments.e1.des.model_dump()
    v["des_e3"] = cfg.experiments.e3.des.model_dump()
    v["timings"] = json.loads((ROOT / cfg.results_dir / "summary" / "run.json").read_text()).get("timings_s", {})
    return v


def render(template: Path, values: dict[str, Any]) -> str:
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(template.parent)),
        undefined=jinja2.StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["h"] = fmt_h
    env.filters["hp"] = fmt_h_prose
    env.filters["pct"] = pct
    env.filters["sci"] = sci
    env.filters["days"] = days
    env.filters["yesno"] = yesno
    env.filters["short"] = short_label
    env.filters["thousands"] = thousands
    env.filters["pm"] = pm
    env.globals["zip"] = zip
    env.filters["dur"] = fmt_dur
    env.filters["vshort"] = very_short_label
    return env.get_template(template.name).render(**values)


def pandoc(src: Path, dest: Path, extra: list[str]) -> None:
    bib = str(ROOT / "comment" / "references.bib")
    cmd = ["pandoc", str(src), "-o", str(dest), "--citeproc", "--bibliography", bib, *extra]
    subprocess.run(cmd, check=True, cwd=ROOT / "comment")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/paper.yaml")
    ap.add_argument("--date", default=date.today().isoformat())
    ap.add_argument("--no-pdf", action="store_true")
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    res = load_results(cfg)
    values = derive_values(cfg, res)
    values["author"] = AUTHOR
    values["date"] = long_date(args.date)
    values["figdir"] = str((ROOT / cfg.results_dir / "figures").resolve())
    build = ROOT / "comment" / "_build"
    build.mkdir(exist_ok=True)
    (ROOT / cfg.results_dir / "summary" / "values.json").write_text(json.dumps(values, indent=1, default=str))
    outputs = {
        "comment": ("comment.md.j2", "comment"),
        "attachment": ("attachment_technical.md.j2", "attachment_technical"),
    }
    have_pandoc = shutil.which("pandoc") is not None
    have_xelatex = shutil.which("xelatex") is not None
    for _, (tpl, stem) in outputs.items():
        md = render(ROOT / "comment" / tpl, values)
        md_path = build / f"{stem}.md"
        md_path.write_text(md)
        if not have_pandoc:
            print("pandoc not found; Markdown written to", md_path)
            continue
        target_dir = ROOT / "comment" if cfg.name == "paper" else build
        if stem == "comment":
            pandoc(md_path, target_dir / f"{stem}.docx", ["--resource-path", values["figdir"]])
        if not args.no_pdf and have_xelatex:
            pandoc(
                md_path,
                target_dir / f"{stem}.pdf",
                [
                    "--pdf-engine=xelatex",
                    "--include-in-header",
                    str(ROOT / "comment" / "header.tex"),
                    "--resource-path",
                    values["figdir"],
                    "-V",
                    "geometry:margin=1in",
                    "-V",
                    "fontsize=10pt",
                    "-V",
                    "colorlinks=true",
                ],
            )
        print("built", stem)
    return 0


if __name__ == "__main__":
    sys.exit(main())
