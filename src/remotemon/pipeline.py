"""Single entry point: ``python -m remotemon.pipeline run --config configs/paper.yaml``."""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from remotemon.config import RootConfig, load_config
from remotemon.experiments import (
    e1_architectures,
    e2_logistics,
    e3_data_access,
    e4_inspection,
    e5_sis,
    e6_sobol,
    e7_duration,
)
from remotemon.experiments.common import Context

EXPERIMENTS: dict[str, Callable[[Context], dict[str, Any]]] = {
    "e1": e1_architectures.run,
    "e2": e2_logistics.run,
    "e3": e3_data_access.run,
    "e4": e4_inspection.run,
    "e5": e5_sis.run,
    "e6": e6_sobol.run,
    "e7": e7_duration.run,
}


def find_root(config_path: Path) -> Path:
    p = config_path.resolve().parent
    while p != p.parent:
        if (p / "pyproject.toml").exists():
            return p
        p = p.parent
    return Path.cwd()


def write_tables(ctx: Context) -> None:
    """Derive the CSV tables (component parameters, architecture catalogue, headline metrics)."""
    cfg = ctx.cfg
    tdir = ctx.out_dir / "tables"
    comps = cfg.components
    rows = []
    for name, c in (
        ("downhole_gauge", comps.downhole_gauge),
        ("surface_transmitter", comps.surface_transmitter),
        ("data_logger", comps.data_logger),
        ("grid_power", comps.grid_power),
        ("hybrid_power_unit", comps.hybrid_power_unit),
    ):
        rep = (
            c.repair.mean
            if c.repair
            else (c.logistics.detect + c.logistics.mobilize + c.logistics.fix if c.logistics else None)
        )
        rows.append(
            {
                "component": name,
                "description": c.description,
                "failure_rate_per_h": c.failure_rate,
                "ccf_beta": c.ccf_beta,
                "repair_mean_h_excluding_access": rep,
                "needs_site_visit": c.logistics is not None,
                "source_id": c.source.source_id,
                "source_rank": c.source.rank,
                "hypothetical": c.source.hypothetical,
                "range_low": c.source.range_low,
                "range_high": c.source.range_high,
                "citation": c.source.citation,
            }
        )
    t = comps.telemetry
    rows.append(
        {
            "component": "telemetry_path",
            "description": t.description,
            "failure_rate_per_h": t.equipment_failure_rate,
            "ccf_beta": t.equipment_ccf_beta,
            "repair_mean_h_excluding_access": t.logistics.detect + t.logistics.mobilize + t.logistics.fix,
            "needs_site_visit": True,
            "source_id": t.source.source_id,
            "source_rank": t.source.rank,
            "hypothetical": t.source.hypothetical,
            "range_low": t.source.range_low,
            "range_high": t.source.range_high,
            "citation": (
                f"{t.source.citation} Carrier outage rate {t.outage_rate:.3g}/h, "
                f"mean {t.outage_mean:g} h (hypothetical)."
            ),
        }
    )
    _write_csv(tdir / "table1_component_parameters.csv", rows)
    arch_rows = [{"architecture": aid, **a.model_dump()} for aid, a in cfg.architectures.items()]
    _write_csv(tdir / "table2_architecture_catalogue.csv", arch_rows)
    e1_path = ctx.out_dir / "experiments" / "e1.json"
    if e1_path.exists():
        e1 = json.loads(e1_path.read_text())
        hl = []
        for r in e1["results"]:
            hl.append(
                {
                    "architecture": r["architecture"],
                    "anomaly": r["anomaly"],
                    **r["exact"]["metrics"],
                }
            )
        _write_csv(tdir / "table3_headline_metrics.csv", hl)
    e6_path = ctx.out_dir / "experiments" / "e6.json"
    if e6_path.exists():
        e6 = json.loads(e6_path.read_text())
        srows = []
        for out_name, o in e6["outputs"].items():
            for name, s1, s1c, st, stc in zip(
                o["group_names"], o["S1"], o["S1_conf"], o["ST"], o["ST_conf"], strict=True
            ):
                srows.append(
                    {
                        "output": out_name,
                        "group": name,
                        "S1": s1,
                        "S1_conf95": s1c,
                        "ST": st,
                        "ST_conf95": stc,
                    }
                )
        _write_csv(tdir / "table4_sensitivity_groups.csv", srows)


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    keys: list[str] = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def run(cfg: RootConfig, root: Path, config_text: str, only: list[str] | None = None) -> None:
    ctx = Context.create(cfg, root, config_text)
    names = only or list(EXPERIMENTS)
    timings: dict[str, float] = {}
    for name in names:
        t0 = time.time()
        print(f"[{cfg.name}] running {name} ...", flush=True)
        payload = EXPERIMENTS[name](ctx)
        ctx.write(name, payload)
        timings[name] = time.time() - t0
        print(f"[{cfg.name}] {name} done in {timings[name]:.0f} s", flush=True)
    write_tables(ctx)
    summary_path = ctx.out_dir / "summary" / "run.json"
    existing: dict[str, Any] = json.loads(summary_path.read_text()) if summary_path.exists() else {}
    existing.update({"config": cfg.name, "seed": cfg.seed, "config_sha256": ctx.config_hash})
    existing.setdefault("timings_s", {}).update(timings)
    summary_path.write_text(json.dumps(existing, indent=2, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="remotemon")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the experiments")
    r.add_argument("--config", required=True)
    r.add_argument("--only", default=None, help="comma-separated experiment names, e.g. e1,e5")
    args = ap.parse_args(argv)
    cfg_path = Path(args.config)
    cfg = load_config(cfg_path)
    only = args.only.split(",") if args.only else None
    run(cfg, find_root(cfg_path), cfg_path.read_text(), only)
    return 0


if __name__ == "__main__":
    sys.exit(main())
