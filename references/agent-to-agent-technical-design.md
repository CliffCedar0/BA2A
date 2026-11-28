# SABER 退役电池智能审计系统技术文档

## 1. 文档目的

本文档定义一个面向**碎片化证据条件下退役电池快速筛查与智能审计**的 `Agent-to-Agent (A2A)` 审计系统。系统不是让一个单体模型从原始遥测数据直接生成 SOH 数值或简单分类，而是把退役电池审计流程拆解为三个专职 Agent：

1. `Perception Agent`
2. `Computation Agent`
3. `Audit Decision Agent`

上一个 Agent 的结构化输出，是下一个 Agent 的唯一正式输入。系统目标是把 EV 原始充电数据逐步转化为：

- 可比较的标准化 SOH
- 可被下游流程消费的结构化证据包
- 可追溯、可声明边界、面向行动的五级分选决策卡（`high-confidence reuse` / `conditional reuse` / `further test` / `recycle` / `audit failed`）

## 2. 问题定义

当前退役电池评估研究主要存在三类断层。

- `RQ1`：BMS 输出通常是单维度、无协议绑定、无不确定性量化的 SOH 点估计，因此跨车辆、跨工况的结果不可直接比较，快速筛查风险高。
- `RQ2`：现有诊断模型虽然能输出残差、风险指标和机制相关特征，但这些结果通常停留在模型内部，缺乏标准字段、分解不确定性和数据质量信息，因此无法被审计流程稳定消费，也难以形成面向行动的分选判断。
- `RQ3`：现有方法通常止步于预测值和误差指标，缺乏带证据溯源、元认知声明、拒答机制和后续动作建议的审计级报告；如果直接让 LLM 自由生成，又会引入 fabricated reasoning 和 hallucination 风险。

在退役电池筛查与再利用决策场景下，系统不能只追求预测精度，还必须满足可比较、可审计、可行动和可操作防御四个要求。

## 3. 设计原则

本系统遵循以下原则。

- `串联专职化`：每个 Agent 只负责一个研究限制和一个信息变换步骤。
- `契约优先`：阶段之间传递 schema 约束的 JSON 或 Markdown，而不是松散 prompt 文本。
- `先证据后叙事`：报告层不能绕过证据层直接讲故事。
- `能力边界显式化`：证据不足时必须降级为受约束拒答，而不是生成模糊但看似合理的结论。
- `安全优先`：安全门控先于 SOH、置信度和 reuse 评分；过热、过充、热失控、过压、过流必须先拦截，未通过安全门不允许直接 reuse。
- `算法可插拔`：底层模型可以替换，但上层 evidence schema 必须保持稳定。
- `追溯内生化`：证据引用、适用边界和元认知声明是产物结构的一部分，不是事后补注。
- `先判断再处置`：审计输出必须落到分流建议、缺失项披露和补测动作，而不是停留在解释型 prose。

因此，本系统的核心约束不只是 prompt engineering，而是嵌入在整个 Agent-to-Agent 数据流中的结构性约束：感知层解决不可比，计算层解决不透明，审计层解决分选决策可审计性。

## 4. 参考对齐

## 4.1 Liu 风格开放 EV 场景

本项目的实验设定对齐 Liu 风格开放 EV 场景，特点包括：

- 大规模历史充电与行驶遥测数据
- 强烈的跨车辆、跨工况异质性
- 主要依赖部分充电片段，而不是实验室全充全放循环
- 结果面向下游评估与披露，而不是仅停留在模型 benchmark

这里需要区分两个相关但不同的数据参照。

- 你给出的 GitHub 仓库 `BatICM/battery-charging-data-of-on-road-electric-vehicles` 提供的是 `20` 辆商用电动车、约 `29` 个月的公开充电数据仓库。
- Liu 等人在 2025 年 Nature Communications 论文中描述的是 `300` 辆 EV、`3` 年监测周期的更大规模开放场景。

因此，本文档采用两层对齐方式：

- 在实验语义上，对齐 `300 辆车 / 大规模车队遥测` 的 Liu-scale 场景。
- 在可复现实验材料上，可使用你给出的 GitHub 开放仓库作为原型验证数据源。

