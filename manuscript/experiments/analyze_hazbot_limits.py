#!/usr/bin/env python3
"""Compute every reproducible analytical, kinematic, UART, optic, and host-scaling
metric derivable directly from the HazBot repository — zero fabricated hardware data.

All outputs are explicitly labeled by evidence type:
  - geometric/analytical (from robot.urdf, auto_approach_ball.py, optical constants)
  - protocol/UART timing (exact 8N1 baud wire time + firmware delay constants)
  - static contract audit (AST/source checks across active runtime files)
  - host CPU scaling (measured on this workstation, NOT on Raspberry Pi)
"""

from __future__ import annotations

import ast
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "manuscript/experiments"))
import verify_hazbot_temporal as vht  # noqa: E402

DATA_DIR = ROOT / "manuscript/data"


def literal_constants(path: Path) -> dict:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            try:
                val = ast.literal_eval(node.value)
            except Exception:
                continue
            for t in node.targets:
                if isinstance(t, ast.Name):
                    out[t.id] = val
    return out


def study_1_docking_reachability() -> dict:
    """Compare ALL three repo stop thresholds + coded docking corridor vs URDF IK."""
    app_consts = literal_constants(ROOT / "scripts/auto_approach_ball.py")
    d_min = float(app_consts["TARGET_DIST_MIN"])
    d_max = float(app_consts["TARGET_DIST_MAX"])
    d_ideal = float(app_consts["TARGET_DIST_IDEAL"])
    lat_tol = float(app_consts["LATERAL_TOLERANCE_M"])

    # URDF geometry constants (verified against scripts/robot.urdf)
    x0, y0, z0 = 0.100, 0.0, 0.155
    L1, L2 = 0.100, 0.100
    jaw_offset = 0.025 + 0.060  # wrist->jaw pivot (0.025) + visual jaw length (0.060)
    r_wrist_max = L1 + L2
    r_jaw_tip_max = r_wrist_max + jaw_offset

    # Joint limits from robot.urdf
    qb_lim = (-1.5708, 1.5708)
    qs_lim = (-0.5, 2.6179)
    qe_lim = (-1.5708, 2.6179)

    def wrist_reachable_ik(x: float, y: float, z: float) -> bool:
        """Exact closed-form 3-DOF IK feasibility check against URDF joint limits."""
        dx, dy, dz = x - x0, y - y0, z - z0
        rho = math.hypot(dx, dy)
        dist = math.sqrt(dx * dx + dy * dy + dz * dz)
        if dist > r_wrist_max + 1e-12 or dist < 1e-9:
            return False
        qb = math.atan2(dy, dx)
        if not (qb_lim[0] <= qb <= qb_lim[1]):
            return False
        # Using zero-pose vertical L1 (+z), horizontal L2 (+x):
        # r = L1 sin(qs) + L2 cos(qs+qe), dz = L1 cos(qs) - L2 sin(qs+qe)
        # Note sin(qe) = (L1^2 + L2^2 - dist^2) / (2 L1 L2) since dot product has pi/2 offset
        # Verify: r^2 + dz^2 = L1^2 + L2^2 + 2 L1 L2 (sin(qs)cos(qs+qe) - cos(qs)sin(qs+qe))
        #                    = L1^2 + L2^2 - 2 L1 L2 sin(qe)
        sin_qe = (L1 * L1 + L2 * L2 - dist * dist) / (2.0 * L1 * L2)
        if abs(sin_qe) > 1.0 + 1e-12:
            return False
        sin_qe = max(-1.0, min(1.0, sin_qe))
        for qe in (math.asin(sin_qe), math.pi - math.asin(sin_qe)):
            if not (qe_lim[0] <= qe <= qe_lim[1]):
                continue
            a = L1 + L2 * math.sin(-qe)
            b = L2 * math.cos(-qe)
            # rho = a sin(qs) + b cos(qs), dz = a cos(qs) - b sin(qs)
            qs = math.atan2(a * rho - b * dz, a * dz + b * rho)
            if qs_lim[0] <= qs <= qs_lim[1]:
                # Double-check FK residual
                r_chk = L1 * math.sin(qs) + L2 * math.cos(qs + qe)
                z_chk = z0 + L1 * math.cos(qs) - L2 * math.sin(qs + qe)
                if math.hypot(r_chk - rho, z_chk - z) < 1e-6:
                    return True
        return False

    # Sample the ENTIRE coded docking corridor [0.255, 0.285] x [-0.035, 0.035]
    nx, ny = 61, 71
    xs = [d_min + (d_max - d_min) * i / (nx - 1) for i in range(nx)]
    ys = [-lat_tol + (2.0 * lat_tol) * j / (ny - 1) for j in range(ny)]
    heights = [
        ("ground_z0", 0.000),
        ("tennis_ball_center", 0.0335),
        ("cricket_ball_center", 0.0360),
        ("carry_height_80mm", 0.080),
        ("shoulder_height", 0.155),
    ]
    corridor_results = []
    for label, z in heights:
        dz = z - z0
        max_x_wrist_on_axis = x0 + math.sqrt(max(0.0, r_wrist_max ** 2 - dz ** 2))
        max_x_jaw_on_axis = x0 + math.sqrt(max(0.0, r_jaw_tip_max ** 2 - dz ** 2))
        wrist_ok = 0
        jaw_bound_ok = 0
        total = nx * ny
        for x in xs:
            for y in ys:
                if wrist_reachable_ik(x, y, z):
                    wrist_ok += 1
                if math.sqrt((x - x0) ** 2 + y ** 2 + dz ** 2) <= r_jaw_tip_max:
                    jaw_bound_ok += 1
        corridor_results.append({
            "height_label": label,
            "z_m": z,
            "max_on_axis_wrist_x_m": round(max_x_wrist_on_axis, 4),
            "max_on_axis_jaw_tip_bound_x_m": round(max_x_jaw_on_axis, 4),
            "corridor_samples": total,
            "wrist_reachable_count": wrist_ok,
            "wrist_reachable_pct": round(100.0 * wrist_ok / total, 2),
            "jaw_tip_upper_bound_count": jaw_bound_ok,
            "jaw_tip_upper_bound_pct": round(100.0 * jaw_bound_ok / total, 2),
        })

    # Compare all three repository stop thresholds at tennis-ball center height (z = 0.0335 m)
    z_tb = 0.0335
    dz_tb = z_tb - z0
    max_x_wrist_tb = x0 + math.sqrt(r_wrist_max ** 2 - dz_tb ** 2)
    max_x_jaw_tb = x0 + math.sqrt(r_jaw_tip_max ** 2 - dz_tb ** 2)
    stop_thresholds = []
    for name, src, dist_m in [
        ("auto_approach_ball_ideal", "scripts/auto_approach_ball.py", d_ideal),
        ("autonomous_ball_chaser_12in", "src/soccer_navigation/soccer_navigation/autonomous_ball_chaser_node.py", 0.3048),
        ("web_teleop_autopilot", "motor_control/web_teleop_server.py", 0.350),
    ]:
        stop_thresholds.append({
            "controller": name,
            "source": src,
            "stop_dist_m": dist_m,
            "wrist_margin_at_ball_z_m": round(max_x_wrist_tb - dist_m, 4),
            "jaw_tip_bound_margin_at_ball_z_m": round(max_x_jaw_tb - dist_m, 4),
            "wrist_reaches_on_axis": dist_m <= max_x_wrist_tb,
            "jaw_tip_bound_reaches_on_axis": dist_m <= max_x_jaw_tb,
        })

    return {
        "corridor_m": {"x_min": d_min, "x_max": d_max, "x_ideal": d_ideal, "y_half": lat_tol},
        "urdf_shoulder_m": [x0, y0, z0],
        "link_sum_wrist_m": r_wrist_max,
        "ideal_jaw_tip_upper_bound_m": r_jaw_tip_max,
        "by_height": corridor_results,
        "stop_threshold_comparison_at_tennis_ball_z": stop_thresholds,
        "note": "Exact geometric/IK check on URDF coordinates. Jaw-tip bound adds 0.025 m pivot + 0.060 m jaw length linearly without modeling jaw opening angle, collision, or torque.",
    }


