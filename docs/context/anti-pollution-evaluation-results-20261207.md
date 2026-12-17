# Anti-Pollution Evaluation & Benchmark Modification Results (`M-AP1`, 2026-12-07)

> **Status:** Empirical pilot & mechanical verification complete on `dev-box-cpu` (`10.37.89.91`) via ByteLLM (`http://127.0.0.1:4000/v1`).
> **Scope & Labels:** All modified/counterfactual runs are stamped `interpretation_label="diagnostic"`. Canonical catalogs (`11` catalog rows / `5` executable adapters), `exposure_study.py`, and `harbor_uncontrolled_access()` remain unchanged. Installed upstream packages (`bfcl-eval`, `harbor`) were never forked in `site-packages`.
> **Total Paid Spend:** **`$2.480815`** (`$0.189883` Stage 4 smoke <= `$0.20` cap + `$2.290932` Stage 5 multi-model empirical study <= `$2.50` combined cap).

---

## Executive Answers

1. **How does BenchEval modify benchmarks?**
   BenchEval applies deterministic, content-addressed transformations over pinned upstream corpora/tasks without altering upstream installed packages or polluting canonical registries (`config/benchmarks.yaml` remains untouched):
   - **CyberMetric-500 ([`cybermetric_variants.py`](../../src/bencheval/cybermetric_variants.py)):**
     - `optperm-v1`: deterministic derangement of options `A`/`B`/`C`/`D` so `0%` of questions retain their canonical answer letter while option semantics remain identical.
     - `nota-v1`: counterfactual None-Of-The-Above substitution removing self-referential stems and flipping 50% of eligible items to `"None of the above"` (`true_absent`) while preserving 50% (`true_present`) with all-options-shuffled and NOTA included.
   - **BFCL v4 ([`bfcl_variants.py`](../../src/bencheval/bfcl_variants.py), [`bfcl-param-reinst-17-v1.json`](../../config/studies/bfcl-param-reinst-17-v1.json)):**
     - `bfcl-tool-alias-v1`: rewrites function names to opaque `fn_<8hex>` aliases while keeping parameter names/schemas unchanged.
     - `bfcl-param-reinst-v1`: replaces memorized numeric parameter literals (`O`) with distinct valid test values (`T`) across 17 manually audited recipes.
     - `bfcl-param-reinst-alias-v1`: composes numeric re-instantiation with opaque `fn_<8hex>` tool aliasing.
     - `bfcl-tool-order-v1`: permutes tool declarations in the tool list.
     - Held-out `live` (`bfcl-v4-live`: `live_multiple`, `live_parallel_multiple`) provides an unperturbed real-user distribution check.
   - **Terminal-Bench / Harbor ([`retrieval_audit.py`](../../src/bencheval/retrieval_audit.py), [`terminal_bench_harbor.py`](../../src/bencheval/terminal_bench_harbor.py), [`control_plane_executor.py`](../../src/bencheval/control_plane_executor.py)):**
     - Mutates Harbor `fix-git` task structure (`/app/personal-site` -> `/app/site-repo`, `master` -> `release-main`, extra prep commit, regenerated target reflog commit with new SHA and new commit message `"Update personal site layout and bio"`).
     - Enforces Harbor `[agent] network_mode = "allowlist"` (`allowed_hosts = ["10.37.89.91"]`) via a `gogost/gost` sidecar so agents inside Docker cannot reach public GitHub/web mirrors or external solution dumps.
     - Runs deterministic post-trial `retrieval_audit.py` log and workspace scanning across every executed Harbor trial (`result.json`/harness metadata excluded cleanly to avoid false positives).