你在口头设定中给出的 `300 辆车、约 72GB` 可视为本项目的目标规模假设。

## 4.2 BioClaw 架构借鉴

BioClaw 本身不是电池健康系统，但它提供了一种值得复用的工程模式：

- orchestrator 与执行环境分离
- skill-oriented 的任务组织方式
- 结构化工件驱动的阶段协作
- 领域工具通过 Agent 接口封装，而不是暴露给上层业务逻辑

BatteryClaw 借鉴的是 BioClaw 的系统组织方式，而不是生物信息学工具链本身。也就是说，本项目应保留：

- 按 Agent 划分的 skill 目录
- 显式的 artifact 产出
- 可追踪的串联执行链

同时，把 BioClaw 的生物信息工具替换为电池领域的感知、计算与审计技能。

## 5. 系统边界

## 5.1 当前版本范围

- `RQ1` 到 `RQ3` 组成主实验链
- 每个阶段都有明确输入输出契约
- 支持标准化 SOH、证据包和审计报告三类工件
- 支持 unconstrained vs constrained 报告对比实验

## 5.2 当前版本不覆盖

- 区块链锚定与市场级信任基础设施
- 实车云边协同在线部署
- 完整法律与合规工作流整合

`RQ4` 更适合作为跨层评估框架，`RQ5` 更适合作为 v2 信任扩展方向。

## 6. 总体架构

```mermaid
flowchart LR
    A["Liu 风格 EV 原始遥测<br/>充电与行驶数据"] --> T["Data Triage Gate<br/>格式与片段有效性检查"]
    T --> P["Perception Agent<br/>RQ1: 可比较、双维度、带不确定性的 SOH"]
    P --> S["standardized_soh.json"]
    S --> C["Computation Agent<br/>RQ2: 结构化证据包"]
    C --> E["evidence_package.json"]
    E --> D["Audit Decision Agent<br/>RQ3: qualification + risk-to-action 审计"]
    D --> R["audit_report.md / audit_metrics.json"]
```

其中 `Data Triage Gate` 是工程保护层，不是研究主层。它的作用是在主链路开始之前剔除格式错误、片段不足或不满足最低披露条件的输入。

## 7. 运行时架构

推荐的实现架构由五个平面组成。

## 7.1 Orchestration Plane

- 接收单车任务或批量车队任务
- 决定当前使用的模型家族与模板
- 按顺序调用三个 Agent
- 管理工件目录和运行状态

## 7.2 Skill Plane

每个 Agent 只能调用自己的专项 Skill。

- `Perception Agent skills`：协议绑定、特征提取、SOH 计算、不确定性输出
- `Computation Agent skills`：evidence schema 组装、不确定性分解、归因翻译、数据质量打分
- `Audit Agent skills`：claim trace 绑定、受约束报告生成、元认知声明、幻觉对比评估

## 7.3 Artifact Plane

每个阶段都要持久化不可变工件。推荐目录结构如下：

```text
artifacts/<vehicle_id>/<segment_id>/
  perception.standardized_soh.json
  computation.evidence_package.json
  audit.constrained_report.md
  audit.unconstrained_report.md
  audit.metrics.json
```

## 7.4 Schema Plane

系统由四类契约连接：

- 输入数据契约
- 标准化 SOH 契约
- 证据包契约
- 审计报告契约

## 7.5 Evaluation Plane

评估层负责统一计算：

- 预测性能指标
- schema 完整性
- 归因解释质量
- 审计可追溯性
- hallucination 与 meta-cognition 指标

## 8. 输入数据契约

最小 Liu 风格数据契约应包含以下字段：

- `terminaltime`
- `soc`
- `speed`
- `totalodometer`
- `chargestatus`
- `totalvoltage`
- `totalcurrent`
- `minvoltagebattery`
- `maxvoltagebattery`
- `mintemperaturevalue`
- `maxtemperaturevalue`
- `batteryvoltage`
- `probetemperatures`

其中：

- `batteryvoltage` 是单体电压序列
- `probetemperatures` 是温度探针序列

