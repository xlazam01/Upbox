# Traceability: REQ-ST Stepper Channels and motor supply

Maps each requirement of [REQ-ST](REQ-ST-stepper.md) to its check (SCH-CAL-05). **calc** is `hw/calc/stepper.py`, asserted by `hw/calc/tests` in CI (job `schematic-rules`); the check names below are the ones in its report. **parts** is `hw/tools/parts`. **HR** is human review at the design-note approval.

| Req | Check |
|---|---|
| ST-01 | calc: motor rail / TMC2226 VS max; TVS clamp vs TMC2226 VS abs max; lowest rail vs TMC2226 VS min; +3V3 min vs VCC_IO min; motor rail / eFuse VIN max; TVS clamp vs eFuse VIN abs max |
| ST-02 | calc: full-scale current, low corner / 1.5 A user maximum; 1.5 A setting at the high corner / IRMS guideline; peak coil current / IOx peak |
| ST-03 | calc: TMC2226 TJ at the 0.8 A default and holding. HR: firmware acts on the overtemperature prewarning |
| ST-04 | calc: RSENSE power at 1.5 A RMS run; RSENSE power at standstill (hold cap) |
| ST-05 | calc: VS bulk / 100 µF minimum; CVS1 working voltage and TVS clamp / rating; ceramic ratings |
| ST-06 | calc: MCU output high vs TMC2226 logic input max; MCU sink current on ENN |
| ST-07 | calc: home input open / VIH; closed / VIL; DH, RHS, RHPU power with the motor rail on the home pin; home input vs FT pin abs max |
| ST-08 | calc: per board eFuse minimum trip / worst draw, TJ, inrush current, inrush power, slowest rise; current-limit blanking min / max; CDVDT and CIN ratings |
| ST-09 | calc: EN with its driver in reset; EN driven high / UVLO rising max; EN / EN max; FLT pull-up current |
| ST-10 | HR: topology against TMC2226 Figure 3.1 / chapter 8 and TPS25947 8.2.2, and the deviation table |
| ST-11 | parts: `partscheck.py` on the netlist in CI (job `schematic-generator`), `tests/test_parts.py` on parts.toml, `jlc_stock.py` weekly (workflow `parts-stock`); calc test `test_design_parts_are_approved` |
