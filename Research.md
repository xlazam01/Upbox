# Research: OnStepX Dew Heater Cadence and 12V Output Topologies

**Date:** 2026-04-11
**Query scope:** OnStepX dew-heater control behavior and robust 12V per-channel output architectures (high-side smart switch/eFuse, discrete high-side, low-side alternatives) for 5A/8A peak + 3A channels with auto-retry overcurrent and light inductive-load switching.

## Summary
OnStepX dew control is time-proportioning, not high-frequency PWM. Default behavior uses a 2000 ms pulse window with heater ON-time mapped inside that window, while the feature task itself runs every 20 ms; therefore ~1 second ON-time is expected at roughly 50% heater command. For robust 12V outputs, integrated smart high-side switches/eFuses are the strongest v1 choice for fault handling, diagnostics, and predictable thermal behavior. Discrete high-side solutions can match or exceed performance but increase design/debug burden. Low-side remains cost-effective but carries system-level drawbacks (ground disturbance, weaker short-to-battery/load-short observability).

## Findings

### 1) OnStepX dew heater timing/PWM behavior (1 second cadence question)
- OnStepX defines DEW_HEATER_PULSE_WIDTH_MS default as 2000 ms.
  - Source: https://raw.githubusercontent.com/hjd1964/OnStepX/main/src/telescope/auxiliary/dewHeater/DewHeater.h
- Dew control maps delta-above-dewpoint to switchTimeMs in the range 0..DEW_HEATER_PULSE_WIDTH_MS and toggles heater state within that 2 s frame.
  - Source: https://raw.githubusercontent.com/hjd1964/OnStepX/main/src/telescope/auxiliary/dewHeater/DewHeater.cpp
- The feature polling task is scheduled at 20 ms, so control evaluation is frequent, but output energy modulation is governed by the 2 s pulse window.
  - Source: https://raw.githubusercontent.com/hjd1964/OnStepX/main/src/telescope/auxiliary/local/Features.cpp

Conclusion: around 1 second is normal as an ON-duration inside a 2-second cycle, not a 1 Hz full control-loop rate.

### 2) Architecture families for robust per-channel 12V outputs

#### A) Smart high-side power switch / eFuse ICs
- Strong built-in protection (programmable current limit, thermal shutdown, short-circuit handling, inrush control, UVLO), and many parts provide current monitor/sense and diagnostics.
  - Sources:
    - https://www.ti.com/product/TPS1HB08-Q1
    - https://www.ti.com/product/TPS2HC16-Q1
    - https://www.ti.com/product/TPS2663
- Auto-retry/latch-off behavior is supported in eFuse class parts.
  - Source: https://www.ti.com/product/TPS2663
- For your current targets:
  - HP 5A continuous/8A peak: practical with low-Ron smart high-side channels (for example 8 mOhm class single-channel devices).
  - Dew 3A channels: dual 5A high-side channels with current monitor are directly aligned.
  - Sources:
    - https://www.ti.com/product/TPS1HB08-Q1
    - https://www.ti.com/product/TPS2HC16-Q1

Thermal implication baseline:
- Conduction loss approximately P = I^2 * R_on.
- Example at 5A:
  - 8 mOhm -> about 0.2 W
  - 18.7 mOhm -> about 0.47 W
(ignoring transient and package theta effects)

Inductive load suitability:
- Product descriptions explicitly call out inductive-load compatibility and load-dump compatibility for automotive-class parts.
  - Sources:
    - https://www.ti.com/product/TPS1HB08-Q1
    - https://www.ti.com/product/TPS2HC16-Q1

#### B) Discrete high-side MOSFET + controller/comparator
- Most flexible path: choose external MOSFET Rds(on), SOA, package, and sense resistor to meet thermal/drop goals.
  - Sources:
    - https://www.analog.com/en/products/ltc7001.html
    - https://www.ti.com/product/LM5069
    - https://www.analog.com/en/products/ltc4368.html
- Protection behavior depends on controller + circuit design, not a fixed internal profile.
  - Example: auto-retry or latch-off selectable in controller families.
  - Sources:
    - https://www.ti.com/product/LM5069
    - https://www.analog.com/en/products/ltc4368.html
- Current measurement options are broad: dedicated current-sense comparator/amplifier + shunt.
  - Sources:
    - https://www.ti.com/product/INA300
    - https://www.ti.com/product/INA240
    - https://www.analog.com/en/resources/analog-dialogue/articles/high-side-current-sensing-wide-dynamic-range.html

Thermal/voltage-drop implication:
- Potentially best if using very low-Rds(on) external FETs, but design must validate transient SOA, gate control, and fault timing.

#### C) Low-side MOSFET alternatives
- Viable for cost-sensitive channels and can have excellent Rds(on)/thermal performance.
  - Source: https://www.infineon.com/products/power/smart-power-switches/low-side-switches
- However, low-side sensing/switching introduces ground disturbance and cannot detect some load-short fault classes as effectively as high-side.
  - Sources:
    - https://www.ti.com/document-viewer/lit/html/SSZTA51
    - https://www.ti.com/document-viewer/lit/html/SSZT805
