# Traceability: REQ-FP Flat Panel Port

Maps each requirement of [REQ-FP](REQ-FP-flat-panel.md) to its check (SCH-CAL-05). **calc** is `hw/calc/flat_panel.py`, asserted by `hw/calc/tests` in CI (job `schematic-rules`); the check names below are the ones in its report. **parts** is `hw/tools/parts`. **HR** is human review at the design-note approval.

| Req | Check |
|---|---|
| FP-01 | calc: rail max / TPS5430, LM3409, eFuse VIN max; TVS clamp vs each abs max and the Servo INA226 common mode; lowest rail vs TPS5430 VIN min; lowest setting vs eFuse VIN min |
| FP-02 | calc: each setting, low and high corner / nominal; highest voltage over any select-line combination. Test `test_servo_settings_rise_monotonically` |
| FP-03 | calc: OVLO trip min vs 7.4 V setting + overshoot; OVLO trip max vs servo limit; divider current vs leakage. HR: firmware OVLO detection and latch |
| FP-04 | calc: L1 range, KIND per setting, L1 peak at the eFuse limit / Isat, L1 RMS, L1 voltage; Equations 13 and 14 limits; crossover per setting; COUT ESR zero (part and alternative), ESR at minimum vs fp2, COUT voltage and ripple; CIN value and rating; CBOOT; D1 VRRM and current |
| FP-05 | calc: TPS5430 and D1 TJ at 1.5 A per setting; TPS5430 at 3 A sustained vs shutdown. HR: firmware 10 s limit above 1.5 A |
| FP-06 | calc: Servo eFuse minimum trip, TJ, inrush current and power, slowest rise. Test `test_servo_ilim_is_the_datasheet_row` |
| FP-07 | calc: Light eFuse minimum trip, RILM range, limit max vs P-FET and SS34, TJ, inrush; current-limit blanking min / max |
| FP-08 | calc: ripple vs Equation 11; IADJ at DAC full scale vs clamp; LED current at DAC full scale (worst corner ≤ 1.1 A, low corner ≥ 0.65 A) and with the DAC floating; clamped peak vs Isat; DAC load; setpoint PWM ripple; switching frequency and on-time; CIN; CVCC; Q1 VDS, gate swing, gate drive, Qg, TJ; D1 TJ and VRRM; RSNS1 power; LM3409 TJ; UVLO turn-on |
| FP-09 | calc: PWM gate at rail max, TVS clamp and VS min; Q2 TJ; Q2 edges; RG1 / RG2 power; Q3 VDS and gate drive |
| FP-10 | calc: eFuse EN in reset and driven high; LM3409 EN in reset and driven high; select FET gate in reset and driven; FLT pull-up |
| FP-11 | calc: INA226 full scale vs the Servo peak; Servo idle error; shunt power; bus voltage error; Servo shunt common mode with a failed buck. Test `test_ina226_addresses_are_unique`. HR: averaging setting |
| FP-12 | calc: RSC and DZ power with the Servo Rail on pin 4; MCU pin vs FT abs max; MCU drive into DZ; edge to the 50 % point |
| FP-13 | calc: TVS clamp vs DOUT VRRM; highest eFuse limit / DOUT IFSM |
| FP-14 | HR: firmware mode interlock, Light default off, Servo voltage applied after settings load |
| FP-15 | HR: topology against TPS5430 Figure 7-1, LM3409 9.2.2 and TPS25947 8.2.2, and the deviation table |
| FP-16 | parts: `partscheck.py` on the netlist in CI (job `schematic-generator`), `tests/test_parts.py` on parts.toml, `jlc_stock.py` weekly (workflow `parts-stock`); calc test `test_design_parts_are_approved` |
| FP-17 | calc: DSE standoff, breakdown and ESD rating; DSE clamp vs RSC rating; current into DZ at the DSE clamp; CEO vs 8.3.1 minimum, strike step vs eFuse OUT abs max and VOUT,PLS, CEO rating; strike on CIN1 + CIN2 vs eFuse OUT abs max; strike peak vs Q2 IDM and DOUT IFSM. FP-12 edge includes the DSE capacitance |