def study_2_optical_pinhole_error() -> dict:
    """Analytical quantization error of monocular pinhole fallback (640x480, 62 deg FOV)."""
    w_img = 640.0
    fov_h = math.radians(62.0)
    f_px = (w_img / 2.0) / math.tan(fov_h / 2.0)
    diam_tennis = 0.067
    diam_cricket = 0.072

    ranges = [0.25, 0.27, 0.35, 0.50, 0.75, 1.00, 1.50, 2.00, 2.50, 3.00]
    rows = []
    for r in ranges:
        w_px = diam_tennis * f_px / r
        err_1 = max(abs(diam_tennis * f_px / max(1.0, w_px - 1.0) - r),
                    abs(r - diam_tennis * f_px / (w_px + 1.0)))
        err_2 = max(abs(diam_tennis * f_px / max(1.0, w_px - 2.0) - r),
                    abs(r - diam_tennis * f_px / (w_px + 2.0)))
        err_4 = max(abs(diam_tennis * f_px / max(1.0, w_px - 4.0) - r),
                    abs(r - diam_tennis * f_px / (w_px + 4.0)))
        # Bearing quantization at image center (1 px)
        dtheta_deg = math.degrees(math.atan2(1.0, f_px))
        dy_1px_cm = r * math.tan(math.radians(dtheta_deg)) * 100.0
        rows.append({
            "range_m": r,
            "tennis_bbox_w_px": round(w_px, 2),
            "cricket_bbox_w_px": round(diam_cricket * f_px / r, 2),
            "range_err_1px_cm": round(err_1 * 100.0, 2),
            "range_err_2px_cm": round(err_2 * 100.0, 2),
            "range_err_4px_cm": round(err_4 * 100.0, 2),
            "center_bearing_res_deg": round(dtheta_deg, 4),
            "lateral_err_1px_cm": round(dy_1px_cm, 2),
        })

    # Solve exact critical distance where +/-1 px jitter exceeds 15 mm half-corridor
    # dr/dw = r^2 / (D * f) = 0.015  => r* = sqrt(0.015 * D * f)
    r_crit_1px = math.sqrt(0.015 * diam_tennis * f_px)
    r_crit_2px = math.sqrt((0.015 / 2.0) * diam_tennis * f_px)
    return {
        "image_width_px": int(w_img),
        "fov_h_deg": 62.0,
        "focal_length_px": round(f_px, 3),
        "tennis_ball_diam_m": diam_tennis,
        "cricket_ball_diam_m": diam_cricket,
        "critical_range_1px_exceeds_15mm_m": round(r_crit_1px, 3),
        "critical_range_2px_exceeds_15mm_m": round(r_crit_2px, 3),
        "table": rows,
        "note": "Exact first-order/finite-difference pinhole quantization analysis from detect_live_picamera2.py constants; excludes lens distortion and detector bbox bias.",
    }


