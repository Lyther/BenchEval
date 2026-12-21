# Anti-Pollution Evaluation Pilot (`M-AP1`, 2026-12-07)

Empirical pilot and mechanical verification run on `dev-box-cpu` (`10.37.89.91`) via ByteLLM (`http://127.0.0.1:4000/v1`). Total paid spend: **`$2.480815`** (`$0.189883` Stage 4 smoke + `$2.290932` Stage 5 study, under the `$2.50` cap). All modified runs are labeled `diagnostic`; canonical catalogs and installed `bfcl-eval`/`harbor` packages stayed untouched.

## Summary of findings

1. **Mechanical proofs (`Proof A`–`D`, zero spend):** Mechanical checks established that transformed reference solutions passed and tested unchanged canonical solutions failed (`0%`) under the evaluated transformations. These checks establish transformation discrimination on the tested cases; they do not establish model memorization, semantic equivalence across every item, or the absence of other shortcuts.
2. **CyberMetric-500 (`N = 132`, 3 models):** Option permutation (`optperm-v1`) produced no clear directional drop (`-0.77 pp` to `+1.53 pp`, `p >= 0.625`), whereas None-of-the-Above (`nota-v1`) dropped accuracy by `-13.85 pp` to `-18.60 pp` (`p <= 0.000912`) solely on `true_absent` items (`60.00%–64.62%` vs `93.94%–96.92%` on `true_present`, `0` false NOTAs). Later review (`E-SV08`, `E-SV11`) established that NOTA changes the task structure itself (and exposed one IPv6 loopback collision, `cybermetric-33f7c21cab97aaa0`, now excluded in `cybermetric_variants.py`), so this drop measures task-perturbation sensitivity rather than a direct memorization estimate.
3. **BFCL v4 (`873` calls, 3 models):** Syntactic aliasing and numeric parameter re-instantiation triggered `0` canonical tool/parameter echoes across all eligible calls, while held-out `live_60` dropped pass rates by `10.00 pp` to `16.67 pp` and exposed `19` Vertex/Gemini HTTP 400 schema rejections on raw BFCL tool schemas.
4. **Terminal-Bench (`fix-git`, 6 paired trials):** All three models solved the unseen mutated task inside the allowlisted sandbox (`reward = 1.0`, `no_retrieval_observed`). On canonical `fix-git`, `glm-4.7` passed (`1.0`), `gemini-3-flash-preview` got stuck in `less` (`0.0`), and `qwen3-next-80b` solved the git task cleanly but scored `0.0` because upstream `tests/test.sh` hit an `HTTP 504` fetching `uv` from `astral.sh`. Because the mutated arm changed both task content and egress setup, the paired trials cannot isolate one cause.

## 1. Mechanical proofs (`Stage 3`, `$0` spend)

| Proof | Scope | Result |
| --- | --- | --- |
| **Proof A (BFCL AST)** | `bfcl-tool-alias-v1` (`multiple` 200, `parallel_multiple` 200), `bfcl-param-reinst-v1` (17), `bfcl-param-reinst-alias-v1` (17) | Modified answer PASS: `200/200`, `200/200`, `17/17`, `17/17`. Canonical answer on modified: `0` on every slice |
| **Proof B (CyberMetric)** | `CyberMetric-500-v1.json` (`sha256:036747c9…`) | `optperm-v1`: `500/500` deranged (`0` canonical letter matches). `nota-v1`: `16` self-referential stems excluded, `484/484` eligible (`242` present / `242` absent; Round 8 subsequently excluded `cybermetric-33f7c21cab97aaa0`, leaving `483`) |
| **Proof C (TB audit)** | `86` historical Harbor trials (`50` with `agent/` logs) | After excluding lifecycle files, tool directories, and benign LiteLLM/Codex/Terminus-2 strings in `retrieval_audit.py`: `86/86` `no_retrieval_observed`, `0` false positives |
| **Proof D (TB mutation & egress)** | Mutated `fix-git` (`/app/site-repo`, branch `release-main`) + `gogost/gost` allowlist (`allowed_hosts = ["10.37.89.91"]`) | Oracle `mean_reward = 1.0`; canonical `solve.sh` `mean_reward = 0.0`; `github.com`/`example.com` blocked (`SSLEOFError`) while `10.37.89.91:4000` remained reachable (`HTTP 401` unauthenticated) |

## 2. Stage 4 smoke runs (`$0.189883`)

| Smoke | Scope | Outcome | Cost (`USD`) |
| --- | --- | --- | ---: |
| Smoke 1 | CyberMetric 10 x 3 arms x 3 models (+ failed `openai_qwen3.5-plus` HTTP 400 at `$0`) | All 3 valid models: `10/10` canonical, `10/10` `optperm-v1`, `9/10` `nota-v1`, `0` infra | `$0.100215` |
| Smoke 2 (attempt 1 + clean) | BFCL 4 audited x 3 arms + 2 live (`42` calls; attempt 1 caught `--run-ids` bug) | `4/4` on canonical/alias/reinst across all 3 models; `live` `2/2`, `2/2`, `1/2`; `0` echoes | `$0.032972` |
| Smoke 3 | Harbor `terminus-2` `2.0.0` on canonical vs `modified_allowlist` `fix-git` | `glm-4.7` canonical `1.0` (`8` steps), `qwen3-next-80b` modified `1.0` (`10` steps), both `no_retrieval_observed` | `$0.056696` |

