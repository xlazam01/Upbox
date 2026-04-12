# Design Specification: UpBox

Status: Draft
Updated: 2026-04-12

## Protection Architecture Summary
- Selected strategy for v1: smart high-side/eFuse family for per-channel robustness, diagnostics, and deterministic fault handling.
- Candidate references captured in research evidence: TPS1HB08-Q1 / TPS2HC16-Q1 / TPS2663 class parts.
- Decision basis: protection completeness, diagnostics, and integration speed over lowest BOM or maximum custom tuning.

## Input Current Headroom Check
- Worst-case simultaneous load envelope: HP 5A continuous + 3 dew channels x 3A = 14A aggregate.
- TPS2663 class input stage is a 6A class current-limit path, so a single device at board input is not sufficient for full simultaneous-load profile.
- Conclusion: use higher-current discrete hot-swap/eFuse-controller style input path for primary architecture; keep TPS2663 class only as reduced-load fallback path.

## Block Comparison and Assessment
| Functional Block | Option | Pros | Cons | Assessment | Decision |
|------------------|--------|------|------|------------|----------|
| Input protection | Smart eFuse class (TPS2663 type) | Integrated OCP/OVP/inrush handling, clear fault behavior | 6A class input path is below 14A worst-case aggregate envelope | Suitable only when simultaneous-load envelope is constrained | Fallback |
| Input protection | Discrete hot-swap/eFuse-controller + external FET (LM5069 class) | Tunable for higher current envelope, better fit for aggregate load | Higher design and validation complexity | Required for full-load envelope without artificial current capping | Selected (primary) |
| HP output channel | Smart high-side low-Ron (TPS1HB08-Q1 type) | Integrated protection, high current suitability, diagnostics | Package/availability dependency | Strong fit for 5A cont and 8A peak profile with validation | Selected (primary) |
| HP output channel | Discrete high-side MOSFET + driver | Lowest conduction loss potential, maximum tuning | More failure modes and validation effort | Acceptable if thermal or stock constraints block primary | Fallback |
| Dew output channels | Multi-channel smart high-side (TPS2HC16-Q1 type) | Channel density, protection integration, telemetry path | Feature set tied to device family | Best integration for multiple 3A channels | Selected (primary) |
| Dew output channels | Low-side smart switch family | Lower cost, simple implementation | Ground-path side effects, weaker system fault semantics | Use only if cost pressure dominates and constraints allow | Secondary fallback |

## Component Selection
| Block | Preferred class | Primary candidate | Fallback path |
|-------|------------------|-------------------|---------------|
| Input protection | Hot-swap/eFuse-controller + external FET | LM5069 class + IPB042N10N3G + WSL25123L000FEA18 (3 mOhm, 2W, 1%) | IPB035N10NF2SATMA1 / TPS26631PWPR / TPS26631RGER under reduced-load policy |
| HP output | Smart high-side low-Ron | TPS1HB08AQPWPRQ1 | TPS1HB08BQPWPRQ1 |
| Dew outputs | Multi-channel smart high-side | TPS2HC16PQVAHRQ1 | TPS2HC08PQVAHRQ1 |

## HP Variant Lock (TPS1HB08-Q1 family)
| Variant | Key behavior (datasheet) | Fit for UpBox HP channel | Decision |
|---------|----------------------------|---------------------------|----------|
| A | Adjustable ILIM (via ILIM pin), standard diagnostics path | Best fit for 5A continuous / 8A peak path where limit tuning is required | Selected (primary) |
| B | Adjustable ILIM plus current-limit foldback behavior | Valid backup if A sourcing shifts or foldback is preferred during validation | Selected (fallback) |
| F | Fixed ILIM (no ILIM pin), FLT pin in place of ILIM | Not preferred for v1 because fixed limit reduces tuning control for this load profile | Not selected |

## HP Candidate Expansion (overcurrent/short focus)
| Candidate | Channel profile | Why considered | Current status |
|-----------|-----------------|----------------|----------------|
| BTS7008-2EPA | 2-channel, 7.5A class per channel | Strong integrated short/overcurrent protection and attractive cost/availability | Candidate for HP path when channeling and board routing fit |
| BTS7008-1EPA (BTS70081EPAXUMA1) | 1-channel, 10A class | Single-channel profile aligned with HP role and low entry cost | Candidate for HP path pending direct bench thermal/transient check |

## Overcurrent/Short Protection Control Basis (v1)
- Scope: prioritize robust hardware-local overcurrent and short-circuit protection behavior.
- In v1, no firmware retry/latch governance is required for acceptance.
- Firmware may still log diagnostics, but protection correctness is judged on hardware behavior first.

## Input Stage Concrete Selection (Stage 3 lock candidate)
- Controller: LM5069 class hot-swap controller.
- External MOSFET candidates:
	- Primary cost/availability lock: IPB042N10N3G (100V N-channel, TO-263-3).
	- Single electrical fallback: IPB035N10NF2SATMA1 (100V N-channel, 3.2 mOhm class @10V, TO-263-3).
