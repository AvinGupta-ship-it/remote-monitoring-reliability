"""Figure 4: latency versus repair-access conditions (E2)."""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np

from common import (
    HYPO,
    TEXT_WIDTH_IN,
    anomaly_label,
    arch_label,
    arch_style,
    config_from_argv,
    label_panels,
    load,
    results_hash,
    save,
    setup,
    style_for,
)


def main() -> None:
    cfg = config_from_argv()
    setup()
    e2 = load(cfg, "e2")
    surf = e2["surface"]
    archs = sorted({s["architecture"] for s in surf})
    fracs = sorted({s["closure_fraction"] for s in surf})
    durs = sorted({s["closure_duration_days"] for s in surf})
    fig, axes = plt.subplots(1, 2, figsize=(TEXT_WIDTH_IN, 3.9), width_ratios=[1.25, 1])
    for ai, aid in enumerate(archs):
        for di, d in enumerate(durs):
            ys = []
            for f in fracs:
                row = next(
                    s
                    for s in surf
                    if s["architecture"] == aid and s["closure_fraction"] == f and s["closure_duration_days"] == d
                )
                ys.append(row["exact"]["metrics"]["p_op_24h"])
            col, _ = style_for(di)
            ls = "-" if ai == 0 else "--"
            axes[0].plot(fracs, ys, color=col, ls=ls, marker="o", ms=3, label=f"{aid}, mean closure {d:g} d")
    axes[0].set_xlabel("fraction of time the site is inaccessible")
    axes[0].set_ylabel("P(operator aware within 24 h)")
    sc = e2["scenarios"]
    labels = [s["scenario"].replace("scenario_hypothetical_", "") for s in sc if s["architecture"] == archs[0]]
    x = np.arange(len(labels))
    width = 0.8 / max(len(archs), 1)
    for ai, aid in enumerate(archs):
        vals = [s["exact"]["metrics"]["q95_op_h"] for s in sc if s["architecture"] == aid]
        axes[1].bar(x + ai * width, vals, width * 0.92, color=arch_style(aid)[0], label=arch_label(aid))
    axes[1].set_xticks(x + width * (len(archs) - 1) / 2)
    axes[1].set_xticklabels(labels, fontsize=8)
    axes[1].set_xlabel("access scenario (hypothetical)")
    axes[1].set_ylabel("95th-percentile operator latency (hours)")
    top = max(s["exact"]["metrics"]["q95_op_h"] for s in sc)
    step = 2.0 if top <= 12 else 6.0
    axes[1].set_ylim(0, step * np.ceil(1.1 * top / step))
    axes[1].set_yticks(np.arange(0, axes[1].get_ylim()[1] + 0.1, step))
    label_panels(axes)
    h0, l0 = axes[0].get_legend_handles_labels()
    h1, l1 = axes[1].get_legend_handles_labels()
    fig.legend(h0 + h1, l0 + l1, loc="lower center", ncol=3, fontsize=8, bbox_to_anchor=(0.5, 0.0))
    fig.get_layout_engine().set(rect=(0, 0.24, 1, 0.76))
    caption = (
        f"Figure 4. Effect of repair access on operator awareness for anomaly type {anomaly_label(e2['anomaly'])} "
        "(E2). (a) Probability of operator awareness within 24 hours against the fraction of time the site is "
        "inaccessible, for several mean closure durations (two-state Markov-modulated access process). "
        "(b) 95th-percentile operator latency for the named access scenarios. Exact Markov evaluation. " + HYPO
    )
    save(fig, cfg, "fig4_logistics", {"e2.json": results_hash(cfg, "e2")}, caption)


if __name__ == "__main__":
    main()