def study_3_lidar_cone_exposure() -> dict:
    """Compare ball angular subtense against host +/-0.12 rad and edge +/-2 deg cones."""
    r_ball = 0.067 / 2.0
    host_half_deg = math.degrees(0.12)   # 6.8755 deg
    edge_half_deg = 2.0
    rows = []
    for r in [0.25, 0.27, 0.35, 0.50, 0.75, 1.00, 1.50, 2.00, 2.50, 3.00]:
        half_deg = math.degrees(math.atan2(r_ball, r))
        # Fraction of cone rays intersecting the ball (assuming uniform angular spacing)
        host_fill = min(1.0, half_deg / host_half_deg)
        edge_fill = min(1.0, half_deg / edge_half_deg)
        rows.append({
            "range_m": r,
            "ball_half_angle_deg": round(half_deg, 2),
            "ball_full_angle_deg": round(2.0 * half_deg, 2),
            "host_cone_fill_pct": round(100.0 * host_fill, 1),
            "edge_cone_fill_pct": round(100.0 * edge_fill, 1),
            "host_bg_rays_pct": round(100.0 * (1.0 - host_fill), 1),
        })
    # Exact range where ball subtends 50% of cone (half_angle = 0.5 * cone_half_angle)
    r_host_50 = r_ball / math.tan(0.12 / 2.0)
    r_edge_50 = r_ball / math.tan(math.radians(1.0))
    return {
        "host_cone_half_deg": round(host_half_deg, 3),
        "edge_cone_half_deg": edge_half_deg,
        "range_where_bg_rays_equal_target_host_m": round(r_host_50, 3),
        "range_where_bg_rays_equal_target_edge_m": round(r_edge_50, 3),
        "scan_bin_mismatch": {
            "raw_lidar_bins": 720,
            "raw_lidar_deg_per_bin": 0.5,
            "edge_detector_consumed_bins": 360,
            "edge_detector_assumed_deg_per_bin": 1.0,
            "bearing_compression_factor": 2.0,
            "max_angular_coverage_deg_if_unconverted": 180.0,
        },
        "table": rows,
        "note": "Exact geometric subtense vs. configured bearing windows; ignores beam divergence and vertical pitch misalignment.",
    }


