# Traceability: REQ-PB v1 power budget

Maps each requirement of [REQ-PB](REQ-PB-power-budget.md) to its check (SCH-CAL-05). **calc** is `hw/calc/power_budget.py`, asserted by `hw/calc/tests` in CI (job `schematic-rules`); the check names below are the ones in its report. A check marked **open** is expected to fail (strict xfail) until its REQ-PB open point is decided. **HR** is human review at approval.

| Req | Check |
|---|---|
| PB-01 | HR: load table in the report (rating, worst sustained, typical) |
| PB-02 | calc: typical rig input current |
| PB-03 | calc: firmware latch below the LM5069 minimum trip; firmware latch within the backstop fuse's continuous rating (**open**, open point 1) |
| PB-04 | calc: shunt power / rating at 16 A; FET VDS: TVS clamp / rating |
| PB-05 | calc: link current per 12 V contact / rating |
| PB-06 | calc: minimum trip / worst draw for the Base and Extension motor eFuses and the Light eFuse |
| PB-07 | calc: 3.3 V worst load / buck capacity; USB-only VBUS current |
| PB-08 | calc: inside air, typical rig; inside air, 16 A thermal design case (**open**, open point 2) |
| PB-09 | calc: rail bulk capacitance needed during a hard short |
