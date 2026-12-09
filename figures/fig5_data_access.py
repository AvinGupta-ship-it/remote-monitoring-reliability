"""Figure 5: regulator-awareness latency versus data-access protocol (E3)."""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np

from common import HYPO, OKABE_ITO, config_from_argv, load, results_hash, save, setup


def main() -> None:
    cfg = config_from_argv()
    setup()
    e3 = load(cfg, "e3")
    grid = e3["grid"]
    modes = list(dict.fromkeys(g["access_mode"] for g in grid))
    periods = sorted({g["review_period_days"] for g in grid})
    pcs = sorted({g["report_compliance"] for g in grid})
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.0))
    pc_ref = pcs[len(pcs) // 2]
    x = np.arange(len(modes))
    width = 0.8 / len(periods)
    for pi, p in enumerate(periods):
        ex = []
        de = []
        for m in modes:
            g = next(
                r
                for r in grid
                if r["access_mode"] == m and r["review_period_days"] == p and r["report_compliance"] == pc_ref
            )
            ex.append(g["exact"]["metrics"]["q95_reg_h"])
            de.append(g["des"]["metrics"]["q95_reg_h"])
        axes[0].bar(
            x + pi * width,
            ex,
            width * 0.9,
            color=OKABE_ITO[pi],
            label=f"review / submission every {p:g} d (exact)",
        )
        axes[0].plot(
            x + pi * width,
            de,
            "k_",
            ms=8,
            mew=1.2,
            label="simulation, deterministic schedules" if pi == 0 else None,
        )
    axes[0].set_xticks(x + width * (len(periods) - 1) / 2)
    axes[0].set_xticklabels(
        [
            {
                "realtime": "real-time\nportal",
                "periodic": "periodic\nsubmission",
                "none": "report\nonly",
            }[m]
            for m in modes
        ]
    )
    axes[0].set_yscale("log")
    lo, hi = axes[0].get_ylim()
    axes[0].set_ylim(lo, hi * 30)
    axes[0].set_ylabel("95th percentile regulator latency (h)")
    axes[0].set_title(f"report compliance {pc_ref:g}")
    axes[0].legend(fontsize=6, loc="upper left")
    for mi, m in enumerate(modes):
        ys = []
        for pc in pcs:
            g = next(
                r
                for r in grid
                if r["access_mode"] == m and r["review_period_days"] == periods[0] and r["report_compliance"] == pc
            )
            ys.append(g["exact"]["metrics"]["p_reg_30d"])
        axes[1].plot(pcs, ys, marker="o", ms=4, color=OKABE_ITO[mi], label=m)
    axes[1].set_xlabel("probability that a 24-hour report is made")
    axes[1].set_ylabel("P(regulator aware within 30 d)")
    axes[1].set_title(f"review / submission every {periods[0]:g} d")
    axes[1].legend(fontsize=7)
    caption = (
        f"Figure 5. Regulator awareness of a persistent anomaly ({e3['anomaly'].replace('_', ' ')}, architecture "
        f"{e3['architecture']}) by data-access protocol (E3). Left: 95th-percentile latency for real-time portal "
        "access, periodic submission and report-only arrangements at several review or submission periods "
        "(bars: exact Markov evaluation with exponential review timers; ticks: simulation with deterministic "
        "schedules). Right: probability of regulator awareness within 30 days against 24-hour reporting "
        "compliance. " + HYPO
    )
    save(fig, cfg, "fig5_data_access", {"e3.json": results_hash(cfg, "e3")}, caption)


if __name__ == "__main__":
    main()
