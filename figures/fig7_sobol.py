"""Figure 7: grouped Sobol indices (E6)."""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np

from common import (
    HYPO,
    OKABE_ITO,
    OUTPUT_SHORT,
    TEXT_WIDTH_IN,
    anomaly_label,
    config_from_argv,
    label_panels,
    load,
    results_hash,
    save,
    setup,
)


def main() -> None:
    cfg = config_from_argv()
    setup()
    e6 = load(cfg, "e6")
    outputs = list(e6["outputs"].keys())
    groups = e6["outputs"][outputs[0]]["group_names"]
    fig, axes = plt.subplots(2, 2, figsize=(TEXT_WIDTH_IN, 4.4), sharey=True)
    x = np.arange(len(groups))
    for ax, name in zip(axes.ravel(), outputs, strict=True):
        o = e6["outputs"][name]
        ax.bar(
            x - 0.2,
            o["S1"],
            0.38,
            yerr=o["S1_conf"],
            color=OKABE_ITO[0],
            capsize=2,
            error_kw={"lw": 0.8},
            label="first order",
        )
        ax.bar(
            x + 0.2,
            o["ST"],
            0.38,
            yerr=o["ST_conf"],
            color=OKABE_ITO[1],
            capsize=2,
            error_kw={"lw": 0.8},
            label="total",
        )
        ax.set_xticks(x)
        ax.set_xticklabels(groups, fontsize=8, rotation=20, ha="right")
        ax.set_title(OUTPUT_SHORT.get(name, name.replace("_", " ")), fontsize=9)
        ax.set_ylim(0, 1.0)
    for ax in axes[:, 0]:
        ax.set_ylabel("Sobol index")
    for ax in axes[1, :]:
        ax.set_xlabel("parameter group")
    label_panels(axes.ravel())
    h, lab = axes[0, 0].get_legend_handles_labels()
    fig.legend(h, lab, loc="lower center", ncol=2, fontsize=8, bbox_to_anchor=(0.5, 0.0))
    fig.get_layout_engine().set(rect=(0, 0.06, 1, 0.94))
    caption = (
        "Figure 7. Grouped Sobol sensitivity indices (E6) of four outputs for architecture "
        f"{e6['base_architecture']} and anomaly type {anomaly_label(e6['anomaly'])}: first-order and total "
        "indices by parameter group (design, operator, regulator, environment, component) with 95 % bootstrap "
        "intervals; panels (a) to (d) are the four outputs; "
        f"Saltelli sampling, N = {e6['n_samples']} ({e6['n_evaluations']} exact Markov evaluations). " + HYPO
    )
    save(fig, cfg, "fig7_sobol", {"e6.json": results_hash(cfg, "e6")}, caption)


if __name__ == "__main__":
    main()
