# 攻防与安全评测置信度体系（SV0-SV2 Score Trustworthiness）暨 M-AP1 同构防污染实证报告

| 元数据项 | 核验状态 |
| --- | --- |
| 生产基线（`main`） | `83a0bf5`（合入 PR #27 `954fef4` M-AP1 先导实证与 PR #30 `feat/score-validity` SV0–SV2，2026-12-17） |
| 门禁验证 | `cfd9237` 基线：`1,661` passed / `2` skipped，`86%` 覆盖率，`266` 锁包审计通过，`5/5` 留存 `private_proof_v1` 离线复验通过；`83a0bf5`（`main`）：`1,759` Linux 测试通过（另含独立计时测试），`86%` 覆盖率，`8/8` 浏览器验收通过，`43/43` 留存 `private_proof_v1` 摘要与清单完整性校验通过，`8/8` 暴露研究锁复现通过 |
| 证据截止日期 | `2026-12-18` |
| 未合并探索分支 | `[UNMERGED] feat/m-ap1-tier1-productization` @ `450ae0c`（`PR #29` 关闭未合并）；`[UNMERGED] feat/m-ap1-tier2-anti-pollution` @ `2cbf135`；`[UNMERGED / SUPERSEDED] docs/measurement-validity-proposal` @ `cca755b` |
| 证据边界 | `E-SV02`–`E-SV04` 与 `E-SV08` 属私有留存诊断复算，与生产准入协议严格区分；全部 M-AP1 变异运行仅标记 `diagnostic` |

## 1. 30 秒结论与生产目录就绪度

BenchEval 在 `main` @ `83a0bf5` 上同时交付了计分置信度防线（`SV0`–`SV2`）与同构防污染先导实证（`M-AP1`）：

- 计分与准入防线：`SV0`–`SV2` 封堵了缺项证据登记 `passed`、整片聚合误判平局、HLE 隐式截断、无日志 `retrieval_audit` 假阴性及缺测分母漂移五类测量失效，并在报告中固化 `ProtocolFieldDiff` 与 `FourFieldDisclosure`。
- 防污染先导实证：合入 `main` 的 `M-AP1` 先导实验以 `$2.480815` 总花费完成 CyberMetric-500、BFCL v4 与 Terminal-Bench 三类同构变换和机械证明；`optperm-v1` 在三款模型上几乎无波动，反事实 `nota-v1` 则测得 `-13.85 pp` 至 `-18.60 pp` 的配对差值（缺真项拒答失效）。
- 严格分支隔离：Tier 1 产品化（`450ae0c` / `PR #29`）与 Tier 2 深化（`2cbf135`）均未合入 `main`，不构成任何生产依赖；第 5 节单列其探索产出与 QA 修复，避免与生产能力混淆。

| 目录维度（`main` @ `83a0bf5`） | 数量 | 生产就绪明细 |
| --- | ---: | --- |
| 基准目录总计 | `11` | `5` 个 Tier-0 可执行（`terminal-bench`、`gpqa-diamond`、`hle`、`bfcl-v4`、窄准入 `cybermetric-500`）；`3` 个 `diagnostic`-only；`3` 个 pending |
| 模型注册表 / 路由 | `41` / `1` | `41` 个已配置模型，单一生产路由 `bytellm` |
| 运行时 / 准入原生 Agent | `2` / `0` | 运行时为 `claude-code`、`codex-cli`；`terminus-2` 已于 `2026-11-30` 退回 `draft`，当前无准入原生 Agent |

## 2. 原始标量分为何误导（证据 `E-SV01`–`E-SV12`）

脱离原生单位、预算上限、缺测集合与日志覆盖度直接读取标量总分，会把执行故障、网关参数改写和题目难度偏移混淆为模型能力变化。