- Rsense lock: 3 mOhm, 1%, Kelvin-capable shunt footprint, power rating >= 2W (target 3920 or larger package).
- LM5069 current-limit basis (datasheet, section 8.3.1): current limit threshold occurs at 55 mV across RS (VIN to SENSE).
- LM5069 circuit-breaker basis (datasheet, section 8.3.2): fast trip occurs at approximately 105 mV / RS.
- Calculated limits with RS = 3 mOhm:
	- I_LIMIT_TYP = 55 mV / 3 mOhm = 18.3 A
	- I_CB_TYP = 105 mV / 3 mOhm = 35.0 A
- Envelope check: 18.3 A current-limit threshold is above 14 A worst-case aggregate load and keeps startup/fault margin.
- Shunt thermal check at 16 A design point: P = I^2 * R = 16^2 * 0.003 = 0.768W, so 2W class keeps practical thermal margin.

## Rsense MPN and Alternative Options
| Option | Implementation | Pros | Cons | Status |
|--------|----------------|------|------|--------|
| A (primary) | Discrete metal-element shunt: Vishay WSL25123L000FEA18 (3 mOhm, 2W, 1%) | Predictable limit threshold behavior with LM5069, straightforward BOM traceability | Slightly larger footprint and BOM cost vs trace-only approach | Selected |
| A fallback | Discrete shunt fallback: YAGEO PA2512FKE7W0R003E (3 mOhm, 2W, 1%) | Similar electrical target and package class for rapid substitution | Alternate vendor characterization/validation required | Approved fallback |
| B (alternative) | PCB trace shunt between VIN and SENSE with Kelvin pick-off pads | Lowest BOM cost, no dedicated shunt part | Requires calibration and tighter layout/process control; use only as provisional/cost-down variant | Optional (not v1 default) |

PCB trace alternative constraints (if Option B is used):
- Keep LM5069 Kelvin sense routing discipline equivalent to discrete-shunt layout intent.
- Treat trace resistance as calibrated production parameter; do not assume nominal copper geometry alone is sufficient for final trip-current accuracy.
- Gate to Stage 4 draft only until bench correlation confirms current-limit and circuit-breaker behavior against target envelope.

## Exact Variant Notes and Sources
| Block | Primary package | Key fit notes | Source |
|-------|------------------|---------------|--------|
| Input protection | LM5069 (VSSOP-10 DGS) + IPB042N10N3G primary / IPB035N10NF2SATMA1 fallback (TO-263-3) + 3 mOhm shunt (>=2W) | LM5069 threshold-based sizing locked: 55mV/RS current limit and 105mV/RS circuit-breaker basis give 18.3A and 35A typ with 3mOhm; IPB042N10N3G selected as cost/stock primary and IPB035N10NF2SATMA1 as single fallback | https://www.ti.com/lit/ds/symlink/lm5069.pdf ; https://www.lcsc.com/search?q=IPB042N10N3G ; https://www.lcsc.com/search?q=IPB035N10NF2SATMA1 ; https://www.lcsc.com/search?q=3mOhm%20current%20sense%20resistor%202W |
| HP output | HTSSOP-16 (PWP) | 6V to 18V operating family, low Ron smart high-side behavior aligned with 5A continuous and 8A peak target pending thermal validation | https://www.ti.com/product/TPS1HB08-Q1 |
| Dew outputs | VQFN-HR-11 (VAH) | Dual-channel smart high-side family for 12V systems, 3A dew target per channel within intended class | https://www.ti.com/product/TPS2HC16-Q1 |

## Protection Path Requirements Mapping
| Requirement | Design response | Status |
|-------------|------------------|--------|
| FR-02 overcurrent and thermal protection | Integrated high-side/eFuse behavior per channel | Satisfied (provisional MPN class selected) |
| FR-03 auto-retry fault handling | Hardware-local retry/latch behavior accepted for v1; firmware control not required for protection acceptance | Satisfied (hardware-first policy) |
| FR-04 inductive-load switching | Use devices with documented inductive-load support and validate bench transients | Partial (bench validation pending) |

## Risk Register
| Risk ID | Category | Severity | Description | Mitigation | Owner | Status |
|---------|----------|----------|-------------|------------|-------|--------|
| R-01 | electrical | High | Peak profile may thermally overload selected channel device. | Bench thermal and surge testing before design freeze. | HW | Open |
| R-02 | electrical | High | Hardware auto-retry may cause rail oscillation under intermittent faults. | Validate hardware retry behavior and add damping/hold-off circuitry only if required by bench data. | HW | Open |
| R-03 | supply chain | Medium | Protection IC stock volatility at target quantity. | Keep fallback MPN path and evidence timestamps. | SCM | Monitoring |

## Open Items to Close Stage 3
- Add sourcing evidence (stock, price break, timestamp, fallback).
- Decide final HP silicon between TPS1HB08A/B and BTS7008-1EPA/2EPA after short/overcurrent bench comparison.
- If selecting PCB trace alternative, add explicit calibration/test plan and correlation acceptance limits.