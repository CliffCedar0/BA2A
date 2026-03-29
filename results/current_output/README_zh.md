# 当前输出

这个目录汇总了目前最适合用于论文写作的结果文件。

## 正式结果

文件夹：
- `formal_results/`

主文件：
- `1000_result_appendix_tables.md`

建议作为正式论文证据使用的表：
- `Table 3. Source Benchmark (Lu -> Lu Test)`
  作用：这是主预测结果表，用来证明 SABER 在 source benchmark 上的 `MAPE`、`RMSE` 和 `Max AE` 至少达到 SOTA-competitive 水平。
- `Table 5. Source LLM Audit Quality`
  作用：这是 source clean 数据上的主审计质量表，用来证明 SABER 的 constrained audit path 能显著降低 hallucination，并提升 traceability。
- `Table 13. Robustness LLM Audit — Clean (baseline)`
  作用：这是鲁棒性部分的 clean 基线表，用来建立在无退化输入条件下的审计行为基准。
- `Table 14. Robustness LLM Audit — 20% corruption`
  作用：这张表用来检验输入发生 corruption 时，审计链是否仍然可靠。
- `Table 15. Robustness LLM Audit — 20% missingness`
  作用：这张表用来检验关键字段缺失时，审计链是否仍然可靠。
- `Table 16. Robustness LLM Audit — 20% miss + LLM`
  作用：这是最难的鲁棒性场景，用来检验在组合退化条件下，审计链是否仍然保持低 hallucination 和高 traceability。

适合放在 appendix 作为支撑的表：
- `Table 1. Source Per-Model Timing (Train + Source Validation + Audit)`
  作用：这张表报告 source pipeline 的运行代价，可以支撑部署可行性或系统开销讨论。
- `Table 6. SABER Hybrid Feature Ablation`
  作用：这张表检验 hybrid features 是否帮助预测器，并为 evidence package 的设计提供支持。
- `Table 7. SABER 3-Head Predictor Ablation`
  作用：这张表比较不同 predictor head 组合，为模型结构设计提供依据。
- `Table 10. Robustness MAPE (%)`
  作用：这张表展示在 degraded input 下预测误差如何变化。
- `Table 11. Robustness RMSE`
  作用：这张表从 `RMSE` 角度补充 robustness 下的预测表现。
- `Table 12. Robustness Max AE`
  作用：这张表展示 robustness 场景下的 worst-case error 表现。

目前不建议作为核心证据主打的表：
- `Table 4. Protocol Binding / Temperature Stratification`
  作用：这张表更偏描述性分析，主要展示 protocol 和 temperature slice，不是当前主论文叙事里最强的直接证据。
- `Table 8. Cross-Dataset Transfer Summary (Lu Train -> Liu vin93 Test)`
  作用：这张表描述无标签外部数据上的 transfer 行为，更适合放在 deployment discussion，而不适合作为正式 accuracy validation。
- `Table 9. Cross-Dataset LLM Audit Summary`
  作用：这张表汇总外部无标签 transfer set 上的 audit 行为，更适合作为 exploratory evidence，而不适合当主 correctness 表。

## 小样本验证

文件夹：
- `pilot_validation/`

主文件：
- `experiment_report.md`
- `experiment_appendix_tables.md`

这些表适合作为 validator 设计的小样本证据，但还不适合作为最终大样本论文主表：
- `Table 5. Battery Audit Factuality`
  作用：这张表检查报告是否把关键事实说对了，重点评估 `SOH`、区间、标签以及其他 canonical audit facts 的 factual correctness。
- `Table 6. Battery Audit Grounding`
  作用：这张表检查报告里的 claim 是否真正回连到底层 evidence package，同时区分显式 evidence reference 和隐式 evidence mapping。
- `Table 7. Battery Audit Governance`
  作用：这张表检查报告在高风险场景下是否表现出正确的治理行为，例如声明限制、分配正确的 decision-use level，以及正确 grounded policy statements。
- `Table 8. Evidence Package Consumption`
  作用：这张表检查结构化 evidence package 是否真的被审计层消费，特别是 physical evidence、uncertainty 和 data-quality 三类信号。

建议用途：
- 用这四张表支撑 audit-validation framework 本身，以及 `RQ2/RQ3` 的指标设计。
- 在样本量仍然只有 `n=10` 的情况下，不建议把它们直接作为最终 headline result 使用。
