"""Figure 3: operator awareness by architecture for two anomaly types (E1)."""

from __future__ import annotations

from typing import Any

import matplotlib.pyplot as plt
import numpy as np

from common import (
    HYPO,
    TEXT_WIDTH_IN,
    anomaly_label,
    arch_label,
    arch_style,
    config_from_argv,
    hours_axis,
    label_panels,
    load,
    results_hash,
    save,
    setup,
)

COINCIDE_TOL = 2e-4


def distinct_groups(rows: list[dict[str, Any]]) -> list[list[str]]:
    """Group architectures whose operator-awareness curves differ by less than COINCIDE_TOL."""
    groups: list[list[str]] = []
    curves = {r["architecture"]: np.array(r["exact"]["f_op"], dtype=float) for r in rows}
    for aid in sorted(curves):
        for g in groups:
            if np.abs(curves[g[0]] - curves[aid]).max() < COINCIDE_TOL:
                g.append(aid)
                break
        else:
            groups.append([aid])
    return groups


def main() -> None:
    cfg = config_from_argv()
    setup()
    e1 = load(cfg, "e1")
    anomalies = [a for a in ("annulus_pressure", "monitoring_zone") if any(r["anomaly"] == a for r in e1["results"])]
    if not anomalies:
        anomalies = [e1["results"][0]["anomaly"]]
    fig, axes = plt.subplots(2, len(anomalies), figsize=(TEXT_WIDTH_IN, 5.9), squeeze=False)
    notes: list[str] = []
    handles_by_col: list[dict[str, Any]] = []
    for j, an in enumerate(anomalies):
        handles: dict[str, Any] = {}
        handles_by_col.append(handles)
        rows = [r for r in e1["results"] if r["anomaly"] == an]
        groups = distinct_groups(rows)
        shown: list[str] = []
        for g in groups:
            rep = g[0]
            r = next(x for x in rows if x["architecture"] == rep)
            t = np.array(r["exact"]["t_grid"], dtype=float)
            f = np.array(r["exact"]["f_op"], dtype=float)
            m = t > 0
            col, ls = arch_style(rep)
            lab = arch_label(rep) if len(g) == 1 else f"{arch_label(rep)} (also {', '.join(g[1:])})"
            (h,) = axes[0, j].plot(t[m], 1.0 - f[m], color=col, ls=ls, lw=1.4, label=lab)
            axes[1, j].plot(t[m], 1.0 - f[m], color=col, ls=ls, lw=1.4)
            handles[lab] = h
            shown.append(rep)
            if len(g) > 1:
                notes.append(f"{anomaly_label(an)}: {', '.join(g)} coincide")
        axes[0, j].set_title(f"{anomaly_label(an)} anomaly", fontsize=9)
        hours_axis(axes[0, j], lo=1.0, hi=17520.0)
        axes[0, j].set_yscale("log")
        axes[0, j].set_ylim(1e-4, 1.0)
        hours_axis(axes[1, j], lo=1.0, hi=720.0)
        ymax = max(
            float((1.0 - np.array(r["exact"]["f_op"]))[np.array(r["exact"]["t_grid"]) >= 1.0].max()) for r in rows
        )
        axes[1, j].set_ylim(0, min(1.0, 1.15 * ymax))
        for ax in axes[:, j]:
            ax.axvline(24, color="#999999", lw=0.8, ls=":")
            ax.set_xlabel("time after anomaly onset")
    axes[0, 0].set_ylabel("P(operator not yet aware), log scale")
    axes[1, 0].set_ylabel("P(operator not yet aware)")
    label_panels(axes.ravel())
    panel_names = [("(a), (c)", "(b), (d)")[j] if len(anomalies) == 2 else "" for j in range(len(anomalies))]
    for j, handles in enumerate(handles_by_col):
        xc = (j + 0.5) / len(anomalies)
        fig.legend(
            list(handles.values()),
            list(handles.keys()),
            loc="upper center",
            ncol=1,
            fontsize=8,
            title=panel_names[j] or None,
            title_fontsize=8,
            bbox_to_anchor=(xc, 0.235),
        )
    fig.get_layout_engine().set(rect=(0, 0.245, 1, 0.755))
    scen = e1["access_scenario"].replace("scenario_hypothetical_", "")
    note = "; ".join(notes)
    caption = (
        "Figure 3. Probability that the operator is not yet aware of a persistent anomaly as a function of time "
        f"since onset, exact Markov evaluation, hypothetical {scen} access scenario. (a) Anomaly observable by the "
        "surface transmitters (annulus pressure), 1 hour to 2 years, log scale. (b) Anomaly observable only by the "
        "downhole gauge (monitoring-zone pressure), same axes. (c) and (d): the same curves from 1 hour to 30 days "
        "on a linear scale. Only architectures with distinct curves are drawn; curves that differ by less than "
        f"{COINCIDE_TOL:g} are listed together ({note}). Dotted line: 24 hours. " + HYPO
    )
    save(fig, cfg, "fig3_awareness_cdfs", {"e1.json": results_hash(cfg, "e1")}, caption)


if __name__ == "__main__":
    main()
