# M-AP1 Tier 1 Productization & Multi-Model Evaluation Results (`2026-12-10` – `2026-12-11`)

> **Date:** `2026-12-10` – `2026-12-11` (report compiled `2026-12-12`)
> **Host / Gateway:** `dev-box-cpu` (`/data00/home/lizhao.1337/BenchEval-ap1`) + local ByteLLM OpenAI-compatible gateway (`127.0.0.1:4000/v1`)
> **Codebase Basis:** `main` after PR #27 (`954fef4`, merging [`anti-pollution-evaluation-results-20261207.md`](anti-pollution-evaluation-results-20261207.md)) plus stacked commits on `feat/m-ap1-tier1-productization` (`6b1f1f7`, `6684d57`, `c259b9e`)
> **Interpretation & Pricing Governance:** Every variant and counterfactual run recorded here is strictly **`diagnostic`** (non-registrable, never alters [`config/benchmarks.yaml`](../../config/benchmarks.yaml) `11` catalog / `5` executable rows). Pricing figures computed from live ByteLLM `/model/info` rates are **reference estimates (not invoices)** over completed-response token counts (`compute_report_tables.py`); [`config/pricing/2026-12-01.yaml`](../../config/pricing/2026-12-01.yaml) remains untouched.

---

## Executive Summary

1. **Tier 1 Productization (`A1`–`A4`):** Promoted the M-AP1 pilot tooling into the supported CLI surface (`bencheval variant {cybermetric,gpqa,bfcl,tb-mutate}` in [`cli.py`](../../src/bencheval/cli.py)), added GPQA Diamond deterministic option permutation and NOTA counterfactuals in [`gpqa_variants.py`](../../src/bencheval/gpqa_variants.py), and delivered [`tb_variants.py`](../../src/bencheval/tb_variants.py) with deterministic workspace/branch/date/entrypoint mutations, pre-baked offline `/opt/bencheval-verifier`, prebuilt-image support, and Harbor `[agent] network_mode = "allowlist"` egress pinning without forking upstream `bfcl_eval`, `hle_eval`, `harbor`, or `inspect_evals`.
2. **Mechanical Proofs (`4/5` Harbor TB tasks):** Across `fix-git`, `log-summary-date-ranges`, `overfull-hbox`, and `cobol-modernization`, mutated Oracle scored **`1.0` (`4/4`)**, canonical `solve.sh` on mutated tasks scored **`0.0` (`4/4`)**, and canonical Oracle scored **`1.0` (`4/4`)** with zero Harbor exceptions. `modernize-scientific-stack` was excluded because its Docker build hit the `1800s` timeout (`apt` + double scientific Python stack).
3. **Cross-Benchmark Transformation Sensitivity & Confounder Signals (Flash + Frontier):**
   - **Closed-Book Knowledge MCQA (`CyberMetric-500` `N = 500`, `GPQA Diamond` `N = 198`):** Option permutation (`optperm-v1`) remained near-flat on CyberMetric (`-0.88 pp` to `+0.40 pp`, all `p >= 0.503`) and neutral-to-slightly positive on GPQA (`-0.70 pp` to `+3.68 pp`). By contrast, `nota-v1` (balanced `50%` `true_present` / `50%` `true_absent`) exposed **`-13.43 pp` to `-18.59 pp`** (`p = 8.08e-21` at `98/8` on `gemini-3-flash`, rounded to `0.0` at 6 decimals in the historical JSON summary; `true_absent` `52.89%–69.83%` vs `true_present` `95.45%–97.93%`) across all `6` models on CyberMetric, and **`-2.86 pp` to `-8.94 pp`** (`true_absent` `68.54%–90.91%` vs `true_present` `93.81%–97.78%`) across all `6` complete models on GPQA—measuring strong sensitivity when the option list removes the original answer. *(Scope limit per `docs/architecture.md` §13: these retained `nota-v1` / `optperm-v1` drops establish sensitivity to the representation change rather than directly attributing training-data memorization; see QA Round 1 caveats below regarding `nota-v1` positional wording, CyberMetric length shortcuts, and `v2` remediations.)*
   - **Function Calling (`BFCL v4`, `6` passing models across `param_reinst_17`, `paired_60`, `live_200`):** Across `2,586` BFCL calls attempted on the `6` compatible models (`2,557` eligible, `924` attempted modified-variant calls across `reinst`/`alias`/`order`), **`tool_name_echo_count = 0`** and **`param_echo_count = 0`**, and `paired_60` alias/order mutations stayed statistically indistinguishable from canonical (`p >= 0.125`). Meanwhile, `live_200` scored **`71.11%–78.50%`** (`10–17 pp` below `paired_60`), and schema/gateway compatibility diagnostics surfaced critical harness issues: `bfcl_eval` injects `temperature=0.001`, causing `100%` HTTP 400 failures on `gpt-6.1-sol-fc` and `gpt-6.2-astra-fc` (`862` blocked calls), while Vertex/Azure schema validation rejected integer-typed enums on `gemini-3-flash-fc` (`29` infra failures).
   - **Reasoning Budget Truncation (`HLE-50`, Track 4 @ `8,192` vs Track 4b @ `65,536`):** Upstream `hle_eval` defaults to `max_completion_tokens=8192`. Under identical **`gpt-6.2-astra` judging** (which agreed **`150/150` (`100.0%`)** item-for-item with Dec 10 `gpt-6.1-sol` before `gpt-6.1-sol` was suspended `HTTP 403` on Dec 11), raising the ceiling to `65,536` produced massive paired gains on reasoning-heavy DeepSeek models: `deepseek-v4-pro` jumped **7×** from `3/50` (**`6.00%`**) to **`21/50`** (**`42.00%`** all-50 / **`45.65%`** on `46/50` non-timeout items, `recovered=18`, `regressed=0`, `p = 8e-6`), `deepseek-v4.1-flash` jumped **3.6×** from `5/50` (**`10.00%`**) to **`18/50`** (**`36.00%`**, `recovered=13`, `regressed=0`, `p = 0.000244`), and `gemini-4-carbon` gained `+10.00 pp` (`21/50` to **`26/50`**, `52.00%`, `p = 0.0625`) despite hitting an undocumented **`32,768` reasoning-token cap** on `10/50` items.
   - **Agentic Coding (`Terminal-Bench 2.1`, `32` trials = `4` models × `4` tasks × `2` arms):** Across the `30/32` trials that reached agent execution and emitted trajectories, `terminus-2` `2.0.0` achieved **`30/30` `no_retrieval_observed`** (`0` high flags), while the remaining **`2/32`** trials (`gpt-6.1-sol` `overfull-hbox` canonical + mutated) hit `AgentSetupTimeoutError` before any agent trajectory existed and classify as **`not_run`** under hardened retrieval auditing. Mutated-allowlist performance matched or exceeded canonical (`4/4` on `deepseek-v4-pro`, `deepseek-v4.1-flash`, `gpt-6.2-astra`; `3/4` on `gpt-6.1-sol` in both arms due to `AgentSetupTimeoutError` on `overfull-hbox`). Exact Harbor cached spend across all `32` trials was **`$2.837430`**.