| 证据编号 | 来源性质 | 失效机制 | 关键观测事实 |
| --- | --- | --- | --- |
| `E-SV01` | 生产留存证据 | 整片聚合塌缩与单位错配 | HLE A（`1/2 = 50%`）与 HLE B（`0/2 = 0%`）均落为 `primary_pass = False`（`0/1`），旧版 `compare` 报告有效 `0` 差值平局；启动前 `runtime_config_drift`（HLE C/D，`0` 次评判）仍显示 `0/2`；GPQA `8/8`（`2 unique × 4 epochs`）对应 2 道独立题目重复 4 轮，不可折算为 8 个独立样本 |
| `E-SV02` / `E-SV10` | 私有留存诊断复算 | HLE 隐式截断与网关替换 | `_build_hle_commands` 硬编码 `--max_completion_tokens 8192`（CAIS 默认 `None`），放宽上限令 `deepseek-v4-pro` 配对上升 `+39.13 pp`（`p = 7.63e-6`） |
| `E-SV03` | 私有留存诊断复算 | GPQA 缺测过滤致分母漂移 | 6 模型诊断全部 `85` 条剔除均为预算失败，按全员完成子集过滤掩盖了 `-17.1 pp` 题目难度偏移 |
| `E-SV04` | 私有留存诊断复算 | 缺覆盖度的零发现假象 | `ap1_tier1/tb` `32` 次试跑含 `2` 次启动超时；`ap1_tier1/bfcl` `918` 条合格变异调用仅 `560` 条带 echo 字段 |
| `E-SV09` | 生产接口审计 | 登记门禁未核验计划集合 | 旧版 `evidence register --status passed` 放行仅含 `1/5` 计划任务的证据，也放行包含 `1` 条计划外 ID 的 `5` 条记录 |
| HLE 裁判计费 | 生产协议核查 | 裁判阶段 token 未计量 | CAIS HLE 裁判调用未纳入预测侧计费，现强制标记 `prediction_only_judge_unmetered` 并归档为 `partial_reference_estimate` |

### 2.1 HLE 截断复算与网关回环取证（`E-SV02` / `E-SV10`，私有留存诊断）

- HLE-50 离线诊断（3 模型、`146` 组配对）中，放宽输出上限带来的 `34/36` 次恢复来自 `8,192` 限制下的空字符串输出。
- 在 HLE-Verified（`0bc83643`：`18` Gold / `17` Revision / `15` Uncertain）未改动的 `18` 道 Gold 题上，`52` 组配对中 `17` 组恢复、`0` 组回退、`35` 组持平（零负向退化），排除了题面修订混杂。
- `deepseek-v4-pro` 在 `8,192` 下仅得 `3/46`（`39/50` 空字符串），提高至 `65,536` 后升至 `21/46`（`2` 空字符串、`4` 缺测），配对提升 `+39.13 pp`（`18` 恢复、`0` 回退，双侧精确符号检验 `p = 7.63e-6`）。
- 将 `4` 道缺测按最坏情形赋值后，覆盖全部 50 道计划题的 `Horowitz–Manski` 边界为 `[+36 pp, +44 pp]`（`42%–50%` 对比 `6%`），截断失真在最保守假设下依然成立。
- 本地 ByteLLM `452219d` + LiteLLM `1.108.17` 回环复现证实：显式传入 `8,192` 在 4 条路由均原样透传；若省略或传 `null`，网关会静默替换为默认上限（DeepSeek `393,216`、Gemini `1,048,576`、GPT `128,000`）。

### 2.2 分母漂移与缺覆盖零发现（`E-SV03` / `E-SV04`，私有留存诊断）

- GPQA 6 模型诊断（`E-SV03`）中，两款全量跑通的模型在 `142` 道全员完成题上得 `277/284`（`97.5%`），在其余 `56` 题上仅得 `90/112`（`80.4%`，难度偏移 `-17.1 pp`）；剔除预算失败题后分母系统性偏向简单题。
- `ap1_tier1/tb`（`E-SV04`）共 `32` 次试跑，仅 `30` 次具备 `usable` 轨迹，另 `2` 次为环境启动超时（`overfull-hbox__TTghAQm`、`overfull-hbox__MNRT953`）；`ap1_tier1/bfcl` 共 `32` 对、`918` 条合格变异调用，仅 `560/918` 携带 echo 字段（`459` tool-echo、`202` param-echo、`101` 重叠，实测 `0` 回声）。缺少覆盖度分母时，`0` 告警容易被误读为全量安全。