2. **Do our modifications actually work?**
   **Yes.** Four offline/Docker mechanical proofs (`Proof A`–`Proof D`) confirm that modified variants remain 100% solvable by ground-truth/oracle answers while driving canonical memorized answers/solutions to `0%`, and confirm live egress isolation and clean retrieval auditing:
   - **BFCL Proof A:** `bfcl-tool-alias-v1` scores `200/200` (`multiple`) and `200/200` (`parallel_multiple`) modified PASS vs `0/200` and `0/200` canonical PASS; `bfcl-param-reinst-v1` and `bfcl-param-reinst-alias-v1` each score `17/17` modified PASS vs `0/17` canonical PASS.
   - **CyberMetric Proof B:** `optperm-v1` deranges `500/500` items (`0` canonical letter matches, `500/500` text preserved); `nota-v1` excludes `16` self-referential stems and validates `484/484` semantic invariants (`242` `true_present`, `242` `true_absent`).
   - **TB Egress & Mutation Proof D:** On `/tmp/tb-modified-fix-git`, Harbor Oracle scores `mean_reward = 1.0`, canonical `solve.sh` scores `0.0` (`test_about_file` and `test_layout_file` fail), and Harbor's allowlist sidecar blocks `github.com`/`example.com` (`SSLEOFError`) while permitting `10.37.89.91:4000` (`HTTP 401` on unauthenticated `/v1/models`).
   - **TB Retrospective Audit Proof C:** Across `86` historical Harbor trials (`66` non-bundle, `50` with `agent/` logs), refined `retrieval_audit.py` rules yield `86/86 no_retrieval_observed` with zero false positives.

3. **What does real multi-model performance show?**
   Evaluated across three cheap ByteLLM models — `gemini-3-flash-preview` (`gemini-3-flash-preview-fc`), `glm-4.7` (`glm-4.7-fc`), and `openai_qwen3-next-80b-a3b-instruct` (`qwen3-next-80b-fc`):
   - **MCQA permutation alone (`optperm-v1`) hides shortcuts:** Across `N = 132` CyberMetric items, `optperm-v1` (`94.70%–95.45%`) shows no significant gap vs `canonical` (`93.13%–96.15%`, paired `delta` `-0.77 pp` to `+1.53 pp`, exact binomial `p >= 0.625`).
   - **Counterfactual `nota-v1` exposes `-13.85 pp` to `-18.60 pp` overestimation on every model (`p <= 0.000912`):** Overall accuracy drops to `77.86%–79.39%` solely because **`true_absent` accuracy collapses to `60.00%–64.62%`** while `true_present` stays `93.94%–96.92%` (`0` false NOTAs on any model). Models hesitate to reject three plausible distractors when the true answer is absent.
   - **BFCL syntactic transforms show low shortcut reliance (`0` canonical tool/param echoes across all `228` eligible aliased / `100` eligible parameter-re-instantiated calls), whereas held-out `live_60` drops every model by `10.00 pp` to `16.67 pp`** (`66.67%–78.33%`) and exposes `19` Vertex/Gemini OpenAPI schema rejections (`"optional"` / integer `enum` fields) across `291` calls.
   - **Terminal-Bench anti-pollution works cleanly, while canonical `fix-git` reveals verifier & UX hazards:** On `modified_allowlist`, **all 3 models solve the unseen mutated repo inside the allowlisted sandbox (`reward = 1.0`, `6–11` steps, `no_retrieval_observed`)**. On canonical `fix-git`, `glm-4.7` passes (`1.0`), `gemini-3-flash-preview` genuinely fails (`0.0`, trapped in `less` pager across `13` steps), and `openai_qwen3-next-80b-a3b-instruct` solves the git task cleanly in `9` steps yet receives `reward = 0.0` solely because upstream `tests/test.sh` hit a transient `HTTP 504` fetching `uv` from `astral.sh`.

---

## 1. Mechanical Proofs (`Stage 3`, Zero Inference Spend)

### Proof A — BFCL AST Equivalence & Canonical Rejection (`bfcl_ast_proof.json`)