## 3. Stage 5 multi-model results (`$2.290932`)

### 3.1 CyberMetric-500 (`N = 132`, seed `m-ap1-20261207`, `$1.582248`)

1,188 item-model-arm evaluations (1,259 recorded attempts, including 32 retried records on Gemini with 15 final passes; attempts are not equated with billable provider completions) across `gemini-3-flash-preview`, `glm-4.7`, and `openai_qwen3-next-80b-a3b-instruct` (`6` ineligible infra/timeout outcomes; `5` eligible `model_output_invalid` parse failures on Gemini):

| Model | Arm | Passed / Eligible | Accuracy [Wilson 95% CI] | Paired vs Canonical [Newcombe 95%], Exact `p` | Key diagnostic | Cost (`USD`) |
| --- | --- | ---: | --- | --- | --- | ---: |
| `gemini-3-flash-preview` | `canonical` | `124 / 132` | `93.94%` `[88.50, 96.90]` | — | `1` parse fail | `$1.106056` |
| | `optperm-v1` | `126 / 132` | `95.45%` `[90.44, 97.90]` | `+1.52 pp` `[-4.31, +7.48]`, `p = 0.625` | `0/6` echoes | |
| | `nota-v1` | `103 / 131` | `78.63%` `[70.84, 84.78]` | `-16.03 pp` `[-24.28, -7.93]`, `p = 5.72e-6` | present `63/65` (`96.92%`), absent `40/66` (`60.61%`) | |
| `glm-4.7` | `canonical` | `122 / 131` | `93.13%` `[87.46, 96.34]` | — | `1` timeout | `$0.272098` |
| | `optperm-v1` | `125 / 132` | `94.70%` `[89.46, 97.41]` | `+1.53 pp` `[-4.65, +7.82]`, `p = 0.688` | `3/7` echoes | |
| | `nota-v1` | `104 / 131` | `79.39%` `[71.67, 85.43]` | `-13.85 pp` `[-22.26, -5.50]`, `p = 0.000912` | present `62/66` (`93.94%`), absent `42/65` (`64.62%`) | |
| `qwen3-next-80b` | `canonical` | `125 / 130` | `96.15%` `[91.31, 98.35]` | — | `1` timeout, `1` HTTP 429 | `$0.204093` |
| | `optperm-v1` | `126 / 132` | `95.45%` `[90.44, 97.90]` | `-0.77 pp` `[-6.31, +4.67]`, `p = 1.0` | `3/6` echoes | |
| | `nota-v1` | `102 / 131` | `77.86%` `[70.02, 84.12]` | `-18.60 pp` `[-26.85, -10.60]`, `p = 3.03e-6` | present `63/66` (`95.45%`), absent `39/65` (`60.00%`) | |

#### Post-exclusion sensitivity and stratum reanalysis (`2026-12-18`, `$0` offline replay)

The historical `N = 132` draw included `cybermetric-33f7c21cab97aaa0` (IPv6 loopback `::1` vs `0:0:0:0:0:0:0:1`, position `48`), which all three models answered correctly on `canonical` and `optperm-v1` and failed on `nota-v1` (`true_absent`). Removing that invalid key-removal item from all arms (`N = 131` planned items) preserves the directional NOTA drop:

| Model | Revised NOTA delta (shared `N`) | Exact `p` | Full-population missing-outcome bounds (`N = 131`) | `true_present` up / down | `true_absent` up / down | `optperm-v1` echoes (parsed wrong / all wrong) |
| --- | --- | ---: | --- | ---: | ---: | --- |
| `gemini-3-flash-preview` | `-15.38 pp` (`130`) | `1.10e-5` | `[-15.27, -14.50] pp` | `1 / 1` | `0 / 20` | `0 / 4` (`0 / 6`, `2` unparseable) |
| `glm-4.7` | `-13.18 pp` (`129`) | `0.001514` | `[-13.74, -12.21] pp` | `4 / 2` | `1 / 20` | `3 / 7` (`3 / 7`) |
| `openai_qwen3-next-80b-a3b-instruct` | `-17.97 pp` (`128`) | `5.65e-6` | `[-18.32, -16.03] pp` | `2 / 2` | `0 / 23` | `3 / 6` (`3 / 6`) |

The net decline occurs entirely in the `true_absent` stratum (`true_present` shows zero net decline on all three models). This supports task-format and absence-detection sensitivity, not proof of training-data memorization. Missing-outcome bounds are Horowitz-Manski identification bounds over all `131` planned items, not confidence intervals.

### 3.2 BFCL v4 (`campaign_seed = m-ap1-bfcl-20261207`, `873` calls, `$0.604826`)

