# Traceability: REQ-FP Flat Panel Port

Maps each requirement of [REQ-FP](REQ-FP-flat-panel.md) to its check (SCH-CAL-05). **calc** is `hw/calc/flat_panel.py`, asserted by `hw/calc/tests` in CI (job `schematic-rules`); the check names below are the ones in its report. **parts** is `hw/tools/parts`. **HR** is human review at the design-note approval.

| Req | Check |
|---|---|
| FP-01 | calc: rail max / eFuse VIN max; TVS clamp vs eFuse VIN abs max; UA supply vs TLV333 VS min and max; TVS clamp on pin 3 / Q1 VCEO |
| FP-02 | Withdrawn by ADR 0013 |
| FP-03 | calc: OVLO trip min vs 13.8 V supply and vs the servo OVP; OVLO trip max vs the 15 V ceiling; divider current vs leakage |
| FP-04 | Withdrawn by ADR 0013 |
| FP-05 | calc: eFuse minimum trip / (servo stall +10 % + LED full scale). HR: firmware reads the servo's own stall status |
| FP-06 | calc: eFuse TJ at the worst draw; inrush current and power; slowest rise; current-limit blanking min and max. Test `test_efuse_ilim_is_the_datasheet_row` |
| FP-07 | calc: full scale low and high corner; error at 1 mA; current with the DAC floating; DAC load; setpoint PWM ripple; RS power. Test `test_led_current_rises_with_the_setpoint` |
| FP-08 | calc: UA output needed at full scale; base current vs TLV333 short-circuit current; headroom for a 9.5 V panel at VS min; Q1 IC; Q1 TJ at the cap and at the cap read 10 % low; Q1 TJ with a shorted panel for 10 ms; sink power with the cap for a 2.6 V and a 9.5 V panel; CF vs loop load |
| FP-09 | Withdrawn by ADR 0013 |
| FP-10 | calc: eFuse EN in reset and driven high; LED current in reset; FLT pull-up |
| FP-11 | calc: pin 3 readback error at 2 V; OVLO max on PA2 vs ADC full scale; CVS vs ADC sample capacitor; PA2 injected current and voltage with the TVS clamp on pin 3; RVS1 power |
| FP-12 | calc: RSC1 and DZ power with pin 2 on pin 4; MCU pin vs FT abs max; MCU drive into DZ; edge to the 50 % point; servo signal high vs STS3215 VIH min; zener clamp vs signal high max |
| FP-13 | calc: TVS clamp vs DOUT VRRM; eFuse limit max / DOUT IFSM |
| FP-14 | HR: firmware power cap, short cut within 10 ms, light off until commanded, watchdog while the sink is on, servo on the bus only |
| FP-15 | HR: eFuse against TPS25947 8.2.2, the sink topology, and the deviation table |
| FP-16 | parts: `partscheck.py` on the netlist in CI (job `schematic-generator`), `tests/test_parts.py` on parts.toml, `jlc_stock.py` weekly (workflow `parts-stock`); calc test `test_design_parts_are_approved` |
| FP-17 | calc: DSE and DSK standoff, breakdown and ESD rating; DSE clamp vs RSC rating; current into DZ at the DSE clamp; DSK clamp vs Q1 VCEO; PA2 current at the DSK clamp; CEO vs 8.3.1 minimum, strike step vs eFuse OUT abs max and VOUT,PLS, CEO rating; strike peak vs DOUT IFSM. FP-12 edge includes the DSE capacitance |
