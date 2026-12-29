#!/usr/bin/env python3
"""HazBot physical hardware-trial & subsystem benchmark logger (stdlib only).

Helps authors collect structured CSV evidence for camera-ready/journal follow-up:
  1. retrieval  - Timed search->dock->grasp->carry->place trials & errors
  2. detector   - Per-frame TFLite latency, TP/FP/FN, confidence, range error
  3. wheel      - Commanded PWM vs measured encoder RPM/velocity tracking
  4. slam       - Saved-map / closed-loop start-return pose drift error

Usage examples:
  python3 scripts/run_hazbot_trial_logger.py init --out-dir trial_logs
  python3 scripts/run_hazbot_trial_logger.py summarize --in-dir trial_logs
  python3 scripts/run_hazbot_trial_logger.py selftest
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
import statistics
import tempfile

TEMPLATES = {
    "retrieval_trials.csv": [
        "trial_id", "target_class", "start_dist_m", "success", "failure_phase",
        "t_search_s", "t_approach_s", "t_dock_s", "t_grasp_s", "t_carry_s",
        "t_place_s", "total_time_s", "dock_err_cm", "place_err_cm", "notes",
    ],
    "detector_eval.csv": [
        "frame_id", "lighting", "true_class", "pred_class", "confidence",
        "tp", "fp", "fn", "inference_ms", "gt_range_m", "est_range_m", "range_mode",
    ],
    "wheel_tracking.csv": [
        "run_id", "battery_v", "cmd_left_pwm", "cmd_right_pwm",
        "meas_left_rpm", "meas_right_rpm", "load_g", "surface", "watchdog_stop_ms",
    ],
    "slam_drift.csv": [
        "run_id", "loop_length_m", "start_x_m", "start_y_m", "start_yaw_deg",
        "return_x_m", "return_y_m", "return_yaw_deg", "notes",
    ],
}


def wilson_ci_95(successes: int, total: int) -> tuple[float, float]:
    if total == 0:
        return 0.0, 0.0
    z = 1.959963984540054
    p = successes / total
    denom = 1.0 + z * z / total
    center = (p + z * z / (2.0 * total)) / denom
    half = z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * total)) / total) / denom
    return max(0.0, center - half), min(1.0, center + half)


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    idx = (len(ordered) - 1) * (pct / 100.0)
    lo = int(math.floor(idx))
    hi = min(len(ordered) - 1, lo + 1)
    frac = idx - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


def mean_sd(values: list[float]) -> dict:
    return {
        "n": len(values),
        "mean": round(statistics.mean(values), 4),
        "sd": round(statistics.stdev(values), 4) if len(values) > 1 else 0.0,
        "median": round(statistics.median(values), 4),
        "p95": round(percentile(values, 95), 4),
    }


def cmd_init(out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, headers in TEMPLATES.items():
        path = out_dir / name
        if path.exists():
            print(f"[SKIP] Exists: {path}")
            continue
        with path.open("w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerow(headers)
        print(f"[OK] Created template: {path}")


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open("r", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def cmd_summarize(in_dir: Path) -> dict:
    summary: dict = {"directory": str(in_dir)}

    ret_rows = read_rows(in_dir / "retrieval_trials.csv")
    if ret_rows:
        n = len(ret_rows)
        ok = sum(1 for r in ret_rows if r.get("success", "").strip() in ("1", "true", "True", "yes"))
        lo, hi = wilson_ci_95(ok, n)
        times = [float(r["total_time_s"]) for r in ret_rows if r.get("total_time_s")]
        dock_e = [abs(float(r["dock_err_cm"])) for r in ret_rows if r.get("dock_err_cm")]
        place_e = [abs(float(r["place_err_cm"])) for r in ret_rows if r.get("place_err_cm")]
        summary["retrieval"] = {
            "trials": n, "successes": ok, "success_rate": round(ok / n, 4),
            "wilson_95_ci": [round(lo, 4), round(hi, 4)],
            "total_time_s": mean_sd(times) if times else None,
            "dock_err_cm": mean_sd(dock_e) if dock_e else None,
            "place_err_cm": mean_sd(place_e) if place_e else None,
        }

    det_rows = read_rows(in_dir / "detector_eval.csv")
    if det_rows:
        tp = sum(int(r["tp"]) for r in det_rows if r.get("tp"))
        fp = sum(int(r["fp"]) for r in det_rows if r.get("fp"))
        fn = sum(int(r["fn"]) for r in det_rows if r.get("fn"))
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
        lats = [float(r["inference_ms"]) for r in det_rows if r.get("inference_ms")]
        rerr = [
            abs(float(r["est_range_m"]) - float(r["gt_range_m"])) * 100.0
            for r in det_rows if r.get("gt_range_m") and r.get("est_range_m")
        ]
        summary["detector"] = {
            "frames": len(det_rows), "tp": tp, "fp": fp, "fn": fn,
            "precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4),
            "inference_ms": mean_sd(lats) if lats else None,
            "abs_range_err_cm": mean_sd(rerr) if rerr else None,
        }

    whl_rows = read_rows(in_dir / "wheel_tracking.csv")
    if whl_rows:
        asym = [
            abs(float(r["meas_left_rpm"]) - float(r["meas_right_rpm"]))
            for r in whl_rows
            if r.get("cmd_left_pwm") == r.get("cmd_right_pwm")
            and r.get("meas_left_rpm") and r.get("meas_right_rpm")
        ]
        wdog = [float(r["watchdog_stop_ms"]) for r in whl_rows if r.get("watchdog_stop_ms")]
        summary["wheel"] = {
            "samples": len(whl_rows),
            "matched_pwm_lr_rpm_diff": mean_sd(asym) if asym else None,
            "watchdog_stop_ms": mean_sd(wdog) if wdog else None,
        }

    slam_rows = read_rows(in_dir / "slam_drift.csv")
    if slam_rows:
        pos_errs = [
            math.hypot(float(r["return_x_m"]) - float(r["start_x_m"]),
                       float(r["return_y_m"]) - float(r["start_y_m"])) * 100.0
            for r in slam_rows
            if r.get("start_x_m") and r.get("return_x_m")
        ]
        summary["slam"] = {
            "runs": len(slam_rows),
            "closure_err_cm": mean_sd(pos_errs) if pos_errs else None,
        }

    return summary


def cmd_selftest():
    """Synthetic self-check in a temp directory only (never saved to repo)."""
    with tempfile.TemporaryDirectory() as tmp:
        td = Path(tmp)
        cmd_init(td)
        with (td / "retrieval_trials.csv").open("a", newline="") as fh:
            w = csv.writer(fh)
            w.writerow([1, "ball", 1.5, 1, "", 2, 5, 3, 2, 4, 2, 18.0, 1.2, 2.0, "test"])
            w.writerow([2, "ball", 1.5, 0, "GRASP", 2, 6, 4, 3, 0, 0, 15.0, 3.5, "", "test"])
        out = cmd_summarize(td)
        assert out["retrieval"]["trials"] == 2
        assert out["retrieval"]["successes"] == 1
        print("[SELFTEST OK]", json.dumps(out))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("init")
    pi.add_argument("--out-dir", type=Path, required=True)
    ps = sub.add_parser("summarize")
    ps.add_argument("--in-dir", type=Path, required=True)
    sub.add_parser("selftest")
    args = p.parse_args()
    if args.cmd == "init":
        cmd_init(args.out_dir)
    elif args.cmd == "summarize":
        print(json.dumps(cmd_summarize(args.in_dir), indent=2))
    elif args.cmd == "selftest":
        cmd_selftest()


if __name__ == "__main__":
    main()