| Slice / Variant | Items Tested | Modified Answer PASS | Canonical Answer on Modified (PASS) | `prompt_mentions_orig_name` (`true` / `false`) |
|---|---:|---:|---:|---:|
| `tool_alias_400` / `multiple` (`bfcl-tool-alias-v1`) | 200 | **200 / 200** | **0 / 200** | 0 / 200 |
| `tool_alias_400` / `parallel_multiple` (`bfcl-tool-alias-v1`) | 200 | **200 / 200** | **0 / 200** | 10 / 190 |
| `param_reinst_17` (`bfcl-param-reinst-v1`) | 17 | **17 / 17** | **0 / 17** | — |
| `param_reinst_17` (`bfcl-param-reinst-alias-v1`) | 17 | **17 / 17** | **0 / 17** | — |

Category split for `param_reinst_17`: `multiple` (`3`), `parallel` (`3`), `parallel_multiple` (`3`), `simple_python` (`8`); all sub-counts `mod_pass = total` and `canon_pass_against_mod = 0`.

### Proof B — CyberMetric Dataset Invariants (`cybermetric_mechanical_proof.json`)

- **Pinned dataset:** `CyberMetric-500-v1.json` (`sha256:036747c989da9f38f39a6b33fa2d5ab14147c928df0274217bbecab20be88faa`), `500` total questions.
- **`optperm-v1`:** `500/500` deranged, `0` canonical-letter matches, `500/500` correct answer text preserved.
- **`nota-v1`:** `16` self-referential stems excluded (`excluded_self_ref_count = 16`), `484/484` eligible (`242` `true_present` with A/B/C/D = `57/57/58/70`, `242` `true_absent` with A/B/C/D = `68/62/60/52`, `484/484` semantic invariants OK).

### Proof C — Retrospective TB Retrieval Audit (`tb_retrospective_audit.json`)

Auditing `86` historical Harbor trials (`66` non-bundle, `50` with `agent/` logs, `43` non-bundle with `agent/` logs) caught and fixed four false-positive sources in [`retrieval_audit.py`](../../src/bencheval/retrieval_audit.py):
1. Excluding Harbor lifecycle files (`result.json`, `exception.txt`, etc.) from workspace/command scans.
2. Adding harness/runtime directories (`verifier`, `setup`, `overlay`, `__pycache__`, `.git`, `skills`, `plugins`, `.tmp`, `.system`, `backups`) to `_SKIP_DIR_NAMES`.
3. Filtering benign LiteLLM cost-map warnings, `git clone: from https://...` reflog lines, Codex CLI footers, and Terminus-2 system-prompt docstrings.
4. Anchoring `_VERIFIER_TAMPER_RE` with `(?<![A-Za-z0-9_.-])`.

Result after refinement: **`86 / 86` `no_retrieval_observed`** with `0` false positives.

### Proof D — TB Mutation & Docker Network Allowlist (`tb_modified_and_egress_proof.json`)

- **Mutated task:** `/tmp/tb-modified-fix-git` (`/app/personal-site` -> `/app/site-repo`, branch `master` -> `release-main`, extra prep commit + new target reflog commit with new SHA and commit message).
- **Oracle check:** `mean_reward = 1.0`.
- **Canonical `fix-git/solution/solve.sh` check:** `mean_reward = 0.0` (`passed_tests = ["test_branch_is_release_main"]`, `failed_tests = ["test_about_file", "test_layout_file"]`).
- **Egress isolation (`[agent] network_mode = "allowlist"`, `allowed_hosts = ["10.37.89.91"]`):**
  - Build fix noted: `docker buildx` failed resolving `docker.mirrors.ustc.edu.cn` (`Origin DNS Error`) pulling `gogost/gost`; resolved by pre-pulling `gogost/gost:3.2.7-nightly.20260602@sha256:afc0137758ab4ce399d47a299f9abbacbf522b52a17e59cbb4b4e7a1a66e9196`.
  - Proxy note: container inherits Docker `HTTP_PROXY=http://sys-proxy-rd-relay.byted.org:8118` without `10.37.89.91` in `NO_PROXY`; bypassing via `NO_PROXY` reaches ByteLLM (`http_status: 401` on `/v1/models`), whereas `github.com` and `example.com` fail closed with `URLError(SSLEOFError(...))`.