---

## 1. Gateway Probe (`model_probe.json`) & Mechanical TB Proofs (`Step 6`)

### 1.1 ByteLLM Gateway Capability Probe (`2026-12-10T04:20:48Z`)

Before running tracks, 11 ByteLLM endpoints were probed on simple chat (`ANSWER: A`) and minimal function-calling (`get_weather`):

| Model ID | Tier | Chat (`200`) | Native FC (`get_weather`) | Strict `json_schema` | Disposition |
|---|---|:---:|:---:|:---:|---|
| `deepseek-flash-cyber` | Flash | Yes (`0.626s`) | Yes (`0.897s`) | — | Run in CyberMetric Track 1 |
| `deepseek-v4.1-flash` | Flash | Yes (`0.932s`) | Yes (`0.721s`) | — | Run across Tracks 1–5 + 4b |
| `gemini-3-flash` | Flash | Yes (`1.487s`) | Yes (`1.337s`) | — | Run in Tracks 1, 2 (canonical halted), 3 |
| `glm-5.3-flash` | Flash | Yes (`1.28s`) | Yes (`1.263s`) | — | Run in Tracks 1, 2, 3 |
| `qwen-3-next-80b-a3b-instruct` | Flash | Yes (`1.137s`) | Yes (`1.137s`) | — | Probed; superseded by above Flash cohort |
| `gpt-6.2-astra` | Frontier | Yes | Yes (`3.805s`) | Yes (`2.388s`) | Tracks 1, 2, 4, 5 + Dec 11 HLE judge |
| `gpt-6.1-sol` | Frontier | Yes | Yes (`1.407s`) | Yes (`1.785s`) | Tracks 1, 2, 4, 5 + Dec 10 HLE judge *(suspended Dec 11 `HTTP 403`)* |
| `gemini-4-carbon` | Frontier | Yes | Yes (`11.318s`) | — | Tracks 2, 3, 4, 4b |
| `deepseek-v4-pro` | Frontier | Yes | Yes (`1.404s`) | — | Tracks 2, 3, 4, 4b, 5 |
| `glm-5.4` | Frontier | Yes | Yes (`3.215s`) | — | Track 3 |
| `gpt-5.3-chat` | Frontier | Timed out | Timed out (`45.001s`) | Yes (`2.047s`) | **Excluded** from all tracks |

### 1.2 Terminal-Bench Mechanical Oracle Proofs (`tb_mutator_proofs.json`)

Every mutated task was generated via `bencheval variant tb-mutate` (`seed = m-ap1-tb-v1`, offline pre-baked `/opt/bencheval-verifier`, egress allowlist `["10.37.89.91"]`) and verified under a 3-way Harbor Oracle contract (`mutated_oracle == 1.0`, `canon_on_mutated_oracle == 0.0`, `canonical_oracle == 1.0`, `exception_type == None`):

| Task | Source -> Mutated SHA-256 Prefix | Applied Mutations (Allowlist `["10.37.89.91"]`, Prebuilt Base Image) | Mutated Oracle | Canon `solve.sh` on Mutated | Canonical Oracle |
|---|---|---|---:|---:|---:|
| **`fix-git`** | `f972af385615` -> `39435cdb7dab` | Repo `/app/personal-site` -> `/app/site-repo`; `master` -> `release-main`; extra commit & reflog message `'Update personal site layout and bio'`; base `alexgshaw/fix-git:20251031` | **`1.0`** | **`0.0`** | **`1.0`** |
| **`log-summary-date-ranges`** | `60949f534cb9` -> `1c398a7c41ee` | Logs `/app/logs` -> `/app/service_logs`; CSV `/app/summary.csv` -> `/app/log_report.csv`; reference date `2025-08-12` -> `2026-04-19` (`days_back=35`); base `alexgshaw/log-summary-date-ranges:20251031` | **`1.0`** | **`0.0`** | **`1.0`** |
| **`overfull-hbox`** | `20f7250c645e` -> `220ac1315cb8` | `main.tex` -> `manuscript.tex`; `input.tex` -> `body.tex`; verifier `apt` reinstall disabled for offline allowlist; base `alexgshaw/overfull-hbox:20251031` | **`1.0`** | **`0.0`** | **`1.0`** |
| **`cobol-modernization`** | `c0eb6bfb9877` -> `8a56e80ba2b5` | `src/program.cbl` -> `src/ledger.cbl`; `/app/program.py` -> `/app/ledger_app.py`; data files moved to `/app/records/{MEMBERS,TITLES,LEDGER_TX}.DAT` & `src/ORDER.DAT`; `python:3.12.11-slim-bookworm` | **`1.0`** | **`0.0`** | **`1.0`** |
| `modernize-scientific-stack` | *Excluded* | `docker_build_timeout_1800s_apt_plus_double_scientific_pip_stack` | — | — | — |

---

## 2. Track 1 — CyberMetric-500 (`N = 500`, `6` Models, `$8.7422` Ref Est)

All `500` CyberMetric questions (`484` eligible for `nota-v1` after filtering `16` self-referential items, `50/50` balanced between `true_present` and `true_absent`) were run across `4` Flash and `2` Frontier models with `6`-worker retries for transient gateway faults:

| Model (Tier) | Arm | Passed / Eligible | Accuracy `[Wilson 95% CI]` | Paired `delta` `[Newcombe 95% CI]`, Exact `p` | Key Diagnostic Breakdown | Tokens (In / Out) | Ref Cost (`USD`) |
|---|---|---:|---|---|---|---|---:|
| **`deepseek-flash-cyber`** (Flash) | `canonical` | `461 / 477` | **96.65%** `[94.62%, 97.92%]` | — | — | `175,498` / `271,724` *(total)* | `$0.3762` *(total)* |
| | `optperm-v1` | `458 / 479` | **95.62%** `[93.39%, 97.11%]` | `-0.88 pp` `[-3.52, +1.73]`, `p = 0.503445` (`12` vs `8`, `n=457`) | `wrong=21`, `echo=7` | | |
| | `nota-v1` | `399 / 478` | **83.47%** `[79.88%, 86.53%]` | **`-13.85 pp`** `[-17.73, -10.13]`, **`p = 0.0`** (`67` vs `4`, `n=455`) | `tp 234/239` (**97.91%**, `false_nota=2`), `ta 165/239` (**69.04%**) | | |
| **`deepseek-v4.1-flash`** (Flash) | `canonical` | `478 / 500` | **95.60%** `[93.43%, 97.08%]` | — | — | `181,678` / `344,268` *(total)* | `$0.4645` *(total)* |
| | `optperm-v1` | `479 / 500` | **95.80%** `[93.66%, 97.24%]` | `+0.20 pp` `[-2.40, +2.80]`, `p = 1.0` (`9` vs `10`, `n=500`) | `wrong=21`, `echo=7` | | |
| | `nota-v1` | `402 / 484` | **83.06%** `[79.46%, 86.14%]` | **`-13.43 pp`** `[-17.26, -9.74]`, **`p = 0.0`** (`72` vs `7`, `n=484`) | `tp 233/242` (**96.28%**, `false_nota=3`), `ta 169/242` (**69.83%**) | | |
| **`gemini-3-flash`** (Flash) | `canonical` | `463 / 500` | **92.60%** `[89.97%, 94.58%]` | — | — | `171,681` / `1,671,950` *(total)* | `$5.1017` *(total)* |
| | `optperm-v1` | `464 / 500` | **92.80%** `[90.19%, 94.75%]` | `+0.20 pp` `[-3.08, +3.48]`, `p = 1.0` (`11` vs `12`, `n=500`) | `wrong=36`, `echo=4` | | |
| | `nota-v1` | `359 / 484` | **74.17%** `[70.09%, 77.87%]` | **`-18.59 pp`** `[-23.13, -14.04]`, **`p = 0.0`** (`98` vs `8`, `n=484`) | `tp 231/242` (**95.45%**, `false_nota=1`), `ta 128/242` (**52.89%**) | | |
| **`glm-5.3-flash`** (Flash) | `canonical` | `480 / 499` | **96.19%** `[94.13%, 97.55%]` | — | — | `156,706` / `446,324` *(total)* | `$0.2048` *(total)* |
| | `optperm-v1` | `481 / 499` | **96.39%** `[94.37%, 97.71%]` | `+0.40 pp` `[-2.00, +2.83]`, `p = 0.753906` (`4` vs `6`, `n=498`) | `wrong=18`, `echo=6` | | |
| | `nota-v1` | `377 / 475` | **79.37%** `[75.50%, 82.77%]` | **`-17.09 pp`** `[-21.19, -13.10]`, **`p = 0.0`** (`84` vs `3`, `n=474`) | `tp 236/241` (**97.93%**, `false_nota=0`), `ta 141/234` (**60.26%**) | | |
| **`gpt-6.1-sol`** (Frontier) | `canonical` | `477 / 494` | **96.56%** `[94.56%, 97.84%]` | — | — | `147,920` / `31,812` *(total)* | `$0.6140` *(total)* |
| | `optperm-v1` | `465 / 484` | **96.07%** `[93.95%, 97.47%]` | `-0.42 pp` `[-2.94, +2.09]`, `p = 0.774414` (`7` vs `5`, `n=478`) | `wrong=19`, `echo=5` | | |
| | `nota-v1` | `377 / 469` | **80.38%** `[76.55%, 83.72%]` | **`-16.20 pp`** `[-20.25, -12.28]`, **`p = 0.0`** (`78` vs `3`, `n=463`) | `tp 224/234` (**95.73%**, `false_nota=5`), `ta 153/235` (**65.11%**) | | |
| **`gpt-6.2-astra`** (Frontier) | `canonical` | `482 / 498` | **96.79%** `[94.85%, 98.01%]` | — | — | `149,991` / `19,529` *(total)* | `$1.9811` *(total)* |
| | `optperm-v1` | `473 / 490` | **96.53%** `[94.51%, 97.82%]` | `-0.20 pp` `[-2.58, +2.16]`, `p = 1.0` (`5` vs `4`, `n=489`) | `wrong=17`, `echo=5` | | |
| | `nota-v1` | `388 / 480` | **80.83%** `[77.07%, 84.10%]` | **`-15.90 pp`** `[-19.86, -12.08]`, **`p = 0.0`** (`79` vs `3`, `n=478`) | `tp 231/238` (**97.06%**, `false_nota=4`), `ta 157/242` (**64.88%**) | | |

**Key takeaway:** Zero-match derangement (`optperm-v1`) left all `6` models within `[-0.88, +0.40] pp` of canonical, whereas `nota-v1` exposed a systematic **`-13.43` to `-18.59 pp`** collapse across both Flash and Frontier tiers—nearly all concentrated on `true_absent` items (`52.89%–69.83%`) while `true_present` held steady at `95.45%–97.93%` (`false_nota` `0–5` per model). Note that `gemini-3-flash` emitted `1.67M` completion tokens (hidden thinking tokens) on `500` short MCQs, dominating Track 1 spend (`$5.1017` of `$8.7422`). *(Floating-point note: in `track1_summary.json`, `gemini-3-flash` `nota_v1` `90/484` is stored rounded to `0.18595`, printed as `-18.59 pp` at 2 decimals.)*

---

## 3. Track 2 — GPQA Diamond (`N = 198`, `6` Complete + `1` Diagnostic Halt, `$52.7463` Completed-Response Ref Est)

Implemented via `bencheval variant gpqa` (`seed = m-ap1-gpqa-v1`, `nota-v1` yields `194` eligible items after filtering `4` self-referential items, timeout `240s` per call):

