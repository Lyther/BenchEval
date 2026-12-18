# Execution Roadmap

This document tracks BenchEval's current shipped baseline, live proof ledger, retained acceptance cases, and open work. Completed historical milestones (`X0`–`X5`, `CF1`–`CF3`, `SEC1`, `M-OC1`, `SV0`–`SV2`) live in git history.

## Current baseline

- **Merged on `main` (`83a0bf5`):** `SV0`–`SV2` score validity (`PR #30`), `M-OC1` operator clarity (`PR #22`), `M-AP1` anti-pollution pilot (`PR #27`), config-first bindings (`CF1`–`CF3`), and loopback NiceGUI console (`bencheval ui`).
- **Stacked Round 8 remediation and `C1`/`C2` refactors (ready for PR):**
  - Core correctness (`fix/round8-core-correctness`): BFCL category aggregates refused in binary compare/`pass^k`/generic pass rate, safe CLI output aliasing & atomic writes, colon-preserving HLE `api_model` resolution, per-slot failure log isolation, fail-closed unreadable private bundle refs, process-group timeout termination + monotonic run-budget clamping, fail-closed duplicate catalog IDs, isolated pilot preflight test.
  - Diagnostic variants & docs (`fix/round8-variants-and-docs`): `public_possible` contamination labeling, CyberMetric semantic IPv6 exclusion (`cybermetric-33f7c21cab97aaa0`) & `optperm` self-reference exclusion while preserving surviving `nota-v1` arms, order/replay-invariant arm preparation and unrounded `exact_binomial_p`.
  - Structural cleanup (`refactor/prepared-evidence-population`): `PreparedEvidencePopulation` (`C1`, report dedup `8 -> 1`, registration JSONL parse `4 -> 1` without pre-deduplication) and shared CLI/Console report & comparison executors (`C2`).
- **Catalog state:** 11 catalog rows, 5 executable (`terminal-bench`, `gpqa-diamond`, `hle`, `bfcl-v4`, `cybermetric-500`), 3 diagnostic-only (`bfcl-v4-live`, `bfcl-v4-tool-order-v1`, `swe-bench-verified`), 3 pending (`swe-bench-pro`, `cybergym`, `exploitgym`), 41 models, 2 admitted runtimes (`claude-code`, `codex-cli`), 0 admitted agents (`terminus-2` draft, `momo` scaffold), 1 admitted provider (`bytellm`; `ollama-cloud` draft since subscription cancellation on 2026-10-18).

## Live proof ledger

| Benchmark | Tier 0 | Tier 1 live anchor | Tier 2 status | Scope note |
| --- | --- | --- | --- | --- |
| `terminal-bench` | Executable | `fix-git` (`tier1-one`): `claude-code` 2.1.235 `run-20261130-072340-564385-8f9648b3` (reward `1.0`), `codex-cli` 0.148.0 `run-20261130-081413-964707-5fecfe16` (reward `1.0`); August proofs `4f43e296`, `aa08dd1d`; cleanup replay `facd93a7` | Approved route-scoped (`bytellm` x `claude-code`/`codex-cli`) | `fix-git` smoke only; `terminus-2` stays `draft` |
| `gpqa-diamond` | Executable | `smoke` (2 unique x 4 epochs): `run-20260825-160511-036214-304c2cee` (`sha256:aa19d02b…ff0eda`, 8/8), refresh `run-20261130-072224-911348-f5268d54`, cleanup replay `7ace1b73` | Approved route-scoped (Inspect on `bytellm`) | Keep 2-unique x 4-epoch bound attached |
| `hle` | Executable | `smoke` (2 samples): `run-20260826-135512-189732-203685b9` (`sha256:4be3b7cd…f4b62b`, official 0/2, cleanup success), clean-host `run-20260909-073706-188201-02ec6d7d` | Approved route-scoped (CAIS + judge on `bytellm`) | 2-sample smoke bound attached; see open HLE judge route item below |
| `bfcl-v4` | Executable | `smoke-5` `run-20260824-045622-854659-a46ae44d`, refresh `run-20260826-083403-019994-e449daac` (`sha256:8323f916…0c38bc`), clean-host `run-20260909-054622-852393-b3c7eefe`, plus 200-case canonical cohorts | Approved route-scoped (`bfcl-eval` allowlist on `bytellm`) | Cleanup replay `not-applicable` |
| `cybermetric-500` | Executable | `smoke-5` `run-20261130-101652-173021-acd16972` (`gemini-3-flash-preview` / `bytellm`, 5/5, proof `sha256:3c565889…871b0b`) | Not claimed (Tier 0 / Tier 1 narrow admission) | Local `cybermetric-evaluator-v1` (`verifier_integrity_label: bencheval`); keep `smoke-5` vs `cybermetric-500-v1` explicit |

