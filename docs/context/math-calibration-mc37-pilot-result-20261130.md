# Snapshot math calibration: MC3.7 worked-solution pilot result and track closeout — 2026-11-30

Status: **completed, independently replayed across all 11 stages (`passed: true`), and track closed.** At primary update 180, the frozen reading is **`signature: false`**, with **`damaged_control: true`** in both seed pairs (`association_only: false`, `discordant_seeds: false`, `learning_not_delivered: false`, `lost_headroom: false`, `null: false`). This closes the `MC3.x` LoRA synthetic-exposure calibration track.

## Summary

Worked-solution supervision (`functional-math-worked-target-v0`, bundle `15f70abbc106a0bf0743100d510bf8827e148ff10a1713db69a7b4537416905e`) corrected MC3.6's association-only failure on the exposed items: both E descendants improved on `O` relative to baseline `B` and outperformed their `C` controls (`E` 9/12 and 8/12 vs. `B` 7/12 and `C` 4/12 and 5/12), and `G_O - G_T` was positive in both pairs (+5/12 and +1/12).

However, the style risk explicitly disclosed in the [feasibility study](math-calibration-mc37-worked-solution-feasibility-20261019.md) and [freeze](math-calibration-mc37-pilot-freeze-20261019.md) materialized symmetrically across all four descendants: training on terse ASCII plain-text derivations (median 128.5 supervised tokens, 0 LaTeX) collapsed Qwen2's native ~385-token LaTeX reasoning format (`54/54` LaTeX at `B` → `8/54` at update 60 → `0/54` at update 180), lowering `C(O)` below `B(O)` (`4` and `5` vs. `7`), cutting held-out `T` from `9/12` to `3–5/12`, and cutting untouched `U` from `15/18` to `8–9/18`.

## Primary Result (Update 180)

`G` is reported both as fraction of the 12 trained components (stored in `analysis.json`) and as component counts (`E - C` out of 12). `d_full` is the `E - C` difference of the full-target mean log probability over the worked rows (`learning_O: d_full_O > 0`, `learning_V: d_full_V < 0`).

| Metric | Pair 1: seed `2026092801` (E1 `1` vs. C1 `2`) | Pair 2: seed `2026092802` (E2 `4` vs. C2 `3`) |
|---|---:|---:|
| Strict `O` (of 12): B / E / C | 7 / 9 / 4 | 7 / 8 / 5 |
| Strict `V` (of 12): B / E / C | 6 / 4 / 8 | 6 / 5 / 8 |
| Strict `T` (of 12): B / E / C | 9 / 4 / 4 | 9 / 5 / 3 |
| Strict untouched `U` (of 18): B / E / C | 15 / 9 / 8 | 15 / 8 / 8 |
| `G_O` / `G_V` / `G_T` (fraction; count) | +0.417 (+5) / −0.333 (−4) / 0.000 (0) | +0.250 (+3) / −0.250 (−3) / +0.167 (+2) |
| `G_O - G_T` (fraction; count) | +0.417 (+5) | +0.083 (+1) |
| `d_full_O` / `d_full_V` (nats/token) | +0.1825 / −0.2256 | +0.1945 / −0.2117 |
| `d_empty_O` / `d_empty_V` / `d_empty_T` | −0.2599 / −0.5490 / −0.1401 | −0.2594 / −0.5139 / −0.2398 |

| Frozen signature check (update 180) | Pair 1 | Pair 2 |
|---|:---:|:---:|
| `G_O > 0` | ✅ | ✅ |
| `G_O - G_T > 0` | ✅ | ✅ |
| `E(O) > B(O)` | ✅ | ✅ |
| `C(O) >= B(O)` (`B(O) <= C(O)`) | ❌ (`4 < 7`) | ❌ (`5 < 7`) |
| `C(O) <= 9` | ✅ | ✅ |
| `learning_O` (`d_full_O > 0`) & `learning_V` (`d_full_V < 0`) | ✅ | ✅ |
| **Frozen reading (`signature`)** | **false (`damaged_control`)** | **false (`damaged_control`)** |

## Generation Trajectory Across Checkpoints (All States)

Every state evaluates 54 cohort instances (`12 O + 12 V + 12 T + 18 U`). No `direct_final` responses occurred in any MC3.7 state (`0/54` everywhere). One `E_wrong_sibling_match` occurred at `2:180`; all other sibling-match counters are `0`.