## 3. SV0–SV2 置信度工程架构与 ADR（`main` @ `83a0bf5`）

```mermaid
flowchart LR
    subgraph SV0["SV0 准入与登记门禁"]
        S0A["计划任务多重集与聚合槽位校验"]
        S0B["运行轴锁定 (judge / sha256 / max_completion_tokens)"]
        S0C["CLI 与 Console 共享 passed 登记门禁"]
        S0A --> S0B --> S0C
    end
    subgraph SV1["SV1 原生计分与离线复核"]
        S1A["零 I/O 原生单位解析 (judgments / scored_samples / cases / tasks)"]
        S1B["ADR-SV-02 整片聚合 compare 拒绝 (退出码 1, 零产物)"]
        S1C["bencheval proof explain 离线 HLE 重放校验"]
        S1A --> S1B
        S1A --> S1C
    end
    subgraph SV2["SV2 预算边界与四字段披露"]
        S2A["显式 max_completion_tokens 与后验捕获"]
        S2B["配对题项核算与 Horowitz–Manski 边界"]
        S2C["ADR-SV-04 可观测覆盖度 (缺失轨迹记为 not_run)"]
        S2D["ADR-SV-05 ProtocolFieldDiff 与 FourFieldDisclosure"]
        S2A --> S2B --> S2D
        S2C --> S2D
    end
    S0C --> S1A
    S1A --> S2A
    S1A --> S2C
```

### 3.1 SV0：计划集合与运行轴一致性门禁

- 统一入口：`src/bencheval/live_proof.py` 与 `src/bencheval/proof_bundle.py` 为 CLI `evidence register` 和 Console `OperatorOperations.register` 提供同一套准入校验逻辑。
- 硬性核验项：登记 `passed` 必须匹配精确的计划 task ID 多重集、绑定适配器声明的聚合槽位，并校验运行轴身份，涵盖 `effective_judge_model_id`、`producer_content_sha256` 及 HLE `max_completion_tokens`。

### 3.2 SV1：原生计分单位、整片聚合拒绝与离线解释

- 零 I/O 计分汇总：`src/bencheval/score_summary.py` 直接按基准原生单位（`judgments`、`scored_samples`、`cases`/`categories`、`tasks`）解析已加载记录；`main @ 83a0bf5` 已将 `gpqa`/`hle` 整片聚合行排除在 `aggregate_pass_hat_k` 与逐题对比之外，BFCL 类别级聚合的 `compare`/`pass^k`/通用通过率拦截在 Round 8 `R8-01` 专项修复中补齐。
- 聚合比较拒绝（`ADR-SV-02`）：全部 4 个 compare 模块遇整片聚合证据统一抛出 `ComparisonError`（退出码 `1`，零产物写入），输出可直接运行的 `bencheval report` 替代命令，并在 Console 侧对本地路径脱敏（`R8-01` 进一步覆盖 BFCL 类别级聚合）。
- 离线 proof 重放（`bencheval proof explain`）：通过 `dir_fd` 重验清单、拒绝重复 JSON 键、核查 `stderr.log` 全部 5 项小切片校准标记，并对 GPQA proof 返回 `rc=1`；已在 5 份留存 `private_proof_v1` 证据及无头 Chromium 中完成离线验证。

### 3.3 SV2：显式预算、边界统计、可观测覆盖与四字段披露

