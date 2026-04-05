# 当前输出

这个目录汇总了目前最适合用于论文写作的结果文件。

## 建议的论文主线

现在最稳的写法是把论文收口成 **两个相互支撑的创新点**：

1. `A2A LLM battery audit`
   要证明的是：框架能够把结构化电池证据转成 traceable、policy-aware、boundary-aware 的审计输出。
2. `a transferable audit framework with shift-aware admissibility and credibility governance`
   要证明的是：同一套审计核心可以跨电池数据域复用，并且在分布偏移下会保守降级或阻断，而不是盲目给出高可信审计。

因此，不要再把第二创新写成一个孤立的 “trust module”。更准确的说法是：**可迁移审计框架中的 shift-aware 治理层**。

## 正式结果

文件夹：
- `formal_results/`

主文件：
- `1000_result_appendix_tables.md`

### 建议作为主文 headline 的表

- `Table 3. Source Benchmark`
  作用：建立 source benchmark 上的主预测底座，说明 predictor/evidence backbone 仍然是 competitive 的。
- `Table 5. Source LLM Audit Quality`
  作用：建立主审计创新，说明 constrained Path B 相比 unconstrained generation 显著降低 hallucination、提升 traceability。
- `Table 4. Cross-Dataset Benchmark`
  作用：这张表应被解读为 **cross-dataset transfer behavior**，不是 cross-dataset accuracy。它用来支撑“同一套 evidence interface + audit core 可以跨域复用”，并显示 `RF(SABER)` 是最平衡的 transfer candidate。
- `Table 18. Source Audit Admissibility`
  作用：说明 benchmark 窗口并不自动等于 audit-admissible evidence，这正是第二创新里的治理逻辑。
- `Table 19. Source Conditional Process Credibility`
  作用：说明一旦样本可采，剩余瓶颈主要在 `computation`，而不是 `audit` 生成本身。
- `Table 20. Cross-Dataset Audit Admissibility`
  作用：说明在外部域上，同一套审计核心会保守阻断不可采样本。这不是失败，而是 shift-aware governance 的证据。
- `Table 21. Cross-Dataset Conditional Process Credibility`
  作用：明确 `0` 个可采 target 样本本身就是一个有效审计结论，而不是“没有结果”。

### 适合作为次级支撑的表

- `Table 1. Source Timing`
  作用：报告 source pipeline 的实际开销。
- `Table 2. Cross-Dataset Timing`
  作用：报告外部 transfer analysis 的实际开销。
- `Table 6–9. Robustness Benchmark`
  作用：展示 clean/corruption/missingness 下的预测鲁棒性。这部分更适合作为支撑，不建议抢第二创新主线。
- `Table 10–13. Robustness LLM Audit`
  作用：展示在退化输入下，Path B 仍保持 traceability 和低 hallucination。
- `Table 14–17. Battery Audit Validation`
  作用：支撑审计 validator 本身，特别是 factuality、grounding、governance 和 evidence consumption。
- `Table 22. Credibility vs Audit Validity`
  作用：作为一个次级检查，说明 conditional process credibility 至少不会和 audit validity 冲突。

### 统一解读规则

- 不写 `cross-dataset accuracy`，写 `cross-dataset transfer behavior` 或 `transfer stability`。
- 不写 “all data are trustworthy”，写 “the framework separates admissible from non-admissible audit inputs”。
- 不写 “a trust module”，写 “shift-aware admissibility and credibility governance within a transferable audit framework”。

## 小样本验证

文件夹：
- `pilot_validation/`

主文件：
- `experiment_report.md`
- `experiment_appendix_tables.md`

这些表仍然更适合作为 validator 设计的小样本证据，而不是最终 headline result：
- `Battery Audit Factuality`
- `Battery Audit Grounding`
- `Battery Audit Governance`
- `Evidence Package Consumption`

建议用途：
- 用它们支撑 `RQ2/RQ3` 的指标设计，以及 Path B 的 contract-first audit logic。
- 在样本量仍然只有 `n=10` 的情况下，不建议直接把它们拔高成最终 headline result。
