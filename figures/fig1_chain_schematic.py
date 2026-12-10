"""Figure 1: schematic of the monitoring-to-oversight chain (no data)."""

from __future__ import annotations

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

from common import HYPO, OKABE_ITO, TEXT_WIDTH_IN, config_from_argv, save, setup

BOX_H = 1.0


def main() -> None:
    cfg = config_from_argv()
    setup()
    fig, ax = plt.subplots(figsize=(TEXT_WIDTH_IN, 3.2))
    ax.set_xlim(0, 11.2)
    ax.set_ylim(-0.1, 4.6)
    ax.axis("off")
    # key: (x, y, width, text)
    boxes = {
        "dpg": (0.2, 3.0, 1.9, "Downhole\ngauge(s)\n(workover repair)"),
        "spt": (0.2, 1.6, 1.9, "Surface\ntransmitters\n(site-visit repair)"),
        "sis": (0.2, 0.2, 1.9, "Logic and\nautomatic shut-off"),
        "logger": (2.5, 1.6, 1.9, "Data logger\n(buffer $B$ hours)"),
        "power": (2.5, 0.2, 1.9, "Power supply\n(grid or hybrid)"),
        "tel": (4.8, 1.6, 1.9, "Telemetry\n(1 or 2 paths)"),
        "access": (4.8, 3.3, 1.9, "Access state $s(t)$\n(repair logistics)"),
        "ctrl": (7.1, 1.6, 2.2, "Operator\ncontrol room\n(alarms, review)"),
        "insp": (7.1, 0.2, 1.9, "Inspection visits\n(period $I$)"),
        "reg": (9.7, 1.6, 1.4, "Regulator\n(AOGCC)"),
    }
    colors = {
        "dpg": OKABE_ITO[0],
        "spt": OKABE_ITO[0],
        "sis": OKABE_ITO[3],
        "logger": OKABE_ITO[2],
        "power": OKABE_ITO[2],
        "tel": OKABE_ITO[1],
        "access": "#777777",
        "ctrl": OKABE_ITO[4],
        "insp": OKABE_ITO[5],
        "reg": OKABE_ITO[4],
    }
    for key, (x, y, w, text) in boxes.items():
        ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                BOX_H,
                boxstyle="round,pad=0.02,rounding_size=0.08",
                fc="white",
                ec=colors[key],
                lw=1.4,
            )
        )
        ax.text(x + w / 2, y + BOX_H / 2, text, ha="center", va="center", fontsize=8, linespacing=1.15)

    def arrow(a: tuple[float, float], b: tuple[float, float], style: str = "-", color: str = "#444444") -> None:
        ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=9, lw=1.0, color=color, linestyle=style))

    mid = 1.6 + BOX_H / 2
    arrow((2.1, 3.5), (2.5, 2.45))  # downhole gauges -> logger
    arrow((2.1, mid), (2.5, mid))  # transmitters -> logger
    arrow((2.1, 0.7), (1.15, 1.6), style="--", color=OKABE_ITO[3])  # shut-off acts on the well side
    arrow((3.45, 1.2), (3.45, 1.6), color=OKABE_ITO[2])  # power -> logger
    arrow((4.4, mid), (4.8, mid))  # logger -> telemetry
    arrow((6.7, mid), (7.1, mid))  # telemetry -> control room
    arrow((9.3, mid), (9.7, mid))  # control room -> regulator
    arrow((5.75, 3.3), (5.75, 2.6), style=":", color="#777777")  # access state modulates repairs
    # inspection visits reach the regulator along a routed path that avoids the labels
    ax.plot([9.0, 10.9], [0.7, 0.7], color=OKABE_ITO[5], lw=1.0)
    arrow((10.9, 0.7), (10.9, 1.6), color=OKABE_ITO[5])
    ax.text(9.5, 2.95, "24-hour report\n(compliance $p_c$)", ha="center", va="center", fontsize=8)
    ax.text(9.72, 1.3, "data access: portal,\nperiodic submission", ha="center", va="center", fontsize=8)
    ax.text(0.2, 4.35, "Field site", fontsize=9, weight="bold")
    ax.text(7.1, 4.35, "Oversight", fontsize=9, weight="bold")
    caption = (
        "Figure 1. Monitoring-to-oversight chain modeled in this study. Components alternate between "
        "up and down states; repairs needing a site visit depend on the access state. Anomaly awareness "
        "propagates through recording, forwarding (live or buffered), alarm handling, reporting, "
        "regulator data access and inspection. Schematic only; " + HYPO
    )
    save(fig, cfg, "fig1_chain_schematic", {}, caption)


if __name__ == "__main__":
    main()