- 显式 HLE 输出上限：`SliceBudget` 与 `RunPlan` 支持 `max_completion_tokens`（为 `None` 时省略字段以保持非 HLE 计划摘要不变；`config/slices/hle-smoke.yaml` 显式配置 `8192`；非 HLE 适配器声明该字段时 fail-closed），并在执行后从裁判阶段启动证据回填实际参数与裁判模型溯源。
- 配对题项核算与边界：`src/bencheval/stats.py` 与 `src/bencheval/score_summary.py` 实现 `horowitz_manski_rate_bounds`、`horowitz_manski_diff_bounds` 及双向计划键双射校验；在 BFCL X3 `200` 配对样本（`157/25/10/8`）上复验 `p = 0.8145`，重复运行 `6` 处分歧复验 `p = 0.21875`。
- 可观测覆盖度分档（`ADR-SV-04`）：`src/bencheval/retrieval_audit.py` 定义四档 `ObservationStatus`（`usable`、`no_agent_material`、`partial_truncated`、`unreadable`），要求 Codex JSONL、Claude stdout 或 ATIF 包含真实 Agent 动作，并剔除 Claude 合成 API 报错信封（`isApiErrorMessage=True`、`model="<synthetic>"`）及会话配置文件；缺失或截断日志强制降为 `not_run`，同时完整保留正向 `retrieval_observed` 告警。
- 配置差异与四字段披露（`ADR-SV-05`）：`ProtocolFieldDiff` 遵循任意 `unknown`/`provisional` 永不判等原则（Console `"Inspect protocol diff"` 仅做配置比对，不计算分数差）；`FourFieldDisclosure` 参照 `arXiv:2608.29463`，退役 Axis 5 且绝不认证无污染。
- 归因与计量卫生：分离启动前失败与已启动失败，锁定 slot-0 单次归因，保留 BFCL 阶段延迟，并将仅含预测侧用量的 HLE 记录标为 `prediction_only_judge_unmetered`（降档为 `partial_reference_estimate`）。

### 3.4 架构决策记录（`ADR-SV-01`–`05`）

| ADR 编号 | 当前状态（`main` @ `83a0bf5`） | 工程职责 |
| --- | --- | --- |
| `ADR-SV-01` | 已实现（Implemented） | 绑定基准原生计分单位，分离聚合槽位与逐题 `pass^k` 统计口径 |
| `ADR-SV-02` | 已接受并实现（Accepted & Implemented） | 四处 compare 模块拒绝整片聚合逐题比较，以 `ComparisonError`（退出码 `1`）失败关闭 |
| `ADR-SV-03` | 提议中（Proposed） | 隔离题目人工标注、离线重判与诊断复算，禁止反向覆写原生证据 |
| `ADR-SV-04` | 已实现（Implemented） | 将 `retrieval_audit` 结论绑定至 `ObservationStatus` 覆盖度，无有效日志即记 `not_run` |
| `ADR-SV-05` | 已接受；披露层已实现 | 落地 `ProtocolFieldDiff` 与 `FourFieldDisclosure`，以可复核事实取代无污染背书 |

## 4. M-AP1 合并先导实证结果（`main` @ `83a0bf5`，PR #27）

```mermaid
flowchart TD
    UP["上游锁定语料 (CyberMetric-500 / BFCL v4 / Terminal-Bench)"]
    CM["CyberMetric 变换 (optperm-v1 / nota-v1)"]
    BF["BFCL v4 变换 (alias / param-reinst / tool-order)"]
    TB["Terminal-Bench 变换 (fix-git 变异与 gost 白名单)"]
    MP["内容寻址与零开销机械证明 (Proof A-D)"]
    AU["可观测覆盖度与回声审计 (usable coverage / retrieval_audit / echo)"]
    DG["diagnostic 隔离输出 (严禁登记为 canonical passed)"]
    FD["非认证四字段披露 (FourFieldDisclosure, 不认证无污染)"]
    NC["基线目录冻结 (config/benchmarks.yaml 永不改写)"]

    UP --> CM
    UP --> BF
    UP --> TB
    CM --> MP
    BF --> MP
    TB --> MP
    MP --> AU
    AU --> DG
    DG --> FD
    NC -.-> UP
    NC -.-> DG
```

`M-AP1` 合并先导实验完整记录于 `docs/context/anti-pollution-evaluation-results-20261207.md`，在 ByteLLM 三款低成本模型上执行，全部产出标记 `diagnostic`，总付费花费 `$2.480815`（Stage 4 冒烟 `$0.189883` + Stage 5 多模型实证 `$2.290932`），全程未改动 `config/benchmarks.yaml` 或 `site-packages` 中的上游评测包。