天气、电池类型、地理位置等上下文可作为可选 exogenous data 接入。

## 8.1 片段有效性条件

一个可进入披露级流程的候选充电片段，至少应满足：

- 可识别的充电区间
- 正向充电电流
- 接近满充结束
- 覆盖固定电压窗口
- 单体电压和温度序列可被稳定解析

协议绑定逻辑必须记录以下上下文：

- 温度带
- SOC 窗口
- 充电功率带
- segment 标识
- 数据质量标记

## 9. Agent 规格

## 9.1 Perception Agent

### 目标

Perception Agent 直接回答 `RQ1`。它的任务是把无协议绑定、单维度、无不确定性的 BMS 风格健康信号，转化为协议绑定、多维度、带不确定性声明的标准化 SOH。

### 输入

- 单车 Liu 风格原始遥测数据
- 可选模型 checkpoint
- 可选 OCV lookup 或校准资产

### 核心功能

1. 充电片段识别与有效性检查
2. 协议绑定
3. 多模态特征提取
4. 容量 SOH 计算
5. 能量 SOH 计算
6. 不确定性量化

### 输出契约

Perception Agent 输出 `standardized_soh.json`。

```json
{
  "vehicle_id": "ev-001",
  "segment_id": "segment-1024-1188",
  "protocol_id": "liu-bound-window-v1",
  "capacity_soh": 0.82,
  "energy_soh": 0.78,
  "predictive_mean": 0.82,
  "confidence_interval": [0.80, 0.84],
  "protocol_context": {
    "temperature_band_c": [18.0, 26.0],
    "soc_window": [0.31, 0.92],
    "power_band_kw": 21.4
  },
  "quality_flags": []
}
```

### 设计意义

这一层同时修复三个缺口：

- `protocol binding`：SOH 不再脱离测量条件
- `multi-dimensionality`：同时输出容量 SOH 与能量 SOH
- `uncertainty quantification`：输出不仅是点估计，还带置信区间

### 失败行为

如果输入片段不满足最低协议条件，则必须输出：

- `status = insufficient_evidence`
- 关键 SOH 字段置空
- 清晰的 insufficiency reasons
- 可供下游 Agent 使用的拒答型 payload

## 9.2 Computation Agent

### 目标

Computation Agent 直接回答 `RQ2`。它的任务是把数值型 SOH 输出转化为一个可被下游审计流程稳定消费、校验和复用的结构化证据包。

### 输入

- `standardized_soh.json`
- 特征摘要或模型输出摘要
- 片段级元信息

### 核心功能

1. schema 标准化
2. 不确定性分解
3. 数据质量评分
4. 物理归因翻译
5. 证据包组装

### 输出契约

Computation Agent 输出 `evidence_package.json`。

```json
{
  "schema_version": "batteryclaw-evidence-v1",
  "algorithm_family": "gpr",
  "capacity_soh": 0.82,
  "energy_soh": 0.78,
  "aleatoric_uncertainty": 0.03,
  "epistemic_uncertainty": 0.04,
  "data_quality_score": 0.91,
  "input_segment_metadata": {
    "vehicle_id": "ev-001",
    "segment_id": "segment-1024-1188",
    "protocol_id": "liu-bound-window-v1"
  },
  "physical_attribution": [
    "High-rate charging stress is present and may accelerate degradation.",
    "Elevated probe temperature suggests additional thermal burden."
  ],
  "quality_flags": []
}
```

### 必填字段

每个 evidence package 必须包含：

- `capacity_soh`
- `energy_soh`
- `aleatoric_uncertainty`
- `epistemic_uncertainty`
- `data_quality_score`
- `input_segment_metadata`
- `physical_attribution`
- `quality_flags`
- `algorithm_family`
- `schema_version`

### 设计意义

这一层解决的是“下游能不能消费”的问题。Audit Agent 不应关心底层到底是 `GPR`、`Random Forest` 还是 `LSTM`。只要 schema 不变，上层审计逻辑就不需要修改接口。

## 9.3 Audit Decision Agent

### 目标

