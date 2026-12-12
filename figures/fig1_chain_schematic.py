"""Figure 1: schematic of the monitoring-to-oversight chain (no data)."""

from __future__ import annotations

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

from common import OKABE_ITO, TEXT_WIDTH_IN, config_from_argv, save, setup

BOX_H = 0.95
GRAY = "#555555"
ACCESS = "#8c6d31"
RED = OKABE_ITO[3]
GREEN = OKABE_ITO[2]
ORANGE = OKABE_ITO[1]
PURPLE = OKABE_ITO[4]
SKY = OKABE_ITO[5]
BLUE = OKABE_ITO[0]


def main() -> None:
    cfg = config_from_argv()
    setup()
    fig, ax = plt.subplots(figsize=(TEXT_WIDTH_IN, 3.55))
    ax.set_xlim(0, 12.3)
    ax.set_ylim(0, 6.45)
    ax.set_aspect("equal")
    ax.axis("off")
    # key: (x, y, width, text, edge color, site-visit repair)
    boxes = {
        "well": (0.15, 2.6, 1.45, "Injection\nwell", GRAY, False),
        "dpg": (2.0, 3.95, 1.9, "Downhole\ngauge(s)\n(workover)", BLUE, True),
        "spt": (2.0, 2.6, 1.9, "Surface\ntransmitter(s)", BLUE, True),
        "sis": (2.0, 1.2, 1.9, "Logic and\nautomatic\nshut-off", RED, False),
        "logger": (4.35, 2.6, 1.9, "Data logger\n(buffer $B$ hours)", GREEN, True),
        "power": (4.35, 1.2, 1.9, "Power supply\n(grid, or two-train\nhybrid)", GREEN, True),
        "tel": (6.7, 2.6, 1.9, "Telemetry\n(1 or 2 paths)", ORANGE, True),
        "ctrl": (9.05, 2.6, 2.35, "Operator\ncontrol room\n(alarms, daily review)", PURPLE, False),
        "reg": (8.9, 0.3, 2.5, "Regulator\n(AOGCC)", PURPLE, False),
    }
    for x, y, w, text, color, visit in boxes.values():
        if visit:
            ax.add_patch(
                FancyBboxPatch(
                    (x - 0.09, y - 0.09),
                    w + 0.18,
                    BOX_H + 0.18,
                    boxstyle="round,pad=0.02,rounding_size=0.12",
                    fc="none",
                    ec=ACCESS,
                    lw=1.0,
                    ls=(0, (3, 2)),
                )
            )
        ax.add_patch(
            FancyBboxPatch((x, y), w, BOX_H, boxstyle="round,pad=0.02,rounding_size=0.08", fc="white", ec=color, lw=1.4)
        )
        ax.text(x + w / 2, y + BOX_H / 2, text, ha="center", va="center", fontsize=8, linespacing=1.15)
    # legend box for the access state
    ax.add_patch(
        FancyBboxPatch(
            (3.55, 5.3),
            5.4,
            0.9,
            boxstyle="round,pad=0.02,rounding_size=0.08",
            fc="white",
            ec=ACCESS,
            lw=1.0,
            ls=(0, (3, 2)),
        )
    )
    ax.text(
        6.25,
        5.75,
        "Dashed outline: repair needs a site visit, with duration\n"
        "detect + mobilize + access($s$) + fix, paused while the\n"
        "access state $s(t)$ (season, weather window) is closed",
        ha="center",
        va="center",
        fontsize=8,
        color=ACCESS,
        linespacing=1.15,
    )

    def arrow(a: tuple[float, float], b: tuple[float, float], color: str = GRAY, style: str = "-") -> None:
        ax.add_patch(
            FancyArrowPatch(
                a, b, arrowstyle="-|>", mutation_scale=9, lw=1.0, color=color, linestyle=style, shrinkA=0, shrinkB=0
            )
        )

    mid = 2.6 + BOX_H / 2
    # signal from the well to the sensors
    arrow((1.6, 3.3), (2.0, 4.3))
    arrow((1.6, mid), (2.0, mid))
    # sensors -> logger -> telemetry -> control room
    arrow((3.9, 4.15), (4.35, 3.45))
    arrow((3.9, mid), (4.35, mid))
    arrow((6.25, mid), (6.7, mid))
    arrow((8.6, mid), (9.05, mid))
    # shut-off logic tripped by the transmitters, acting on the well
    arrow((2.95, 2.6), (2.95, 2.15), color=RED)
    arrow((2.0, 2.0), (1.3, 2.6), color=RED, style="--")
    ax.text(1.35, 1.55, "shut-in\non trip", ha="center", va="center", fontsize=8, color=RED)
    # power supply feeds the recording path (logger and sensors)
    arrow((5.3, 2.15), (5.3, 2.6), color=GREEN)
    arrow((4.35, 1.95), (3.6, 2.6), color=GREEN, style=":")
    ax.plot([6.25, 6.47, 6.47], [1.75, 1.75, 4.45], color=GREEN, lw=1.0, ls=":")
    arrow((6.47, 4.45), (3.9, 4.45), color=GREEN, style=":")
    # 24-hour or semi-annual report: control room -> regulator
    arrow((11.1, 2.6), (11.1, 1.25), color=PURPLE)
    ax.text(
        10.95, 1.93, "24-hour report\n(compliance $p_c$),\nor semi-annual\nreport", ha="right", va="center", fontsize=8
    )
    # direct data access: recorded data -> regulator (portal or periodic submission)
    ax.plot([7.65, 7.65, 9.2], [2.6, 2.3, 2.3], color=ORANGE, lw=1.0)
    arrow((9.2, 2.3), (9.2, 1.25), color=ORANGE)
    ax.text(
        7.7,
        1.78,
        "data access:\nportal reviewed\nevery $R$ days, or\nsubmission every $P$ days",
        ha="center",
        va="center",
        fontsize=8,
        color=ORANGE,
    )
    # inspection visits: regulator -> field site
    ax.plot([8.9, 0.6], [0.72, 0.72], color=SKY, lw=1.0)
    arrow((0.6, 0.72), (0.6, 2.6), color=SKY)
    ax.text(
        4.75,
        0.8,
        "inspection visits every $I$ days (persistent anomaly, or archived record)",
        ha="center",
        va="bottom",
        fontsize=8,
        color=SKY,
    )
    ax.text(0.15, 6.2, "Field site", fontsize=9, weight="bold")
    ax.text(9.05, 6.2, "Oversight", fontsize=9, weight="bold")
    caption = (
        "Figure 1. Monitoring-to-oversight chain modeled in this study (schematic, no data). Gray arrows carry the "
        "signal and the recorded data; red: the shut-off logic tripped by the surface transmitters and acting on "
        "the well; green: the power supply as a condition of recording (logger and sensors); dashed brown outline: "
        "components whose repair needs a site visit and therefore depends on the access state (the grid supply "
        "restores itself, the hybrid supply needs a visit). The regulator learns of an anomaly through the "
        "operator's report (purple), through direct access to the recorded data (orange) or through an inspection "
        "(blue). Hypothetical structure; parameters in Table 1."
    )
    save(fig, cfg, "fig1_chain_schematic", {}, caption)


if __name__ == "__main__":
    main()