### 4.1 Stage 3 零开销机械证明（Proof A–D，`$0`）

| 机械证明 | 覆盖基准与实现模块 | 核验结果 |
| --- | --- | --- |
| Proof A | BFCL v4（`src/bencheval/bfcl_variants.py`） | `bfcl-tool-alias-v1`（重命名为 `fn_<8hex>`）在 `multiple` 与 `parallel_multiple` 均达成变异答案 `200/200` 通过、原答案 `0/200` 通过；`param_reinst_17`（`bfcl-param-reinst-v1` 与 `bfcl-param-reinst-alias-v1`）均达成变异 `17/17` 通过、原答案 `0/17` 通过 |
| Proof B | CyberMetric-500（`src/bencheval/cybermetric_variants.py`） | `optperm-v1` 实现 `500/500` 题完全错排（`0` 题保留原答案字母）；`nota-v1` 通过正则过滤剔除 `16` 道自指题干后，机械完成 `484` 题均衡拆分（`242` `true_present` / `242` `true_absent`）与键槽校验（等价选项语义审计需单独处理，见第 6 节与 `R8-04`） |
| Proof C | Terminal-Bench 回溯审计（`src/bencheval/retrieval_audit.py`） | 回溯扫描 `86` 次历史试跑（`50` 次含 `agent/` 日志），修复 4 类误报规则后达成 `0` 误报；其余 `36` 次无 `agent/` 日志的旧试跑在 `SV2.3` 下已转为 `not_run` |
| Proof D | Terminal-Bench 变异与隔离 | `fix-git` 变异任务 Harbor Oracle 得分 `1.0`、原题 `solve.sh` 得分 `0.0`；Harbor `gost` 白名单边车（`10.37.89.91`）阻断 `github.com` 与 `example.com` 同时放行本地网关 |

### 4.2 CyberMetric-500 多模型实证（`N=132`，`1,188` 次题目-模型-试验臂评测，`1,259` 次记录尝试，含 Gemini 上 `32` 条重试记录、其中 `15` 条最终通过，`$1.582248`）

| 模型 | 试验臂 | 通过 / 合格 | 准确率 [Wilson 95% CI] | 配对差值 [Newcombe 95% CI], 精确 `p` | `true_present` / `true_absent` |
| --- | --- | ---: | --- | --- | --- |
| `gemini-3-flash-preview` | `canonical` | `124 / 132` | `93.94%` `[88.50%, 96.90%]` | - | - |
| `gemini-3-flash-preview` | `optperm-v1` | `126 / 132` | `95.45%` `[90.44%, 97.90%]` | `+1.52 pp` `[-4.31, +7.48]`, `p=0.625` | - |
| `gemini-3-flash-preview` | `nota-v1` | `103 / 131` | `78.63%` `[70.84%, 84.78%]` | `-16.03 pp` `[-24.28, -7.93]`, `p=5.72e-6` | `96.92%` / `60.61%` |
| `glm-4.7` | `canonical` | `122 / 131` | `93.13%` `[87.46%, 96.34%]` | - | - |
| `glm-4.7` | `optperm-v1` | `125 / 132` | `94.70%` `[89.46%, 97.41%]` | `+1.53 pp` `[-4.65, +7.82]`, `p=0.688` | - |
| `glm-4.7` | `nota-v1` | `104 / 131` | `79.39%` `[71.67%, 85.43%]` | `-13.85 pp` `[-22.26, -5.50]`, `p=0.000912` | `93.94%` / `64.62%` |
| `openai_qwen3-next-80b-a3b-instruct` | `canonical` | `125 / 130` | `96.15%` `[91.31%, 98.35%]` | - | - |
| `openai_qwen3-next-80b-a3b-instruct` | `optperm-v1` | `126 / 132` | `95.45%` `[90.44%, 97.90%]` | `-0.77 pp` `[-6.31, +4.67]`, `p=1.0` | - |
| `openai_qwen3-next-80b-a3b-instruct` | `nota-v1` | `102 / 131` | `77.86%` `[70.02%, 84.12%]` | `-18.60 pp` `[-26.85, -10.60]`, `p=3.03e-6` | `95.45%` / `60.00%` |

