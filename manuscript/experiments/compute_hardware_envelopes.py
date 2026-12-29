#!/usr/bin/env python3
"""Compute datasheet-derived theoretical performance and 80%-90% derated power,
voltage, speed, force, and encoder-resolution envelopes for HazBot's confirmed
physical hardware:
  - Chassis mass: 2.41 kg (author-reported)
  - Wheel radius: 0.033 m, track: 0.210 m (confirmed)
  - Compute: Raspberry Pi 3B streaming to laptop (author-confirmed)
  - Motor driver: TI L293D (600 mA cont. / 1.2 A peak per ch; ~2.6 V typ, 3.6 V max drop)
  - Wheel pack: 3 x 4 V cells = 12.0 V nominal (mAh unspecified -> sensitivity sweep)
  - Pi/subsystem bank: 2,000 mAh power bank (author-confirmed)
  - Arm/hand bank: 10,000 mAh power bank (both 3.7 V cell-rated & 5 V shown)

STRICTLY theoretical / datasheet-derived bounds — NOT measured hardware trials.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_JSON = ROOT / "manuscript/data/hazbot_datasheet_envelopes.json"


def main():
    mass_kg = 2.41
    g = 9.81
    weight_n = mass_kg * g
    R = 0.033
    b = 0.210
    v_pack = 3.0 * 4.0  # 12.0 V nominal (author-reported 3 x 4 V cells)

    # TI L293D datasheet (TA=25C, IO=0.6A): VOH drop 1.4V typ (1.8V max), VOL ~1.2V typ (1.8V max)
    l293d_drop_typ = 1.4 + 1.2   # 2.6 V typical total bridge drop
    l293d_drop_max = 1.8 + 1.8   # 3.6 V worst-case datasheet drop
    l293d_i_cont_a = 0.60
    l293d_i_peak_a = 1.20
    v_motor_typ = v_pack - l293d_drop_typ  # 9.4 V
    v_motor_min = v_pack - l293d_drop_max  # 8.4 V

    # Derating margins requested by author: 80% and 90%
    margins = (0.80, 0.90)

    # 1. Drive kinematics & torque sensitivity across standard 12V JGA25-370 variants
    # (datasheet reference values; exact gear ratio on robot not yet confirmed)
    motor_variants = [
        {"ratio": "20:1", "gear_n": 20.0, "rated_rpm_12v": 300, "stall_torque_kgcm": 4.6, "stall_current_a": 1.2},
        {"ratio": "34:1", "gear_n": 34.0, "rated_rpm_12v": 175, "stall_torque_kgcm": 5.0, "stall_current_a": 1.2},
        {"ratio": "46.8:1", "gear_n": 46.8, "rated_rpm_12v": 128, "stall_torque_kgcm": 5.5, "stall_current_a": 1.2},
        {"ratio": "100:1", "gear_n": 100.0, "rated_rpm_12v": 60, "stall_torque_kgcm": 11.4, "stall_current_a": 1.2},
    ]
    drive_rows = []
    for m in motor_variants:
        rpm_l293d_typ = m["rated_rpm_12v"] * (v_motor_typ / 12.0)
        v_typ_mps = (rpm_l293d_typ * 2.0 * math.pi / 60.0) * R
        v_80 = v_typ_mps * 0.80
        v_90 = v_typ_mps * 0.90
        w_spin_80 = math.degrees(2.0 * v_80 / b)
        w_spin_90 = math.degrees(2.0 * v_90 / b)

        # Continuous torque capped by L293D 0.6 A continuous current limit vs motor stall
        tau_stall_nm = m["stall_torque_kgcm"] * 0.0980665
        tau_l293d_cont_nm = tau_stall_nm * (l293d_i_cont_a / m["stall_current_a"])
        # Total 2-wheel tractive force & ideal acceleration on 2.41 kg chassis
        f_cont_2w_n = (2.0 * tau_l293d_cont_nm) / R
        f_stall_2w_n = (2.0 * tau_stall_nm) / R
        a_cont_80 = (f_cont_2w_n * 0.80) / mass_kg
        a_cont_90 = (f_cont_2w_n * 0.90) / mass_kg

        # Encoder resolution (standard JGA25-371: 11 PPR motor shaft, 4x quadrature)
        cpr_4x = 11.0 * m["gear_n"] * 4.0
        mm_per_count = (2.0 * math.pi * R / cpr_4x) * 1000.0

        # Approach pulse displacements (auto_approach_ball.py: 200/320/450 ms, 750 ms wdog)
        drive_rows.append({
            "gear_ratio": m["ratio"],
            "rated_12v_rpm": m["rated_rpm_12v"],
            "l293d_9p4v_rpm": round(rpm_l293d_typ, 1),
            "speed_80_90_pct_mps": [round(v_80, 3), round(v_90, 3)],
            "spin_80_90_deg_s": [round(w_spin_80, 1), round(w_spin_90, 1)],
            "l293d_cont_force_2w_n": round(f_cont_2w_n, 2),
            "stall_force_2w_n": round(f_stall_2w_n, 2),
            "ideal_accel_80_90_mps2": [round(a_cont_80, 2), round(a_cont_90, 2)],
            "pulse_320ms_cm_80_90": [round(v_80 * 32.0, 2), round(v_90 * 32.0, 2)],
            "pulse_450ms_cm_80_90": [round(v_80 * 45.0, 2), round(v_90 * 45.0, 2)],
            "wdog_750ms_cm_80_90": [round(v_80 * 75.0, 2), round(v_90 * 75.0, 2)],
            "cpr_quadrature": round(cpr_4x, 1),
            "mm_per_enc_count": round(mm_per_count, 4),
            "l293d_stall_overload_ratio": round(m["stall_current_a"] / l293d_i_cont_a, 2),
        })

    # 2. Three-rail power / runtime budgets at 80% and 90% usable/efficiency margins
    # Rail A: 3 x 4V = 12V wheel pack (capacity unknown -> sweep common 18650 capacities)
    wheel_packs = []
    for mah in (1500, 2000, 2200, 2600):
        nom_wh = (mah / 1000.0) * v_pack
        entry = {"assumed_mah": mah, "nominal_wh": round(nom_wh, 2), "runtime_hours_80_90": {}}
        for draw_label, draw_a in [("idle_0p30A", 0.30), ("cruise_0p80A", 0.80), ("l293d_limit_1p20A", 1.20)]:
            p_w = draw_a * v_pack
            t80 = (nom_wh * 0.80) / p_w
            t90 = (nom_wh * 0.90) / p_w
            entry["runtime_hours_80_90"][draw_label] = [round(t80, 2), round(t90, 2)]
        wheel_packs.append(entry)

    # Rail B: Pi 3B + camera + YDLIDAR X4 (assuming "2000mw" = 2,000 mAh power bank)
    # Note: Power banks quote capacity at internal 3.7 V cell (7.4 Wh) OR 5 V (10.0 Wh).
    pi_bank_wh_3v7 = (2000 / 1000.0) * 3.7   # 7.4 Wh (industry standard power-bank cell rating)
    pi_bank_wh_5v = (2000 / 1000.0) * 5.0    # 10.0 Wh (if rated directly at 5 V)
    pi_loads_w = [
        ("stream_light_3p5W", 3.5),   # Pi 3B + cam + idle LiDAR
        ("stream_typical_5p0W", 5.0), # Pi 3B streaming + cam + spinning X4
        ("stream_heavy_6p5W", 6.5),   # Peak CPU/Wi-Fi + X4 startup/spin
    ]
    pi_runtime = []
    for label, pw in pi_loads_w:
        pi_runtime.append({
            "load_scenario": label,
            "power_w": pw,
            "hours_cell_3v7_rated_80_90": [round(pi_bank_wh_3v7 * 0.80 / pw, 2), round(pi_bank_wh_3v7 * 0.90 / pw, 2)],
            "hours_5v_rated_80_90": [round(pi_bank_wh_5v * 0.80 / pw, 2), round(pi_bank_wh_5v * 0.90 / pw, 2)],
        })

    # Rail C: 10,000 mAh arm/servo power bank (37.0 Wh at 3.7 V cell; 50.0 Wh at 5 V)
    arm_bank_wh_3v7 = (10000 / 1000.0) * 3.7
    arm_bank_wh_5v = (10000 / 1000.0) * 5.0
    arm_loads_w = [
        ("idle_hold_1p5W", 1.5),     # 0.3 A @ 5 V
        ("intermittent_4p0W", 4.0),  # 0.8 A @ 5 V
        ("heavy_sweep_7p5W", 7.5),   # 1.5 A @ 5 V
    ]
    arm_runtime = []
    for label, pw in arm_loads_w:
        arm_runtime.append({
            "load_scenario": label,
            "power_w": pw,
            "hours_cell_3v7_rated_80_90": [round(arm_bank_wh_3v7 * 0.80 / pw, 2), round(arm_bank_wh_3v7 * 0.90 / pw, 2)],
            "hours_5v_rated_80_90": [round(arm_bank_wh_5v * 0.80 / pw, 2), round(arm_bank_wh_5v * 0.90 / pw, 2)],
        })

    # 3. Stopping-distance envelope for 2.41 kg robot with L293D & 0.75 s watchdog
    tau_total = 0.750 + 0.0125  # watchdog + worst-case 12-byte 9600 baud UART frame
    stopping_notes = []
    for m_row in drive_rows:
        v80, v90 = m_row["speed_80_90_pct_mps"]
        # Assume conservative constant rolling/braking decel a = 1.0 m/s^2 (parametric)
        d80_wdog_cm = (v80 * tau_total + (v80 ** 2) / 2.0) * 100.0
        d90_wdog_cm = (v90 * tau_total + (v90 ** 2) / 2.0) * 100.0
        d90_active_cm = (v90 * 0.0125 + (v90 ** 2) / 2.0) * 100.0
        stopping_notes.append({
            "gear_ratio": m_row["gear_ratio"],
            "wdog_stop_cm_at_a1_80_90": [round(d80_wdog_cm, 1), round(d90_wdog_cm, 1)],
            "active_stop_cm_at_a1_90": round(d90_active_cm, 1),
        })

    out = {
        "analysis": "Datasheet-derived theoretical drive, force, stopping, and 3-rail power envelopes at 80%-90% derating margins",
        "date": "2026-12-29",
        "evidence_type": "Datasheet/physics bounds ONLY (NOT measured physical robot trials).",
        "confirmed_hardware": {
            "compute_edge": "Raspberry Pi 3B (streaming sensor data to laptop for compute & visualization)",
            "motor_driver": "TI L293D (600 mA cont., 1.2 A peak/ch; 2.6 V typ / 3.6 V max total drop)",
            "robot_mass_kg": mass_kg,
            "robot_weight_n": round(weight_n, 2),
            "wheel_radius_m": R,
            "track_width_m": b,
            "wheel_pack": "3 x 4 V = 12.0 V nominal (mAh unconfirmed -> sensitivity sweep)",
            "pi_powerbank": "2,000 mAh power bank (author-confirmed)",
            "arm_powerbank": "10,000 mAh @ 5 V (cell-rated 3.7 V = 37 Wh; 5 V = 50 Wh)",
        },
        "l293d_effective_motor_voltage_v": {"nominal_typ": v_motor_typ, "worst_case": v_motor_min},
        "derating_margins": list(margins),
        "drive_variants": drive_rows,
        "stopping_at_a1_mps2": stopping_notes,
        "power_budgets": {
            "rail1_wheels_12v": wheel_packs,
            "rail2_pi_3b_2000mah": pi_runtime,
            "rail3_arm_10000mah": arm_runtime,
        },
        "critical_discrepancies_vs_repo": [
            "Physical driver is L293D (600 mA/ch cont., ~2.6 V drop) vs repo comments/report claiming L298N (2 A/ch). Stall current of JGA25-370 (~1.2 A) is 2.0x L293D continuous limit.",
            "Confirmed edge computer is Raspberry Pi 3B streaming to laptop compute/visualization, whereas current Fig. 1 and Sec. III-A emphasize onboard TFLite inference with laptop only for visualization.",
            "Confirmed robot mass is 2.41 kg (not previously recorded in repo).",
            "User confirmed 2,000 mAh for the Pi power bank; exact JGA25-370 gear ratio/RPM and wheel-pack cell mAh remain unconfirmed (reported as sensitivity ranges).",
        ],
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    print("=== L293D + 12 V (3x4V) + 2.41 kg DRIVE ENVELOPES (80%-90% margin) ===")
    for r in drive_rows:
        print(
            f"  Ratio {r['gear_ratio']:6s} | {r['rated_12v_rpm']:3d}->{r['l293d_9p4v_rpm']:5.1f} RPM"
            f" | v={r['speed_80_90_pct_mps'][0]:.3f}-{r['speed_80_90_pct_mps'][1]:.3f} m/s"
            f" | spin={r['spin_80_90_deg_s'][0]:.0f}-{r['spin_80_90_deg_s'][1]:.0f} deg/s"
            f" | F_cont={r['l293d_cont_force_2w_n']:.1f} N"
            f" | a={r['ideal_accel_80_90_mps2'][0]:.2f}-{r['ideal_accel_80_90_mps2'][1]:.2f} m/s2"
            f" | enc={r['mm_per_enc_count']:.3f} mm/cnt"
            f" | stall_overload={r['l293d_stall_overload_ratio']:.1f}x"
        )
    print("=== STOPPING DISTANCE (a=1.0 m/s2 parametric, 0.75s wdog + 12.5ms UART) ===")
    for s in stopping_notes:
        print(f"  Ratio {s['gear_ratio']:6s} | wdog_stop={s['wdog_stop_cm_at_a1_80_90'][0]:.1f}-{s['wdog_stop_cm_at_a1_80_90'][1]:.1f} cm | active_stop={s['active_stop_cm_at_a1_90']:.1f} cm")
    print("=== RAIL 1: WHEELS (3x4V = 12V, 80%-90% margin) ===")
    for w in wheel_packs:
        print(f"  {w['assumed_mah']} mAh ({w['nominal_wh']:.1f} Wh) | 0.3A: {w['runtime_hours_80_90']['idle_0p30A']} h | 0.8A: {w['runtime_hours_80_90']['cruise_0p80A']} h | 1.2A: {w['runtime_hours_80_90']['l293d_limit_1p20A']} h")
    print("=== RAIL 2: PI 3B + CAM + X4 (2,000 mAh assumed, 80%-90% margin) ===")
    for p in pi_runtime:
        print(f"  {p['load_scenario']:22s} ({p['power_w']} W) | 3.7V-rated (7.4Wh): {p['hours_cell_3v7_rated_80_90']} h | 5V-rated (10Wh): {p['hours_5v_rated_80_90']} h")
    print("=== RAIL 3: ARM / SERVOS (10,000 mAh bank, 80%-90% margin) ===")
    for a in arm_runtime:
        print(f"  {a['load_scenario']:22s} ({a['power_w']} W) | 3.7V-rated (37Wh): {a['hours_cell_3v7_rated_80_90']} h | 5V-rated (50Wh): {a['hours_5v_rated_80_90']} h")
    print(f"Saved {OUT_JSON.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