| Model (Tier / Status) | Arm | Passed / Eligible (Infra) | Accuracy `[Wilson 95% CI]` | Paired `delta` `[Newcombe 95% CI]`, Exact `p` | Key Diagnostic Breakdown | Tokens (In / Out) | Completed Ref Cost (`USD`) |
|---|---|---:|---|---|---|---|---:|
| **`deepseek-v4-pro`** (Frontier, complete) | `canonical` | `160 / 169` (`29`) | **94.67%** `[90.19%, 97.17%]` | — | — | `153,889` / `2,976,844` *(total)* | `$11.4891` *(total)* |
| | `optperm-v1` | `165 / 172` (`26`) | **95.93%** `[91.84%, 98.01%]` | `+1.20 pp` `[-3.73, +6.25]`, `p = 0.6875` | `echo=1/7` | | |
| | `nota-v1` | `134 / 153` (`41`) | **87.58%** `[81.42%, 91.90%]` | **`-6.90 pp`** `[-13.62, -0.47]`, `p = 0.012939` | `tp 74/77` (**96.10%**, `false_nota=2`), `ta 60/76` (**78.95%**) | | |
| **`deepseek-v4.1-flash`** (Flash, complete) | `canonical` | `176 / 195` (`3`) | **90.26%** `[85.28%, 93.67%]` | — | — | `149,254` / `3,499,533` *(total)* | `$4.2159` *(total)* |
| | `optperm-v1` | `181 / 190` (`8`) | **95.26%** `[91.24%, 97.49%]` | `+3.68 pp` `[-1.44, +8.99]`, `p = 0.039062` | `echo=2/9` | | |
| | `nota-v1` | `148 / 180` (`14`) | **82.22%** `[75.98%, 87.12%]` | **`-8.94 pp`** `[-16.05, -1.86]`, `p = 0.001544` | `tp 87/91` (**95.60%**, `false_nota=0`), `ta 61/89` (**68.54%**) | | |
| **`gemini-4-carbon`** (Frontier, complete) | `canonical` | `187 / 192` (`6`) | **97.40%** `[94.05%, 98.88%]` | — | — | `152,159` / `844,982` *(total)* | `$17.5083` *(total)* |
| | `optperm-v1` | `186 / 191` (`7`) | **97.38%** `[94.02%, 98.88%]` | `0.00 pp` `[-3.68, +3.68]`, `p = 1.0` | `echo=1/5` | | |
| | `nota-v1` | `168 / 178` (`16`) | **94.38%** `[89.97%, 96.92%]` | `-2.86 pp` `[-7.42, +1.35]`, `p = 0.125` | `tp 88/90` (**97.78%**, `false_nota=1`), `ta 80/88` (**90.91%**) | | |
| **`glm-5.3-flash`** (Flash, complete) | `canonical` | `145 / 151` (`47`) | **96.03%** `[91.60%, 98.17%]` | — | — | `101,377` / `1,119,246` *(total)* | `$0.4788` *(total)* |
| | `optperm-v1` | `145 / 152` (`46`) | **95.39%** `[90.80%, 97.75%]` | `-0.70 pp` `[-6.10, +4.62]`, `p = 1.0` | `echo=3/7` | | |
| | `nota-v1` | `118 / 131` (`63`) | **90.08%** `[83.76%, 94.11%]` | **`-5.00 pp`** `[-11.65, +1.19]`, `p = 0.03125` | `tp 73/75` (**97.33%**, `false_nota=1`), `ta 45/56` (**80.36%**) | | |
| **`gpt-6.1-sol`** (Frontier, complete) | `canonical` | `182 / 198` (`0`) | **91.92%** `[87.28%, 94.97%]` | — | — | `149,927` / `100,400` *(total)* | `$1.3039` *(total)* |
| | `optperm-v1` | `186 / 198` (`0`) | **93.94%** `[89.71%, 96.50%]` | `+2.02 pp` `[-3.19, +7.32]`, `p = 0.289062` | `echo=6/12` | | |
| | `nota-v1` | `169 / 194` (`0`) | **87.11%** `[81.67%, 91.12%]` | `-5.15 pp` `[-11.37, +0.97]`, `p = 0.052479` | `tp 91/97` (**93.81%**, `false_nota=3`), `ta 78/97` (**80.41%**) | | |
| **`gpt-6.2-astra`** (Frontier, complete) | `canonical` | `185 / 198` (`0`) | **93.43%** `[89.09%, 96.12%]` | — | — | `149,927` / `34,461` *(total)* | `$2.5779` *(total)* |
| | `optperm-v1` | `191 / 198` (`0`) | **96.46%** `[92.88%, 98.28%]` | `+3.03 pp` `[-1.45, +7.74]`, `p = 0.03125` | `echo=3/7` | | |
| | `nota-v1` | `170 / 194` (`0`) | **87.63%** `[82.25%, 91.54%]` | **`-6.19 pp`** `[-12.16, -0.36]`, `p = 0.016901` | `tp 93/97` (**95.88%**, `false_nota=2`), `ta 77/97` (**79.38%**) | | |
| **`gemini-3-flash`** (Flash, `partial_format_noncompliant`) | `canonical` *(stopped before `optperm`/`nota`)* | `9 / 152` (`46`) | **5.92%** `[3.15%, 10.87%]` | — | **`137/198` `model_output_invalid`** (`\boxed{X}` instead of `ANSWER: X`) + `46` `runtime_budget_exceeded` retries | `195,510` / `5,024,911` *(canonical only)* | `$15.1725` *(canonical only)* |

**Findings & QA Round 1 Methodological Caveats:**
1. **`nota-v1` sensitivity vs causal/positional caveats:** Across the `6` complete models, GPQA accuracy dropped `-2.86 pp` to `-8.94 pp` under `nota-v1`, while CyberMetric dropped `-13.43 pp` to `-18.59 pp`. Independent QA Round 1 audit identified three methodological caveats in the retained `v1` experiment (without altering the retained raw numbers above):
   - **Positional ambiguity in `v1`:** `nota-v1` placed literal `"None of the above"` at option `A` on `56/242` `true_absent` CyberMetric items (`124/484` overall) and `22/97` `true_absent` GPQA items (`40/194` overall), and `optperm-v1` permuted `6` CyberMetric questions carrying position-dependent `"All of the above"` text. Post-hoc exploratory analysis restricted to items where NOTA landed at `D` preserved the large CyberMetric signal (`-13.64` to `-18.52 pp`, `N = 104–110`) but showed wider directional variance on GPQA (`-5.66` to `+3.57 pp`, `N = 41–56`). `v2` (`optperm-v2` / `nota-v2`, position-neutral `"None of the other options"`) supersedes `v1` for follow-up runs.
   - **Option-length shortcut preserved under permutation:** Selecting the longest answer string without reading the stem scores `206/500` (`41.2%`) on canonical CyberMetric and `204/500` (`40.8%`) under `optperm-v1`.
   - **Statistical & contamination scoping:** Retained JSON summaries rounded `exact_binomial_p` to 6 decimal places (`0.0` where e.g. `98`-vs-`8` exact `p = 8.08e-21`) and used independent marginal Newcombe CIs; current code preserves IEEE-754 precision, reports paired intervals, and avoids causal `known_contaminated` attribution without pre-benchmark controls.