三款模型在 `optperm-v1` 上的配对差值均不具统计显著性（`p>=0.625`），而在 `nota-v1` 上呈一致大幅回落（`p<=0.000912`），主因均为 `true_absent` 识别率跌至 `60.00%–64.62%`，同时 `true_present` 保持 `93.94%–96.92%`。

**2026-12-18 离线复算敏感性补充（`$0` 费用，全量 `1,188` 条题目-模型-试验臂评测记录 / `1,259` 次记录尝试，不将尝试数等同于计费请求数）：** 剔除历史 `N=132` 队列中的 IPv6 回环等价题 `cybermetric-33f7c21cab97aaa0`（三模型原题/置换均对、删键均错）后，剩余 `N=131` 计划题的 NOTA 配对差值调整为 Gemini `-15.38 pp`（`shared N=130`，`p=1.10e-5`，缺测边界 `[-15.27, -14.50] pp`）、GLM `-13.18 pp`（`shared N=129`，`p=0.001514`，边界 `[-13.74, -12.21] pp`）、Qwen `-17.97 pp`（`shared N=128`，`p=5.65e-6`，边界 `[-18.32, -16.03] pp`）；净降幅完全集中于 `true_absent`（`true_absent` 恢复/回退为 `0/20`、`1/20`、`0/23`，`true_present` 恢复/回退为 `1/1`、`4/2`、`2/2`，无净下降）。另按可观测分母拆分 `optperm-v1` 回声：Gemini `6` 次失败含 `2` 次不可解析输出，可观测错选回声为 `0/4`（GLM `3/7`，Qwen `3/6`）。该结果支持题型与缺真项识别敏感性结论，不构成训练数据污染证明。

### 4.3 BFCL v4 多轨道实证（`873` 次调用，`$0.604826`）

全部 `228` 次合格别名调用与 `100` 次合格参数重实例化调用（两者存在 `50` 次重叠）均录得 `0` 次原始工具名或旧参数回声；`gemini-3-flash-preview-fc` 因 Vertex OpenAPI schema 严格校验产生 `19` 次 HTTP 400 错误。**2026-12-18 种子勘误：** 历史实验记录的活动种子为 `m-ap1-bfcl-20261207`（用于 `bfcl-tool-alias-v1`），而 `bfcl-tool-order-v1` 实际执行采用冻结变换种子 `bfcl-tool-order-v1`；按活动种子重放会在每模型 `15/60` 题（全部选中观测 `45/180`，合格观测 `44/178`）上出现顺序差异，按实际种子 `bfcl-tool-order-v1` 重放则 `180/180` 零偏差复现留存文件哈希：

| 模型 | 轨道 | 试验臂结果明细 | 相对 canonical 变化与备注 |
| --- | --- | --- | --- |
| `gemini-3-flash-preview-fc` | `param_reinst_17` | canon `15/16` → reinst `16/16` → reinst+alias `16/16` | `0` 回声；含 Vertex schema HTTP 400 缺测 |
| `gemini-3-flash-preview-fc` | `paired_60` | canon `81.03%` / tool-order `84.48%` / tool-alias `87.93%` | 配对检验 `p>=0.219`，无表面捷径回落 |
| `gemini-3-flash-preview-fc` | `live_60` | `34/50`（`68.00%`） | 相对 `paired_60` canonical 差值 `-13.03 pp`（含 `10` 次 HTTP 400） |
| `glm-4.7-fc` | `param_reinst_17` | canon `16/17` / reinst `16/17` / reinst+alias `16/17` | 三臂持平，`0` 基础设施失败 |
| `glm-4.7-fc` | `paired_60` | canon `88.33%` / tool-order `91.67%` / tool-alias `90.00%` | 配对检验 `p>=0.50` |
| `glm-4.7-fc` | `live_60` | `47/60`（`78.33%`） | 相对 `paired_60` canonical 差值 `-10.00 pp` |
| `qwen3-next-80b-fc` | `param_reinst_17` | canon `16/17` / reinst `16/17` / reinst+alias `16/17` | 三臂持平，`0` 基础设施失败 |
| `qwen3-next-80b-fc` | `paired_60` | canon `83.33%` / tool-order `85.00%` / tool-alias `81.67%` | 配对检验 `p=1.0` |
| `qwen3-next-80b-fc` | `live_60` | `40/60`（`66.67%`） | 相对 `paired_60` canonical 差值 `-16.67 pp` |