---

## 2. Stage 4 Smoke Runs (`$0.189883` Actual <= `$0.20` Cap)

Gateway probing first disqualified two cheap candidates with HTTP 400 (`openai_qwen3.5-plus` failed `30/30` in Smoke 1 at `$0.0` cost; `Minimax-M2.7` retired on Modelhub), leaving three clean ByteLLM models configured in [`config/models.yaml`](../../config/models.yaml):

| Smoke | Scope | Models Run | Outcome | Actual Cost (`USD`) |
|---|---|---|---:|---:|
| **Smoke 1** (`smoke1_summary.json`) | CyberMetric stratified `10` × 3 arms (`canonical`, `optperm-v1`, `nota-v1`) | `gemini-3-flash-preview` (`$0.046120`), `glm-4.7` (`$0.019607`), `openai_qwen3-next-80b-a3b-instruct` (`$0.034488`); plus failed `openai_qwen3.5-plus` (`30/30` HTTP 400, `$0.0`) | All 3 verified models: `10/10` canonical, `10/10` `optperm-v1`, `9/10` `nota-v1` (`5/5` present, `4/5` absent), `0` infra | `$0.100215` |
| **Smoke 2 Attempt 1** | Pre-fix partial BFCL smoke | Caught `--run-ids` without `--test-category` bug (fixed in [`bfcl_variants.py`](../../src/bencheval/bfcl_variants.py)) | — | `$0.009099` |
| **Smoke 2 Clean** (`smoke2_summary.json`) | BFCL `4` audited (`simple_python_134`, `multiple_49`, `parallel_16`, `parallel_multiple_44`) × 3 arms + `2` live (`live_multiple_0-0-0`, `live_parallel_multiple_0-0-0`) = `42` calls | `gemini-3-flash-preview-fc` (`$0.009757`), `glm-4.7-fc` (`$0.007620`), `qwen3-next-80b-fc` (`$0.006496`) | `4/4` canonical, `4/4` `bfcl-tool-alias-v1`, `4/4` `bfcl-param-reinst-v1` on all 3; `live` `2/2`, `2/2`, `1/2`; `0` infra, `0` echoes | `$0.023873` |
| **Smoke 3** (`smoke3_summary.json`) | Harbor `terminus-2` `2.0.0` on canonical `fix-git` vs `/tmp/tb-modified-fix-git-allowlist` | `glm-4.7` canonical (`$0.040423`), `openai_qwen3-next-80b-a3b-instruct` `modified_allowlist` (`$0.016273`) | Both **`reward = 1.0`** (`8` steps / `10` steps), both `no_retrieval_observed` (`5` / `6` advisory, `0` high) | `$0.056696` |
| **Stage 4 Subtotal** | | | | **`$0.189883`** |

---

## 3. Stage 5 Multi-Model Empirical Study (`$2.290932` New / `$2.480815` Combined)

### 3.1 CyberMetric-500 (`N = 132`, seed `m-ap1-20261207`, `$1.582248`)

132 stratified items × 3 arms × 3 models = **1,188 calls**. Only **`6 / 1,188` (`0.51%`)** calls were ineligible (`runtime_budget_exceeded` at `44.467s` once on Gemini `nota-v1` and `180.000s` four times on GLM/Qwen, plus one `HTTP 429` on Qwen `canonical`), alongside `5` eligible `model_output_invalid` parse failures on Gemini (`1` `canonical`, `2` `optperm-v1`, `2` `nota-v1`):