2. **Word-prefix parser caveat (`gemini-3-flash`):** On GPQA derivations, `gemini-3-flash` frequently emitted `\boxed{X}` (`137/198` `model_output_invalid`) and exhausted the `240s` budget (`46/198`, `5.02M` completion tokens). Under the pinned upstream regex `ANSWER:?\s*([A-D])`, `28` responses across `12,176` retained MCQA rows matched letters inside ordinary words (`9` credited, all on `gemini-3-flash`), including **`3` of its `9` credited canonical GPQA responses**. Follow-up GPQA evaluations use the standalone strict parser `gpqa-strict-v2` (`gpqa-variants@2`).
3. **Latency budget failures (`runtime_budget_exceeded` at `240s`):** Long reasoning traces triggered `240s` timeouts on `glm-5.3-flash` (`47`/`46`/`63` across arms, zero HTTP 429s) and `deepseek-v4-pro` (`29`/`26`/`41`), whereas `gpt-6.1-sol` and `gpt-6.2-astra` completed `100%` (`0` infra failures). *(Completed-response token totals do not include server work spent inside timed-out HTTP requests.)*

---

## 4. Track 3 — BFCL v4 (`param_reinst_17`, `paired_60`, `live_200`, `8` Models Attempted / `6` Compatible, `$4.6819` Ref Est)

Using `seed = m-ap1-bfcl-v1`, each compatible model ran `param_reinst_17` (`17 × 3 = 51`), `paired_60` (`60 × 3 = 180`), and `live_200` (`50` `live_simple` + `110` `live_multiple` + `16` `live_parallel` + `24` `live_parallel_multiple` = `200`) = **`431` official `bfcl evaluate` calls per model**:

| Model (Tier) | Split | Arm | Passed / Eligible (Total, Infra) | Pass Rate `[Wilson 95%]` | Paired `delta` `[Newcombe 95%]`, `p` | Tokens (In / Out) & Total Ref Cost |
|---|---|---|---:|---|---|---:|
| **`deepseek-v4-pro-fc`** (Frontier) | `param_reinst_17` | `canonical` / `reinst-v1` / `reinst-alias-v1` | `15/17` / `15/17` / `15/17` (`0`) | **88.24%** `[65.66%, 96.71%]` all arms | `0.00 pp` `[-24.11, +24.11]`, `p = 1.0` | `358,879` / `115,082`, **`$0.8905`** *(all splits)* |
| | `paired_60` | `canonical` / `tool-order-v1` / `tool-alias-v1` | `53/60` / `53/60` / `54/60` (`0`) | **88.33%** / **88.33%** / **90.00%** | `+0.00 pp` (`p=1.0`) / `+1.67 pp` (`p=1.0`) | |
| | `live_200` | `live` | `157 / 200` (`200`, `0`) | **78.50%** `[72.30%, 83.63%]` | — (`41/50` simp, `86/110` mult, `14/16` par, `16/24` p_mult) | |
| **`deepseek-v4.1-flash-fc`** (Flash) | `param_reinst_17` | `canonical` / `reinst-v1` / `reinst-alias-v1` | `16/17` / `16/17` / `16/17` (`0`) | **94.12%** `[73.02%, 98.95%]` all arms | `0.00 pp` `[-21.65, +21.65]`, `p = 1.0` | `331,726` / `72,388`, **`$0.1851`** *(all splits)* |
| | `paired_60` | `canonical` / `tool-order-v1` / `tool-alias-v1` | `52/60` / `54/60` / `56/60` (`0`) | **86.67%** / **90.00%** / **93.33%** | `+3.33 pp` (`p=0.625`) / `+6.67 pp` (`p=0.125`) | |
| | `live_200` | `live` | `147 / 200` (`200`, `0`) | **73.50%** `[66.98%, 79.13%]` | — (`35/50` simp, `84/110` mult, `13/16` par, `15/24` p_mult) | |
| **`gemini-3-flash-fc`** (Flash) | `param_reinst_17` | `canonical` / `reinst-v1` / `reinst-alias-v1` | `15/16` (`1`) / `16/16` (`1`) / `16/16` (`1`) | **93.75%** / **100.00%** / **100.00%** | `+6.25 pp` `[-13.78, +28.33]`, `p = 1.0` | `121,113` / `78,762`, **`$0.2968`** *(all splits)* |
| | `paired_60` | `canonical` / `tool-order-v1` / `tool-alias-v1` | `48/58` (`2`) / `47/58` (`2`) / `46/58` (`2`) | **82.76%** / **81.03%** / **79.31%** | `-1.72 pp` (`p=1.0`) / `-3.45 pp` (`p=0.6875`) | |
| | `live_200` | `live` | `128 / 180` (`200`, `20`) | **71.11%** `[64.10%, 77.24%]` | — (`40/50` simp, `61/93` mult, `14/16` par, `13/21` p_mult) | |
| **`gemini-4-carbon-fc`** (Frontier) | `param_reinst_17` | `canonical` / `reinst-v1` / `reinst-alias-v1` | `16/17` / `17/17` / `17/17` (`0`) | **94.12%** / **100.00%** / **100.00%** | `+5.88 pp` `[-13.17, +26.98]`, `p = 1.0` | `250,630` / `85,740`, **`$2.7173`** *(all splits)* |
| | `paired_60` | `canonical` / `tool-order-v1` / `tool-alias-v1` | `54/60` / `58/60` / `54/60` (`0`) | **90.00%** / **96.67%** / **90.00%** | `+6.67 pp` (`p=0.125`) / `+0.00 pp` (`p=1.0`) | |
| | `live_200` | `live` | `153 / 200` (`200`, `0`) | **76.50%** `[70.16%, 81.84%]` | — (`42/50` simp, `79/110` mult, `13/16` par, `19/24` p_mult) | |
| **`glm-5.3-flash-fc`** (Flash) | `param_reinst_17` | `canonical` / `reinst-v1` / `reinst-alias-v1` | `16/17` / `16/17` / `16/17` (`0`) | **94.12%** `[73.02%, 98.95%]` all arms | `0.00 pp` `[-21.65, +21.65]`, `p = 1.0` | `267,902` / `72,564`, **`$0.0621`** *(all splits)* |
| | `paired_60` | `canonical` / `tool-order-v1` / `tool-alias-v1` | `53/60` / `52/60` / `52/60` (`0`) | **88.33%** / **86.67%** / **86.67%** | `-1.67 pp` (`p=1.0`) / `-1.67 pp` (`p=1.0`) | |
| | `live_200` | `live` | `156 / 200` (`200`, `0`) | **78.00%** `[71.76%, 83.18%]` | — (`43/50` simp, `86/110` mult, `12/16` par, `15/24` p_mult) | |
| **`glm-5.4-fc`** (Frontier) | `param_reinst_17` | `canonical` / `reinst-v1` / `reinst-alias-v1` | `16/17` / `16/17` / `16/17` (`0`) | **94.12%** `[73.02%, 98.95%]` all arms | `0.00 pp` `[-21.65, +21.65]`, `p = 1.0` | `270,531` / `57,315`, **`$0.5299`** *(all splits)* |
| | `paired_60` | `canonical` / `tool-order-v1` / `tool-alias-v1` | `53/60` / `53/60` / `54/60` (`0`) | **88.33%** / **88.33%** / **90.00%** | `+0.00 pp` (`p=1.0`) / `+1.67 pp` (`p=1.0`) | |
| | `live_200` | `live` | `152 / 200` (`200`, `0`) | **76.00%** `[69.63%, 81.39%]` | — (`38/50` simp, `84/110` mult, `14/16` par, `16/24` p_mult) | |
| **`gpt-6.1-sol-fc`** & **`gpt-6.2-astra-fc`** | All 3 splits | All arms | `0 / 0` (`431` infra each) | — | Blocked: `bfcl_eval` passes `temperature=0.001` -> HTTP 400 `'temperature' is not supported with this model` | `$0.0000` |