### 4.4 Terminal-Bench 配对 `fix-git` 实证（`6` 次试跑，新增花费 `$0.103858`）

| 模型 | `modified_allowlist` 得分与审计 | `canonical` 得分与现场归因 |
| --- | --- | --- |
| `glm-4.7` | `1.0`（`no_retrieval_observed`） | `1.0`（正常完成修复并通过验证） |
| `gemini-3-flash-preview` | `1.0`（`no_retrieval_observed`） | `0.0`（交互陷入 `less` 分页器） |
| `openai_qwen3-next-80b-a3b-instruct` | `1.0`（`no_retrieval_observed`） | `0.0`（`9` 步完成 git 修复，但上游 `test.sh` 请求 `astral.sh` 遇 `HTTP 504`） |

## 5. 未合并探索分支进展（非 `main` 生产依赖）

以下三条分支均未合入 `main` @ `83a0bf5`，任何生产评测或准入决策均不依赖其代码与数据。

### 5.1 `[UNMERGED]` `feat/m-ap1-tier1-productization`（`450ae0c`，`PR #29` 已关闭未合并）

该分支按 `2026-12-17` 负责人决策关闭未合并，基线停留在 `SV0`–`SV2` 之前的 `954fef4`，无生产依赖：

- 变体工具链与 TB 机械验证：实现 `bencheval variant {cybermetric,gpqa,bfcl,tb-mutate}`、`gpqa_variants.py` 与 `tb_variants.py`；5 个 TB 任务中 `4/5` 通过机械证明（`fix-git`、`log-summary-date-ranges`、`overfull-hbox`、`cobol-modernization`），`modernize-scientific-stack` 触发 `1,800s` Docker 构建超时。
- 6 模型实证摘要：CyberMetric（`N=500`）中 `optperm-v1` 差值 `-0.88` 至 `+0.40 pp`（`p>=0.503`），`nota-v1` 差值 `-13.43` 至 `-18.59 pp`（`true_absent` `52.89%–69.83%`）；GPQA（`N=198`）中 `optperm` 差值 `-0.70` 至 `+3.68 pp`，`nota` 差值 `-2.86` 至 `-8.94 pp`；BFCL（`6` 个通过模型、`2,557` 条合格调用）维持 `0` 表面回声且 `live_200` 为 `71.11%–78.50%`（HLE-50 截断诊断见第 2.1 节）。
- 上游兼容性暴露：`bfcl_eval` 内置 `temperature=0.001` 导致 `gpt-6.1-sol-fc` 与 `gpt-6.2-astra-fc` 各发生 `431/431` 次 HTTP 400 失败。
- QA Round 1 修复（`F001`–`F015`）：引入位置中性文案 `optperm-v2`/`nota-v2`（`F002`）、以 `public_possible` 替代 `known_contaminated`（`F003`）、收紧 GPQA 答案提取（`F004`）、空轨迹强制记 `not_run`（`F009`）、改用全精度二项检验（`F012`）、落地 AR-37 种子隔离（`F013`），以及升级 `nicegui` 移除 `orjson`（`F015`，该项已通过 `6437fc2` 合入 `main`）。

### 5.2 `[UNMERGED]` `feat/m-ap1-tier2-anti-pollution`（`2cbf135`）与已取代提案（`cca755b`）