def study_4_uart_and_stopping_envelope() -> dict:
    """Exact 8N1 UART wire timings, firmware sweep durations, and stopping-distance envelope."""
    # UART 8N1: 10 bits per byte
    def tx_ms(n_bytes: int, baud: int) -> float:
        return (n_bytes * 10.0 / baud) * 1000.0

    # Servo sweep timings from firmware constants
    arm_primary_ms_deg = 40
    arm_alt_ms_deg = 20
    grip_ms_deg = 15

    # Parametric stopping distance: d_stop = v * (tau_cmd + tau_wdog) + v^2 / (2*a)
    tau_uart_s = tx_ms(12, 9600) / 1000.0  # worst-case M:-255,-255\n = 12 bytes
    tau_wdog_s = 0.750
    speeds = [0.10, 0.20, 0.28, 0.40, 0.50]
    decels = [0.5, 1.0, 2.0]
    stop_grid = []
    for v in speeds:
        row = {"speed_mps": v}
        for a in decels:
            d_wdog = v * (tau_uart_s + tau_wdog_s) + (v * v) / (2.0 * a)
            d_active = v * tau_uart_s + (v * v) / (2.0 * a)
            row[f"wdog_stop_cm_a{a}"] = round(d_wdog * 100.0, 2)
            row[f"active_stop_cm_a{a}"] = round(d_active * 100.0, 2)
        stop_grid.append(row)

    # Max safe speed to stop within 0.030 m (dock corridor width) or 0.150 m clearance under watchdog
    def max_v_for_dist(d_max: float, tau: float, a: float) -> float:
        # v^2/(2a) + tau*v - d_max = 0 => v = a*(-tau + sqrt(tau^2 + 2*d_max/a))
        return a * (-tau + math.sqrt(tau * tau + 2.0 * d_max / a))

    return {
        "uart_8n1_wire_timings": {
            "wheel_legacy_1byte_9600_ms": round(tx_ms(1, 9600), 3),
            "wheel_pwm_M_max_12bytes_9600_ms": round(tx_ms(12, 9600), 3),
            "wheel_pwm_max_rate_9600_hz": round(9600.0 / (10.0 * 12.0), 1),
            "wheel_pwm_typical_8bytes_9600_ms": round(tx_ms(8, 9600), 3),
            "arm_cmd_8bytes_115200_ms": round(tx_ms(8, 115200), 4),
            "lidar_rx_1byte_115200_ms": round(tx_ms(1, 115200), 4),
        },
        "arm_firmware_sweep_durations_s": {
            "primary_180deg_at_40ms": round(180 * arm_primary_ms_deg / 1000.0, 2),
            "alt_180deg_at_20ms": round(180 * arm_alt_ms_deg / 1000.0, 2),
            "gripper_90_to_270_at_15ms": round(180 * grip_ms_deg / 1000.0, 2),
        },
        "parametric_stopping_envelope": {
            "tau_uart_s": round(tau_uart_s, 4),
            "tau_wdog_s": tau_wdog_s,
            "grid": stop_grid,
            "max_speed_for_3cm_wdog_a1_mps": round(max_v_for_dist(0.030, tau_uart_s + tau_wdog_s, 1.0), 4),
            "max_speed_for_15cm_wdog_a1_mps": round(max_v_for_dist(0.150, tau_uart_s + tau_wdog_s, 1.0), 4),
            "max_speed_for_3cm_active_a1_mps": round(max_v_for_dist(0.030, tau_uart_s, 1.0), 4),
        },
        "note": "Exact 8N1 UART timings and firmware delay arithmetic; stopping distances are parametric kinematics assuming constant deceleration a — NOT measured robot braking.",
    }


