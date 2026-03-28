# ABSER 技术文档：Uncertainty Calibration 与审计路径 Ablation

## 1. 文档目的

本文档用于明确 ABSER 当前论文补强中的两项优先实验：

1. `uncertainty / calibration`
2. `audit-path ablation`

本轮不覆盖：

- 新的外部有标签数据集接入
- protocol binding 收益重证
- 3-head stress ablation

本轮目标是把当前论文中最接近核心贡献的部分补强到可投稿级别，即：

- 证明 ABSER 的 uncertainty 不是装饰字段，而是可校准、可验证的
- 证明 ABSER 的 LLM 审计优势来自可解释的系统设计，而不是单纯 prompt 工程

---

## 2. 研究目标

### 2.1 Uncertainty / calibration

需要回答的问题：

- ABSER 输出的 uncertainty 是否与真实误差匹配
- prediction interval 是否接近目标覆盖率
- uncertainty 是否能作为 audit report 中可被信任的边界信息

### 2.2 审计路径 ablation

需要回答的问题：

- ABSER 的审计质量提升究竟来自哪里
- 是来自 free-form LLM 能力，还是来自 evidence-constrained audit pipeline
- policy support 在最终审计质量中起到了多大作用

---

## 3. 实验范围

本轮实验只在 **Lu source benchmark** 上做正式实现。

### 当前数据范围

- `train`
- `val`
- `test`

说明：

- `train` 用于训练模型
- `val` 用于 uncertainty calibration
- `test` 用于最终评估

本轮暂不在 `Liu vin93` 上做 uncertainty correctness，因为目标域没有 ground truth。

---

## 4. Uncertainty / Calibration 技术方案

## 4.1 当前已有基础

系统当前已经输出以下 uncertainty 字段：

- `ensemble_uncertainty`
- `aleatoric_uncertainty`
- `epistemic_uncertainty`

它们已经进入：

- predictor bundle
- evidence package
- audit report inputs

当前缺口是：

- 没有 calibration
- 没有 interval coverage
- 没有 uncertainty validity table

---

## 4.2 方法选择

采用：

- `validation-only scaled conformal calibration`

选择原因：

- 不需要重写当前预测模型
- 可以复用现有 `ensemble_uncertainty`
- 可兼容 ABSER/SABER 当前所有 source-side 模型
- 容易写成论文方法和实验

---

## 4.3 输入定义

对每个样本，需要：

- `y_true`
- `y_pred`
- `u_raw`

其中：

- `u_raw = ensemble_uncertainty`

---

## 4.4 校准流程

在 validation set 上：

1. 得到预测值 `yhat_val`
2. 计算绝对误差：

   `r_i = |y_i - yhat_i|`

3. 计算 scaled residual：

   `s_i = r_i / max(u_i, eps)`

4. 对不同 nominal coverage 取分位数：

- `q80 = quantile(s_i, 0.80)`
- `q90 = quantile(s_i, 0.90)`

在 test set 上构造区间：

- `lo80 = yhat - q80 * u_raw`
- `hi80 = yhat + q80 * u_raw`
- `lo90 = yhat - q90 * u_raw`
- `hi90 = yhat + q90 * u_raw`

区间可裁剪到当前 SOH 合法范围：

- `[0.5, 1.0]`

---

## 4.5 评估指标

至少输出以下指标：

- `PICP@80`
- `PICP@90`
- `MPIW@80`
- `MPIW@90`
- `CalErr@80 = |PICP@80 - 0.80|`
- `CalErr@90 = |PICP@90 - 0.90|`

定义：

- `PICP`: empirical coverage
- `MPIW`: mean prediction interval width
- `CalErr`: nominal coverage 与 empirical coverage 的偏差

---

## 4.6 建议先评估的模型

为控制工作量，首轮推荐只覆盖下面几类：

- `RF (SABER)`
- `XGB (SABER)`
- `GPR (SABER)`
- `Random Forest`
- `XGBoost`

如果工作量还要再压缩，优先保留：

- `RF (SABER)`
- `XGB (SABER)`
- `Random Forest`
- `XGBoost`

---

## 4.7 输出形式

新增主表：

### Table U1. Source Uncertainty Calibration

建议列：

- `Model`
- `Framework`
- `PICP@80`
- `PICP@90`
- `MPIW@80`
- `MPIW@90`
- `CalErr@80`
- `CalErr@90`

可选新增图：

- `Calibration / Coverage Plot`

图的横轴：

- nominal coverage

图的纵轴：

- empirical coverage

---

## 4.8 预期结论

如果结果正常，可支持如下论断：

- ABSER 不仅输出 uncertainty 字段，而且这些 uncertainty 经过 validation-only calibration 后，在 held-out source test 上表现出接近 nominal coverage 的 prediction intervals。

---

## 5. 审计路径 Ablation 技术方案

## 5.1 实验目标

当前最强结果是：