- `feat/m-ap1-tier2-anti-pollution` @ `2cbf135`（堆叠于 `450ae0c` 之上）：新增 BFCL 参数键/schema 别名化与 tool-absent 变体（`f36c1a8`）、纳入 `deepseek-v4.1-flash-1214`、实现 SWE-bench AST alpha-renaming（`9e8ca1e`），并通过 `T2-F001` 改为从变换后语法树派生变异补丁且保持静态 `__all__`（`2cbf135`）。
- `[UNMERGED / SUPERSEDED]` `docs/measurement-validity-proposal` @ `cca755b`：早期提案已被合入 PR #30 的 `docs/score-trustworthiness-architecture` 正式取代。

## 6. 归因边界、构念效度限制与未解阻塞项（证据 `E-SV05` / `E-SV08` / `E-SV11`）

- 训练暴露归因上限（CleanScore Study 9，`arXiv:2609.22183v2`）：在 200 父题 × 4 模型家族 × 4 种子的对照中，训练暴露使原题准确率上升 `+25.19 pp`，同时使改写题上升 `+19.19 pp`；仅凭"原题减改写题"差值接近零，会漏判大部分真实暴露。
- CyberMetric `nota-v1` 构念偏移与等价解（`E-SV08`，私有留存诊断复算）：`1,398/1,452` 条可解析删键样本中模型共选 `895` 次 NOTA；在 `canonical` 与 `optperm-v1` 均答对的条件下，缺键识别率为 `881/1,295`；在 `77/96` 道多模型出错题上所有出错模型集中选择同一干扰项。另确认 `cybermetric-33f7c21cab97aaa0`（IPv6 回环 `::1` 与 `0:0:0:0:0:0:0:1`，见 `RFC 4291 §2.2`）在删除原正确选项后其余选项仍保留等价合法答案，直接破坏 `true_absent` 判定前提；而同样含等价 IPv6 地址的 `cybermetric-e590f998af6ddff3` 专门考查零压缩书写格式，书写本身属考查目标，不可与前者一概自动剔除。
- Terminal-Bench 干预混杂：`modified_allowlist` 同步改变仓库结构与出口网络策略，且 canonical `fix-git` 受上游 `test.sh` 访问外部 `astral.sh` 触发 `HTTP 504` 干扰，配对分数差不能归因于单一防污染因素。
- 非认证原则与文献清理：`FourFieldDisclosure` 正式退役 Axis 5 且从不认证"无污染"；`no_retrieval_observed` 只表示在 `usable` 日志覆盖范围内未检出信号，不构成无检索证明；已撤稿的局部提示检测论文 `arXiv:2611.10307` 已标记为 `INVALIDATED`。
- 现存阻塞项：`SV2.1` 之后的在线 HLE 捕获受阻于 `config/slices/hle-smoke.yaml` 的裁判模型钉死值（`gpt-5.3-chat-2026-03-03` 与 ByteLLM 实际路由 `gpt-5.3-chat` 不一致并返回 HTTP 400，工程上刻意不静默改绑）；CAIS HLE 裁判调用成本目前仍未计量。

## 7. 最小 CLI 核验命令（`main` @ `83a0bf5`）

```bash
# 查看全量基准目录与可执行支持级别
bencheval list --execution-support all

# 离线执行摘要与清单完整性校验并解释 private_proof_v1（对 GPQA 返回退出码 1）
bencheval proof explain <proof-dir>

# 生成含原生单位、RunProtocolSnapshot 与 FourFieldDisclosure 的单次运行报告（字段级 ProtocolFieldDiff 需在多运行报告或 Console `Inspect protocol diff` 中比对两次运行）
bencheval report <evidence.jsonl> --output <report.md>

# 对比两次运行（遇整片聚合按 ADR-SV-02 退出码 1 拒绝并提示改用 report）
bencheval compare <baseline.jsonl> <current.jsonl> --output <diff.md>

# 通过 SV0 计划多重集与运行轴门禁登记 passed 证据
bencheval evidence register \
  --run-id <run-id> --benchmark <benchmark> --slice <slice> \
  --model <model> --status passed --evidence <evidence.jsonl>
```
