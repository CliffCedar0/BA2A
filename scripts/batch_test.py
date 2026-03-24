"""Batch test: run 1000 segments through the full BatteryClaw pipeline.

Usage:
    python scripts/batch_test.py <csv_dir> [--output-dir DIR] [--use-llm] [--model-family FAMILY] [--max N]

Environment variables for LLM:
    BATTERYCLAW_LLM_BACKEND=openai
    OPENAI_BASE_URL=http://localhost:11434/v1
    OPENAI_API_KEY=ollama
    BATTERYCLAW_LLM_MODEL=qwen2.5:7b
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from batteryclaw.pipeline import AuditRequest, run_audit_pipeline
from batteryclaw.evidence import verify_evidence_hash
from batteryclaw.fleet_metrics import (
    compute_evidence_field_completeness,
    compute_health_dimension_coverage,
    compute_protocol_binding_rate,
)


def main():
    parser = argparse.ArgumentParser(description="BatteryClaw batch test")
    parser.add_argument("csv_dir", type=Path, help="Directory with Liu-format CSVs")
    parser.add_argument("--output-dir", type=Path, default=Path("/tmp/batteryclaw-batch"))
    parser.add_argument("--use-llm", action="store_true", help="Enable LLM audit (uses BATTERYCLAW_LLM_BACKEND)")
    parser.add_argument("--model-family", type=str, default=None, help="SOH model: gpr, random_forest, svr, etc.")
    parser.add_argument("--max", type=int, default=None, help="Max segments to process")
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)

    csv_files = sorted(args.csv_dir.glob("car*.csv"))
    if args.max:
        csv_files = csv_files[: args.max]
    print(f"Processing {len(csv_files)} segments...")

    results = []
    evidence_packages = []
    perception_outputs = []
    errors = []
    hash_ok_count = 0
    t0 = time.time()

    # Process with optional LLM — only on first 10 for LLM (expensive)
    llm_limit = 10 if args.use_llm else 0

    for i, csv_file in enumerate(csv_files):
        if (i + 1) % 100 == 0 or i == 0:
            elapsed = time.time() - t0
            rate = (i + 1) / elapsed if elapsed > 0 else 0
            print(f"  [{i+1}/{len(csv_files)}] {rate:.1f} seg/s — {csv_file.name}")

        # Enable LLM only for first N
        if args.use_llm and i < llm_limit:
            os.environ["BATTERYCLAW_LLM_BACKEND"] = "openai"
        elif "BATTERYCLAW_LLM_BACKEND" in os.environ:
            del os.environ["BATTERYCLAW_LLM_BACKEND"]

        try:
            request = AuditRequest(
                dataset_root=args.csv_dir,
                vehicle_file=csv_file,
                task_type="audit",
                report_mode="audit",
                model_checkpoint=None,
                ocv_table_path=None,
                language="en",
                output_dir=args.output_dir / csv_file.stem,
                strict=False,  # Relaxed for partial charging segments
            )
            result = run_audit_pipeline(request)

            # Verify hash
            if verify_evidence_hash(result.evidence):
                hash_ok_count += 1

            results.append({
                "file": csv_file.name,
                "status": result.status,
                "capacity_soh": result.evidence.get("capacity_soh"),
                "energy_soh": result.evidence.get("energy_soh"),
                "model_mode": result.evidence.get("soh_estimate", {}).get("model_mode"),
            })

            # Collect for fleet metrics
            ep = result.evidence.get("agent_chain", {}).get("computation_agent", {}).get("evidence_package", {})
            evidence_packages.append(ep)

            # Collect perception experiments
            pe = result.evidence.get("agent_chain", {}).get("perception_agent", {})
            perception_outputs.append({
                "standardized_soh": pe.get("standardized_soh", {}),
                "experiments": pe.get("experiments", {}),
            })

        except Exception as e:
            errors.append({"file": csv_file.name, "error": str(e)})
            if len(errors) <= 3:
                traceback.print_exc()

    elapsed = time.time() - t0

    # Compute fleet metrics
    ok_results = [r for r in results if r["status"] == "ok"]
    ie_results = [r for r in results if r["status"] == "insufficient_evidence"]

    protocol_binding_rate = compute_protocol_binding_rate(perception_outputs)
    health_dim_coverage = compute_health_dimension_coverage(perception_outputs)
    field_completeness = compute_evidence_field_completeness(evidence_packages)

    # Audit metrics from LLM runs (if any)
    audit_metrics = []
    for csv_file in csv_files[:llm_limit]:
        audit_json_path = args.output_dir / csv_file.stem / f"{csv_file.stem}.evidence.json"
        if audit_json_path.exists():
            ev = json.loads(audit_json_path.read_text())
            aa = ev.get("agent_chain", {}).get("audit_agent", {})
            if aa:
                audit_metrics.append(aa)

    # Print summary
    print("\n" + "=" * 70)
    print("BATTERYCLAW BATCH TEST RESULTS")
    print("=" * 70)
    print(f"Total segments:      {len(csv_files)}")
    print(f"Successful (ok):     {len(ok_results)}")
    print(f"Insufficient:        {len(ie_results)}")
    print(f"Errors:              {len(errors)}")
    print(f"Hash verified:       {hash_ok_count}/{len(results)}")
    print(f"Elapsed:             {elapsed:.1f}s ({len(csv_files)/elapsed:.1f} seg/s)")
    print()

    if ok_results:
        cap_values = [r["capacity_soh"] for r in ok_results if r["capacity_soh"] is not None]
        eng_values = [r["energy_soh"] for r in ok_results if r["energy_soh"] is not None]
        print("--- SOH Distribution ---")
        print(f"Capacity SOH:  mean={sum(cap_values)/len(cap_values):.4f}  "
              f"min={min(cap_values):.4f}  max={max(cap_values):.4f}  n={len(cap_values)}")
        if eng_values:
            print(f"Energy SOH:    mean={sum(eng_values)/len(eng_values):.4f}  "
                  f"min={min(eng_values):.4f}  max={max(eng_values):.4f}  n={len(eng_values)}")
        # Hidden risk: capacity OK but energy degraded
        hidden_risk = sum(1 for r in ok_results
                        if r["capacity_soh"] and r["energy_soh"]
                        and r["capacity_soh"] - r["energy_soh"] >= 0.03)
        print(f"Hidden risk vehicles (cap-energy gap >= 0.03): {hidden_risk}/{len(ok_results)}")

    print()
    print("--- RQ1 Metrics ---")
    print(f"Protocol Binding Rate:       {protocol_binding_rate}")
    print(f"Health Dimension Coverage:   {health_dim_coverage}")

    print()
    print("--- RQ2 Metrics ---")
    print(f"Evidence Field Completeness: {json.dumps(field_completeness, indent=2)}")

    if audit_metrics:
        print()
        print("--- RQ3 Metrics (LLM audit on first {0} segments) ---".format(llm_limit))
        for i, am in enumerate(audit_metrics):
            ua = am.get("unconstrained_assessment", {})
            ca = am.get("constrained_assessment", {})
            comp = am.get("comparison", {})
            print(f"  Segment {i}: halluc_rate={ua.get('hallucination_rate','?')}/{ca.get('hallucination_rate','?')} "
                  f"trace={ua.get('evidence_traceability','?')}/{ca.get('evidence_traceability','?')} "
                  f"meta_cog={ua.get('meta_cognitive_declaration_coverage','?')}/{ca.get('meta_cognitive_declaration_coverage','?')}")
            cc = comp.get("consistency_check", {})
            if cc:
                print(f"    Consistency: passed={cc.get('passed')} issues={cc.get('issues', [])}")

    if errors:
        print()
        print(f"--- Errors ({len(errors)}) ---")
        for e in errors[:5]:
            print(f"  {e['file']}: {e['error']}")

    # Save summary
    summary = {
        "total": len(csv_files),
        "ok": len(ok_results),
        "insufficient": len(ie_results),
        "errors": len(errors),
        "hash_verified": hash_ok_count,
        "elapsed_seconds": round(elapsed, 1),
        "protocol_binding_rate": protocol_binding_rate,
        "health_dimension_coverage": health_dim_coverage,
        "field_completeness": field_completeness,
        "soh_stats": {
            "capacity_mean": round(sum(cap_values) / len(cap_values), 4) if ok_results and cap_values else None,
            "energy_mean": round(sum(eng_values) / len(eng_values), 4) if eng_values else None,
        },
    }
    summary_path = args.output_dir / "batch_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2))
    print(f"\nSummary saved to: {summary_path}")


if __name__ == "__main__":
    main()
