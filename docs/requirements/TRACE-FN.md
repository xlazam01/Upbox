# Traceability: REQ-FN Fan Output

Maps each requirement of [REQ-FN](REQ-FN-fan-output.md) to its check (SCH-CAL-05). **calc** is `hw/calc/fan_output.py`, asserted by `hw/calc/tests` in CI (job `schematic-rules`); the check names below are the ones in its report. **parts** is `hw/tools/parts`. **HR** is human review at the design-note approval.

| Req | Check |
|---|---|
| FN-01 | calc: rail max / eFuse VIN operating max; TVS clamp vs eFuse VIN abs max |
| FN-02 | calc: RILM max vs the datasheet range; eFuse minimum trip / fan rating; fan start current / eFuse minimum trip; eFuse TJ at the trip maximum; start power during the ramp; slowest rise time; COUT charging current at the fastest slew / minimum trip; COUT after tolerance and bias / SLVSFC9C 8.3.1 minimum; current-limit blanking, max. Test `test_rilm_is_two_parts_already_on_the_base_unit` |
| FN-03 | calc: EN with the expander in reset; EN driven high / UVLO rising max and / EN max; FLT pull-up current |
| FN-04 | calc: PWM frequency vs fan spec min and max; fan PWM low level at the strongest supported pull-up; gate overdrive; MCU sink into the gate pull-up |
| FN-05 | calc: Q1 TJ and RS power with the rail on the PWM pin; TVS clamp / Q1 VDS; DT, RTS and RTPU power with the rail on the tach pin; tach input vs the FT pin abs max; DOUT VRRM and IF |
| FN-06 | calc: tach open / MCU VIH; tach low / MCU VIL; tach rise time constant / half tach period |
| FN-07 | calc: CIN, COUT, CDVDT, CT rating / working voltage; contact current at the eFuse maximum / PH rating. `hw/connectors` test on the FAN entry |
| FN-08 | HR: firmware "fan fitted" setting, fan curve, stall alarm, restart limit, inverted duty |
| FN-09 | HR: topology against TPS25947 8.2.2 and the deviation table |
| FN-10 | parts: `partscheck.py` on the netlist in CI (job `schematic-generator`), `tests/test_parts.py` on parts.toml, `jlc_stock.py` weekly (workflow `parts-stock`); calc test `test_design_parts_are_approved` |
