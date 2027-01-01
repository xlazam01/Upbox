# Traceability: REQ-ST Stepper Channels and motor supply

Maps each requirement of [REQ-ST](REQ-ST-stepper.md) to its check (SCH-CAL-05). **calc** is `hw/calc/stepper.py`, asserted by `hw/calc/tests` in CI (job `schematic-rules`); the check names below are the ones in its report. **parts** is `hw/tools/parts`. **HR** is human review at the design-note approval.

| Req | Check |
|---|---|
| ST-01 | calc: motor rail / TMC2209 VS max; TVS clamp vs TMC2209 VS abs max; lowest rail vs TMC2209 VS min; +3V3 min vs VCC_IO min; motor rail / eFuse VIN max; TVS clamp vs eFuse VIN abs max |
| ST-02 | calc: full-scale current, low corner / 1.1 A user maximum; 1.1 A setting at the high corner / IRMS guideline; peak coil current / IOx peak |
| ST-03 | calc: TMC2209 TJ at the 1.1 A run current cap (vs 0.8 × TJ max), at 0.8 A and holding. HR: firmware acts on the overtemperature prewarning |
| ST-04 | calc: RSENSE power at 1.1 A RMS run; RSENSE power at standstill (hold cap) |
| ST-05 | calc: VS bulk (CVS1 + CVS4, low tolerance, end of life) / 100 µF minimum; CVS1 and CVS4 working voltage and TVS clamp / rating; ceramic ratings; lowest chopper frequency / full ripple rating frequency; CVS1/CVS4 ripple holding and slow at 0.8 A / rating. HR: ripple at 1.1 A measured at bring-up (REQ-ST open point 3) |
| ST-06 | calc: MCU output high vs TMC2209 logic input max; MCU sink current on ENN |
| ST-07 | calc: home input open / VIH; closed / VIL; DH, RHS, RHPU power with the motor rail on the home pin; home input vs FT pin abs max |
| ST-08 | calc: per board eFuse minimum trip / worst draw, TJ, inrush current, inrush power, slowest rise; current-limit blanking min / max; CDVDT and CIN ratings |
| ST-09 | calc: EN with its driver in reset; EN driven high / UVLO rising max; EN / EN max; FLT pull-up current |
| ST-10 | HR: topology against TMC2209 Figure 3.1 / chapter 8 and TPS25947 8.2.2, and the deviation table |
| ST-11 | parts: `partscheck.py` on the netlist in CI (job `schematic-generator`), `tests/test_parts.py` on parts.toml, `jlc_stock.py` weekly (workflow `parts-stock`); calc test `test_design_parts_are_approved` |
| ST-12 | calc: motor output capacitor vs the TMC2209 3.7 range; chopper loss of the 4 output capacitors / driver loss; capacitor rating / working voltage and TVS clamp; DHE standoff, breakdown, ESD rating; current into DH at the DHE clamp; DHE leakage on the pull-up |
| ST-13 | calc: the ST-02, ST-03 and ST-04 checks run at the 1.1 A cap (`I_RUN_MAX`); the highest steps with `vsense` = 1 against both caps. Unit test `test_motor_drivers`: every setting against both caps (FW-31). HR: coil current on the bench |
| ST-14 | calc (`hw/calc/power_budget.py`, REQ-PB): PB-08 inside air, one motor moving 3 min at the 1.1 A cap, typical rig; PB-08 inside air, 3 min, 1 s and one-step moves, moves of both motors in turn and random moves under the ST-14 rule, typical rig. `test_power_budget` shows that these checks fail with a weaker rule, such as 19 min of rest. HR: firmware moves one Base Unit motor at a time above holding, ends a move at the cap after `T_MOVE` and refuses a move by the rule of ST-14 (#351; the 200 J/K behind it are assumed, REQ-ST open point 8). UNIT: `test_move_heat` the rule, `test_motor_heat` what each event adds, `test_motor_moves` the answers of the box |
