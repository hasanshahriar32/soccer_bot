# HazBot — ICEEICT 2027 Camera-Ready Readiness (Paper ID 2491)

Updated: **2026-12-31** (Phase 1 deadline: **01 January 2027**).

## Submission package

- Revised anonymous manuscript (6 A4 pages, 0.57 MB, 16 verified DOI-complete refs, 6 full-width figures, 5 tables): `HazBot_IEEE_Anonymous.pdf`
- Point-by-point Response to Reviewers (Paper ID 2491): `Response_to_Reviewers_ICEEICT2027_Paper2491.pdf` (and `.tex` source)
- Clean Overleaf source archive: `HazBot_IEEE_Overleaf.zip`
- Complete bibliography DOCX (`[1]`–`[16]`, clickable DOIs/URLs): `HazBot_Bibliography_ICEEICT2027_Paper2491.docx`
- Mechanical check report: `format_report.json`

## Key technical revisions completed

1. **Wheel-gateway & firmware defect fixed (`motor_control/motor_server.py`, `motor_control/soccer_bot_motor_driver.ino`):** Replaced direction-only `SET:` translation with magnitude-preserving `M:<l>,<r>\n` framing, strict integer parsing (`parseStrictInt`), clamping to `[-255, 255]`, explicit stop pass-through, malformed-input rejection, and a 0.75 s command-age watchdog. Verified exhaustively offline across all 261,121 input pairs in Python (`1,020 → 0` dropped mixed-zero; `1 → 261,121` exact pairs; `326/326` checks) AND by compiling the verbatim Arduino sketch with `g++ -std=c++17 -Wall -Wextra -Werror` (`test_motor_firmware_host.cpp`: `261,121/261,121` frames, `5/5` clamps, `8/8` bad/overflow safe stops, `25/25` presets, watchdog stops at `751 ms`).
2. **Closed-loop product-automaton verification (`manuscript/experiments/verify_hazbot_temporal.py`):** Replaced single-step table checking with a nondeterministic plant/gateway/coordinator model (delayed braking, arm transit, causal grip state, discrete age buckets, link dropout, Tarjan SCC analysis, and 6 orthogonal fault mutations M1–M6). Fixed model: 594 states, 61,040 transitions, 0 violations, 0 deadlocks; all 6 mutations caught in 2–4 steps (`M1=1,696`, `M2=2,208 [S5 only]`, `M3=3,840`, `M4=528`, `M5=264`, `M6=512`; `16/16` checks).
3. **Confirmed hardware, datasheet envelopes, & co-researcher artifacts:** Updated to **Raspberry Pi 3B** (streaming to laptop, opt. onboard TFLite), **2.41 kg** mass, **L293D** motor driver, and 3 isolated rails (`3×4 V`, `2,000 mAh`, `10,000 mAh`) with 80%–90% datasheet bounds. Integrated verified `test_first_map.pgm` coverage (`82×83`, `2.13%/22.85%/75.02%`), co-researcher `11,718`-image dataset audit (`0` bad val/test, weights still absent), `n=4` external HUD snapshots (`0.2–1.1 FPS`, `1 TP/3 TN`, not general accuracy), and `4`-vs.-`2` thread-count reconciliation (`hazbot_co_researcher_audit.json`).
4. **Formatting, size, figures, & references:** Reduced PDF from `3,040,304` bytes (>3 MB!) to ~`566 KB` (`566,416` bytes, `0.57 MB`) via DCTDecode photo optimization (250 DPI, vector callouts intact); compacted Fig. 1 horizontally (`7.1×2.80 in`, 100% full width), fixed Fig. 4 inset `200 / x (mm)` spacing and Fig. 5(b) `M1: Stop != stopped` glyph, added formal `S1–S5`, Eq. (6) constants, and strict `Fig. 1–6` / `Table I–V` citation order, with **16 verified, DOI-complete IEEE references** (`twist_mux` pinned to `a8225e2d9b`).

## Author action items before CMT upload (Jan 1, 2027)

- Review and approve the manuscript, code fixes, bibliography, and Response to Reviewers PDF.
- Confirm the **Acknowledgment** LLM disclosure wording accurately reflects the authors' workflow and verify compliance with ICEEICT 2027's policy.
- Run **IEEE PDF eXpress** (free service at `https://ieee-pdf-express.org/`, Conference ID: **`72922X`**) and verify similarity score (<30% overall, <3% single source).
- Complete **IEEE eCF** copyright form and confirm registration.
- Keep `Anonymous Authors` for Phase 1 review; after Phase 2 final acceptance (Jan 3, 2027), uncomment the author block in `manuscript/main.tex` and recompile.
- Optionally run physical hardware trials with `scripts/run_hazbot_trial_logger.py` if robot access becomes available.