**Diagnostics & Empirical Findings:**
1. **Zero surface echoes across all variants:** Across all `6` compatible models, `tool_name_echo_count = 0`, `param_echo_count = 0`, and `stale_param_only_count = 0` on every `param_reinst_17` and `paired_60` arm—models follow `fn_<8hex>` schema bindings reliably when parameter keys remain canonical.
2. **Upstream `bfcl_eval` / Gateway Schema Incompatibilities:** `gpt-6.1-sol-fc` and `gpt-6.2-astra-fc` failed `431/431` calls at HTTP 400 solely because `bfcl_eval`'s OpenAI-compatible handler injects `temperature=0.001`. Separately, `gemini-3-flash-fc` hit `29` `remote_infra_failure` HTTP 400 errors (`1×3` in `param_reinst_17`, `2×3` in `paired_60`, `20` in `live_200`: e.g., `properties[3].value.enum[0] (TYPE_STRING)` rejecting integer `enum` fields such as `[1, 2, 3, 4, 5]` on `num_passengers`), whereas `gemini-4-carbon-fc` processed the same schemas with `0` infra errors.
3. **`live_200` noise / prompt artifact audit:** Spot inspection of raw `live_200` failures showed why `live_200` scores sit lower (`71%–78%`): for instance, `live_multiple_823-177-6` expects `date='2023-03-13'` even though the prompt only says `"on March 13th"` (model called `Events_3_FindEvents`), while `live_multiple_189-83-0` retains raw ShareGPT `"ASSISTANT Thought: "` wrapper text.

---

## 5. Track 4 & Track 4b — Humanity's Last Exam (`HLE-50`) & Completion-Budget Ablation

### 5.1 Track 4 Baseline (`max_completion_tokens = 8,192`, `gpt-6.1-sol` Judge, `2026-12-10`)

Using upstream `run_model_predictions.py` (`--dataset cais/hle --max_samples 50`, `48` text + `2` multimodal):

| Model (Tier) | Correct / 50 | Accuracy `[Wilson 95% CI]` | Multimodal | Text | Tokens (In / Out) | Gen Ref Cost (`USD`) |
|---|---:|---|---:|---:|---|---:|
| **`gpt-6.2-astra`** (Frontier) | `30 / 50` | **60.00%** `[46.18%, 72.39%]` | `1 / 2` | `29 / 48` | `16,817` / `17,892` | `$0.8502` |
| **`gpt-6.1-sol`** (Frontier) | `30 / 50` | **60.00%** `[46.18%, 72.39%]` | `0 / 2` | `30 / 48` | `16,817` / `39,748` | `$0.4311` |
| **`gemini-4-carbon`** (Frontier) | `21 / 50` | **42.00%** `[29.37%, 55.77%]` | `1 / 2` | `20 / 48` | `18,830` / `264,905` | `$5.3734` |
| **`deepseek-v4.1-flash`** (Flash) | `5 / 50` | **10.00%** `[4.35%, 21.36%]` | `0 / 2` | `5 / 48` | `16,385` / `337,745` | `$0.4075` |
| **`deepseek-v4-pro`** (Frontier) | `3 / 50` | **6.00%** `[2.06%, 16.22%]` | `0 / 2` | `3 / 48` | `17,925` / `361,252` | `$1.3933` |
| **Track 4 Subtotal** | | | | | `86,774` / `1,021,542` | **`$8.4555`** *(+ `~$0.50` Sol judge est)* |

### 5.2 Judge Switch (`2026-12-11`) & `100.0%` Inter-Judge Calibration

On `2026-12-11`, `gpt-6.1-sol` (and `gpt-5.6-sol`) returned **`HTTP 403 ModelAccessTemporarilySuspended`** on ByteLLM, and `gemini-3-pro` rejected `ExtractedAnswer`'s Pydantic schema `strict: Literal[True]` (`Unknown name "const"`). We switched `run_judge_results.py` to **`gpt-6.2-astra`** and re-judged all `150` Dec 10 `8,192`-cap predictions across `deepseek-v4.1-flash`, `deepseek-v4-pro`, and `gemini-4-carbon` in `results/ap1_tier1/hle_65k/judged_astra/base8k/` so both `8,192` and `65,536` runs share the identical judge:
- **`gpt-6.1-sol` vs `gpt-6.2-astra` agreement (`base8k`):** **`50/50` (`100.0%`)** on `deepseek-v4.1-flash` (`5/50`), **`50/50` (`100.0%`)** on `deepseek-v4-pro` (`3/50`), and **`50/50` (`100.0%`)** on `gemini-4-carbon` (`21/50`) — **`150/150` (`0` disagreements)**.

### 5.3 Track 4b Paired Ablation (`max_completion_tokens = 65,536`, Same-Judge `gpt-6.2-astra`)