Audit Decision Agent 直接回答 `RQ3`。它把 schema 约束的证据包转化为一个面向资格审查、面向行动的审计报告，同时抑制 unsupported reasoning，强制要求证据绑定、置信声明、超出能力范围声明和确定性的分流输出。

### 输入

- `evidence_package.json`
- 链路级元信息
- 报告模板与 claim trace schema

### 核心功能

1. 受约束资格审查报告生成
2. claim-to-evidence 绑定
3. 元认知声明
4. 证据不足时拒答
5. constrained vs unconstrained 对比
6. 确定性的分流与补测动作生成

### 输出工件

- `audit.constrained_report.md`
- `audit.unconstrained_report.md`
- `audit.metrics.json`

### 报告约束

最终资格审查报告中的每条结论都应包含：

- 结论句
- 至少一个 evidence reference
- 置信标签
- 适用边界说明
- 在无法判断时输出 `out_of_scope` 声明
- 明确的分流结果或补测动作

### Claim Trace 示例

```json
{
  "claim_id": "soh-estimate",
  "text": "Capacity SOH is estimated at 0.82 with guarded confidence.",
  "evidence_refs": [
    "capacity_soh",
    "aleatoric_uncertainty",
    "epistemic_uncertainty",
    "data_quality_score"
  ],
  "confidence_label": "guarded"
}
```

### 设计意义

生产路径中，Audit Agent 不允许直接读取原始时间序列。它只能消费证据包，而不能绕过中间层重新解释原始数据。这样可以从架构层防止报告层脱离证据自由发挥，并把最终资格审查判断绑定到可追溯证据。

## 10. 研究问题映射

| Research Question | 核心限制 | 负责 Agent | 主输出 | 验证目标 |
| --- | --- | --- | --- | --- |
| `RQ1` | 无协议绑定、单维度、无不确定性的 SOH | Perception Agent | `standardized_soh.json` | 可比较、完整、可信的 SOH |
| `RQ2` | 模型输出不透明、下游流程无法消费 | Computation Agent | `evidence_package.json` | 字段完整、可解释、可审计的证据 |
| `RQ3` | 没有资格审查级报告且 LLM 自由生成会幻觉 | Audit Decision Agent | 受约束资格审查报告 | 可追溯、面向行动、受治理的报告 |

## 11. 实验设计

## 11.1 RQ1：感知层实验

### 实验 RQ1-A：协议绑定实验

#### 目标

验证协议绑定是否能降低异质充电条件下 SOH 估计的波动性。

#### 设计

- 选择同一批车辆的多个充电片段
- 在温度、SOC 区间和充电功率上形成不同组合
- 分别计算绑定前 SOH 与绑定后 SOH

#### 自变量

- `unbound SOH`
- `protocol-bound SOH`

#### 因变量

- 同车 SOH 方差
- 标准差下降幅度
- `Protocol Binding Rate`
- 当标签可得时的 `MAPE / RMSE / Max AE`

#### 预期结果

协议绑定后的 SOH 应显著降低同车跨工况波动。

### 实验 RQ1-B：多维 SOH 表征实验

#### 目标

验证单一 capacity-based 指标是否会掩盖在 energy-based 视角下已经显著退化的车辆。

#### 设计

- 对所有有效车辆同时计算 `capacity SOH` 和 `energy SOH`
- 定义 `capacity-energy separation` 指标
- 统计“容量看起来尚可，但能量已明显下降”的隐性风险车辆比例

#### 建议规则

初步可采用：

- `capacity_soh - energy_soh >= 0.03`

作为 hidden-risk 阈值，并在后续敏感性分析中测试更严格阈值。

#### 因变量

- `Health Dimension Coverage`
- hidden-risk vehicle ratio
- capacity-energy gap 分布

#### 预期结果

车队中应存在非少量样本，其容量 SOH 看似正常，但能量 SOH 已显示运行层退化风险。

### 实验 RQ1-C：不确定性量化实验

#### 目标

证明两个预测均值相同的样本，可能因为区间宽度不同而具有完全不同的信息价值。

#### 设计

