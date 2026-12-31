#!/usr/bin/env python3
"""Generate publication-grade 4-panel IEEE analytics figure strictly from verified artifacts.

Inputs (no hardcoded curves or synthetic data):
  - manuscript/data/hazbot_docking_reach.csv
  - manuscript/data/hazbot_pinhole_error.csv
  - manuscript/data/hazbot_lidar_cone.csv
  - manuscript/data/hazbot_datasheet_envelopes.json
  - src/soccer_slam/maps/test_first_map.pgm (+ .yaml)

Outputs:
  - manuscript/figures/hazbot_subsystem_analytics.pdf (vector + crisp raster map)
  - manuscript/figures/hazbot_subsystem_analytics.png (preview)
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
import numpy as np
from PIL import Image

BASE = Path(__file__).resolve().parents[1]
REPO = BASE.parent

DOCK_CSV = BASE / "data/hazbot_docking_reach.csv"
PINHOLE_CSV = BASE / "data/hazbot_pinhole_error.csv"
LIDAR_CSV = BASE / "data/hazbot_lidar_cone.csv"
ENV_JSON = BASE / "data/hazbot_datasheet_envelopes.json"
MAP_PGM = REPO / "src/soccer_slam/maps/test_first_map.pgm"

OUT_PDF = BASE / "figures/hazbot_subsystem_analytics.pdf"
OUT_PNG = BASE / "figures/hazbot_subsystem_analytics.png"

INK = "#253748"
MUTED = "#5a6d7c"
BLUE = "#2c6e91"
TEAL = "#16858d"
GOLD = "#b07d2b"
RED = "#b0483e"
SLATE = "#cbd6de"
LIGHT = "#f2f6f8"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Noto Sans", "DejaVu Sans", "Liberation Sans"],
    "font.size": 6.4,
    "axes.titlesize": 7.0,
    "axes.titleweight": "bold",
    "axes.labelsize": 6.3,
    "xtick.labelsize": 5.8,
    "ytick.labelsize": 5.8,
    "axes.edgecolor": "#c7d3dc",
    "axes.linewidth": 0.65,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "savefig.pad_inches": 0.03,
})


def load_csv(path: Path) -> list[dict[str, float]]:
    rows = []
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            rows.append({k: (float(v) if k != "height_label" else v) for k, v in row.items()})
    return rows


def main() -> None:
    dock = load_csv(DOCK_CSV)
    pin = load_csv(PINHOLE_CSV)
    lid = load_csv(LIDAR_CSV)
    env = json.loads(ENV_JSON.read_text(encoding="utf-8"))

    # Exact URDF shoulder=(0.100, 0, 0.155) m, L1+L2=0.200 m
    z_grid = np.linspace(0.0, 0.155, 200)
    x_wrist = 0.100 + np.sqrt(np.maximum(0.0, 0.200**2 - (0.155 - z_grid)**2))

    # Full-width two-column IEEE figure: 7.05 x 1.62 in with custom per-panel gaps
    fig = plt.figure(figsize=(7.05, 1.62))
    gs = fig.add_gridspec(1, 5, width_ratios=[1.14, 1.18, 0.28, 1.18, 0.90], wspace=0.36)
    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 1])
    # gs[0, 2] is an intentional spacer separating ax_b's right y-axis from ax_c's labels
    ax_c = fig.add_subplot(gs[0, 3])
    ax_d = fig.add_subplot(gs[0, 4])

    # --- (a) Wrist Reach vs Target Height ---
    ax_a.axvspan(0.255, 0.285, color=TEAL, alpha=0.16, label="Corridor")
    ax_a.plot(x_wrist, z_grid * 100.0, color=BLUE, lw=1.5, label="URDF wrist")
    zd = [r["z_m"] * 100.0 for r in dock]
    xd = [r["max_on_axis_wrist_x_m"] for r in dock]
    ax_a.scatter(xd, zd, s=16, color=INK, zorder=5, edgecolors="white", linewidths=0.4)
    # Stagger threshold labels cleanly (zero overlap)
    for tx, ty, lbl, col, ha in [
        (0.268, 15.1, "0.270", TEAL, "right"),
        (0.3068, 12.2, "0.305", GOLD, "left"),
        (0.348, 15.1, "0.350", RED, "right"),
    ]:
        ax_a.axvline(tx + (0.002 if ha == "right" else -0.002), color=col, ls="--", lw=0.75, alpha=0.9)
        ax_a.text(tx, ty, lbl, fontsize=4.8, color=col, ha=ha, va="top", fontweight="bold")
    # Key reach callout
    ax_a.annotate("9.1% reach\n(z=3.4 cm)", xy=(0.2589, 3.35), xytext=(0.296, 1.8),
                  fontsize=4.9, color=INK, va="center",
                  arrowprops=dict(arrowstyle="->", color=INK, lw=0.55, shrinkA=0.5, shrinkB=1.6))
    ax_a.set_xlim(0.220, 0.365)
    ax_a.set_ylim(-0.5, 16.5)
    ax_a.set_xlabel("On-axis $x$ (m)", color=INK)
    ax_a.set_ylabel("Target height $z$ (cm)", color=INK)
    ax_a.set_title("(a) Docking Reachability", color=INK, loc="left", pad=5)
    ax_a.grid(True, ls=":", lw=0.45, color=SLATE, zorder=0)
    ax_a.spines["top"].set_visible(False)
    ax_a.spines["right"].set_visible(False)

    # --- (b) Optical Pinhole Error & LiDAR Background Clutter ---
    r_vals = [row["range_m"] for row in pin]
    e1 = [row["range_err_1px_cm"] for row in pin]
    e2 = [row["range_err_2px_cm"] for row in pin]
    bg = [row["host_bg_rays_pct"] for row in lid]

    l1, = ax_b.plot(r_vals, e1, color=BLUE, lw=1.35, marker="o", ms=2.3, label="±1 px")
    l2, = ax_b.plot(r_vals, e2, color=RED, lw=1.2, ls="-", marker="s", ms=2.0, label="±2 px")
    ax_b.axhline(1.5, color=GOLD, ls="--", lw=0.75)
    ax_b.text(1.66, 2.3, "1.5 cm limit", fontsize=4.8, color=GOLD, ha="center", va="bottom", fontweight="bold")
    ax_b.set_xlim(0.2, 2.1)
    ax_b.set_ylim(0, 28)
    ax_b.set_xlabel("Target range $r$ (m)", color=INK)
    ax_b.set_ylabel("Range error (cm)", color=BLUE, labelpad=1.5)
    ax_b.tick_params(axis="y", colors=BLUE, pad=1.5)
    ax_b.grid(True, ls=":", lw=0.45, color=SLATE, zorder=0)
    ax_b.spines["top"].set_visible(False)

    ax_b2 = ax_b.twinx()
    l3, = ax_b2.plot(r_vals, bg, color=TEAL, lw=1.25, ls="--", label="Bg.%")
    ax_b2.axhline(50, color=TEAL, ls=":", lw=0.6, alpha=0.65)
    ax_b2.set_ylim(0, 100)
    ax_b2.set_ylabel("Bg. rays (%)", color=TEAL, labelpad=1.5)
    ax_b2.tick_params(axis="y", colors=TEAL, pad=1.5)
    ax_b2.spines["top"].set_visible(False)
    ax_b2.spines["right"].set_color("#c7d3dc")
    ax_b2.spines["right"].set_linewidth(0.65)
    ax_b.set_title("(b) Sensor Error vs. Range", color=INK, loc="left", pad=5)
    ax_b.legend([l1, l2, l3], ["±1 px", "±2 px", "Bg.%"], loc="upper left",
                frameon=True, facecolor="white", edgecolor="#dce5eb", fontsize=4.8,
                handlelength=1.1, borderpad=0.25, labelspacing=0.18)

    # --- (c) 3-Rail Power Endurance (80%-90% Datasheet Margin) ---
    pb = env["power_budgets"]
    pi_lo, pi_hi = pb["rail2_pi_3b_2000mah"][1]["hours_cell_3v7_rated_80_90"]  # 5.0 W typ
    wh_lo = pb["rail1_wheels_12v"][1]["runtime_hours_80_90"]["l293d_limit_1p20A"][0]  # 2 Ah @ 1.2 A
    wh_hi = pb["rail1_wheels_12v"][3]["runtime_hours_80_90"]["cruise_0p80A"][1]       # 2.6 Ah @ 0.8 A
    arm_lo, arm_hi = pb["rail3_arm_10000mah"][1]["hours_cell_3v7_rated_80_90"]        # 4.0 W int.

    labels_c = ["Pi 3B/X4\n2 Ah, 5 W", "Wheels\n2–2.6 Ah", "Arm\n10 Ah, 4 W"]
    y_c = np.array([2.0, 1.0, 0.0])
    lows = [pi_lo, wh_lo, arm_lo]
    highs = [pi_hi, wh_hi, arm_hi]
    cols_c = [RED, GOLD, TEAL]

    for y, lo, hi, col in zip(y_c, lows, highs, cols_c):
        ax_c.barh(y, lo, height=0.46, color=col, alpha=0.88, edgecolor="white", lw=0.4)
        ax_c.barh(y, hi - lo, left=lo, height=0.46, color=col, alpha=0.38, edgecolor=col, lw=0.6)
        txt = f"{lo:.2f}–{hi:.2f} h" + ("\n(limit)" if col == RED else "")
        ax_c.text(hi + 0.28, y, txt, va="center", ha="left", fontsize=5.0,
                  color=INK, fontweight=("bold" if col == RED else "normal"))

    ax_c.set_yticks(y_c)
    ax_c.set_yticklabels(labels_c, color=INK, fontsize=5.3)
    ax_c.set_xlim(0, 12.6)
    ax_c.set_ylim(-0.55, 2.55)
    ax_c.set_xticks([0, 2, 4, 6, 8, 10])
    ax_c.set_xlabel("Runtime (h, 80–90% margin)", color=INK)
    ax_c.set_title("(c) 3-Rail Endurance*", color=INK, loc="left", pad=5)
    ax_c.grid(axis="x", ls=":", lw=0.45, color=SLATE, zorder=0)
    ax_c.set_axisbelow(True)
    ax_c.spines["top"].set_visible(False)
    ax_c.spines["right"].set_visible(False)

    # --- (d) Real Saved SLAM Map (test_first_map.pgm) ---
    raw = np.array(Image.open(MAP_PGM))
    grid = np.ones_like(raw, dtype=int)
    grid[raw < 50] = 0
    grid[raw > 210] = 2
    cmap = ListedColormap([INK, "#cad5de", "#f7fafc"])
    ax_d.imshow(grid, cmap=cmap, vmin=0, vmax=2, origin="upper",
                extent=[0, raw.shape[1] * 0.05, 0, raw.shape[0] * 0.05], interpolation="nearest")
    ax_d.plot([0.28, 1.28], [0.34, 0.34], color=INK, lw=1.7, zorder=4)
    ax_d.text(0.78, 0.50, "1 m", ha="center", va="bottom", fontsize=5.0, color=INK, fontweight="bold",
              bbox=dict(fc="white", ec="none", alpha=0.85, pad=0.6))
    ax_d.set_xlabel("x (m)", color=INK, labelpad=1.5)
    ax_d.set_ylabel("y (m)", color=INK, labelpad=1.0)
    ax_d.set_xticks([0, 2, 4])
    ax_d.set_yticks([0, 2, 4])
    ax_d.set_title("(d) Saved Map", color=INK, loc="left", pad=5)
    occ_p = 100.0 * (raw < 50).sum() / raw.size
    free_p = 100.0 * (raw > 210).sum() / raw.size
    unk_p = 100.0 * ((raw >= 50) & (raw <= 210)).sum() / raw.size
    ax_d.legend(
        handles=[
            Patch(fc=INK, ec="none", label=f"Occ {occ_p:.1f}%"),
            Patch(fc="#f7fafc", ec="#9aaab6", lw=0.5, label=f"Free {free_p:.1f}%"),
            Patch(fc="#cad5de", ec="none", label=f"Unk {unk_p:.1f}%"),
        ],
        loc="upper center", bbox_to_anchor=(0.48, -0.39), ncol=2,
        frameon=False, fontsize=4.6, handlelength=0.8, columnspacing=0.6, labelspacing=0.16,
    )

    fig.subplots_adjust(left=0.055, right=0.978, top=0.85, bottom=0.35)
    OUT_PDF.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PDF, format="pdf")
    fig.savefig(OUT_PNG, format="png", dpi=240)
    plt.close(fig)
    print(f"Saved {OUT_PDF.relative_to(BASE)} ({OUT_PDF.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