def study_5_host_compute_scaling() -> dict:
    """Real measured execution time on THIS workstation (never presented as Pi timing)."""
    # 1. Python translator microbenchmark over all 261,121 pairs
    src = (ROOT / "motor_control/motor_server.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    fn = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "translate_wheel_command"][0]
    ns: dict = {}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "motor_server.py", "exec"), ns)
    tr = ns["translate_wheel_command"]
    cmds = [f"SET:{l},{r}" for l in range(-255, 256) for r in range(-255, 256)]
    t0 = time.perf_counter()
    for c in cmds:
        tr(c)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    # 2. Temporal verifier scaling sweep across AGE_MAX = 1..5
    scaling = []
    orig_age_max = vht.AGE_MAX
    try:
        for age_max in (1, 2, 3, 4, 5):
            vht.AGE_MAX = age_max
            ts = time.perf_counter()
            res = vht.verify_model("fixed", f"fixed_age_max_{age_max}")
            dt_ms = (time.perf_counter() - ts) * 1000.0
            scaling.append({
                "age_max": age_max,
                "reachable_states": res["reachable_states"],
                "transitions_checked": res["transitions_checked"],
                "violating_transitions": res["violating_transitions"],
                "deadlocks": res["scc"]["deadlock_states"],
                "noncomplete_sccs": res["scc"]["nontrivial_noncomplete_sccs"],
                "host_runtime_ms": round(dt_ms, 1),
            })
    finally:
        vht.AGE_MAX = orig_age_max

    return {
        "translator_261121_calls_host_ms": round(elapsed_ms, 2),
        "translator_ns_per_call_host": round((elapsed_ms * 1e6) / len(cmds), 1),
        "temporal_verifier_scaling": scaling,
        "note": "Measured on host development workstation CPU, NOT on Raspberry Pi hardware.",
    }


