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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from remotemon.config import RootConfig, load_config  # noqa: E402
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
SOURCE_NAMES = {"inl_ext_21_65055": "INL/EXT-21-65055 (NUREG/CR-6928, 2020 update)"}
ANOMALY_NAMES = {
    "injection_pressure": "injection pressure",
    "annulus_pressure": "annulus pressure",
    "monitoring_zone": "monitoring zone",
    "transient_pressure_24h": "transient pressure, 24 h",
}
ACCESS_NAMES = {"realtime": "real-time portal", "periodic": "periodic submission", "none": "report only"}
OUTPUT_NAMES = {
    "p_op_24h": "P(operator aware within 24 h)",
    "p_reg_30d": "P(regulator aware within 30 d)",
    "mean_op_h": "mean operator latency",
    "mean_reg_h": "mean regulator latency",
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
    "regulator_review_h": "regulator review or submission period",
    "inspection_h": "inspection period",
    "report_compliance": "report compliance",
}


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


def fmt_h(h: float | None) -> str:
    """Format a duration in hours as a readable string."""
    if h is None:
        return "n/a"
    if h < 1:
        return f"{h * 60:.0f} min"
    if h < 48:
        return f"{h:.1f} h"
    if h < 24 * 60:
        return f"{h / 24:.1f} d"
    return f"{h / 24 / 30.4375:.1f} months"


def short_label(name: str) -> str:
    return ANOMALY_NAMES.get(name, name.replace("_", " "))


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


def yesno(v: Any) -> str:
    s = str(v).strip().lower()
    return "yes" if s in {"true", "1", "yes"} else "no"


def arch_desc(label: str) -> str:
    """Strip the 'A7: ' / 'A1 baseline: ' prefix from an architecture label."""
    return re.sub(r"^A\d+( baseline)?:\s*", "", label)


