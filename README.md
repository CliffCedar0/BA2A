# EVA-Batt: Explainable and Traceable Battery Health Assessment

This is the code for the EVA-Batt paper. It includes the battery health experiments and the QLoRA code used to adapt the Audit Agent. Both are in the default branch. In the source, `batteryclaw` is the Python package name and some experiment scripts use the earlier name `SABER`.

| Paper component | Where to start |
| --- | --- |
| State-of-health prediction | [Source-domain ablation](scripts/run_source_ablation_1000.py) · [BatICM cross-domain evaluation](scripts/cross_domain_baticm_proxy_accuracy.py) |
| Report evaluation | [Compare the three reporting workflows](scripts/run_source_rf_vs_rf_saber_llm_compare.py) · [Validate the comparison outputs](scripts/validate_three_arm_results.py) |
| Source tracing and robustness | [Preprocess the Liu vehicle records](scripts/preprocess_liu_vin93.py) · [Evaluate missing or corrupted inputs](scripts/robustness_eval.py) |
| Audit Agent fine-tuning | [QLoRA training implementation](src/batteryclaw/audit_qlora/training.py) · [Training configuration](configs/audit_qlora/source1500.json) · [Stage-by-stage CLI](scripts/audit_qlora.py) |

## Run the battery experiments

Use a Python 3.13 environment for the pinned experiment requirements. From the repository root:

```bash
python -m pip install -r requirements.txt
python scripts/run_source_ablation_1000.py --help
python scripts/cross_domain_baticm_proxy_accuracy.py --help
python scripts/run_source_rf_vs_rf_saber_llm_compare.py --help
```

The full runs need the corresponding datasets. See the [dataset layout and experiment guide](SABER_GUIDE.md) for the Lu charging segments and labels, Liu vehicle records, BatICM files, and model-service setup. Use the scripts' path arguments to point to your local data.

## Fine-tune the audit model

The [QLoRA pipeline](src/batteryclaw/audit_qlora/) trains two Qwen3-8B adapters: one on clean examples, and one on examples that also include counterfactuals and wording changes. To inspect the workflow without a GPU, a model download, or training data:

```bash
python scripts/audit_qlora.py preflight --dry-run
python scripts/audit_qlora.py train --help
```

For training, install the optional dependencies with `python -m pip install -e '.[qlora]'` in a CUDA-capable environment. The `train` command takes the prepared dataset stage, approved freeze stage, model cache, and GPU index. Select `--arm clean` or `--arm cfmut`. The [source1500 configuration](configs/audit_qlora/source1500.json) records the base model, data splits, and adapter settings. A dry run prints a plan; it does not train or provide adapter weights.

## Check the installation

After installing the experiment requirements and `python -m pip install -e '.[dev]'`, these tests exercise the prediction and audit paths without a training run:

```bash
python -m pytest -q tests/test_computation_agent.py tests/test_audit_qlora_contracts.py tests/test_audit_qlora_report_backend.py
```