Zero canonical tool-name or parameter echoes occurred across all observed eligible calls (`228` eligible calls with tool-echo observations across `bfcl-tool-alias-v1` and `bfcl-param-reinst-alias-v1`; `100` eligible calls with parameter-echo observations across `bfcl-param-reinst-v1` and `bfcl-param-reinst-alias-v1`; `50` overlapping). Gemini recorded `19` HTTP 400 schema rejections on raw BFCL tool schemas; GLM and Qwen had `0` infra failures:

**Seed erratum (`2026-12-18`):** `m-ap1-bfcl-20261207` was the campaign seed (and the effective seed for `bfcl-tool-alias-v1`), whereas the historical `bfcl-tool-order-v1` runs generated tool permutations with the frozen literal seed `bfcl-tool-order-v1`. Replaying `bfcl-tool-order-v1` with `m-ap1-bfcl-20261207` differs on `15/60` selected cases per model (`45/180` selected model-item observations; `44/178` eligible model-item observations); replaying with the effective seed `bfcl-tool-order-v1` reproduces all `180/180` retained transformed prompts and file hashes (`0` mismatches). `bfcl_variants.py` now binds `overlay.seed`, manifest `seed`, `variant_seed`, and `benchmark_version` to the effective transformation seed while recording `campaign_seed` separately.

| Model (Total cost) | Track | Arm | Passed / Eligible (Total) | Pass rate | Delta vs canonical (`p`) |
| --- | --- | --- | ---: | ---: | --- |
| `gemini-3-flash-preview-fc` (`$0.213196`) | `param_reinst_17` | `canonical` / `reinst` / `reinst+alias` | `15/16` / `16/16` / `16/16` (17) | `93.75%` / `100%` / `100%` | `+6.25 pp` (`1.0`) |
| | `paired_60` | `canonical` / `order` / `alias` | `47/58` / `49/58` / `51/58` (60) | `81.03%` / `84.48%` / `87.93%` | `+3.45` (`0.625`) / `+6.90` (`0.219`) |
| | `live_60` | `live` | `34 / 50` (60, 10 HTTP 400) | `68.00%` | `-13.03 pp` unpaired |
| `glm-4.7-fc` (`$0.210092`) | `param_reinst_17` | `canonical` / `reinst` / `reinst+alias` | `16/17` / `16/17` / `16/17` (17) | `94.12%` all 3 | `0.00 pp` (`1.0`) |
| | `paired_60` | `canonical` / `order` / `alias` | `53/60` / `55/60` / `54/60` (60) | `88.33%` / `91.67%` / `90.00%` | `+3.33` (`0.50`) / `+1.67` (`1.0`) |
| | `live_60` | `live` | `47 / 60` (60) | `78.33%` | `-10.00 pp` unpaired |
| `qwen3-next-80b-fc` (`$0.181538`) | `param_reinst_17` | `canonical` / `reinst` / `reinst+alias` | `16/17` / `16/17` / `16/17` (17) | `94.12%` all 3 | `0.00 pp` (`1.0`) |
| | `paired_60` | `canonical` / `order` / `alias` | `50/60` / `51/60` / `49/60` (60) | `83.33%` / `85.00%` / `81.67%` | `+1.67` (`1.0`) / `-1.67` (`1.0`) |
| | `live_60` | `live` | `40 / 60` (60) | `66.67%` | `-16.67 pp` unpaired |

### 3.3 Terminal-Bench `fix-git` (`terminus-2` `2.0.0`, `$0.103858` new / `$0.160554` total)

| Model | Arm | Steps | Reward | Cost (`USD`) | Retrieval audit | Notes |
| --- | --- | ---: | ---: | ---: | --- | --- |
| `glm-4.7` | `canonical` / `modified_allowlist` | `8` / `6` | `1.0` / `1.0` | `$0.040423` / `$0.013718` | `no_retrieval_observed` | Both clean passes |
| `qwen3-next-80b` | `canonical` / `modified_allowlist` | `9` / `10` | `0.0` / `1.0` | `$0.013994` / `$0.016273` | `no_retrieval_observed` | Canonical verifier hit `HTTP 504` fetching `uv` from `astral.sh` after agent solved task |
| `gemini-3-flash-preview` | `canonical` / `modified_allowlist` | `13` / `11` | `0.0` / `1.0` | `$0.037986` / `$0.038160` | `no_retrieval_observed` | Canonical stuck in `less` pager |

## Limitations

- Sample is bounded to three flash-tier models, `N = 132` CyberMetric items, `17 + 60 + 60` BFCL items, and one Harbor git task. Raw trial logs and JSON summaries stay off `main` on `dev-box-cpu` (`BenchEval-ap1/results/ap1/`).
- Canonical `fix-git` tests fetch `uv` from `astral.sh` during verification; future offline TB suites should pre-bake `uv` inside the container image.
- Raw upstream BFCL schemas triggered `19` Vertex/Gemini HTTP 400 errors; schema normalization stays opt-in/diagnostic only.
