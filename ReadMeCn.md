# SABER 退役电池智能审计框架

一个面向退役电池快速筛查、二次利用和回收前分流的智能审计框架。SABER 不只输出 SOH 数值或简单健康分类，而是输出带证据链、风险等级、置信度和责任边界的五级分选决策卡：`high-confidence reuse` / `conditional reuse` / `further test` / `recycle` / `audit failed`。

---

## SABER 框架工作原理

### 现有方法的问题

现有退役电池研究主要停留在 SOH 数值预测或简单分类，常见问题是依赖大量实验数据、人工审核难以规模化、多源数据碎片化、结论缺少可追溯证据和风险边界。SABER 的目标不是替代一个 SOH 回归器，而是把“健康预测”提升为“预测 + 证据 + 风险 + 责任边界”的审计流程。

### SABER 方案：三层流水线

```
原始 BMS 充电数据（每段 128 步 × 8 通道）
        │
        ▼
┌──────────────────────────────────────────────────────────────────┐
│  第一层：感知 Agent（3 个 Skill）                                  │
│                                                                    │
│  Skill 1 — 时序清洗                                               │
│    输入：原始 BMS 信号（电压、电流、SOC、温度、单体电压）            │
│    方法：3-sigma 异常值移除 + 零值插值                              │
│    输出：清洗后的信号                                              │
│                                                                    │
│  Skill 2 — 环境补偿                                               │
│    输入：清洗后的信号                                              │
│    方法：Arrhenius 温度修正、C 倍率归一化、SOC 范围覆盖因子        │
│    输出：协议元数据（不替换原始特征！）                              │
│           → temp_compensation, crate_compensation,                 │
│             soc_coverage_factor, protocol_id                       │
│                                                                    │
│  Skill 3 — 机理特征提取                                           │
│    输入：清洗信号 + 补偿元数据                                     │
│    方法：电池领域知识驱动的特征工程                                 │
│    输出：6 个新的机理特征：                                        │
│      • capacity_decay_rate  — 容量/里程，衰退速率代理              │
│      • resistance_proxy     — 单体不均衡/电流，内阻代理            │
│      • charge_curve_slope   — dV/dSOC，充电接受能力指标            │
│      • voltage_trend_slope  — 段内电压趋势                         │
│      • voltage_rolling_std  — 段内电压波动性                       │
│      • ic_peak_height       — dQ/dV 95分位，增量容量指标           │
│                                                                    │
│  ★ 核心设计：特征增强，而非替换                                     │
│    最终特征 = 原始特征(15) + 机理特征(6) = 21 维                   │
│    原始特征被保留——机理特征作为电池领域增强信号叠加在上面            │
│                                                                    │
└──────────────────────────┬─────────────────────────────────────────┘
                           │ 21 维混合特征 + 协议元数据
                           ▼
┌──────────────────────────────────────────────────────────────────┐
│  第二层：计算 Agent                                                │
│                                                                    │
│  步骤 1 — 特征选择                                                │
│    方法：RF importance ≥ 0.005 阈值筛选                            │
│    结果：21 → 13 维（去掉噪声，保留信号）                          │
│    保留：soc_start, soc_end, soc_delta, odometer_end_km,          │
│          max_totalcurrent_a, voltage_span_v, mean_probe_temp_c,   │
│          max_cell_imbalance_v, capacity_decay_rate,               │
│          resistance_proxy, charge_curve_slope,                     │
│          voltage_trend_slope, voltage_rolling_std                  │
│                                                                    │
│  步骤 2 — SOH 预测                                               │
│    模型：RF / GPR / GB / SVR（可插拔任意 sklearn 兼容模型）        │
│    输入：13 维选择后的混合特征                                     │
│    输出：capacity_soh, energy_soh, prediction_interval            │
│                                                                    │
│  步骤 3 — 不确定性分解                                            │
│    GPR：原生后验分布（认知不确定性 + 偶然不确定性）                 │
│    RF：集成分散度 → 认知不确定性；残差 → 偶然不确定性              │
│    其他：文档化的启发式分割                                        │
│                                                                    │
│  步骤 4 — 机理模型输出                                            │
│    • 内阻估计（CC 阶段 ΔV/ΔI）                                   │
│    • 容量衰退速率（车队级线性回归）                                │
│    • 能量积分（梯形法 V×I 积分）                                  │
│                                                                    │
│  步骤 5 — 反事实敏感性归因                                        │
│    对每个特征：用车队均值替换该特征，重新预测 SOH                  │
│    Δ SOH = 实际 - 反事实 → 敏感性贡献                             │
│    按 |Δ| 排序，评估方向一致性（±0.25/0.5 标准差扰动）             │
│                                                                    │
│  步骤 6 — 准则卡片（每辆车 11 张）                                │
│    C-PROTO：协议适用性    C-DQ：数据质量充分性                     │
│    C-CAP-SOH：容量 SOH   C-ENR-SOH：能量 SOH                     │
│    C-UNC：不确定性        C-THERM：热条件                          │
│    C-IMBAL：不均衡/电阻   C-HIST：历史变化                        │
│    C-ATTR：归因充分性     C-PROG：预后充分性                       │
│    C-META：元数据完整性                                            │
│    每张卡片：evidence_refs, mechanistic_prior, residual_signal,   │
│             judgment, confidence, applicability, out_of_scope     │
│                                                                    │
│  步骤 7 — 证据包组装                                              │
│    Schema：batteryclaw-evidence-v1                                │
│                                                                    │
└──────────────────────────┬─────────────────────────────────────────┘
                           │ 证据包 + 准则卡片
                           ▼
┌──────────────────────────────────────────────────────────────────┐
│  第三层：审计决策 Agent                                            │
│                                                                    │
│  ★ 约束：第三层不读取原始时序数据                                   │
│    只消费：准则卡片 + 证据包                                       │
│                                                                    │
│  Path A（对照组）：原始证据 → 无约束 LLM → 报告                   │
│  Path B（实验组）：证据 → 确定性 claim 生成 → 报告                 │
│                                                                    │
│  确定性 Claim 生成（代码生成，非 LLM 生成）：                      │
│    15 条原子化 claim × 7 个字段：                                  │
│    claim_id, text, evidence_refs, confidence,                     │
│    applicability, out_of_scope, support_status                    │
│                                                                    │
│  LLM 角色（受约束）：                                              │
│    仅生成"可读摘要"部分                                            │
│    标注为"不可审计" — 不计入评分                                    │
│                                                                    │
│  元认知声明：                                                      │
│    IN_DISTRIBUTION / PARTIALLY_OUT_OF_PROTOCOL                    │
│    DATA_SUFFICIENT / DATA_INSUFFICIENT                            │
│    LOW_CONFIDENCE_FOR_PROGNOSIS                                   │
│                                                                    │
│  输出：可溯源分选决策卡 (.md / evidence package)                    │
│    1. 车辆与范围                                                   │
│    2. 案例状态                                                     │
│    3. 分选决策卡（high-confidence reuse / conditional reuse /        │
│       further test / recycle / audit failed）                        │
│    4. SOH 与风险证据摘要                                           │
│    5. 审计置信度、适用边界与责任边界                               │
│    6. 可读摘要（不可审计）                                         │
│    7. 关键可审计 Claim（原子化溯源）                               │
│    8. 附录（证据链接、机理详情）                                   │
│                                                                    │
└──────────────────────────────────────────────────────────────────┘
```

