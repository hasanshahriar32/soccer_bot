#!/usr/bin/env python3
"""Datasheet-derived theoretical drive/kinematics/power calculator for HazBot.

Computes theoretical bounds strictly from manufacturer specifications — NOT
measured floor performance. Zero fake data.

Example:
  python3 scripts/hazbot_spec_calc.py \
      --rated-rpm 200 --rated-v 12 --battery-v 11.1 \
      --battery-mah 2200 --ppr 11 --gear-ratio 30 \
      --stall-torque-kgcm 5.2 --robot-mass-kg 1.6 \
      --wheel-radius-m 0.033 --track-m 0.210
"""

from __future__ import annotations

import argparse
import json
import math


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rated-rpm", type=float, required=True, help="Output-shaft RPM at rated voltage")
    p.add_argument("--rated-v", type=float, default=12.0, help="Motor rated voltage (V)")
    p.add_argument("--battery-v", type=float, default=11.1, help="Battery nominal voltage (V, e.g. 3S LiPo)")
    p.add_argument("--l298n-drop-v", type=float, default=2.0, help="Approx. L298N bipolar drop (V, typical 1.8-2.5V)")
    p.add_argument("--wheel-radius-m", type=float, default=0.033)
    p.add_argument("--track-m", type=float, default=0.210)
    p.add_argument("--ppr", type=float, default=None, help="Motor-shaft encoder pulses per rev (single channel)")
    p.add_argument("--gear-ratio", type=float, default=None, help="Gearbox ratio (e.g. 30, 45, 90)")
    p.add_argument("--quadrature", action="store_true", help="Count 4x edges on A+B channels")
    p.add_argument("--stall-torque-kgcm", type=float, default=None, help="Output-shaft stall torque (kg*cm)")
    p.add_argument("--robot-mass-kg", type=float, default=None, help="Estimated total robot mass (kg)")
    p.add_argument("--battery-mah", type=float, default=None, help="Battery capacity (mAh)")
    p.add_argument("--avg-current-a", type=float, default=None, help="Estimated average total current draw (A)")
    args = p.parse_args()

    eff_v = max(0.0, args.battery_v - args.l298n_drop_v)
    no_load_rpm_eff = args.rated_rpm * (eff_v / args.rated_v)
    omega_rated = args.rated_rpm * 2.0 * math.pi / 60.0
    omega_eff = no_load_rpm_eff * 2.0 * math.pi / 60.0
    v_max_rated = omega_rated * args.wheel_radius_m
    v_max_eff = omega_eff * args.wheel_radius_m
    w_spin_eff = (2.0 * v_max_eff) / args.track_m

    out: dict = {
        "evidence_type": "Manufacturer-datasheet / theoretical bound ONLY (excludes rolling friction, load sag, slip).",
        "inputs": vars(args),
        "kinematics": {
            "effective_motor_voltage_after_l298n_v": round(eff_v, 2),
            "rated_wheel_omega_rad_s": round(omega_rated, 3),
            "rated_linear_speed_m_s": round(v_max_rated, 3),
            "eff_no_load_rpm": round(no_load_rpm_eff, 1),
            "eff_no_load_linear_speed_m_s": round(v_max_eff, 3),
            "eff_no_load_spin_rate_rad_s": round(w_spin_eff, 3),
            "eff_no_load_spin_deg_s": round(math.degrees(w_spin_eff), 1),
            "pulse_travel_ideal_cm": {
                "200ms": round(v_max_eff * 0.20 * 100.0, 2),
                "320ms": round(v_max_eff * 0.32 * 100.0, 2),
                "450ms": round(v_max_eff * 0.45 * 100.0, 2),
                "750ms_watchdog": round(v_max_eff * 0.75 * 100.0, 2),
            },
        },
    }

    if args.ppr and args.gear_ratio:
        mult = 4.0 if args.quadrature else 1.0
        cpr = args.ppr * args.gear_ratio * mult
        circ_m = 2.0 * math.pi * args.wheel_radius_m
        mm_per_count = (circ_m / cpr) * 1000.0
        out["encoder"] = {
            "counts_per_wheel_rev": round(cpr, 1),
            "linear_resolution_mm_per_count": round(mm_per_count, 4),
            "heading_resolution_deg_per_count": round(math.degrees((circ_m / cpr) / args.track_m), 4),
            "max_count_rate_hz_per_wheel": round(cpr * (no_load_rpm_eff / 60.0), 1),
        }

    if args.stall_torque_kgcm:
        tau_nm = args.stall_torque_kgcm * 0.0980665
        f_pair_n = 2.0 * tau_nm / args.wheel_radius_m
        out["torque"] = {
            "stall_torque_per_wheel_nm": round(tau_nm, 3),
            "theoretical_max_tractive_force_2wheels_n": round(f_pair_n, 2),
        }
        if args.robot_mass_kg:
            a_max = f_pair_n / args.robot_mass_kg
            out["torque"]["theoretical_ideal_accel_m_s2"] = round(a_max, 2)

    if args.battery_mah and args.avg_current_a:
        # 80% usable capacity rule of thumb for LiPo longevity
        usable_ah = (args.battery_mah / 1000.0) * 0.80
        out["energy"] = {
            "nominal_wh": round((args.battery_mah / 1000.0) * args.battery_v, 2),
            "usable_80pct_runtime_min": round((usable_ah / args.avg_current_a) * 60.0, 1),
        }

    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
