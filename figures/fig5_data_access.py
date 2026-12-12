"""Figure 5: regulator awareness versus data-access protocol (E3)."""

from __future__ import annotations

from typing import Any

import matplotlib.pyplot as plt

from common import (
    ACCESS_SHORT,
    HYPO,
    SEQUENTIAL_BLUES,
    TEXT_WIDTH_IN,
    anomaly_label,
    config_from_argv,
    hours_axis,
    label_panels,
    load,
    results_hash,
    save,
    setup,
)

MODE_COLORS = {"realtime": "#0072B2", "periodic": "#E69F00", "none": "#000000"}


def main() -> None:
    cfg = config_from_argv()
    setup()
    e3 = load(cfg, "e3")
    grid = e3["grid"]
    modes = [m for m in ("realtime", "periodic", "none") if any(g["access_mode"] == m for g in grid)]
    periods = sorted({g["review_period_days"] for g in grid})
    pcs = sorted({g["report_compliance"] for g in grid})
    pc_ref = pcs[len(pcs) // 2]

    def pick(mode: str, period: float, pc: float) -> dict[str, Any]:
        return next(
            r
            for r in grid
            if r["access_mode"] == mode and r["review_period_days"] == period and r["report_compliance"] == pc
        )

    fig, axes = plt.subplots(1, 3, figsize=(TEXT_WIDTH_IN, 3.6))
    # bar positions: the report-only arrangement has no period, so it gets one bar
    width = 0.8 / len(periods)
    xpos: dict[tuple[str, float], float] = {}
    centers: list[float] = []
    labels: list[str] = []
    x = 0.0
    for m in modes:
        if m == "none":
            xpos[(m, periods[0])] = x
            centers.append(x)
            x += 1.0
        else:
            for pi, p in enumerate(periods):
                xpos[(m, p)] = x + pi * width
            centers.append(x + width * (len(periods) - 1) / 2)
            x += 1.0
        labels.append(ACCESS_SHORT.get(m, m).replace(" ", "\n", 1))
    for pi, p in enumerate(periods):
        col = SEQUENTIAL_BLUES[pi + (len(SEQUENTIAL_BLUES) - len(periods))]
        for m in modes:
            if m == "none" and pi > 0:
                continue
            g = pick(m, p, pc_ref)
            bw = width * 0.9
            fc = col if m != "none" else "#777777"
            lab = f"every {p:g} d" if (m == modes[0] and m != "none") else None
            sim_lab = "simulation, deterministic schedules" if (pi == 0 and m == modes[0]) else None
            axes[0].bar(xpos[(m, p)], g["exact"]["metrics"]["p_reg_7d"], bw, color=fc, label=lab)
            axes[0].plot(xpos[(m, p)], g["des"]["metrics"]["p_reg_7d"], "k_", ms=7, mew=1.2, label=sim_lab)
            axes[1].bar(xpos[(m, p)], g["exact_no_report"]["metrics"]["q90_reg_h"], bw, color=fc)
    for ax in axes[:2]:
        ax.set_xticks(centers)
        ax.set_xticklabels(labels, fontsize=8)
    axes[0].set_ylabel("P(regulator aware within 7 d)")
    axes[0].set_ylim(0.5, 1.0)
    hours_axis(axes[1], which="y", lo=6.0, hi=8760.0)
    axes[1].set_ylabel("90th-percentile latency given no 24-hour report")
    for m in modes:
        ys = [pick(m, periods[0], pc)["exact"]["metrics"]["p_reg_30d"] for pc in pcs]
        axes[2].plot(pcs, ys, marker="o", ms=4, color=MODE_COLORS.get(m, "#777777"), label=ACCESS_SHORT.get(m, m))
    axes[2].set_xticks(pcs)
    axes[2].set_xlabel("probability that the\n24-hour report is made")
    axes[2].set_ylabel("P(regulator aware within 30 d)")
    label_panels(axes)
    h0, l0 = axes[0].get_legend_handles_labels()
    h2, l2 = axes[2].get_legend_handles_labels()
    order = sorted(range(len(l0)), key=lambda i: (l0[i].startswith("simulation"), i))
    handles = [h0[i] for i in order] + h2
    labels = [l0[i] for i in order] + l2
    fig.legend(handles, labels, loc="lower center", ncol=4, fontsize=8, bbox_to_anchor=(0.5, 0.0))
    fig.get_layout_engine().set(rect=(0, 0.16, 1, 0.84))
    caption = (
        f"Figure 5. Regulator awareness of a persistent anomaly ({anomaly_label(e3['anomaly'])}, architecture "
        f"{e3['architecture']}) by data-access arrangement (E3). (a) Probability that the regulator is aware "
        f"within 7 days at a 24-hour report compliance of {pc_ref:g}, for a real-time portal reviewed every "
        f"{', '.join(f'{p:g}' for p in periods)} days, periodic submission at the same intervals (bars, exact "
        "Markov evaluation with phase-type schedule clocks) and reports only (gray bar); black ticks: simulation "
        "with deterministic schedules and lognormal repairs. (b) 90th percentile of the regulator latency given "
        "that no 24-hour report is made, same arrangements. (c) Probability of regulator awareness within 30 days "
        f"against report compliance, review or submission every {periods[0]:g} day(s). " + HYPO
    )
    save(fig, cfg, "fig5_data_access", {"e3.json": results_hash(cfg, "e3")}, caption)


if __name__ == "__main__":
    main()