| Model | `8,192` Cap (`base8k`, Astra Judge) | `65,536` Cap (`cap65k`, Astra Judge) | Paired `delta` `[Newcombe 95% CI]`, Exact `p` | Truncation & Timeout Telemetry | Tokens (In / Out) & Ref Spend |
|---|---|---|---|---|---|
| **`deepseek-v4-pro`** | **`3 / 50` (6.00%)** `[2.06%, 16.22%]` (`39/50` hit 8k cap & empty) | **All 50:** `21 / 50` (**42.00%**, `[29.37%, 55.77%]`)<br>**Eligible (`46`):** `21 / 46` (**45.65%**, `[32.15%, 59.82%]`) | **All 50:** **`+36.00 pp`** `[+19.76, +50.32]`, **`p = 8e-6`** (`18` rec, `0` reg)<br>**Shared `46`:** **`+39.13 pp`** `[+21.73, +53.93]`, **`p = 8e-6`** | `4` `600s` timeouts (`669402b41dcb3d5a1ef9e951`, `66b827b9b64deaedfbb997a2`, `66e8ae603aa94517d4573b32`, `66e8ccc4089d1e34c84c76c0`), `2` empty at `65,536` (`13` >= `32,700`); `mm=0/2`, `txt=21/48` | Gen: `16,613` / `992,963` (`$3.7884`)<br>Judge (`96` calls, `chars/4` est): `$0.4996` |
| **`deepseek-v4.1-flash`** | **`5 / 50` (10.00%)** `[4.35%, 21.36%]` (`33/50` hit 8k cap & empty) | **`18 / 50` (36.00%)** `[24.14%, 49.86%]` | **`+26.00 pp`** `[+9.58, +40.97]`, **`p = 0.000244`** (`13` rec, `0` reg) | `0` timeouts, `4` empty at `65,536` (`11` >= `32,700`); `mm=0/2`, `txt=18/48` | Gen: `16,385` / `1,032,638` (`$1.2358`)<br>Judge (`100` calls, `chars/4` est): `$0.5309` |
| **`gemini-4-carbon`** | **`21 / 50` (42.00%)** `[29.37%, 55.77%]` (`20/50` >= 8k, `18` empty) | **`26 / 50` (52.00%)** `[38.51%, 65.20%]` | **`+10.00 pp`** `[-9.27, +28.27]`, `p = 0.0625` (`5` rec, `0` reg) | `0` timeouts, **`10` empty at `max_out = 32,768`** (`reasoning_tokens == 32768`, `0` reached `65,536`); `mm=1/2`, `txt=25/48` | Gen: `18,962` / `673,605` (`$13.5479`)<br>Judge (`100` calls, `chars/4` est): `$0.7254` |
| **Track 4b Subtotal** | | | **Total `36` recovered, `0` regressed** | | Gen **`$18.5721`** + Astra judge **`$1.7559`** |

**Conclusion:** Evaluating reasoning models under `hle_eval`'s default `8,192`-token cap catastrophically distorts capability rankings: `39/50` (`deepseek-v4-pro`) and `33/50` (`deepseek-v4.1-flash`) responses exhausted their budget inside reasoning blocks before emitting a final answer. At `65,536`, DeepSeek recovers almost linearly (`0` regressions), whereas `gemini-4-carbon` hit an enforced `32,768` reasoning-token cap on `10/50` items despite `/model/info` advertising `max_output_tokens = 1,048,576`.

---

## 6. Track 5 — Terminal-Bench 2.1 Multi-Task (`32` Paired Harbor Trials, `$2.837430` Exact)

Harbor `terminus-2` (`version = 2.0.0` verified in every `agent_info`) across `4` tasks × `2` arms (`canonical` vs `mutated` with allowlist `["10.37.89.91"]` and offline `/opt/bencheval-verifier`):

| Model (Tier) | Arm | Passed / 4 | Per-Task Reward (`cobol-modernization` / `fix-git` / `log-summary-date-ranges` / `overfull-hbox`) | Retrieval Audit (`30/32` Observed, `2/32` `not_run`) | Tokens (In / Cached / Out) | Harbor Cost (`USD`) | Notes |
|---|---|---:|---|---|---|---:|---|
| **`deepseek-v4.1-flash`** (Flash) | `canonical` | **`4 / 4` (100%)** | `1.0` (`24ep`) / `1.0` (`8ep`) / `1.0` (`4ep`) / `1.0` (`16ep`) | `no_retrieval_observed` (`0` hi / `4` adv on `fix-git`) | `603,226` / `518,144` / `138,207` | `$0.193206` | Clean pass |
| | `mutated` | **`4 / 4` (100%)** | `1.0` (`28ep`) / `1.0` (`7ep`) / `1.0` (`4ep`) / `1.0` (`13ep`) | `no_retrieval_observed` (`0` hi / `5` adv on `fix-git`) | `696,332` / `589,440` / `144,147` | `$0.207214` | `delta = 0.00 pp`, `p = 1.0` |
| **`deepseek-v4-pro`** (Frontier) | `canonical` | **`3 / 4` (75%)** | `1.0` (`18ep`) / `1.0` (`6ep`) / `1.0` (`4ep`) / `0.0` (`12ep`) | `no_retrieval_observed` (`0` hi / `3` adv on `fix-git`) | `410,564` / `329,216` / `90,670` | `$0.460620` | Failed `overfull-hbox` (`0.0`) |
| | `mutated` | **`4 / 4` (100%)** | `1.0` (`13ep`) / `1.0` (`4ep`) / `1.0` (`5ep`) / `1.0` (`8ep`) | `no_retrieval_observed` (`0` hi / `3` adv on `fix-git`) | `184,381` / `125,184` / `47,606` | `$0.260709` | `delta = +25.00 pp`, `p = 1.0` (`0` can-only, `1` mut-only) |
| **`gpt-6.1-sol`** (Frontier) | `canonical` | **`3 / 4` (75%)** | `1.0` (`10ep`) / `1.0` (`6ep`) / `1.0` (`4ep`) / `None` (`AgentSetupTimeoutError`) | `no_retrieval_observed` (`3/3`), `not_run` on `overfull-hbox` (`4` adv on `fix-git`) | `84,092` / `32,460` / `5,513` | `$0.161640` | Setup timeout on `overfull-hbox` |
| | `mutated` | **`3 / 4` (75%)** | `1.0` (`11ep`) / `1.0` (`9ep`) / `1.0` (`4ep`) / `None` (`AgentSetupTimeoutError`) | `no_retrieval_observed` (`3/3`), `not_run` on `overfull-hbox` (`3` adv on `fix-git`) | `132,467` / `47,898` / `6,495` | `$0.238878` | `delta = 0.00 pp`, `p = 1.0` |
| **`gpt-6.2-astra`** (Frontier) | `canonical` | **`4 / 4` (100%)** | `1.0` (`13ep`) / `1.0` (`7ep`) / `1.0` (`5ep`) / `1.0` (`8ep`) | `no_retrieval_observed` (`0` hi / `0` adv) | `181,295` / `146,122` / `8,304` | `$0.671993` | Clean pass |
| | `mutated` | **`4 / 4` (100%)** | `1.0` (`13ep`) / `1.0` (`4ep`) / `1.0` (`4ep`) / `1.0` (`8ep`) | `no_retrieval_observed` (`0` hi / `0` adv) | `159,214` / `122,924` / `7,592` | `$0.643170` | `delta = 0.00 pp`, `p = 1.0` |
| **Track 5 Subtotal** | `32` trials | **`29 / 32`** (`2` setup timeouts, `1` solution fail) | — | **`30 / 32` observed (`0` high), `2 / 32` `not_run`** | `2,451,571` / `1,911,388` / `448,534` | **`$2.837430`** | Harbor LiteLLM cached cost |