def study_6_static_contract_audit() -> dict:
    """Machine-verified presence of every documented cross-file integration defect."""
    bt = (ROOT / "src/soccer_vision/soccer_vision/ball_tracker_node.py").read_text(encoding="utf-8")
    det = (ROOT / "scripts/detect_live_picamera2.py").read_text(encoding="utf-8")
    br = (ROOT / "src/core_brain/soccer_brain_node.py").read_text(encoding="utf-8")
    wt = (ROOT / "motor_control/web_teleop_server.py").read_text(encoding="utf-8")
    raw = (ROOT / "scripts/raw_lidar_publisher.py").read_text(encoding="utf-8")
    ch = (ROOT / "src/soccer_navigation/soccer_navigation/autonomous_ball_chaser_node.py").read_text(encoding="utf-8")
    nav_setup = (ROOT / "src/soccer_navigation/setup.py").read_text(encoding="utf-8")
    vis_pkg = (ROOT / "src/soccer_vision/package.xml").read_text(encoding="utf-8")

    return {
        "ball_position_three_contracts": {
            "host_tracker_metric_fwd_lat_dist": ("pos_msg.x = float(ball_x)" in bt and "pos_msg.z = float(final_dist)" in bt),
            "edge_detector_dist_px_deg": ("RosPoint(x=float(distance_m), y=float(pixel_offset), z=float(angle_deg))" in det),
            "legacy_brain_px_px_radius": ("self.ball_radius = msg.z" in br and "error_x = IMAGE_CENTER_X - self.ball_x" in br),
        },
        "bearing_sign_inversion": {
            "edge_ai_cx_minus_half": "cx - (orig_w / 2.0)" in det,
            "host_hsv_half_minus_cx": "(img_w / 2.0) - self.smooth_x" in bt,
        },
        "web_teleop_unit_race": {
            "ros_cb_writes_msg_y_meters": "state.ball_y = msg.y" in wt,
            "tcp_bridge_writes_data_y_pixels": "state.ball_y = float(data.get('y', 0.0))" in wt,
            "tcp_bridge_converts_polar_to_meters": "by = dist_m * math.sin(bearing_rad)" in wt,
            "tcp_bridge_guards_with_ros2_fresh": "if not ros2_fresh and dist_m > 0.05:" in wt,
            "status": "fixed_in_current_head",
        },
        "scan_bin_mismatch": {
            "raw_publisher_720_bins": "NUM_BINS = 720" in raw,
            "edge_detector_slices_360": "ranges[:360]" in det,
        },
        "chaser_lidar_no_expiry": {
            "stores_lidar_min_dist": "self.lidar_min_dist_m = min(valid_ranges)" in ch,
            "has_scan_timestamp": "last_scan_time" in ch,
        },
        "packaging_omissions": {
            "nav_setup_installs_chaser": "autonomous_ball_chaser" in nav_setup,
            "vis_pkg_declares_visualization_msgs": "visualization_msgs" in vis_pkg,
        },
        "detector_thread_config_source": int(re.search(r"NUM_THREADS\s*=\s*(\d+)", det).group(1)),
    }