- 使用 `GPR` 作为首要不确定性感知基线
- 为每个样本输出 predictive mean 与 confidence interval
- 对比相同均值、不同区间宽度的车辆

#### 示例

- Vehicle A：`82%`，区间 `[80%, 84%]`
- Vehicle B：`82%`，区间 `[72%, 92%]`

#### 因变量

- 平均区间宽度
- calibration quality
- uncertainty-stratified error

#### 预期结果

带区间的输出应能清晰区分“有把握的 82%”与“证据很弱的 82%”。

## 11.2 RQ2：计算层实验

### 实验 RQ2-A：字段完整性验证

#### 目标

验证 evidence package 是否稳定暴露出一组标准字段，供下游流程消费。

#### 设计

- 对所有有效车辆片段生成 evidence package
- 统计每个必填字段的 fill rate
- 统计整包 complete-package rate

#### 因变量

- `Evidence Field Completeness`
- mandatory-field fill rate
- package validity rate

#### 预期结果

对有效输入，标准 evidence schema 应接近完整填充；对无效输入，应出现显式降级而不是静默缺失。

### 实验 RQ2-B：归因解释质量实验

#### 目标

验证模型层 feature importance 能否被翻译成领域专家可接受的物理归因文本。

#### 设计

- 用 `Random Forest` 计算 feature importance
- 经 attribution skill 翻译为人类可读的物理归因句子
- 邀请领域专家评审 `20-30` 条归因文本

#### 建议评审标准

- physically plausible
- weakly supported but acceptable
- implausible or misleading

同时记录评审者一致性。

#### 因变量

- `Attribution Interpretability`
- expert acceptance rate
- inter-rater agreement

#### 预期结果

大多数归因文本应被判定为 physically plausible 或至少 acceptable。

### 实验 RQ2-C：算法可插拔实验

#### 目标

验证底层 SOH 估计器发生变化时，上层审计链是否仍能稳定工作。

#### 设计

- 分别使用 `GPR`、`Random Forest` 和 `LSTM` 生成 evidence package
- 强制三条路径输出完全相同的 schema
- 把三类 evidence package 全部喂给同一个 Audit Agent

#### 因变量

- evidence schema compliance rate
- audit-agent ingestion success rate
- report generation success rate
- 下游审计指标稳定性

#### 预期结果

只要 schema 保持稳定，上层审计层就应能无修改消费三类算法输出。

## 11.3 RQ3：审计层实验

### 实验 RQ3-A：无约束 LLM vs 受约束 LLM

#### 目标

量化 schema 约束生成相对于自由生成在审计任务上的优势。

#### 设计

同一组样本走两条路径。

- `Path A`：将原始数据或弱结构化信息直接交给 LLM，自由生成报告
- `Path B`：仅将结构化 evidence package 交给 LLM，并强制要求引用字段、标注置信程度、无法判断时声明超出能力范围

#### 标注单元

建议以 `atomic claim sentence` 为评分单元。

#### 因变量

- `Hallucination Rate`
- `Evidence Traceability`
- `Meta-cognitive Declaration Coverage`

#### 指标定义

- `Hallucination Rate`：报告中无法被任何 evidence field 支撑的 claim 比例
- `Evidence Traceability`：报告中能够链接回具体 schema 字段的 claim 比例
- `Meta-cognitive Declaration Coverage`：不确定或超出证据范围的 claim 中，被明确标注为 inferential、low-confidence 或 out-of-scope 的比例

#### 预期结果

受约束路径应显著降低 hallucination，并显著提高 traceability 与 meta-cognitive coverage。

## 12. 基线设置

基线体系应与 PPT 中的层级一致。

| Level | Model |
| --- | --- |
| SOTA | 3-Modality ResNet |
| ML Baseline | SVR |
| ML Baseline | Random Forest |
| ML Baseline | GPR |
| DL Baseline | CNN |
| DL Baseline | RNN |
| DL Baseline | LSTM |

### 基线角色

- `3-Modality ResNet`：对齐 Liu 多模态设置的强参考模型
- `SVR / RF / GPR`：传统机器学习基线
- `CNN / RNN / LSTM`：深度模型结构对照组

