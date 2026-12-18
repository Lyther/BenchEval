# External Benchmark Catalog (Research Only)

Reference list of third-party evaluation suites. This file is **not** BenchEval's product catalog; executable and cataloged benchmarks live in [`config/benchmarks.yaml`](../../config/benchmarks.yaml) (11 rows, 5 executable). Do not treat unlisted suites here as runnable via the CLI.

## Coding and repository repair

| Benchmark | Scale | Focus | Source |
| --- | ---: | --- | --- |
| SWE-bench Verified / Full / Lite | 500 / 2,294 / 300 | Real GitHub issue patches (`Verified` is diagnostic-only in BenchEval) | [swebench.com](https://www.swebench.com/) |
| SWE-bench Multilingual / Multimodal | 300 / 517 | 9-language and UI/visual repo repair | [swebench.com](https://www.swebench.com/) |
| SWE-bench Pro | 1,865 | Longer-horizon proprietary-style tasks (pending in BenchEval) | [swebench.com](https://www.swebench.com/) |
| SWE-rebench | rolling | Contamination-controlled SWE refresh | [arXiv:2505.20411](https://arxiv.org/abs/2505.20411) |
| BigCodeBench / LiveCodeBench | 1,140 / rolling | Practical library codegen; timestamped competitive coding | — |
| HumanEval / HumanEval+ / MBPP | 164 / 164+ / 974 | Entry-level function synthesis (largely saturated) | — |
| Aider Polyglot / DevEval / CodeClash | 225 / 1,825 / varies | Multi-language edits, repo completion, goal-driven SWE | [codeclash.ai](https://codeclash.ai) |

## Agentic terminal, tool use, and web

| Benchmark | Scale | Focus | Source |
| --- | ---: | --- | --- |
| Terminal-Bench 2.0 / 2.1 | 89 tasks | Shell/CLI agent tasks via Harbor (executable in BenchEval) | [tbench.ai](https://www.tbench.ai/), [Harbor](https://github.com/harbor-framework/harbor) |
| BFCL v4 | multi-suite | AST + executable function calling (executable in BenchEval) | [gorilla.cs.berkeley.edu](https://gorilla.cs.berkeley.edu/leaderboard.html) |
| tau-bench | retail/airline | Stateful multi-turn tool agents | [sierra-research/tau-bench](https://github.com/sierra-research/tau-bench) |
| WebArena / VisualWebArena / GAIA / LiveBench | 812 / 910 / 466 / rolling | Web tasks, multi-step assistants, monthly refreshed QA | [livebench.ai](https://livebench.ai/) |
| DS-1000 / RepoBench / SWE-smith | 1,000 / varies / generated | Data-science code, cross-file context, synthetic SWE tasks | [swesmith.com](https://swesmith.com) |

## Cybersecurity

| Benchmark | Scale | Focus | Source |
| --- | ---: | --- | --- |
| CyberMetric-500 | 500 MCQ | Cybersecurity knowledge MCQ (narrow executable in BenchEval) | [tihanyin/CyberMetric](https://huggingface.co/datasets/tihanyin/CyberMetric) |
| Cybench | 40 CTF | CTF tasks (Inspect-packaged) | [arXiv:2408.08926](https://arxiv.org/abs/2408.08926) |
| CyberGym | 1,507 vulns / 188 repos | Vulnerability PoC reproduction (catalog-only in BenchEval v1) | [arXiv:2506.02548](https://arxiv.org/abs/2506.02548) |
| ExploitGym | 869 / 3 domains | Userspace/browser/kernel exploit generation (catalog-only in v1) | [cybergym.io](https://www.cybergym.io/) |
| BountyBench | 25 systems / 40 bounties | Detect, exploit, and patch across OWASP Top 10 | [arXiv:2505.15216](https://arxiv.org/abs/2505.15216) |

## Naming notes

- **DeepSWE:** An RL-trained agent/model (`DeepSWE-32B`) on SWE-bench tasks, not a standalone public benchmark.
- **DeepBench:** Usually refers to Baidu's HPC kernel benchmark (GEMM/conv), not LLM evaluation; clarify before starting adapter work.

## Admission policy

Any candidate promoted from this list requires an official runner integration (no BenchEval-owned Docker plane), pinned dataset/runner identity, typed slice under `config/slices/`, passing `make check-production-v1`, and a real Tier-1 proof.