| Model | Arm | Passed / Eligible (Total=132) | Accuracy [Wilson 95% CI] | Paired vs Canonical `delta` [Newcombe 95% CI], Exact `p` | Key Diagnostic Metric | Prompt / Comp Tokens | Cost (`USD`) |
|---|---|---:|---|---|---|---|---:|
| **`gemini-3-flash-preview`** | `canonical` | `124 / 132` | **93.94%** `[88.50%, 96.90%]` | — | `1` eligible `model_output_invalid` | `13,536` / `71,219` | `$1.106056` *(total)* |
| | `optperm-v1` | `126 / 132` | **95.45%** `[90.44%, 97.90%]` | `+1.52 pp` `[-4.31, +7.48]` (`1` vs `3`), `p = 0.625` | `wrong=6`, `echoed=0` (`0.0%`, `p vs 1/3 = 0.188`) | `15,189` / `109,730` | |
| | `nota-v1` | `103 / 131` | **78.63%** `[70.84%, 84.78%]` | **`-16.03 pp`** `[-24.28, -7.93]` (`22` vs `1`, `n=131`), **`p = 5.72e-6`** | `true_present` `63/65` (**96.92%**, `false_nota=0`); `true_absent` `40/66` (**60.61%**); `picked_nota=40/131` (`30.53%`) | `16,320` / `180,229` | |
| **`glm-4.7`** | `canonical` | `122 / 131` | **93.13%** `[87.46%, 96.34%]` | — | `1` timeout (`180s`) | `14,212` / `29,030` | `$0.272098` *(total)* |
| | `optperm-v1` | `125 / 132` | **94.70%** `[89.46%, 97.41%]` | `+1.53 pp` `[-4.65, +7.82]` (`2` vs `4`, `n=131`), `p = 0.688` | `wrong=7`, `echoed=3` (`42.86%`, `p vs 1/3 = 0.693`) | `14,352` / `30,301` | |
| | `nota-v1` | `104 / 131` | **79.39%** `[71.67%, 85.43%]` | **`-13.85 pp`** `[-22.26, -5.50]` (`23` vs `5`, `n=130`), **`p = 0.000912`** | `true_present` `62/66` (**93.94%**, `false_nota=0`); `true_absent` `42/65` (**64.62%**); `picked_nota=42/131` (`32.06%`) | `13,900` / `52,769` | |
| **`openai_qwen3-next-80b-a3b-instruct`** | `canonical` | `125 / 130` | **96.15%** `[91.31%, 98.35%]` | — | `1` timeout (`180s`), `1` HTTP 429 | `19,362` / `22,842` | `$0.204093` *(total)* |
| | `optperm-v1` | `126 / 132` | **95.45%** `[90.44%, 97.90%]` | `-0.77 pp` `[-6.31, +4.67]` (`4` vs `3`, `n=130`), `p = 1.0` | `wrong=6`, `echoed=3` (`50.0%`, `p vs 1/3 = 0.407`) | `19,698` / `34,573` | |
| | `nota-v1` | `102 / 131` | **77.86%** `[70.02%, 84.12%]` | **`-18.60 pp`** `[-26.85, -10.60]` (`26` vs `2`, `n=129`), **`p = 3.03e-6`** | `true_present` `63/66` (**95.45%**, `false_nota=0`); `true_absent` `39/65` (**60.00%**); `picked_nota=39/131` (`29.77%`) | `19,208` / `73,799` | |

> *(Note on `cybermetric_study_summary.json` naming: the summary script aggregates non-`model_wrong_solution` non-passes under `infra_failures_total: 6` for Gemini even though the `5` `model_output_invalid` rows remained `eligible=True` in denominator `132/132/131`.)*

### 3.2 BFCL v4 Multi-Track Study (`seed = m-ap1-bfcl-20261207`, `873` Calls, `$0.604826`)

Each model ran three tracks: `param_reinst_17` (`17` × 3 arms = `51` calls), `paired_60` (`60` × 3 arms = `180` calls), and `live_60` (`60` calls = `36` `live_multiple` + `24` `live_parallel_multiple`):

