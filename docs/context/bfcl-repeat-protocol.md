# BFCL Tool-Order Repeat Protocol & Specification

Design and implementation specification for `src/bencheval/exposure_protocol.py` and `src/bencheval/exposure_repeat.py` (`X6.1`–`X6.3` implemented and verified offline; paid execution `X6.4` remains **deferred** unless detecting an 8-point excess flip rate would change an operational decision).

## Research question

On a fixed BFCL cohort and one confirmed serving configuration (`gpt-5.2-2025-12-11-FC` on `bytellm`), does a fixed tool-order rotation produce excess case-level disagreement over an unchanged-repeat control? A positive result supports retaining a repeat-adjusted sensitivity view; it never yields a model ranking, a decontaminated score, or a clean-model verdict.

## Frozen design parameters (`X6.1`–`X6.2`)

| Parameter | Frozen value |
| --- | --- |
| Population | 400 cases (`200 multiple` + `200 parallel_multiple`, `config/studies/bfcl-tool-order-repeat-400-v1.yaml`), separately versioned so historical 200-case locks remain byte-identical |
| Blocking | 40 blocks of 10 cases, stratum-balanced via deterministic hash-ranking with a `blocking_seed` distinct from the cohort/treatment seed (`bencheval-bfcl-tool-order-v1`) |
| Rounds & arms | 1 round; 3 fresh logical arms per block: **A** (canonical anchor, slot 1), **B** (fixed tool-order treatment), **C** (independent canonical repeat) |
| Runs | 120 ordinary BenchEval runs (`1,200` logical case attempts), one `private_proof_v1` per run; A and C must carry distinct run and proof IDs |
| Slot randomization | Uniform balanced draw assigning half the blocks `A -> B -> C` (`z_j = +1`) and half `A -> C -> B` (`z_j = -1`), frozen once before execution |
| Effect target & alpha | Planning effect `+8` percentage points (two-sided `alpha = 0.05`; the initial `+5`-point target is recorded as unmet because no affordable shape reaches 80% power) |
| Failure policy | Strict `native_eligible_only`: any timeout, provider/runner error, missing/duplicate ID, binding drift, or missing proof invalidates the primary population and stops further block scheduling |

## Estimand, exact randomization test, and interval

For each valid triple `(A_i, B_i, C_i)` sharing anchor `A_i`:

- Let `V_i = 1[A_i != B_i]`, `R_i = 1[A_i != C_i]`, and `D_i = V_i - R_i`. Reports emit `v_count`, `r_count`, `mean_d`, and all eight A/B/C cells.
- Within block `j`, let `e_j` be the count of anchor disagreements in chronological slot 2 minus slot 3. The observed test statistic is `T(z) = sum_j (z_j * e_j) = 2 * sum(selected e_j) - sum(all e_j)`.
- **Exact counting (`reference_method = "exact-counting"`).** Rather than sampling or enumerating all `C(40, 20) = 137,846,528,820` balanced allocations, `exposure_repeat.py` counts exact integer subset-sum multiplicities via dynamic programming (`0.7–14 ms`). The two-sided p-value is the plain exact fraction `at_or_beyond / allocation_space_size` with no `+1` correction and no Monte Carlo seed.
- **Tested null vs estimand.** The randomization test is exact for the sharp null (no order effect on any case); exactness under the sharp null does not prove validity for a heterogeneous zero-average-effect null.
- **Block t-interval.** Computed on observable block estimates `b_j = z_j * e_j / (per_block * rounds)` with `ddof = 1` and `t(0.975, B - 1) * sd / sqrt(B)` (in percentage points; zero-variance cohorts return `degenerate=True`, half-width `0`). Reports must carry the exact precision wording: five points is a median planning half-width in the evaluated scenarios, not a promise about the interval produced; an imprecise or nonsignificant result is inconclusive and never authorizes replacement attempts.

## Module, CLI, and lock contracts

- **`exposure_protocol.py`:** cohort binding, `BlockPartition`, balanced `ProtocolSchedule`, frozen `ProtocolManifest`, and `exposure-protocol-lock-v1` lock generation/verification. Existing two-proof `exposure-study-lock-v1` files remain untouched and byte-identical.
- **`exposure_repeat.py`:** `RepeatEstimand`, exact-counting `RandomizationResult`, and `BlockInterval`.
- **CLI:**
  ```bash
  uv run bencheval study protocol bfcl-tool-order-repeat-400-v1 --blocking-seed <seed> --output <record.json>
  uv run bencheval study protocol-verify --lock <lock.json> --proofs <proofs-dir> [--output <report.json>]
  ```
- **Offline verification:** `exposure-protocol-lock-v1` binds manifest, partition, schedule, all 120 `ArmRunRef` proof IDs, and the full report payload/digest so `protocol-verify` reproduces the exact report from copied proofs without the source checkout. Concatenated pseudo-proofs, shared A/C proofs, tampered schedules, or missing slots fail closed. Contract suites: `tests/specs/test_exposure_protocol_contracts.py` and `tests/specs/test_exposure_repeat_analysis_contracts.py`.
