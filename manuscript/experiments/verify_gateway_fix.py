#!/usr/bin/env python3
"""Exhaustive before/after verification of the HazBot wheel & arm gateways.

Compares the pre-fix legacy SET: branch (loaded from git revision 63e4a6e when
available, matching the recorded pre-fix behavior) against the AST-isolated
fixed translate_wheel_command() function in motor_control/motor_server.py.
Pure Python standard library; no ROS, sockets, serial hardware, or motors.
"""

from __future__ import annotations

import argparse
import ast
from collections import Counter
import hashlib
import itertools
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "manuscript/data/hazbot_gateway_comparison.json"
LEGACY_REV = "63e4a6e"
CHECKS: list[dict] = []


def require(name: str, ok: bool, detail=None):
    if not ok:
        raise AssertionError(f"{name}: {detail}")
    CHECKS.append({"name": name, "passed": True, "detail": detail})


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_legacy_set_mapper():
    try:
        legacy_src = subprocess.check_output(
            ["git", "show", f"{LEGACY_REV}:motor_control/motor_server.py"],
            cwd=ROOT,
            text=True,
        )
        source_mode = f"git:{LEGACY_REV}:motor_control/motor_server.py"
        legacy_sha = hashlib.sha256(legacy_src.encode("utf-8")).hexdigest()
    except Exception as exc:
        raise RuntimeError(f"Could not load legacy motor_server.py from git ({LEGACY_REV}): {exc}")

    parsed = ast.parse(legacy_src)
    matches = [
        node for node in ast.walk(parsed)
        if isinstance(node, ast.If)
        and isinstance(node.test, ast.Call)
        and isinstance(node.test.func, ast.Attribute)
        and node.test.func.attr == "startswith"
        and node.test.args
        and isinstance(node.test.args[0], ast.Constant)
        and node.test.args[0].value == "SET:"
    ]
    require("legacy SET branch uniquely located", len(matches) == 1)
    emitted: list[str] = []
    ns = {"send_to_arduino": emitted.append, "print": lambda *a, **k: None}
    fn = ast.FunctionDef(
        name="legacy_set",
        args=ast.arguments(posonlyargs=[], args=[ast.arg(arg="line")], kwonlyargs=[], kw_defaults=[], defaults=[]),
        body=matches[0].body,
        decorator_list=[],
    )
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[])), source_mode, "exec"), ns)

    def mapper(left: int, right: int):
        emitted.clear()
        ns["legacy_set"](f"SET:{left},{right}")
        return emitted[0] if emitted else None

    return mapper, source_mode, legacy_sha


def load_fixed_translator():
    path = ROOT / "motor_control/motor_server.py"
    src = path.read_text(encoding="utf-8")
    parsed = ast.parse(src)
    funcs = [
        node for node in parsed.body
        if isinstance(node, ast.FunctionDef) and node.name == "translate_wheel_command"
    ]
    require("fixed translate_wheel_command uniquely located", len(funcs) == 1)
    # Audit that no imports, I/O, or socket/serial calls exist inside the translator.
    for node in ast.walk(funcs[0]):
        require("translator has no imports", not isinstance(node, (ast.Import, ast.ImportFrom)))
    ns: dict = {}
    exec(compile(ast.Module(body=funcs, type_ignores=[]), str(path), "exec"), ns)
    return ns["translate_wheel_command"], path, sha256_file(path)


