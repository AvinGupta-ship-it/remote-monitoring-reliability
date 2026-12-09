"""Figure 3: awareness distributions by architecture (E1)."""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np

from common import HYPO, config_from_argv, hours_axis, load, results_hash, save, setup, style_for


def main() -> None:
    cfg = config_from_argv()
    setup()
    e1 = load(cfg, "e1")
    anomaly = (
        "annulus_pressure"
        if any(r["anomaly"] == "annulus_pressure" for r in e1["results"])
        else e1["results"][0]["anomaly"]
    )
    rows = [r for r in e1["results"] if r["anomaly"] == anomaly]
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.1))
    for k, r in enumerate(rows):
        col, ls = style_for(k)
        t = np.array(r["exact"]["t_grid"], dtype=float)
        m = t > 0
        for ax, key in ((axes[0], "f_op"), (axes[1], "f_reg")):
            f = np.array(r["exact"][key], dtype=float)
            ax.plot(t[m], 1.0 - f[m], color=col, ls=ls, label=r["architecture"])
    for ax, ttl in zip(axes, ("Operator not yet aware", "Regulator not yet aware"), strict=True):
        hours_axis(ax)
        ax.set_yscale("log")
        ax.set_ylim(1e-4, 1.0)
        ax.set_xlabel("time after anomaly onset")
        ax.set_title(ttl)
        ax.axvline(24, color="#999999", lw=0.8, ls=":")
    axes[0].set_ylabel("probability (survival function)")
    axes[1].legend(ncol=2, fontsize=7)
    caption = (
        f"Figure 3. Probability that the operator (left) and the regulator (right) are not yet aware of a "
        f"persistent anomaly ({anomaly.replace('_', ' ')}) as a function of time since onset, for architectures "
        f"A1 to A8 (Table 2), exact Markov evaluation, {e1['access_scenario']} access scenario. "
        "Dotted line: 24 hours. " + HYPO
    )
    save(fig, cfg, "fig3_awareness_cdfs", {"e1.json": results_hash(cfg, "e1")}, caption)


if __name__ == "__main__":
    main()