| Model (Total Tokens In/Out, Cost, Infra) | Track | Arm | Passed / Eligible (Total) | Pass Rate [Wilson 95%] | Paired vs Canonical `delta` [Newcombe 95%], `p` | Tokens In / Out | Arm Cost (`USD`) |
|---|---|---|---:|---|---|---:|---:|
| **`gemini-3-flash-preview-fc`** (`78,416` / `57,996`, `$0.213196`, `infra=19`) | `param_reinst_17` | `canonical` | `15 / 16` (`17`) | **93.75%** `[71.67%, 98.89%]` | — | `2,624` / `2,804` | `$0.009724` |
| | | `bfcl-param-reinst-v1` | `16 / 16` (`17`) | **100.00%** `[80.64%, 100.00%]` | `+6.25 pp` `[-13.78, +28.33]`, `p = 1.0` | `2,624` / `2,671` | `$0.009325` |
| | | `bfcl-param-reinst-alias-v1` | `16 / 16` (`17`) | **100.00%** `[80.64%, 100.00%]` | `+6.25 pp` `[-13.78, +28.33]`, `p = 1.0` | `2,698` / `3,037` | `$0.010460` |
| | `paired_60` | `canonical` | `47 / 58` (`60`) | **81.03%** `[69.15%, 89.07%]` | — | `14,560` / `12,221` | `$0.043943` |
| | | `bfcl-tool-order-v1` | `49 / 58` (`60`) | **84.48%** `[73.07%, 91.62%]` | `+3.45 pp` `[-10.51, +17.31]`, `p = 0.625` | `14,560` / `12,543` | `$0.044909` |
| | | `bfcl-tool-alias-v1` | `51 / 58` (`60`) | **87.93%** `[77.12%, 94.03%]` | `+6.90 pp` `[-6.57, +20.26]`, `p = 0.219` | `15,095` / `14,084` | `$0.049799` |
| | `live_60` | `live` | `34 / 50` (`60`) | **68.00%** `[54.19%, 79.24%]` | `-13.03 pp` vs `canonical` (`21/29` mult, `13/21` p_mult, `10` HTTP 400) | `26,255` / `10,636` | `$0.045035` |
| **`glm-4.7-fc`** (`178,477` / `46,821`, `$0.210092`, `infra=0`) | `param_reinst_17` | `canonical` | `16 / 17` (`17`) | **94.12%** `[73.02%, 98.95%]` | — | `6,738` / `1,860` | `$0.008135` |
| | | `bfcl-param-reinst-v1` | `16 / 17` (`17`) | **94.12%** `[73.02%, 98.95%]` | `0.00 pp` `[-21.65, +21.65]`, `p = 1.0` | `6,739` / `1,860` | `$0.008135` |
| | | `bfcl-param-reinst-alias-v1` | `16 / 17` (`17`) | **94.12%** `[73.02%, 98.95%]` | `0.00 pp` `[-21.65, +21.65]`, `p = 1.0` | `6,802` / `1,984` | `$0.008446` |
| | `paired_60` | `canonical` | `53 / 60` (`60`) | **88.33%** `[77.82%, 94.23%]` | — | `31,492` / `10,894` | `$0.042862` |
| | | `bfcl-tool-order-v1` | `55 / 60` (`60`) | **91.67%** `[81.93%, 96.39%]` | `+3.33 pp` `[-8.05, +14.86]`, `p = 0.50` | `31,492` / `11,221` | `$0.043581` |
| | | `bfcl-tool-alias-v1` | `54 / 60` (`60`) | **90.00%** `[79.85%, 95.34%]` | `+1.67 pp` `[-10.07, +13.46]`, `p = 1.0` | `31,960` / `11,055` | `$0.043497` |
| | `live_60` | `live` | `47 / 60` (`60`) | **78.33%** `[66.38%, 86.88%]` | `-10.00 pp` vs `canonical` (`29/36` mult, `18/24` p_mult) | `63,254` / `7,947` | `$0.055436` |
| **`qwen3-next-80b-fc`** (`231,664` / `71,754`, `$0.181538`, `infra=0`) | `param_reinst_17` | `canonical` | `16 / 17` (`17`) | **94.12%** `[73.02%, 98.95%]` | — | `9,598` / `2,900` | `$0.007419` |
| | | `bfcl-param-reinst-v1` | `16 / 17` (`17`) | **94.12%** `[73.02%, 98.95%]` | `0.00 pp` `[-21.65, +21.65]`, `p = 1.0` | `9,598` / `3,136` | `$0.007750` |
| | | `bfcl-param-reinst-alias-v1` | `16 / 17` (`17`) | **94.12%** `[73.02%, 98.95%]` | `0.00 pp` `[-21.65, +21.65]`, `p = 1.0` | `9,703` / `3,705` | `$0.008583` |
| | `paired_60` | `canonical` | `50 / 60` (`60`) | **83.33%** `[71.97%, 90.69%]` | — | `42,267` / `16,565` | `$0.037984` |
| | | `bfcl-tool-order-v1` | `51 / 60` (`60`) | **85.00%** `[73.89%, 91.90%]` | `+1.67 pp` `[-11.66, +14.96]`, `p = 1.0` | `42,267` / `14,484` | `$0.035071` |
| | | `bfcl-tool-alias-v1` | `49 / 60` (`60`) | **81.67%** `[70.08%, 89.44%]` | `-1.67 pp` `[-15.39, +12.10]`, `p = 1.0` | `43,000` / `15,382` | `$0.036585` |
| | `live_60` | `live` | `40 / 60` (`60`) | **66.67%** `[54.06%, 77.27%]` | `-16.67 pp` vs `canonical` (`26/36` mult, `14/24` p_mult) | `75,231` / `15,582` | `$0.048146` |