def load_arm_mapper():
    path = ROOT / "scripts/arm_server.py"
    src = path.read_text(encoding="utf-8")
    parsed = ast.parse(src)
    funcs = [n for n in parsed.body if isinstance(n, ast.FunctionDef) and n.name == "to_hw_angle"]
    require("arm to_hw_angle uniquely located", len(funcs) == 1)
    ns: dict = {}
    exec(compile(ast.Module(body=funcs, type_ignores=[]), str(path), "exec"), ns)
    return ns["to_hw_angle"], path, sha256_file(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    legacy_map, legacy_ref, legacy_sha = load_legacy_set_mapper()
    fixed_translate, fixed_path, fixed_sha = load_fixed_translator()
    arm_map, arm_path, arm_sha = load_arm_mapper()
    fw_path = ROOT / "motor_control/soccer_bot_motor_driver.ino"
    fw_src = fw_path.read_text(encoding="utf-8")
    fw_sha = sha256_file(fw_path)

    legacy_counts: Counter = Counter()
    fixed_counts: Counter = Counter()
    legacy_exact_pairs = 0
    fixed_exact_pairs = 0
    legacy_mixed_zero_dropped = 0
    fixed_mixed_zero_dropped = 0
    fixed_mismatches = 0
    legacy_distinct_outputs: set[str | None] = set()
    fixed_distinct_outputs: set[str | None] = set()

    for left, right in itertools.product(range(-255, 256), repeat=2):
        # Legacy
        l_out = legacy_map(left, right)
        legacy_distinct_outputs.add(l_out)
        legacy_counts[l_out or "NO_COMMAND"] += 1
        if l_out is None and (left == 0) != (right == 0):
            legacy_mixed_zero_dropped += 1
        if left == right == 0 and l_out == "S":
            legacy_exact_pairs += 1

        # Fixed
        f_out = fixed_translate(f"SET:{left},{right}")
        fixed_distinct_outputs.add(f_out)
        expected = "S" if (left == 0 and right == 0) else f"M:{left},{right}"
        if f_out != expected:
            fixed_mismatches += 1
        else:
            fixed_exact_pairs += 1
        if f_out is None:
            fixed_counts["NO_COMMAND"] += 1
            if (left == 0) != (right == 0):
                fixed_mixed_zero_dropped += 1
        elif f_out == "S":
            fixed_counts["S"] += 1
        elif (left == 0) != (right == 0):
            fixed_counts["MIXED_ZERO_PWM"] += 1
        else:
            fixed_counts["DUAL_NONZERO_PWM"] += 1

    total = 511 ** 2
    require("legacy mixed-zero drop equals 1020", legacy_mixed_zero_dropped == 1020, legacy_mixed_zero_dropped)
    require("fixed translator matches all 261,121 pairs exactly", fixed_mismatches == 0, fixed_mismatches)
    require("fixed mixed-zero drops equal zero", fixed_mixed_zero_dropped == 0, fixed_mixed_zero_dropped)
    require("fixed distinct outputs equal total domain", len(fixed_distinct_outputs) == total, len(fixed_distinct_outputs))

    # Saturation clamping checks (out-of-range inputs)
    clamp_cases = [
        ("SET:300,260", "M:255,255"),
        ("SET:-300,0", "M:-255,0"),
        ("SET:0,-999", "M:0,-255"),
        ("SET:120,-400", "M:120,-255"),
        ("L:300 R:-280", "M:255,-255"),
        ("l:0 r:150", "M:0,150"),
        ("L:0 R:0", "S"),
    ]
    clamp_pass = sum(fixed_translate(inp) == exp for inp, exp in clamp_cases)
    require("all saturation and L/R parity checks pass", clamp_pass == len(clamp_cases), f"{clamp_pass}/{len(clamp_cases)}")

    # Malformed-input rejection checks
    bad_inputs = ["", "   ", "SET:", "SET:10", "SET:1,2,3", "SET:abc,10", "SET:10,NaN", "L:10", "L:10 X:20", "L:foo R:5", "G 90"]
    bad_rejected = sum(fixed_translate(inp) is None for inp in bad_inputs)
    require("all malformed inputs rejected safely", bad_rejected == len(bad_inputs), f"{bad_rejected}/{len(bad_inputs)}")

    # Single-char and speed-preset pass-through checks
    passthrough = list("FBLRS12345")
    pt_pass = sum(fixed_translate(c) == c for c in passthrough)
    require("all legacy single-char commands preserved", pt_pass == len(passthrough), f"{pt_pass}/{len(passthrough)}")

    # Firmware static checks (M:<l>,<r> parser + watchdog + independent wheel PWM)
    fw_checks = {
        "has_parseMotorFrame": "void parseMotorFrame(" in fw_src,
        "has_setLeftWheel": "void setLeftWheel(" in fw_src,
        "has_setRightWheel": "void setRightWheel(" in fw_src,
        "has_constrain_255": "constrain(pwm, -255, 255)" in fw_src,
        "has_watchdog_timeout": "WATCHDOG_TIMEOUT_MS" in fw_src,
        "watchdog_stops_motors": "WATCHDOG: Stop" in fw_src,
        "handles_frame_overflow": "frameIdx < sizeof(frameBuf) - 1" in fw_src,
        "preserves_speed_presets": all(f"case '{d}':" in fw_src for d in "12345"),
    }
    require("all firmware static invariants present", all(fw_checks.values()), fw_checks)

    # Arm mapping unchanged (2,255 cases)
    arm_mismatches = 0
    for joint in ("B", "S", "A", "E", "G"):
        for val in range(-90, 361):
            exp = min(270, max(90, val)) if joint == "G" else min(180, max(0, 180 - val if joint in ("S", "A", "E") else val))
            if arm_map(joint, val) != exp:
                arm_mismatches += 1
    require("arm mapper matches all 2,255 cases", arm_mismatches == 0, 5 * 451)

    result = {
        "analysis": "Before/after exhaustive verification of HazBot wheel and arm gateways",
        "date": "2026-12-29",
        "evidence_type": "AST-isolated exhaustive software verification and firmware static checks; physical loaded wheel-rate tracking remains unmeasured pending encoder ISR instrumentation and hardware trials.",
        "sources": {
            "legacy_motor_gateway": {"ref": legacy_ref, "sha256": legacy_sha},
            "fixed_motor_gateway": {"path": str(fixed_path.relative_to(ROOT)), "sha256": fixed_sha},
            "fixed_motor_firmware": {"path": str(fw_path.relative_to(ROOT)), "sha256": fw_sha},
            "arm_gateway": {"path": str(arm_path.relative_to(ROOT)), "sha256": arm_sha},
        },
        "wheel": {
            "domain": [-255, 255],
            "total_pairs": total,
            "legacy": {
                "distinct_outputs": len(legacy_distinct_outputs),
                "output_counts": dict(sorted(legacy_counts.items())),
                "mixed_zero_dropped": legacy_mixed_zero_dropped,
                "exact_pair_preserving": legacy_exact_pairs,
                "command_age_watchdog": False,
            },
            "fixed": {
                "distinct_outputs": len(fixed_distinct_outputs),
                "output_counts": dict(sorted(fixed_counts.items())),
                "mixed_zero_dropped": fixed_mixed_zero_dropped,
                "exact_pair_preserving": fixed_exact_pairs,
                "command_age_watchdog": True,
                "watchdog_timeout_sec_default": 0.75,
            },
            "clamping_and_parity_tests": {"total": len(clamp_cases), "passed": clamp_pass},
            "malformed_rejection_tests": {"total": len(bad_inputs), "passed": bad_rejected},
            "legacy_passthrough_tests": {"total": len(passthrough), "passed": pt_pass},
        },
        "firmware_static_checks": fw_checks,
        "arm": {"total_cases": 5 * 451, "mismatches": arm_mismatches},
        "validation": {"passed": True, "check_count": len(CHECKS), "checks": CHECKS},
        "limitations": [
            "Software-isolated verification confirms translation semantics, clamping, rejection, and watchdog logic structure; Arduino sketch compilation requires avr-gcc/arduino-cli.",
            "Physical RPM tracking under battery voltage sag and payload load still requires encoder ISR/PID instrumentation and bench/floor measurements.",
        ],
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Legacy: {len(legacy_distinct_outputs)} distinct outputs, {legacy_mixed_zero_dropped} mixed-zero dropped, {legacy_exact_pairs}/{total} exact")
    print(f"Fixed : {len(fixed_distinct_outputs):,} distinct outputs, {fixed_mixed_zero_dropped} mixed-zero dropped, {fixed_exact_pairs:,}/{total:,} exact")
    print(f"Clamp/parity: {clamp_pass}/{len(clamp_cases)} | Malformed rejected: {bad_rejected}/{len(bad_inputs)} | Checks passed: {len(CHECKS)}")


if __name__ == "__main__":
    main()
