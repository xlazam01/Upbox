# Traceability: REQ-IP Input protection and monitoring

Maps each requirement of [REQ-IP](REQ-IP-input-protection.md) to its check (SCH-CAL-05). **calc** is `hw/calc/input_protection.py`, asserted by `hw/calc/tests` in CI (job `schematic-rules`); the check names below are the ones in its report. **parts** is `hw/tools/parts`. **HR** is human review at the design-note approval.

| Req | Check |
|---|---|
| IP-01 | calc: reversed input / LM74700 ANODE min; reversed input / MX74700T ANODE min; QRP VDS reversed / rating |
| IP-02 | calc: reverse turn-off: detection + gate discharge |
| IP-03 | calc: UVLO turn-on, max; UVLO turn-off, min; UVLO hysteresis, min |
| IP-04 | calc: OVLO turn-off, min; OVLO turn-off, max; OVLO reconnect, min |
| IP-05 | calc: LM5069 current limit min / input rating; LM5069 current limit min / firmware latch; INA226 full scale / LM5069 current limit max |
| IP-06 | calc: power limit sense voltage at the highest VIN; fault time min / start time with the power-up load |
| IP-07 | calc: QHS current in power limit / SOA at the longest fault time; QHS TJ in endless retry into a short (MCU down) |
| IP-08 | calc: QLATCH gate drive minus VGS(th) max; QLATCH VDS / rating; RLATCH power / rating. HR: gate pull-down keeps the stage running with the MCU unpowered |
| IP-09 | calc: PGD sink current / 2 mA test point |
| IP-10 | calc: current error from 3 A to 15 A; current error below 3 A; bus voltage error at the 15.5 V cutoff. HR: VBUS on `+12V_TAP` |
| IP-11 | calc: TVS clamp vs the clamp REQ-PO derated against; TVS clamp / each rating behind it; cable energy at a circuit-breaker trip / TVS pulse energy |
| IP-12 | calc: input stage idle draw at 15.5 V |
| IP-13 | calc: QRP and QHS TJ at 15 A and TJ / TJ max; VGS drive / rating; RSHUNT power, full-power range and body temperature; capacitor and resistor ratings |
| IP-14 | calc (REQ-PB): `power_budget.input_path_loss` is `input_protection.input_path_loss`, used by PB-08 |
| IP-15 | HR: topology against SNOSD17G Figure 10-1 and SNVS452G Figure 27 / Option B, and the deviation table |
| IP-16 | parts: `partscheck.py` on the netlist in CI (job `schematic-generator`), `tests/test_parts.py` on parts.toml, `jlc_stock.py` weekly (workflow `parts-stock`); calc test `test_design_parts_are_approved` |
| IP-17 | calc: CVCAP (tolerance, DC bias) / 10 x Ciss; LM5069 insertion delay min / LM74700 VCAP charge max |
| IP-18 | calc: negative strike on VIN_RAW (into CIN) / LM74700 and MX74700T ANODE min; CIN rating / strike |
