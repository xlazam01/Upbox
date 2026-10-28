# Traceability: REQ-PO Power Output channel

Maps each requirement of [REQ-PO](REQ-PO-power-output.md) to its check (SCH-CAL-05). **calc** is `hw/calc/power_output.py`, asserted by `hw/calc/tests` in CI (job `schematic-rules`); the check names below are the ones in its report. **parts** is `hw/tools/parts`. **HR** is human review at the design-note approval.

| Req | Check |
|---|---|
| PO-01 | calc: TA max within the IL(NOM) test condition; U1 load current / IL(NOM) |
| PO-02 | calc: TVS clamp vs VS abs max; U1 VS max / VS abs max |
| PO-03 | HR: part choice (ADR 0007, latch without retry) |
| PO-04 | calc: SENSE at 9 A and IS headroom for BTS7008 and BTS7004; load current per ADC count |
| PO-05 | calc: SENSE in fault minus SENSE at trip |
| PO-06 | calc: SENSE max (zener max) vs ADC pin abs max |
| PO-07 | calc: IN with IN_BIAS at +3V3 |
| PO-08 | HR: one RDEN per sheet |
| PO-09 | calc: BTS7004 load current, TJ and sense range; HR: footprint serves both parts |
| PO-10 | calc: TJ at 6 A DC; TJ at 3 A PWM 100 Hz |
| PO-11 | calc: every power / rating and rating / working voltage check |
| PO-12 | calc: (RADC + RIS_PROT) x CSENSE; HR: topology against Figure 37 and the deviation table |
| PO-13 | parts: `partscheck.py` on the netlist in CI (job `schematic-generator`), `tests/test_parts.py` on parts.toml, `jlc_stock.py` weekly (workflow `parts-stock`) |
| PO-14 | calc: COUT vs the Table 22 ESD capacitor; strike energy / output clamp EAS |
| PO-15 | HR: CONN-connector-list "Output port guidance" and open point 1 state the contract |