- Low-side smart switches still provide substantial protection features (overcurrent/overtemp/short-circuit), but system behavior differs because load high side remains tied to supply.
  - Sources:
    - https://www.infineon.com/products/power/smart-power-switches/low-side-switches
    - https://www.infineon.com/cms/en/product/power/smart-power-switches/low-side-switches/

## Family Comparison (Protection, Thermal, Measurement, Voltage Drop)

### A) Smart high-side / eFuse
- Protection behavior: best out-of-box; integrated current limit, thermal shutdown, diagnostic pins, selectable fault response in many eFuses.
- Thermal implications: predictable; limited by package and integrated FET R_on.
- Current measurement: usually direct via current-sense output/monitor pin.
- Low voltage drop suitability: good if low-R_on variant is selected (single-channel high-current variants strongest).

### B) Discrete high-side + controller/comparator
- Protection behavior: can be excellent but implementation-dependent.
- Thermal implications: potentially best with external MOSFET selection and copper area.
- Current measurement: best flexibility (shunt placement, gain, thresholding).
- Low voltage drop suitability: excellent with suitable external MOSFET.

### C) Low-side alternatives
- Protection behavior: can be strong with smart low-side ICs.
- Thermal implications: often very good due to low-Rds options.
- Current measurement: simpler analog front-end in many cases.
- Low voltage drop suitability: excellent electrically, but system-level drawbacks (ground movement and fault visibility constraints) are the trade.

## Robustness-First v1 Recommendation
Choose family A as default: smart high-side/eFuse channels for all external 12V outputs.

Practical split for your requirements:
- HP channel (5A continuous / 8A peak): single-channel low-R_on smart high-side (or eFuse + external FET if peak profile is harsh and sustained).
- Dew channels (3A): dual-channel 5A smart high-side devices are a strong fit.
- Configure fault response to auto-retry where available; use telemetry (current sense/fault) to enforce retry backoff in firmware.

Why this is best for v1 robustness:
- Fastest path to comprehensive protections with fewer external parts.
- Better deterministic fault handling and easier field diagnostics versus fully discrete.
- Avoids low-side ground-disturbance side effects for mixed accessory ecosystem.

## Open Questions Requiring Bench Validation
- Peak-current waveform and duration for the HP load: validate whether 8A peak is startup-only or repetitive duty.
- Real board thermal rise at ambient extremes: verify junction margins for selected package and copper area.
- Auto-retry behavior under intermittent faults: confirm restart cadence does not induce oscillatory brownout on shared 12V rail.
- Inductive load turn-off stress: verify clamp energy and wiring harness transients with representative cable lengths.
- Measurement fidelity at low current (dew channels near minimum duty): verify ADC resolution/noise floor with selected sense method.

## Decision Matrix (Weighted)
Weights: robustness 35%, thermal loss 20%, complexity 15%, cost 10%, measurement fidelity 20%

Scoring scale: 1 (poor) to 5 (excellent)

| Architecture | Robustness (35) | Thermal Loss (20) | Complexity (15) | Cost (10) | Measurement Fidelity (20) | Weighted Score |
|---|---:|---:|---:|---:|---:|---:|
| A) Smart high-side / eFuse | 5 | 4 | 4 | 3 | 4 | 4.25 |
| B) Discrete high-side + controller | 4 | 5 | 2 | 2 | 5 | 3.95 |
| C) Low-side MOSFET | 3 | 5 | 4 | 4 | 3 | 3.65 |

Interpretation:
- A wins for robustness-first v1.
- B is attractive for optimized v2 when engineering bandwidth is available.
- C is viable for cost-focused, non-critical channels if low-side system drawbacks are acceptable.

## Sources (Direct URLs)
- OnStepX dew heater default pulse width and logic:
  - https://raw.githubusercontent.com/hjd1964/OnStepX/main/src/telescope/auxiliary/dewHeater/DewHeater.h
  - https://raw.githubusercontent.com/hjd1964/OnStepX/main/src/telescope/auxiliary/dewHeater/DewHeater.cpp
  - https://raw.githubusercontent.com/hjd1964/OnStepX/main/src/telescope/auxiliary/local/Features.cpp
- Smart high-side/eFuse references:
  - https://www.ti.com/product/TPS1HB08-Q1
  - https://www.ti.com/product/TPS2HC16-Q1
  - https://www.ti.com/product/TPS1H200A-Q1
  - https://www.ti.com/product/TPS2663
  - https://www.infineon.com/products/power/smart-power-switches/high-side-switches
- Discrete high-side/controller references:
  - https://www.analog.com/en/products/ltc7001.html
  - https://www.ti.com/product/LM5069
  - https://www.analog.com/en/products/ltc4368.html
  - https://www.ti.com/product/INA300
  - https://www.ti.com/product/INA240
- High-side vs low-side tradeoff references:
  - https://www.ti.com/document-viewer/lit/html/SSZTA51
  - https://www.ti.com/document-viewer/lit/html/SSZT805
  - https://www.analog.com/en/resources/analog-dialogue/articles/high-side-current-sensing-wide-dynamic-range.html
  - https://www.infineon.com/products/power/smart-power-switches/low-side-switches

## Currency note
- Some background content used for tradeoff context is older than 2 years (notably Analog Dialogue 2010 article and some legacy application notes). Primary selection-relevant claims were cross-checked against current product pages/datasheets.