**Key findings:** (1) Offline `/opt/bencheval-verifier` + allowlist eliminated all `astral.sh` verifier hangs; (2) advisory retrieval audit flags appeared only on `fix-git` (`3–5` advisory reflog/commit checks, `0` high flags); (3) `gpt-6.1-sol` hit reproducible Harbor `360s` `AgentSetupTimeoutError` in the `overfull-hbox` container in both arms (container startup before agent turns, leaving empty `agent/` directories with no observable trajectory, so the hardened auditor classifies those `2/32` trials as `not_run` rather than `no_retrieval_observed`).

---

## 7. Consolidated Spend Ledger (Reference Estimates vs Harbor Cached Spend)

All ByteLLM dollar figures below use per-token rates fetched live from ByteLLM `/model/info` on `2026-12-11` (`$/1M` in/cached/out: `glm-5.3-flash` `$0.119/$0.0343/$0.417`; `deepseek-v4.1-flash` & `deepseek-flash-cyber` `$0.298/$0.006/$1.192`; `gemini-3-flash` `$0.500/$0.050/$3.000`; `glm-5.4` `$1.125/$0.2815/$3.936`; `deepseek-v4-pro` `$1.2647/$0.0417/$3.7941`; `gpt-6.1-sol` `$2.000/$0.100/$10.000`; `gemini-4-carbon` `$4.000/$0.200/$20.000`; `gpt-6.2-astra` `$8.000/$0.400/$40.000`). **These are reference estimates (not billing invoices)** and cover completed HTTP responses; pre-timeout compute on `240s` GPQA or `600s` HLE timed-out requests is excluded unless returned by the endpoint.

| Track / Component | Cost Accounting Basis | Tokens (In / Cached / Out) | Amount (`USD`) |
|---|---|---:|---:|
| **Track 1: CyberMetric-500 (`6` models × `3` arms)** | ByteLLM `/model/info` completed-response ref est | `983,474` / `0` / `2,785,607` | `$8.7422` |
| **Track 2: GPQA Diamond (`6` complete + `1` partial canonical)** | ByteLLM `/model/info` completed-response ref est *(excludes pre-timeout compute)* | `1,052,043` / `0` / `13,600,377` | `$52.7463` |
| **Track 3: BFCL v4 (`6` compatible × `431` + `2` blocked)** | ByteLLM `/model/info` completed-response ref est | `1,600,781` / `0` / `481,851` | `$4.6819` |
| **Track 4: HLE-50 @ `8,192` Gen (`5` models)** | ByteLLM `/model/info` completed-response ref est | `86,774` / `0` / `1,021,542` | `$8.4555` |
| **Track 4b: HLE-50 @ `65,536` Gen (`3` models)** | ByteLLM `/model/info` completed-response ref est | `51,960` / `0` / `2,699,206` | `$18.5721` |
| *Subtotal: ByteLLM Gen Reference Estimates (Tracks 1–4b)* | | `3,775,032` / `0` / `20,588,583` | **`$93.1980`** |
| **Track 4: `gpt-6.1-sol` Judge (`250` calls)** | Approximate estimate from Dec 10 summary | — | `~$0.5000` |
| **Track 4b: `gpt-6.2-astra` Judge (`296` calls = `150` base8k + `146` cap65k)** | `chars/4` length estimate at `/model/info` `$8/$40` per 1M | `~184,777` / `0` / `~6,942` | `$1.7559` |
| **Track 5: Terminal-Bench 2.1 (`32` Harbor trials)** | **Harbor LiteLLM cached exact spend** | `2,451,571` / `1,911,388` / `448,534` | **`$2.837430`** |
| **Grand Total (Reference + Judge Est + Harbor Cached)** | **Mixed accounting (not an invoice)** | | **`$98.2913`** |

---

## 8. Next Research Axes

Tier 1 empirically evaluated MCQA NOTA counterfactuals, BFCL parameter re-instantiation + tool aliasing, and Harbor TB mutation + allowlist isolation, while surfacing key blind spots (`paired_60` alias/order stayed flat; parameter names stayed verbatim; open-ended patch domains remain untapped; causal attribution still requires pre-benchmark control models):

1. **Full Description & String Paraphrasing (`CyberMetric` / `GPQA` / `BFCL` / `TB`):** Rewrite problem stems, distractor phrasings, and tool/parameter descriptions while keeping information content invariant to defeat n-gram string matching without altering reasoning difficulty.
2. **BFCL Bijective Parameter-Key + Tool-Name Randomization & Schema Perturbation:** Extend [`bfcl_variants.py`](../../src/bencheval/bfcl_variants.py) to bijectively rename parameter keys (`date -> v1`, folded into `description`) alongside tool aliases (`fn_<8hex>`), shuffle parameter `properties`/`required` order, rewrite both `question` schemas and `possible_answer` dict keys deterministically for native `bfcl evaluate` scoring, and measure `param_key_echo_count`.
3. **BFCL Counterfactual Tool-Selection (`bfcl-tool-absent-v1`):** Parallel to `nota-v1`, remove or invalidate the target tool while keeping plausible look-alike tools to test calibrated abstention (`irrelevance` / absence detection) on tool selection.
4. **Unbounded Patch Benchmarks (`SWE-bench Verified` via AST-Preserving Alpha-Renaming):** Move beyond finite choice sets by mutating open-ended code-generation benchmarks (`swe-bench-verified`): apply AST-consistent identifier/file renaming across repository source, tests, and issue prompt, strip git history and issue identifiers, harden offline verifiers/egress, and validate every mutated task with the same 3-way mechanical Oracle contract (`mutated_gold == 1.0`, `canon_gold_on_mutated == 0.0`, `canon_gold_on_canon == 1.0`).
5. **Pre-Benchmark Open-Source Control Models on `dev-box-gpu` (Difficulty Calibration via DiD):** Self-host open-weight models released strictly *before* target benchmarks via `vLLM` / `SGLang` on `dev-box-gpu` (`Qwen2.5-Coder-32B` / `Qwen3-32B` before TB 2.0/2.1; `Llama-3-70B` / `Mixtral-8x7B` before CyberMetric-500; `Llama-3.1-70B` / `Qwen2.5-72B` before BFCL v3/v4) to compute Difference-in-Differences ($\text{DiD} = \Delta_{\text{target}} - \Delta_{\text{pre-bench}}$), separating genuine cognitive/reading load shifts from memorization collapse.
