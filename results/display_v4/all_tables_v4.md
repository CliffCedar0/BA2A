# NASA Ablation V4: OT vs CORAL + LLM Audit

**Experiment**: Lu source (N=1000) → NASA PCoE target (636 cycles)  
**Seeds**: [42, 123, 7]  
**MMD Distance**: 1.2065 (severe)  
**DAEI Inflation Factor**: 2.8098×  

---

## Table 1: OT vs CORAL Domain Alignment

> OT reduces MMD by **35.9%** vs CORAL **15.6%**.  
> OT (Sinkhorn) is superior to CORAL (2nd-order stats only) for this large domain shift (MMD=1.207).

| Method | MMD Before | MMD After | Reduction | Alert Before | Alert After |
|---|---|---|---|---|---|
| OT (Sinkhorn) | 0.8758 | 0.5618 | 35.9% | severe | moderate |
| CORAL (2nd-order) | 0.8758 | 0.7391 | 15.6% | severe | severe |


## Table 2: RMSE/MAE with T-Test Significance (3 seeds)

> Paired t-test (2 DoF, n=3 seeds). p < 0.05 = significant.  
> OT achieves lower RMSE than CORAL on 5/5 SABER models.  
> Note: With 3 seeds, t-tests have limited statistical power.

| Model | RMSE_base±std | RMSE_OT±std | RMSE_CORAL±std | p(base-OT) | p(base-CORAL) | p(OT-CORAL) | OT_better |
|---|---|---|---|---|---|---|---|
| SVR (SABER) | 0.2160±0.0421 | 0.1930±0.0351 | 0.2382±0.0324 | 0.5045 | 0.0870 | 0.1934 | OT |
| Random Forest (SABER) | 0.1397±0.0361 | 0.1309±0.0237 | 0.2064±0.0128 | 0.4281 | 0.1781 | 0.0909 | OT |
| GB (SABER) | 0.1394±0.0316 | 0.1371±0.0288 | 0.2245±0.0200 | 0.6641 | 0.1285 | 0.1039 | OT |
| GPR (SABER) | 0.2951±0.0577 | 0.1367±0.0221 | 0.3044±0.0393 | 0.1048 | 0.5521 | 0.0600 | OT |
| LSTM (SABER) | 0.1489±0.0097 | 0.1498±0.0139 | 0.1768±0.0421 | 0.9536 | 0.3611 | 0.5303 | OT |


## Table 3: LLM Audit Credibility (NASA, MMD+OT Variant)

> NASA lab cycles pass triage at 98% rate (full charge cycles, vs BatICM 14.6%).  
> Perception credibility penalized by DAEI domain shift signal (MMD=1.207 → inflation=2.81×).  
> Overall credibility 0.68 vs BatICM 0.70 — consistent cross-domain behavior.

| Dataset | Cycles Audited | Pass Rate | Evaluable | Overall | Perception | Computation | Audit | MMD Distance | Inflation Factor |
|---|---|---|---|---|---|---|---|---|---|
| NASA PCoE (lab) | 50 | 98.0% | 49 | 0.6847 | 0.7200 | 0.6847 | 1.0000 | 1.2065 | 2.8098× |