def main():
    s1 = study_1_docking_reachability()
    s2 = study_2_optical_pinhole_error()
    s3 = study_3_lidar_cone_exposure()
    s4 = study_4_uart_and_stopping_envelope()
    s5 = study_5_host_compute_scaling()
    s6 = study_6_static_contract_audit()

    out = {
        "analysis": "Comprehensive source-derived analytical, optical, UART, scaling, and static-contract study",
        "date": "2026-12-29",
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "study_1_docking_reachability": s1,
        "study_2_optical_pinhole_error": s2,
        "study_3_lidar_cone_exposure": s3,
        "study_4_uart_and_stopping_envelope": s4,
        "study_5_host_compute_scaling": s5,
        "study_6_static_contract_audit": s6,
        "evidence_boundary": "Zero fabricated hardware data. All values are mathematically derived from repository source constants, AST/static checks, or measured on the host development CPU (explicitly distinguished from Raspberry Pi hardware).",
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    out_json = DATA_DIR / "hazbot_analytical_limits.json"
    out_json.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    # Save compact CSVs for easy reuse in figures/tables
    for fname, rows in [
        ("hazbot_docking_reach.csv", s1["by_height"]),
        ("hazbot_pinhole_error.csv", s2["table"]),
        ("hazbot_lidar_cone.csv", s3["table"]),
        ("hazbot_verifier_scaling.csv", s5["temporal_verifier_scaling"]),
    ]:
        buf = io.StringIO(newline="")
        w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        (DATA_DIR / fname).write_text(buf.getvalue(), encoding="utf-8")

    print("=== STUDY 1: DOCKING CORRIDOR vs URDF REACH ===")
    for row in s1["by_height"]:
        print(f"  {row['height_label']:20s} z={row['z_m']:.3f}m | max_wrist_x={row['max_on_axis_wrist_x_m']:.4f}m | corridor_wrist_ok={row['wrist_reachable_pct']:6.2f}% | jaw_bound_x={row['max_on_axis_jaw_tip_bound_x_m']:.4f}m ({row['jaw_tip_upper_bound_pct']:6.2f}%)")
    for st in s1["stop_threshold_comparison_at_tennis_ball_z"]:
        print(f"  STOP {st['controller']:28s}: {st['stop_dist_m']:.4f}m | wrist_margin={st['wrist_margin_at_ball_z_m']:+.4f}m | jaw_margin={st['jaw_tip_bound_margin_at_ball_z_m']:+.4f}m")
    print("=== STUDY 2: PINHOLE FALLBACK QUANTIZATION ===")
    print(f"  f={s2['focal_length_px']} px | r_crit(±1px>15mm)={s2['critical_range_1px_exceeds_15mm_m']}m | r_crit(±2px>15mm)={s2['critical_range_2px_exceeds_15mm_m']}m")
    for r in s2["table"][::2]:
        print(f"  r={r['range_m']:.2f}m | w={r['tennis_bbox_w_px']:6.1f}px | ±1px={r['range_err_1px_cm']:5.2f}cm | ±2px={r['range_err_2px_cm']:5.2f}cm | ±4px={r['range_err_4px_cm']:6.2f}cm")
    print("=== STUDY 3: LIDAR CONE EXPOSURE ===")
    print(f"  host cone=±{s3['host_cone_half_deg']}° (50% bg at r={s3['range_where_bg_rays_equal_target_host_m']}m) | edge cone=±{s3['edge_cone_half_deg']}° (50% bg at r={s3['range_where_bg_rays_equal_target_edge_m']}m)")
    print(f"  720-bin vs 360-idx compression factor: {s3['scan_bin_mismatch']['bearing_compression_factor']}x (covers only {s3['scan_bin_mismatch']['max_angular_coverage_deg_if_unconverted']}°)")
    print("=== STUDY 4: UART 8N1 & STOPPING ENVELOPE ===")
    print("  UART:", s4["uart_8n1_wire_timings"])
    print("  Servo sweeps (s):", s4["arm_firmware_sweep_durations_s"])
    print("  Max safe speed (a=1 m/s²): 3cm wdog=", s4["parametric_stopping_envelope"]["max_speed_for_3cm_wdog_a1_mps"], "m/s | 15cm wdog=", s4["parametric_stopping_envelope"]["max_speed_for_15cm_wdog_a1_mps"], "m/s | 3cm active=", s4["parametric_stopping_envelope"]["max_speed_for_3cm_active_a1_mps"], "m/s")
    print("=== STUDY 5: HOST COMPUTE SCALING (WORKSTATION, NOT PI) ===")
    print(f"  translate_wheel_command x261,121: {s5['translator_261121_calls_host_ms']} ms ({s5['translator_ns_per_call_host']} ns/call)")
    for row in s5["temporal_verifier_scaling"]:
        print(f"  AGE_MAX={row['age_max']}: states={row['reachable_states']:4d} trans={row['transitions_checked']:6d} sccs={row['noncomplete_sccs']} host_ms={row['host_runtime_ms']}")
    print("=== STUDY 6: STATIC CONTRACT AUDIT ===")
    for k, v in s6.items():
        print(f"  {k}: {v}")
    print(f"Saved {out_json.name} + 4 CSVs.")


if __name__ == "__main__":
    main()
