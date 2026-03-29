### Battery Health Audit Report for Vehicle ID: car_187

**Audit Timestamp:** 2026-03-29T23:05:15.548240

---

#### Summary of Current Battery Health State:

The battery health assessment indicates that the vehicle's powertrain (car_187) is operating within satisfactory ranges, with a present state confidence level and attribution confidence both set at MEDIUM. The assessed conditions include an SOH (State of Health) of 85.64%, an energy SoH of 96.36%, and capacity SoH at 85.64%. These metrics suggest the battery is currently functioning efficiently, but there are grounds for some caution given the medium levels of confidence.

**Health Grade:** B

**Risk Label:** MEDIUM

---

#### Evidence-Supported Concerns:

##### Present State Confidence:
- The medium confidence level implies that there might be some underlying uncertainties in the immediate operational state of the battery. This is not a cause for immediate concern but warrants closer monitoring.
  
##### Attribution Confidence:
- Similar to the present state, this metric also falls at MEDIUM due to potential uncertainties regarding the contribution factors influencing the current SOH levels.

##### Prognosis Confidence:
- The LOW prognosis confidence indicates that while the current health metrics are acceptable (as evaluated by SoH measures), there is substantial uncertainty about future performance trends. This places a limit on making definitive predictions or long-term warranties without thorough diagnostic review.
  
##### ALEATORIC & EPISTEMIC UNCERTAINTIES:
- Both aleatoric and epistemic uncertainties, at 0.024281 and 0.021345 respectively, suggest there is a relatively high degree of error in the assessed estimates due to variability (aleatoric) and knowledge gaps (epistemic). This uncertainty should be factored into any long-term maintenance planning.

---

#### Decision Limits and Recommendations:

##### Status & Protocol Applicability:
- The battery is currently classified as having 'ok' status, indicating it's functioning within acceptable parameters. However, the "PARTIALLY_OUT_OF_PROTOCOL" indicates that some critical data for comprehensive decision-making are missing or incomplete.
  
**Recommendations for Further Action:**
1. **Metadata and Policy Compliance Gaps:**
   - There are compliance gaps due to two required fields: BMS software version and cell balancing state. Ensuring these details are collected is crucial as per the relevant Australian Consumer Law, specifically s56 of Schedule 2 (Australian Consumer Law). These data points are critical for warranty attribution.
     - **Next Step Recommended:** Prioritize obtaining accurate and up-to-date BMS software version and balancing state before drawing conclusions regarding long-term warranties.

2. **Battery Feature Sensitivity Analysis:**
   - The counterfactual sensitivity analysis suggests odometer readings (km) decrease SOH by 0.0076, while mean total current increases it by 0.0020. This implies that the battery's capacity and health are indeed sensitive to usage patterns.
     - **Next Step Recommended:** Monitor these metrics closely over time to validate trends in performance.

3. **Temperature Concerns:**
   - The observed peak temperature of 35.2°C is within typical safe limits but still necessitates ongoing monitoring, especially as extreme temperatures can expediate battery degradation.
     - **Next Step Recommended:** Ensure cooling systems are functioning correctly and consider conducting periodic thermal scans to track any overheating trends.

4. **Voltage Window:**
   - The voltage window of 3.85V to 3.91V is within acceptable limits, indicating normal operating conditions. However, minor variations in these thresholds must be noted.
     - **Next Step Recommended:** Maintain a record of periodic voltage checks for monitoring gradual changes.

---
### Conclusion:

While the current health grades indicate an operational battery, there are critical gaps in data that limit firm predictions and warranty attributions. It is advisable to address compliance gaps and continue with regular inspections and diagnostics to ensure long-term reliability and safety, aligning with consumer protection laws.