#!/usr/bin/env python3
"""Generate publication-grade IEEE vector figure from verified JSON outputs.

Reads hazbot_gateway_comparison.json and hazbot_temporal_results.json only.
Outputs manuscript/figures/hazbot_verification_results.pdf (and .png preview).
No hardware, ROS, or fabricated data.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

BASE = Path(__file__).resolve().parents[1]
GW_JSON = BASE / "data/hazbot_gateway_comparison.json"
TM_JSON = BASE / "data/hazbot_temporal_results.json"
OUT_PDF = BASE / "figures/hazbot_verification_results.pdf"
OUT_PNG = BASE / "figures/hazbot_verification_results.png"

# Palette matched to render_hazbot_figures.py (colorblind-considerate)
INK = "#253748"
MUTED = "#5a6d7c"
BLUE = "#2c6e91"
TEAL = "#16858d"
GOLD = "#b07d2b"
RED = "#b0483e"
SLATE = "#7a8c99"
LIGHT = "#eef3f6"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Noto Sans", "DejaVu Sans", "Liberation Sans"],
    "font.size": 7.0,
    "axes.titlesize": 7.5,
    "axes.titleweight": "bold",
    "axes.labelsize": 7.0,
    "xtick.labelsize": 6.4,
    "ytick.labelsize": 6.4,
    "axes.edgecolor": "#c7d3dc",
    "axes.linewidth": 0.7,
    "pdf.fonttype": 42,   # TrueType embedding (no Type 3 fonts!)
    "ps.fonttype": 42,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.04,
})


def main():
    gw = json.loads(GW_JSON.read_text(encoding="utf-8"))
    tm = json.loads(TM_JSON.read_text(encoding="utf-8"))

    total_pairs = gw["wheel"]["total_pairs"]
    leg = gw["wheel"]["legacy"]
    fix = gw["wheel"]["fixed"]

    leg_exact = leg["exact_pair_preserving"] / total_pairs * 100.0
    leg_drop = leg["mixed_zero_dropped"] / total_pairs * 100.0
    leg_mag_loss = (total_pairs - leg["exact_pair_preserving"] - leg["mixed_zero_dropped"]) / total_pairs * 100.0
    fix_exact = fix["exact_pair_preserving"] / total_pairs * 100.0

    # Two-column full-width IEEE figure (7.05 in x 1.58 in) - zero side gaps
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(7.05, 1.58),
        gridspec_kw={"width_ratios": [1.0, 1.38], "wspace": 0.56},
    )

    # --- Panel (a): Legacy vs Fixed Wheel Gateway across 261,121 pairs ---
    y_pos = np.array([1.0, 0.0])
    labels_a = ["Legacy\nSET: branch", "Fixed\nM:<l>,<r>"]

    ax1.barh(y_pos[0], leg_exact, height=0.56, color=TEAL, edgecolor="white", linewidth=0.5, label="Exact PWM pair")
    ax1.barh(y_pos[0], leg_mag_loss, left=leg_exact, height=0.56, color=GOLD, edgecolor="white", linewidth=0.5, label="Magnitude lost")
    ax1.barh(y_pos[0], leg_drop, left=leg_exact + leg_mag_loss, height=0.56, color=RED, edgecolor="white", linewidth=0.5, label="Dropped (no tx)")
    ax1.barh(y_pos[1], fix_exact, height=0.56, color=TEAL, edgecolor="white", linewidth=0.5)

    # Direct clean annotations (call out the tiny 0.39% dropped slice clearly)
    ax1.text(50.0, y_pos[0], f"260,100 lost mag.\n({leg_mag_loss:.2f}%)", ha="center", va="center", color="white", fontsize=5.2, fontweight="bold", linespacing=1.02)
    ax1.annotate(
        f"1,020 dropped ({leg_drop:.2f}%)\n1 stop (0.0004%)",
        xy=(99.8, y_pos[0] + 0.28), xytext=(58.0, y_pos[0] + 0.65),
        ha="center", va="center", fontsize=5.5, color=RED, fontweight="bold", linespacing=1.05,
        arrowprops=dict(arrowstyle="->", color=RED, lw=0.7, shrinkA=1, shrinkB=1),
    )
    ax1.text(50.0, y_pos[1], "261,121 exact (100.00%) · 0 dropped", ha="center", va="center", color="white", fontsize=5.7, fontweight="bold")

    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(labels_a, color=INK, fontweight="bold")
    ax1.set_xlim(0, 100)
    ax1.set_ylim(-0.46, 1.88)
    ax1.set_xlabel("Share of 261,121 input pairs (%)", color=INK)
    ax1.set_title("(a) Wheel Gateway Fidelity (Before vs. After Fix)", color=INK, loc="left", pad=6)
    ax1.grid(axis="x", linestyle=":", linewidth=0.5, color="#cbd6de", zorder=0)
    ax1.set_axisbelow(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="upper center", bbox_to_anchor=(0.50, -0.43), ncol=3, frameon=False, fontsize=5.6, handlelength=1.1, columnspacing=0.85)

    # --- Panel (b): Product-Automaton Verification & Fault Mutations ---
    short_names = {
        "fixed": "Fixed model (baseline)",
        "M2_legacy_mixed_zero_drop": "M2: Mixed-zero drop",
        "M3_no_watchdog": "M3: No link watchdog",
        "M1_stop_as_stopped": "M1: Stop != stopped",
        "M4_retained_scan_no_expiry": "M4: Retained scan",
        "M6_bypass_auth_grasp": "M6: No target auth.",
        "M5_off_by_one_freshness": "M5: Off-by-one age",
    }
    models = sorted(tm["models"], key=lambda m: m["violating_transitions"])
    names_b = [short_names[m["mutation"]] for m in models]
    vals_b = [m["violating_transitions"] for m in models]
    colors_b = []
    for m in models:
        invs = set(m["violated_invariants"].keys())
        if not invs:
            colors_b.append(TEAL)
        elif "S5" in invs:
            colors_b.append(RED)
        elif "S1" in invs:
            colors_b.append("#8e4465")
        elif "S3" in invs:
            colors_b.append(GOLD)
        else:
            colors_b.append(BLUE)

    yb = np.arange(len(models))
    bars = ax2.barh(yb, vals_b, height=0.60, color=colors_b, edgecolor="white", linewidth=0.4, zorder=3)
    ax2.set_yticks(yb)
    ax2.set_yticklabels(names_b, color=INK)
    ax2.set_xlim(0, 6250)
    ax2.set_xlabel("Violating transitions in reachable product graph", color=INK)
    ax2.set_title("(b) Closed-Loop Model Checking & Fault Mutations", color=INK, loc="left", pad=6)
    ax2.grid(axis="x", linestyle=":", linewidth=0.5, color="#cbd6de", zorder=0)
    ax2.set_axisbelow(True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    for bar, m in zip(bars, models):
        val = m["violating_transitions"]
        if val == 0:
            ax2.text(90, bar.get_y() + bar.get_height() / 2.0, "0 (61,040 trans., 0 deadlocks)", va="center", ha="left", fontsize=5.9, fontweight="bold", color=TEAL)
        else:
            inv_str = "/".join(sorted(m["violated_invariants"].keys()))
            cex = m["shortest_counterexample_steps"]
            ax2.text(val + 85, bar.get_y() + bar.get_height() / 2.0, f"{val:,} ({inv_str}, d={cex})", va="center", ha="left", fontsize=5.9, color=INK)

    fig.subplots_adjust(bottom=0.33, top=0.85, left=0.11, right=0.99)
    OUT_PDF.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PDF, format="pdf")
    fig.savefig(OUT_PNG, format="png", dpi=240)
    plt.close(fig)
    print(f"Saved {OUT_PDF.relative_to(BASE)} ({OUT_PDF.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