Run IDs locate evidence on the operator host (`dev-box-cpu`); exported `private_proof_v1` directories are portable by digest. Detailed Tier-2 ledgers live in `docs/context/tier2/`.

## Retained offline acceptance cases

Five private proofs on `dev-box-cpu` (`BenchEval-r5/results/proofs/sha256/`) serve as offline regression checks for native-unit reporting, comparison refusal, and `proof explain`:

| Case | Inventory SHA-256 | Expected offline behavior |
| --- | --- | --- |
| HLE A | `b3260e8b17d46ec4da9a848270df2aa69bcf0d59ef94f8cedd81b6dc48601b77` | `1/2 judgments (50.00%)`, whole slice failed, `proof explain` verified (post-artifact calibration exception) |
| HLE B | `4be3b7cdfb9f06b5eef96929dface503ea68cdbd5b3652126fdaf939e9f4b62b` | `0/2 judgments (0.00%)`, whole slice failed, `proof explain` verified |
| HLE C | `4a00ff6e057d0da347366179587d991e5a9a3a8feea6f96e73be47da3fa6c80e` | Prelaunch drift on 2 planned slots, score unavailable, `proof explain` returns `unavailable` |
| HLE D | `85c59dce2e1ebcbe5decd7cd625a72216382a00a1812b07f6ecbf30e9f9b079b` | Second prelaunch failure proof, score unavailable |
| GPQA | `a8f17d90cd44dea3f6a032f7db406ec8061f878626c8b2a7615552fe4c6da2f8` | `8/8 scored samples (100.00%)` (2 unique x 4 epochs), `compare` and `proof explain` refused |

## Open operational items

1. **HLE judge route update (live capture blocker for `SV2.1`).** `config/slices/hle-smoke.yaml` pins `judge_model_id: gpt-5.3-chat-2026-03-03`, while ByteLLM on `dev-box-cpu` serves undated `gpt-5.3-chat` (`HTTP 400` on the dated ID). Re-pin the slice explicitly or restore the dated route alias before running a live post-`SV2.1` HLE smoke capture.
2. **GPQA offline `proof explain`.** `bencheval proof explain` currently covers HLE only. Extend it to GPQA only once exact item-and-epoch Inspect log replay is specified and locked.

## Conditional research tracks (unscheduled)

Run these only when an answer would change a concrete operator decision. Keep analyses outside production scorers and set a pre-run token/cost estimate before any paid call.

- **`SV-R1` · External item-quality sensitivity.** Reconcile retained HLE or GPQA runs offline against pinned external audits (such as HLE-Verified or GPQA-Diamond-Clean) with bound source hashes, keeping exclusions separate from native scores.
- **`SV-R2` · Detector calibration.** Measure sensitivity and false-positive rates of contamination probes against randomized exposure controls (such as CleanScore Study 9) before trusting any diagnostic flag.
- **`SV-R3` · Controlled mechanism checks.** Test one isolated intervention at a time (budget change, compatible upstream regrade, or matched runtime access) on a fixed cohort while retaining the original proof.

## Explicitly deferred

- **`BFCL X6.4` paid repeat campaign:** deferred unless detecting an 8-point excess flip rate would change an operational decision (protocol frozen in [bfcl-repeat-protocol.md](context/bfcl-repeat-protocol.md)).
- **Catalog promotions:** `swe-bench-verified` stays diagnostic-only; `terminus-2` stays `draft` until a ByteLLM workflow needs it; `momo` stays `scaffold`; `swe-bench-pro`, `cybergym`, and `exploitgym` stay pending.
- **Broader structural cleanups (`C3`–`C6`) and console `U3`/`U4` expansion:** deferred unless a demonstrated defect requires a targeted slice.
- **Closed research campaigns:** `MC3.x` math calibration and September BFCL mitigation research are closed (see [docs/context/README.md](context/README.md) for git-history pointers).