- `Path A`: free-form LLM
- `Path B`: constrained ABSER audit

但要进一步证明：

- 审计质量提升来自 ABSER 的系统设计
- 不是“换个 prompt”就能得到同样结果

---

## 5.2 必做的 ablation 版本

### Path A

`Unconstrained free-form LLM`

特点：

- 直接根据输入材料生成报告
- 不要求 structured claim trace
- 不要求 evidence refs
- 不要求 policy grounding

### Path B-full

`Full ABSER constrained audit`

特点：

- evidence package
- structured claim construction
- atomic claim trace
- evidence refs
- policy support
- meta-cognitive declaration
- constrained rendering

### Path B-no-policy

`Constrained audit without policy support`

特点：

- 保留 evidence package
- 保留 structured claim trace
- 保留 constrained rendering
- 去掉 policy retrieval / policy support

这一组是本轮最关键的新增 ablation。

它用于回答：

- low hallucination / high traceability 的主要来源是否是 evidence constraint
- policy support 对 meta coverage 和 disclosure completeness 的贡献有多大

---

## 5.3 可选扩展

如果时间允许，可再增加：

### Path B-no-claim-trace

特点：

- 有 evidence package
- 有 LLM
- 但不强制 atomic claim trace / evidence ref structure

它可以更强地证明：

- `traceability = structured claim trace 带来的`

但这不是本轮必做项。

---

## 5.4 评估场景

### Source clean

在 source test 上对比：

- `Path A`
- `Path B-no-policy`
- `Path B-full`

### Robustness

建议在已有四个场景上重复该 ablation：

- `Clean`
- `20% corruption`
- `20% missingness`
- `20% miss + LLM`

如果工作量太大，第一轮可只对以下模型做：

- `RF (SABER)`
- `XGB (SABER)`

---

## 5.5 评估指标

必做指标：

- `Hallucination`
- `Traceability`
- `Meta Coverage`

含义：

- `Hallucination`: 越低越好
- `Traceability`: 越高越好
- `Meta Coverage`: 越高越好

可选新增：

- `Policy Grounding Rate`

如果当前 scoring pipeline 不方便改，可先不加。

---

## 5.6 输出形式

新增主表：

### Table A1. Source Audit Path Ablation

建议列：

- `Path`
- `Reports`
- `Claims`
- `Hallucination`
- `Traceability`
- `Meta Coverage`

建议行：

- `Path A`
- `Path B - no policy`
- `Path B - full`

如果 robustness 也同步做，则新增：

### Table A2-A5. Robustness Audit Path Ablation

按场景拆分：

- `Clean`
- `20% corruption`
- `20% missingness`
- `20% miss + LLM`

---

## 5.7 预期结论

如果实验结果符合预期，则可支持：

- `Path A` 高 hallucination、低 traceability
- `Path B-no-policy` 相比 `Path A` 已显著降低 hallucination、提高 traceability
- `Path B-full` 在 `Path B-no-policy` 的基础上进一步提高 meta coverage 与 disclosure completeness

这样就能把 ABSER 的审计收益拆解为两层：

1. `evidence constraint`
2. `policy support`

---

## 6. 代码改动建议

## 6.1 uncertainty / calibration

建议新增模块：

- `src/batteryclaw/uncertainty_eval.py`

建议函数：

- `fit_scaled_conformal(...)`
- `predict_intervals(...)`
- `compute_picp(...)`
- `compute_mpiw(...)`
- `compute_calibration_error(...)`

## 6.2 source benchmark 脚本

修改：

- `scripts/a2a_vs_standalone.py`

新增输出：

- `uncertainty_calibration`
- `audit_path_ablation`

## 6.3 总报告生成器

修改：

- `scripts/build_1000_result_report.py`

新增表：

- `Source Uncertainty Calibration`
- `Source Audit Path Ablation`

如果 robustness 路径 ablation 同步完成，则再新增：

- `Robustness Audit Path Ablation`

---

## 7. 最小交付版本

如果本轮目标是“最小可投稿补强”，建议只完成：

### 必做

1. `Source uncertainty calibration`
2. `Source audit path ablation`
   - `Path A`
   - `Path B-no-policy`
   - `Path B-full`

### 可选

3. `Robustness audit path ablation`

---

## 8. 完成后可支持的论文表述

### 对 uncertainty

- ABSER 输出的 uncertainty 不再是装饰字段，而是经过 validation-only calibration 的 prediction interval，可在 held-out source benchmark 上定量评估。

### 对审计路径

- ABSER 的审计优势并非来自普通 free-form LLM 生成，而是来自 evidence-constrained audit design；其中 policy support 进一步提升了 disclosure-oriented completeness。

---

## 9. 一句话总结

本轮最该补的不是更多 predictor 花样，而是：

- 把 uncertainty 从“字段”升级成“校准后的区间”
- 把 ABSER 的审计优势从“现象对比”升级成“来源可解释的路径 ablation”