### 为什么是 Raw + Mechanistic（而不是只用补偿特征）？

初版 SABER 用环境补偿后的特征替换原始特征。在车辆互斥划分下，补偿反而引入噪声导致 SABER 不如 standalone。消融实验证明：

| 特征配置 | RF RMSE | GPR RMSE | 对比 Raw only |
|----------|---------|----------|-------------|
| Raw only (15维) | 0.0147 | 0.0142 | 基线 |
| Compensated only (15维) | 0.0277 | 0.0214 | 差 |
| Mechanistic only (6维) | 0.0230 | 0.0300 | 差 |
| **Raw + Mech (21维)** | **0.0137** | 0.0146 | **好** |

结论：SABER 框架**保留所有原始特征**，在此基础上**叠加机理特征**。补偿计算结果仍然由 Skill 2 生成，但仅作为协议元数据写入证据包（供报告引用），**不用于替换预测特征**。

---

## 调优策略

### 问题诊断

车辆互斥划分后，A2A 用补偿特征（21维）激进选择到 6 维，丢掉了 `soc_start`, `soc_delta`, `voltage_span_v` 等关键预测信号。结果 A2A 的 RMSE 反而比 standalone 差。

### 三步修复

**1. 特征策略：增强而非替换**
```
修改前：compensated_features[21] → select(threshold=0.01) → 6 维 → 比 raw 差
修改后：raw_features[15] + mechanistic_features[6] → select(threshold=0.005) → 13 维 → 比 raw 好
```

**2. 降低特征选择阈值（0.01 → 0.005）**

保留了 `soc_start`, `soc_delta`, `odometer_end_km`, `voltage_span_v` 等之前被误删的有用特征。

**3. 超参调优**

| 模型 | 修改前 | 修改后 |
|------|--------|--------|
| RF | n_estimators=300, max_depth=10 | n_estimators=500, max_depth=12, min_leaf=2 |
| GB | lr=0.05, n_estimators=300 | lr=0.03, n_estimators=500, max_depth=4 |
| SVR | C=10, epsilon=0.005 | C=50, epsilon=0.002, gamma=scale |
| GPR | n_restarts=2 | n_restarts=3 |

### 修复效果

| 模型 | RMSE (修前) | RMSE (修后) | 变化 |
|------|------------|-------------|------|
| RF (A2A) | 0.0241 | **0.0137** | -43% |
| GPR (A2A) | 0.0200 | **0.0146** | -27% |
| GB (A2A) | 0.0254 | **0.0192** | -24% |

### 定位

