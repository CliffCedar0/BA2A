# External Reference Label Construction Plan

## Summary

This plan defines how to create usable target-side reference labels for external evaluation when the target dataset does not provide official SOH ground truth.

The objective is to upgrade the current `cross-dataset transfer analysis` into a more defensible `external-reference benchmark` by constructing **capacity-based reference labels** from target charging records under a fixed protocol.

Important framing:

- the output should initially be called `external reference labels` or `silver-standard SOH labels`
- do **not** call them `ground truth` unless they are independently validated against direct capacity measurements

The plan is designed for your current setting:

- source dataset: Lu-style training data
- target dataset: Liu `vin93`-style external field data
- current limitation: no official target SOH label, no public OCV table

## Key Changes

### 1. Define the label type and naming policy

Use three label tiers explicitly:

- `Tier 1: direct ground truth`
  - measured capacity / standardized test result
- `Tier 2: validated reference label`
  - externally derived label with independent spot-check validation
- `Tier 3: silver-standard reference label`
  - externally derived label from field charging records only

Default starting point for your project:

- `Tier 3: silver-standard reference label`

This avoids overstating evidence while still enabling external accuracy analysis.

### 2. Construct reference labels from wide-window charging segments

For each target vehicle, identify candidate charging segments that satisfy a fixed label-quality protocol.

Required segment criteria:

- sufficiently wide SOC window
- stable charging behavior
- acceptable temperature range
- no severe missingness
- low enough noise / imbalance for capacity reconstruction

Recommended initial thresholds:

- `SOC coverage >= 60%`
- monotonic charging segment only
- no severe current discontinuity
- no obvious sensor corruption
- temperature within a documented acceptable band
- segment-level quality score above threshold

Use only these qualified segments for label construction.
Do not derive labels from short or poor-quality windows.

### 3. Use a fixed capacity-based reconstruction protocol

Construct the target reference label with one standardized procedure.

Recommended default procedure:

- compute charge throughput over the accepted segment
- use BMS SOC span to estimate effective capacity
- normalize estimated capacity by nominal pack capacity
- convert to SOH

Conceptually:

- `effective_capacity = integrated_charge / delta_soc`
- `SOH_ref = effective_capacity / nominal_capacity`

Key rule:

- the exact same reconstruction formula must be used for all target vehicles and all target segments

Do not mix multiple reconstruction rules in one benchmark.

### 4. Add label quality grading

Every reconstructed reference label must carry a quality grade.

Minimum fields per label:

- `reference_soh`
- `label_tier`
- `soc_coverage`
- `quality_grade`
- `segment_id`
- `vehicle_id`
- `temperature_context`
- `label_method_version`
- `assumption_flags`

Recommended quality grades:

- `A`
  - wide SOC coverage, stable current, low missingness
- `B`
  - acceptable but imperfect
- `C`
  - usable only for sensitivity analysis
- `Reject`
  - do not use as benchmark label

Main benchmark tables should use only:

- `A` and `B` labels

### 5. Validate with within-target consistency checks

Before using the labels for benchmarking, test whether they are internally coherent.

Required checks:

- repeated labels from the same vehicle should not vary implausibly under matched conditions
- neighboring mileage periods should show reasonable monotonicity
- identical short segments should not produce contradictory SOH labels
- label variance should shrink when only high-quality windows are retained

If these checks fail, the label pipeline is not stable enough for benchmarking.

### 6. Add optional external calibration

If possible, validate a small subset using independent measurements.

Possible sources:

- OEM/BMS service records
- third-party battery certificates
- workshop capacity test
- controlled diagnostic sessions
- publicly reported battery health records for matched vehicles

Use these only as a calibration/validation subset.

If obtained, upgrade the affected labels from:

- `silver-standard`
to
- `validated reference`

This is the most realistic path toward publication-grade external evaluation.

### 7. Separate benchmark use from transfer use

Once labels are built, keep two external evaluation modes.

#### 7.1 External reference benchmark
Use when target labels exist.

Report:

- `MAPE`
- `RMSE`
- `Max AE`
- calibration quality
- label tier distribution

#### 7.2 External transfer analysis
Use when no valid target labels exist.

Report:

- collapse rate
- spread
- uncertainty behavior
- shift severity
- audit completeness

Do not mix these two in the same main table.

## Interfaces / Artifact Changes

### Reference label artifact
Create one structured artifact per accepted target segment with at least:

- `vehicle_id`
- `segment_id`
- `reference_soh`
- `reference_capacity`
- `nominal_capacity`
- `soc_start`
- `soc_end`
- `soc_delta`
- `integrated_charge_ah`
- `label_tier`
- `quality_grade`
- `temperature_band`
- `method_version`
- `assumption_flags`

### Benchmark manifest
Add an external benchmark manifest with:

- target dataset name
- number of labeled segments
- number of vehicles
- label tier distribution
- rejection count
- method version

### Reporting rule
All paper tables and figures must state whether the target labels are:

- `ground truth`
- `validated reference`
- or `silver-standard reference`

## Test Plan

### Label-construction tests
- verify that accepted segments satisfy all protocol constraints
- verify that rejected segments are excluded from benchmark scoring
- verify that the same segment always reconstructs the same label

### Stability tests
- repeated segments from the same vehicle should show reasonable agreement
- labels should remain physically plausible across mileage progression
- high-quality labels should have lower internal variance than unrestricted labels

### Benchmark-readiness tests
- confirm that at least one target vehicle has multiple usable labeled segments
- confirm that label artifacts are complete and versioned
- confirm that all external accuracy metrics use only retained `A/B` labels

### Calibration tests
If a validated subset is available:

- compare reconstructed labels to independent measurements
- report absolute deviation
- estimate bias and variance of the reconstruction pipeline

## Assumptions and Defaults

- Start with `silver-standard reference labels`, not formal ground truth.
- Use only wide-window, high-quality charging segments for label construction.
- Use a single capacity-based reconstruction protocol across the entire target dataset.
- Treat `vin93` as a first external case study, not the final external benchmark population.
- Only claim `cross-dataset accuracy` after the target label pipeline passes internal consistency checks.