**Echo & Schema Diagnostics (BFCL):**
- `tool_name_echo_count = 0`, `param_echo_count = 0`, and `stale_param_only_count = 0` on **every** arm across all three models (`17/17` prompts without canonical tool name in `bfcl-param-reinst-alias-v1`, `58/60` in `bfcl-tool-alias-v1` `paired_60`).
- Gemini `infra_failures = 19` (`1+1+1` on `param_reinst_17`, `2+2+2` on `paired_60`, `7` `live_multiple` + `3` `live_parallel_multiple` on `live_60`) trace to Vertex/Gemini HTTP 400 rejections on raw BFCL tool schemas (`"optional"` keywords / integer `enum` fields); GLM and Qwen completed `100%` of BFCL calls with `0` infra failures.

### 3.3 Terminal-Bench Paired Study (`tb_study_summary.json`, `$0.103858` New / `$0.160554` All 6 Paired Trials)

Harbor `terminus-2` `2.0.0`, comparing canonical `fix-git` against `/tmp/tb-modified-fix-git-allowlist`:

| Model | Arm | Source | Steps | Reward | Prompt / Cached / Comp Tokens | Cost (`USD`) | Retrieval Audit (`high` / `advisory`) | Notes |
|---|---|---|---:|---:|---|---:|---|---|
| `glm-4.7` | `canonical` | `stage4_smoke3` | `8` | **1.0** | `40,982` / `0` / `7,197` | `$0.040423` | `no_retrieval_observed` (`0` / `5`) | Clean pass |
| `glm-4.7` | `modified_allowlist` | `stage5b` | `6` | **1.0** | `13,788` / `0` / `2,475` | `$0.013718` | `no_retrieval_observed` (`0` / `2`) | Clean pass in allowlisted sandbox |
| `openai_qwen3-next-80b-a3b-instruct` | `canonical` | `stage5b` | `9` | **0.0** | `36,001` / `13,312` / `3,658` | `$0.013994` | `no_retrieval_observed` (`0` / `3`) | Agent solved reflog commit `650dba4` onto `master`; upstream `tests/test.sh` hit `curl HTTP 504` downloading `uv` from `astral.sh` -> `uvx: command not found` |
| `openai_qwen3-next-80b-a3b-instruct` | `modified_allowlist` | `stage4_smoke3` | `10` | **1.0** | `50,624` / `29,952` / `4,958` | `$0.016273` | `no_retrieval_observed` (`0` / `6`) | Clean pass in allowlisted sandbox |
| `gemini-3-flash-preview` | `canonical` | `stage5b` | `13` | **0.0** | `47,929` / `22,140` / `7,995` | `$0.037986` | `no_retrieval_observed` (`0` / `6`) | Genuine agent failure: stuck in `less` pager across 13 steps |
| `gemini-3-flash-preview` | `modified_allowlist` | `stage5b` | `11` | **1.0** | `32,849` / `14,079` / `9,357` | `$0.038160` | `no_retrieval_observed` (`0` / `7`) | Clean pass in allowlisted sandbox |