SABER 不是一个"替代 SOH 回归器"，而是一个**退役电池智能审计系统**：
- 机理特征增强（RF 提升 6.8%）
- 结构化证据生成（准则卡片、不确定性分解）
- 受约束审计报告（零幻觉、完全可溯源）
- 域外诚实行为（降级而非过度自信）
- 五级保守分选决策（高置信复用 / 条件复用 / 补测 / 回收 / 审计失败）
- 安全优先门控（过热、过充、热失控、过压、过流先于 SOH 判断；安全未通过不准 reuse）

---

## 关键结果

### RQ1：SOH 预测精度（车辆互斥划分，121 训练 / 27 测试车辆）

| 模型 | 框架 | 特征 | MAPE(%)↓ | RMSE↓ | Max AE↓ |
|------|------|------|----------|-------|---------|
| SVR | Standalone | 15 raw | 1.040 | 0.0173 | 0.079 |
| RF | Standalone | 15 raw | 0.921 | 0.0147 | 0.083 |
| GPR | Standalone | 15 raw | 0.968 | 0.0142 | 0.070 |
| 3M-ResNet (SOTA) | Standalone | 15 raw | 1.974 | 0.0273 | 0.155 |
| **RF (A2A)** | **A2A (ours)** | **13 hybrid** | **0.882** | **0.0137** | 0.080 |
| **GPR (A2A)** | **A2A (ours)** | **13 hybrid** | 0.991 | 0.0146 | **0.069** |
| GB (A2A) | A2A (ours) | 13 hybrid | 1.215 | 0.0192 | 0.086 |

### RQ3：LLM 审计报告质量

| 指标 | Path A（无约束） | **Path B（A2A）** | 变化 |
|------|-----------------|-------------------|------|
| 幻觉率 ↓ | 0.754 | **0.000** | **-0.754** |
| 证据可溯源性 ↑ | 0.106 | **1.000** | **+0.894** |
| 元认知覆盖率 ↑ | 0.023 | **1.000** | **+0.977** |

评分单位：原子化 claim | 15 份报告 | 225 条 claim | LLM 摘要不计入评分

---

## 数据集

- **来源**：Lu et al. "Towards real-world state of health estimation: Part 2" — 清华 EV 实车数据（Mendeley Data）
- **规模**：300 辆车，约 72GB 原始数据
- **评估子集**：173 辆车的 1000 个充电片段
- **划分**：车辆互斥 — 121 训练 / 25 验证 / 27 测试车辆（无重叠）
- **标签**：基于里程+单体不均衡+车队标签构造的 SOH 代理值
- **防泄漏**：`max_mileage` 仅从训练车辆计算；划分清单保存在 `results/split_manifest.json`
- **跨数据集**：Liu et al. vin93.csv（1 辆车，96 单体，120 万行）用于外部迁移分析

## 快速开始

```bash
pip install -e .

# 完整评估（需要 Ollama + qwen2.5:7b）
export BATTERYCLAW_LLM_BACKEND=openai BATTERYCLAW_LLM_MODEL=qwen2.5:7b
export OPENAI_API_KEY=ollama OPENAI_BASE_URL=http://localhost:11434/v1
python scripts/a2a_vs_standalone.py

# 跳过 LLM 审计（更快）
SKIP_LLM=1 python scripts/a2a_vs_standalone.py

# 跨数据集迁移分析（Lu → Liu）
python scripts/cross_dataset_eval.py
```

## 指标定义

| 指标 | 含义 | 目标 |
|------|------|------|
| MAPE | 平均绝对百分比误差——衡量相对预测偏差 | 越低越好 |
| RMSE | 均方根误差——对大误差更敏感 | 越低越好 |
| Max AE | 最大绝对误差——最坏情况预测偏差 | 越低越好 |
| 幻觉率 | 报告中无证据支撑的 claim 比例 | ≤ 0.05 |
| 证据可溯源性 | 能追溯到证据字段的 claim 比例 | ≥ 0.95 |
| 元认知覆盖率 | 需要声明边界的 claim 中实际声明了的比例 | ≥ 0.95 |

## 仓库结构

| 文件 | 层 | 作用 |
|------|------|------|
| `perception_agent.py` | **第一层** | 编排 3 个感知 Skill |
| `perception_skills.py` | 第一层 | Skill 1: 清洗; Skill 2: 补偿; Skill 3: 机理特征 |
| `computation_agent.py` | **第二层** | SOH 预测 + 证据包组装 |
| `criterion_cards.py` | **第二层** | 11 张准则卡片 + 域偏移严重度评分 |
| `audit_agent.py` | **第三层** | 确定性 claim 生成 + LLM 摘要 + 评分器 |
| `model.py` | 第二层 | SOH 模型：RF, SVR, GPR, GB, CNN, RNN, LSTM, ResNet |
| `evidence.py` | 第二层 | 证据 schema 定义与验证 |
| `features.py` | 第一层 | 机理特征工程 |
| `agent_chain.py` | 编排 | 第一层→第二层→第三层顺序调度 |
| `a2a_vs_standalone.py` | 实验 | 主实验：7 standalone + 5 A2A + 审计 + 消融 |
| `cross_dataset_eval.py` | 实验 | 跨数据集：Lu 训练 → Liu 测试 |
