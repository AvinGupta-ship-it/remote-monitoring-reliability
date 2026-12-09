"""Produce every figure from saved results: python figures/make_all.py --config configs/paper.yaml"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = [
    "fig1_chain_schematic.py",
    "fig2_verification.py",
    "fig3_awareness_cdfs.py",
    "fig4_logistics.py",
    "fig5_data_access.py",
    "fig6_sis_pfd.py",
    "fig7_sobol.py",
    "fig8_duration.py",
]


def main() -> None:
    sys.path.insert(0, str(HERE))
    for s in SCRIPTS:
        print(f"figure: {s}", flush=True)
        runpy.run_path(str(HERE / s), run_name="__main__")


if __name__ == "__main__":
    main()