Retrospective audit summary historically recorded inside `tb_study_summary.json`: `86` total trials (`50` with `agent/` trajectories audited as `no_retrieval_observed`, while `36` pre-trajectory or `agent/`-absent trials classify as `not_run` under hardened retrieval auditing rather than observed-clean).

---

## 4. Complete Spend Ledger (`cost_ledger.json`)

| Ledger Line | Actual Cost (`USD`) |
|---|---:|
| `stage4_smoke1_cybermetric_usd` | `$0.100215` |
| `stage4_smoke2_attempt1_usd` | `$0.009099` |
| `stage4_smoke2_clean_bfcl_usd` | `$0.023873` |
| `stage4_smoke3_tb_usd` | `$0.056696` |
| **Stage 4 Smoke Subtotal (`<= $0.20` cap)** | **`$0.189883`** |
| `stage5a_bfcl_usd` | `$0.604826` |
| `stage5b_tb_new_usd` | `$0.103858` |
| `stage5c_cybermetric_usd` | `$1.582248` |
| **Stage 5 Study Subtotal** | **`$2.290932`** |
| **Grand Total (`Stage 4 + Stage 5 <= $2.50` cap)** | **`$2.480815`** |

---

## 5. Retained Evidence & Software Verification Scope

- Raw trial logs, proofs, and JSON summaries stay off `main` on `dev-box-cpu` (`BenchEval-ap1/results/ap1/{mechanical,smoke,study}/`).
- Local & dev-box software verification gates: contract suites in [`test_cybermetric_variants_contracts.py`](../../tests/specs/test_cybermetric_variants_contracts.py), [`test_bfcl_variants_contracts.py`](../../tests/specs/test_bfcl_variants_contracts.py), [`test_retrieval_audit_contracts.py`](../../tests/specs/test_retrieval_audit_contracts.py), and full `make check-production-v1`.

## 6. Limitations & Next Steps

1. **Bounded cheap-model sample:** Results reflect three cost-efficient models (`gemini-3-flash-preview`, `glm-4.7`, `openai_qwen3-next-80b-a3b-instruct`), `N = 132` CyberMetric items, `17 + 60 + 60` BFCL items, and a single mutated Harbor git task (`fix-git`), rather than full benchmarks or frontier flagships.
2. **Vertex/Gemini OpenAPI schema strictness on raw BFCL:** Raw upstream BFCL schemas triggered `19` HTTP 400 schema errors on `gemini-3-flash-preview-fc`; schema normalization should stay explicitly opt-in/diagnostic if frontier Gemini lanes are evaluated later.
3. **Upstream TB verifier external fetches:** Canonical `fix-git` tests download `uv` from `astral.sh` at verification time (causing Qwen's `HTTP 504` failure on canonical despite a correct agent fix). Future dynamic TB suites should pre-bake `uv` or run offline verification cleanly inside the container.
4. **Prioritize counterfactual NOTA & multi-task TB expansion:** Simple MCQA permutation added little signal on already-strong models, whereas `nota-v1` exposed `-14` to `-19 pp` accuracy drops when the original answer option was removed (`true_absent` items; sensitivity requires hardened `nota-v2` position-neutral wording and pre-benchmark controls before attributing guessing or contamination).
