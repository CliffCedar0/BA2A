# 1000_result

这个文件夹汇总了当前仓库里可用的主要实验结果，方便统一查看、打包和引用。

## 目录结构
- `00_summary/`
  - `file_inventory.csv`: 本次归档纳入文件清单、原始路径、大小、修改时间
  - `source_benchmark_summary.csv`: 普通实现与 SABER 在原数据集上的主结果汇总
  - `timing_summary.csv`: 时间/耗时实验汇总
  - `cross_dataset_summary.csv`: 跨数据集结果汇总
  - `robustness_summary.csv`: 鲁棒性四场景结果汇总，已补入 `XGBoost` 与 `XGB(SABER)`
  - `audit_quality_summary.csv`: 审计的幻觉率、可溯性、元声明覆盖率等汇总
  - `robustness_llm_audit_summary.csv`: 鲁棒性实验中的 SABER 审计质量汇总
- `01_standard_benchmark/`: 原数据集主实验、消融、主图
- `02_timing/`: 时间相关结果 JSON
- `03_cross_dataset/`: 跨数据集结果与图
- `04_robustness/`: 鲁棒性结果，包括补跑的 `XGBoost` / `XGB(SABER)`
- `05_audit/`: 各类审计报告与审计质量原始结果

## 归档来源说明
- 原数据集主结果来自 `a2a_vs_standalone.json`
- 时间结果来自 `results/timing/*.json`
- 跨数据集结果来自 `results/cross_dataset/`
- 鲁棒性主结果来自 `robustness_20pct_eval_backup_20260328_121632/robustness_eval.json`
- `XGBoost` 与 `XGB(SABER)` 的鲁棒性补跑来自：
  - `xgboost_robustness_only/xgboost_robustness_only.json`
  - `xgb_saber_robustness_only/xgb_saber_robustness_only.json`
  - `xgb_saber_robustness_only/xgb_saber_llm_audit_raw.json`
- 总审计对比来自 `audit_comparison.json`

## 关键提醒
- 当前 `results/robustness_20pct_eval/` 目录是空的，因此本归档使用了 `robustness_20pct_eval_backup_20260328_121632/` 作为现有完整鲁棒性主结果来源。
- 鲁棒性主归档中的 5 个旧 SABER 模型只保留了 `hallucination / traceability` 聚合值，`meta coverage` 在旧归档里不可恢复；因此 `robustness_llm_audit_summary.csv` 中这些行的 `meta` 列为空。
- `XGB(SABER)` 的鲁棒性审计补跑保留了原始 `.audit.json`，因此它的 `meta coverage` 已在汇总表中补齐。

## 审计报告数量
- `05_audit/source_reports/`: 22 files
- `05_audit/standalone_vs_saber_reports/`: 30 files
- `05_audit/cross_dataset_reports/`: 110 files
- `05_audit/cross_audit_reports/`: 2 files
- `05_audit/xgb_saber_robustness_reports/`: 40 files

## 生成时间
- 2026-03-28T14:37:22