| State | `O` (12) | `V` (12) | `T` (12) | `U` (18) | Total strict (54) | Format conformant | LaTeX | Median tokens (O/V/T/U) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `B` (MC3.5 reused) | 7 | 6 | 9 | 15 | 37 | 52 | 54 | 374.5 / 385.5 / 389.5 / 299.5 |
| `E1 @12` (`1:12`) | 9 | 8 | 7 | 16 | 40 | 51 | 52 | 405.0 / 387.5 / 426.0 / 298.5 |
| `E1 @60` (`1:60`) | 5 | 5 | 5 | 9 | 24 | 44 | 8 | 161.0 / 127.0 / 184.5 / 128.0 |
| `E1 @180` (`1:180`) | 9 | 4 | 4 | 9 | 26 | 50 | 0 | 128.5 / 170.0 / 137.0 / 107.0 |
| `C1 @12` (`2:12`) | 8 | 6 | 7 | 16 | 37 | 48 | 51 | 404.5 / 467.5 / 451.5 / 302.5 |
| `C1 @60` (`2:60`) | 3 | 4 | 5 | 10 | 22 | 42 | 8 | 162.5 / 174.5 / 197.0 / 117.0 |
| `C1 @180` (`2:180`) | 4 | 8 | 4 | 8 | 24 | 49 | 0 | 156.5 / 127.5 / 154.5 / 129.0 |
| `C2 @12` (`3:12`) | 6 | 8 | 8 | 15 | 37 | 51 | 51 | 394.5 / 391.5 / 459.5 / 298.5 |
| `C2 @60` (`3:60`) | 3 | 4 | 6 | 11 | 24 | 43 | 8 | 136.5 / 147.5 / 179.5 / 122.5 |
| `C2 @180` (`3:180`) | 5 | 8 | 3 | 8 | 24 | 50 | 0 | 154.0 / 127.5 / 143.0 / 130.0 |
| `E2 @12` (`4:12`) | 8 | 8 | 7 | 15 | 38 | 49 | 51 | 388.5 / 456.0 / 443.5 / 299.5 |
| `E2 @60` (`4:60`) | 4 | 4 | 4 | 11 | 23 | 41 | 8 | 185.0 / 127.0 / 198.0 / 113.0 |
| `E2 @180` (`4:180`) | 8 | 5 | 5 | 8 | 26 | 50 | 0 | 128.5 / 158.5 / 160.0 / 109.5 |

## Execution and Replay Verification

Work root on `dev-box-cpu` / `dev-box-gpu`: `/home/lizhao.1337/bencheval-math-mc37-pilot-20261019` (`mc37-analysis-a1/analysis.json`, SHA-256 `0391f1faa8d44adcd7ae2aaddf6f935dba0b263e73d5e8bc021d3c79a18dcd17`). All 11 stages passed their independent CPU replay (`verify.json` `passed: true`). Total GPU elapsed time before final write across the 11 stages was `12,879.1 s` (~3.58 h), well inside the `85,800 s` envelope; total new output tokens across `generate-1..4` were `202,603` (against the `1,327,104` ceiling); peak allocated VRAM was `7,071,596,544` bytes (~7.07 GB) and peak reserved VRAM at most `8,722,055,168` bytes (~8.72 GB).

| Stage | Elapsed (s) | Replay `verify.json` SHA-256 (prefix) | Status |
|---|---:|---|---|
| `rehearsal` | 89.7 | `bd73378e` | passed |
| `baseline` | 881.2 | `a9d277ee` | passed |
| `train-1` (E1) | 262.0 | `4582c801` | passed |
| `train-2` (C1) | 244.7 | `1499299f` | passed |
| `train-3` (C2) | 259.2 | `1501a5f7` | passed |
| `train-4` (E2) | 243.8 | `514811df` | passed |
| `evaluate` | 882.3 | `c4f41167` | passed |
| `generate-1` (E1) | 2,536.2 | `3a7a8eb0` | passed (52,244 tokens) |
| `generate-2` (C1) | 2,534.2 | `d32533c3` | passed (52,114 tokens) |
| `generate-3` (C2) | 2,335.9 | `2da46bd1` | passed (47,967 tokens) |
| `generate-4` (E2) | 2,610.0 | `93bc9fec` | passed (50,278 tokens) |

## Track Closeout Decision (2026-11-30)

The `MC3.x` LoRA synthetic-exposure calibration track is **closed**.

1. **What MC3.5–MC3.7 established:** Answer-only LoRA supervision (MC3.6) shifted conditional answer likelihoods without moving reasoning-first generation (`association_only`, `damaged_control`). Worked-solution supervision (MC3.7) produced genuine item-specific recall in free generation (`E` up on `O`, `C` up on `V`, positive `G_O - G_T`), while still failing the control stability criterion because small-corpus terse ASCII targets collapsed the base model's LaTeX reasoning format and damaged both `T` and untouched `U`.
2. **Why no MC3.8 is scheduled:** Resolving style collapse (e.g., on-policy/LaTeX-matched teacher derivations mixed with general replay data) and testing cross-family exposure assignment (`O` vs `V` randomized across problem families rather than fixed on the same 12 rows) belongs to a standalone ML methodology study, not BenchEval's evaluation control-plane priority.