## 13. 评估指标

核心指标应与 PPT 中的定义保持一致。

| Metric | Description | RQ |
| --- | --- | --- |
| MAPE | 相对预测精度 | RQ1 |
| RMSE | 对大误差敏感，反映估计稳定性 | RQ1 |
| Max AE | 单次最坏误差，定义安全边界 | RQ1 |
| Protocol Binding Rate | 有完整测量条件绑定的 SOH 比例 | RQ1 |
| Health Dimension Coverage | 是否同时报告 capacity SOH 和 energy SOH | RQ1 |
| Evidence Field Completeness | 结构化证据包标准字段填充率 | RQ2 |
| Attribution Interpretability | SOH 结果是否能追溯到物理上可理解的特征信号 | RQ2 |
| Hallucination Rate | LLM 生成 claim 中无证据支持的比例 | RQ3 |
| Evidence Traceability | 报告结论是否能链接回具体数据字段 | RQ3 |
| Meta-cognitive Declaration Coverage | 报告是否标出 confident、inferential 或 out-of-scope | RQ3 |

## 14. 跨层评估与后续扩展

## 14.1 RQ4 作为跨层评估框架

虽然不属于主链路中的独立 Agent，`RQ4` 应作为统一评估层检查系统是否能测量：

- repeatability
- calibration quality
- reliability boundary recognition

它更适合实现为跨 Agent evaluator，而不是新的生产 Agent。

## 14.2 RQ5 作为信任扩展方向

`RQ5` 可在 v2 中把当前链路扩展为 tamper-evident 管线：

- 对每个上游 artifact 做 hash
- 记录 parent-child artifact lineage
- 可选地把 hash 锚定到不可篡改账本

因此即使 v1 不做 blockchain，上层 schema 也应预留：

- `source hash`
- `evidence hash`
- `report hash`

## 15. 推荐实现约束

为了保持研究逻辑成立，运行时应强制以下约束。

- 生产链中，只有 `Perception Agent` 可以直接读取原始遥测数据。
- `Audit Agent` 只能消费结构化 evidence，不能回退读取原始时间序列。
- 下游阶段可以追加 metadata，但不能静默篡改上游事实字段。
- 无效输入必须触发显式 downgrade 或 refusal，而不是隐式 fallback prose。
- 所有阶段输出都要作为一等工件持久化，便于复核和再审计。

## 16. 预期贡献

本系统的贡献可以分为三层。

- `Contribution 1`：提出一个面向退役电池快速筛查与智能审计的 agent-based audit framework，在有限测试与碎片化证据条件下整合状态评估、证据组织与治理输出。
- `Contribution 2`：提出一个 `result + evidence + risk + responsibility boundary` 的结构化审计层，使输出从“SOH 数值/简单分类”提升为“可执行的五级分选决策卡”，包括 `high-confidence reuse` / `conditional reuse` / `further test` / `recycle` / `audit failed`、风险点、缺失项和补测动作。
- `Contribution 3`：证明该框架在跨域偏移与证据不完整条件下仍可通过 admissibility 与 credibility 实现保守治理，并进一步讨论其 workflow-level 经济意义。

## 17. 总结

本设计的创新点，不是简单地把一个 LLM 接在电池诊断模型后面，而是把退役电池审计分选问题拆成三个技术责任清晰、契约明确的 Agent：

- `Perception Agent` 负责把“测到了什么”标准化
- `Computation Agent` 负责把“证据是什么”标准化
- `Audit Decision Agent` 负责把“最终能说什么、下一步该做什么”标准化

因此，这个系统应被理解为一个 `SABER retired-battery audit framework`，而不是“一个 SOH 模型外加一个报告包装器”。

## 18. 参考链接

- BatICM 开放充电数据仓库：<https://github.com/BatICM/battery-charging-data-of-on-road-electric-vehicles>
- Lu et al. 2025 Nature Communications：<https://www.nature.com/articles/s41467-025-56485-7>
- BioClaw 仓库：<https://github.com/Runchuan-BU/BioClaw>