def derive_values(cfg: RootConfig, res: dict[str, Any]) -> dict[str, Any]:
    """Extract every number quoted in the documents."""
    v: dict[str, Any] = {"cfg_name": cfg.name, "seed": cfg.seed}
    e1 = res["e1"]
    by = {(r["architecture"], r["anomaly"]): r["exact"]["metrics"] for r in e1["results"]}
    v["e1_scenario"] = e1["access_scenario"].replace("scenario_hypothetical_", "")
    v["e1_rows"] = []
    for (a, an), m in by.items():
        v["e1_rows"].append({"arch": a, "anomaly": an, **m})
    archs = list(dict.fromkeys(r["architecture"] for r in e1["results"]))
    anomalies = list(dict.fromkeys(r["anomaly"] for r in e1["results"]))
    v["archs"] = archs
    v["anomalies"] = anomalies
    v["arch_labels"] = {a: cfg.architectures[a].label for a in archs}
    v["arch_desc"] = {a: arch_desc(cfg.architectures[a].label) for a in archs}
    v["anomaly_labels"] = {a: cfg.anomalies[a].label for a in anomalies}
    key_an = "annulus_pressure" if "annulus_pressure" in anomalies else anomalies[0]
    v["key_anomaly"] = key_an
    first, last = archs[0], archs[-1]
    v["first_arch"], v["last_arch"] = first, last
    for tag, a in (("first", first), ("last", last)):
        m = by[(a, key_an)]
        v[f"{tag}_p_op_24h"] = m["p_op_24h"]
        v[f"{tag}_p_op_7d"] = m["p_op_7d"]
        v[f"{tag}_p_reg_24h"] = m["p_reg_24h"]
        v[f"{tag}_p_reg_30d"] = m["p_reg_30d"]
        v[f"{tag}_mean_op_h"] = m["mean_op_h"]
        v[f"{tag}_q95_op_h"] = m["q95_op_h"]
        v[f"{tag}_mean_reg_h"] = m["mean_reg_h"]
        v[f"{tag}_q95_reg_h"] = m["q95_reg_h"]
        v[f"{tag}_unobs"] = m["unobserved_fraction"]
        v[f"{tag}_missed24"] = m["p_missed_24h_operator"]
    # best catalogue entry for the key anomaly (largest gain in P(op 24h) over the baseline)
    gains = {a: by[(a, key_an)]["p_op_24h"] - by[(first, key_an)]["p_op_24h"] for a in archs[1:]}
    v["gains"] = gains
    v["best_single"] = max(gains, key=lambda a: gains[a]) if gains else first
    v["best_single_gain"] = gains.get(v["best_single"], 0.0)
    v["min_p_op_24h"] = min(by[(a, key_an)]["p_op_24h"] for a in archs)
    v["max_p_op_24h"] = max(by[(a, key_an)]["p_op_24h"] for a in archs)
    # monitoring-zone anomaly (downhole gauge only)
    if "monitoring_zone" in anomalies:
        v["mz_first"] = by[(first, "monitoring_zone")]
        v["mz_last"] = by[(last, "monitoring_zone")]
        v["mz_dual"] = by[("A5", "monitoring_zone")] if ("A5", "monitoring_zone") in by else None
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
            "conv": x["convergence_24h"],
        }
        for x in ver
    ]
    v["ver_max_rel_se"] = max(
        max(r["se_24"] / r["des_24"], r["se_r30"] / r["des_r30"]) for r in v["ver_rows"] if r["des_24"] > 0
    )
    # E2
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
    v["e2_surface"] = [
        {
            "arch": s["architecture"],
            "f": s["closure_fraction"],
            "d": s["closure_duration_days"],
            **s["exact"]["metrics"],
        }
        for s in surf
    ]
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
    # E3
    e3 = res["e3"]
    v["e3_arch"], v["e3_anomaly"] = e3["architecture"], e3["anomaly"]
    grid = e3["grid"]
    pcs = sorted({g["report_compliance"] for g in grid})
    periods = sorted({g["review_period_days"] for g in grid})
    v["e3_pcs"], v["e3_periods"] = pcs, periods
    v["e3_rows"] = [
        {
            "mode": g["access_mode"],
            "mode_label": ACCESS_NAMES.get(g["access_mode"], g["access_mode"]),
            "period": g["review_period_days"],
            "pc": g["report_compliance"],
            "q95": g["exact"]["metrics"]["q95_reg_h"],
            "mean": g["exact"]["metrics"]["mean_reg_h"],
            "p24": g["exact"]["metrics"]["p_reg_24h"],
            "p30": g["exact"]["metrics"]["p_reg_30d"],
            "p6": g["exact"]["metrics"]["p_reg_6mo"],
            "des_q95": g["des"]["metrics"]["q95_reg_h"],
            "des_p30": g["des"]["metrics"]["p_reg_30d"],
            "des_se_p30": g["des"]["se"]["p_reg_30d"],
            "ratio": g["q95_ratio_to_report_only"],
        }
        for g in grid
    ]
    pc_mid = pcs[len(pcs) // 2]
    v["e3_pc_mid"] = pc_mid

    def pick(mode: str, period: float, pc: float) -> dict[str, Any]:
        return next(r for r in v["e3_rows"] if r["mode"] == mode and r["period"] == period and r["pc"] == pc)

    modes = list(dict.fromkeys(g["access_mode"] for g in grid))
    v["e3_modes"] = modes
    if "none" in modes and "realtime" in modes:
        none_mid = pick("none", periods[0], pc_mid)
        rt_short = pick("realtime", periods[0], pc_mid)
        rt_long = pick("realtime", periods[-1], pc_mid)
        v["e3_none"] = none_mid
        v["e3_rt_short"] = rt_short
        v["e3_rt_long"] = rt_long
        v["e3_ratio_rt_short"] = rt_short["q95"] / none_mid["q95"] if none_mid["q95"] else None
        v["e3_ratio_rt_long"] = rt_long["q95"] / none_mid["q95"] if none_mid["q95"] else None
        if "periodic" in modes:
            per = pick("periodic", periods[-1], pc_mid)
            v["e3_periodic_long"] = per
            v["e3_ratio_periodic_long"] = per["q95"] / none_mid["q95"] if none_mid["q95"] else None
        v["e3_none_lowpc"] = pick("none", periods[0], pcs[0])
        v["e3_none_highpc"] = pick("none", periods[0], pcs[-1])
        v["e3_rt_lowpc"] = pick("realtime", periods[0], pcs[0])
        v["e3_rt_highpc"] = pick("realtime", periods[0], pcs[-1])
    # E4
    e4 = res["e4"]
    v["e4_rows"] = [
        {
            "period": r["inspection_period_days"],
            "anomaly": r["anomaly"],
            "full_p30": r["exact_full_chain"]["metrics"]["p_reg_30d"],
            "full_q95": r["exact_full_chain"]["metrics"]["q95_reg_h"],
            "full_mean": r["exact_full_chain"]["metrics"]["mean_reg_h"],
            "insp_p30": r["exact_inspection_only"]["metrics"]["p_reg_30d"],
            "insp_q95": r["exact_inspection_only"]["metrics"]["q95_reg_h"],
            "insp_mean": r["exact_inspection_only"]["metrics"]["mean_reg_h"],
            "insp_p6": r["exact_inspection_only"]["metrics"]["p_reg_6mo"],
            "des_p30": r["des_full_chain"]["metrics"]["p_reg_30d"],
            "des_se_p30": r["des_full_chain"]["se"]["p_reg_30d"],
        }
        for r in e4["rows"]
    ]
    e4_an = e4["rows"][0]["anomaly"]
    pers = [r["inspection_period_days"] for r in e4["rows"] if r["anomaly"] == e4_an]
    v["e4_periods"] = pers
    v["e4_anomaly"] = e4_an
    e4_main = [r for r in v["e4_rows"] if r["anomaly"] == e4_an]
    v["e4_full_p30_max"] = max(r["full_p30"] for r in e4_main)
    v["e4_full_p30_min"] = min(r["full_p30"] for r in e4_main)
    v["e4_range_pp"] = 100 * (v["e4_full_p30_max"] - v["e4_full_p30_min"])
    v["e4_annual"] = next((r for r in e4_main if r["period"] == 365), e4_main[-1])
    v["e4_shortest"] = e4_main[0]
    # E5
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
    v["e5_max_z"] = max(abs(c["pfd_simulated"] - c["pfd_formula"]) / c["se"] for c in e5["checks"] if c["se"] > 0)
    v["e5_max_rel_se"] = max(c["se"] / c["pfd_simulated"] for c in e5["checks"] if c["pfd_simulated"] > 0)
    # E6
    e6 = res["e6"]
    v["e6_n"] = e6["n_samples"]
    v["e6_evals"] = e6["n_evaluations"]
    v["e6_outputs"] = {}
    for name, o in e6["outputs"].items():
        rows = [
            {"group": g, "S1": s1, "S1c": s1c, "ST": st, "STc": stc}
            for g, s1, s1c, st, stc in zip(o["group_names"], o["S1"], o["S1_conf"], o["ST"], o["ST_conf"], strict=True)
        ]
        rows.sort(key=lambda r: -r["ST"])
        v["e6_outputs"][name] = rows
    v["e6_top"] = {name: rows[0] for name, rows in v["e6_outputs"].items()}
    v["e6_output_names"] = OUTPUT_NAMES
    v["e6_groups"] = {}
    for p in e6.get("parameters", []):
        v["e6_groups"].setdefault(p["group"], []).append(PARAM_NAMES.get(p["name"], p["name"].replace("_", " ")))
    # E7
    e7 = res["e7"]
    v["e7_rows"] = []
    for r in e7["rows"]:
        row = {"arch": r["architecture"], "d": r["duration_h"], **r["exact"]["metrics"]}
        if "des" in r:
            row["des_missed"] = r["des"]["metrics"]["p_missed_detection"]
            row["des_se"] = r["des"]["se"]["p_missed_detection"]
        v["e7_rows"].append(row)
    e7_arch0 = e7["rows"][0]["architecture"]
    r0 = [r for r in v["e7_rows"] if r["arch"] == e7_arch0 and r["d"] is not None]
    v["e7_arch0"] = e7_arch0
    v["e7_short"] = r0[0]
    v["e7_long"] = r0[-1]
    v["e7_sensors"] = e7["sensors"]
    v["e7_sensor_names"] = ", ".join(SENSOR_NAMES.get(s, s) for s in e7["sensors"])
    a2 = [r for r in v["e7_rows"] if r["arch"] == "A2" and r["d"] == r0[0]["d"]]
    if a2:
        v["e7_a2_short"] = a2[0]
    des_rows = [r for r in v["e7_rows"] if "des_missed" in r and r["des_missed"]]
    v["e7_max_rel_se"] = max((r["des_se"] / r["des_missed"] for r in des_rows), default=0.0)
    v["e7_max_abs_se"] = max((r["des_se"] for r in des_rows), default=0.0)
    v["e7_max_z"] = max((abs(r["des_missed"] - r["p_missed_detection"]) / r["des_se"] for r in des_rows), default=0.0)
    v["e3_max_se_p30"] = max(r["des_se_p30"] for r in v["e3_rows"])
    v["e4_max_se_p30"] = max(r["des_se_p30"] for r in v["e4_rows"])
    v["e3_max_rel_se_p30"] = max(r["des_se_p30"] / r["des_p30"] for r in v["e3_rows"] if r["des_p30"] > 0)
    v["e4_max_rel_se_p30"] = max(r["des_se_p30"] / r["des_p30"] for r in v["e4_rows"] if r["des_p30"] > 0)
    v["e7_archs"] = list(dict.fromkeys(r["architecture"] for r in e7["rows"]))
    # tables
    tdir = ROOT / cfg.results_dir / "tables"
    v["table1"] = [
        {
            **r,
            "name": COMPONENT_NAMES.get(r["component"], r["component"].replace("_", " ")),
            "source_label": SOURCE_NAMES.get(r["source_id"], "hypothetical"),
        }
        for r in read_csv(tdir / "table1_component_parameters.csv")
    ]
    v["table2"] = read_csv(tdir / "table2_architecture_catalog.csv")
    v["provisions"] = read_csv(ROOT / "data" / "transcribed" / "docket_provisions_entry1.csv")
    v["nureg"] = read_csv(ROOT / "data" / "transcribed" / "nureg_component_rates_entry1.csv")
    v["git_commit"] = git_commit()
    v["ov"] = cfg.oversight.model_dump()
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
    env.filters["pct"] = pct
    env.filters["sci"] = sci
    env.filters["days"] = days
    env.filters["yesno"] = yesno
    env.filters["short"] = short_label
    env.globals["zip"] = zip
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
    values["date"] = args.date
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
