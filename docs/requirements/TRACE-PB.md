# Traceability: REQ-PB v1 power budget

Maps each requirement of [REQ-PB](REQ-PB-power-budget.md) to its check (SCH-CAL-05). **calc** is `hw/calc/power_budget.py`, asserted by `hw/calc/tests` in CI (job `schematic-rules`); the check names below are the ones in its report. A check marked **open** is expected to fail (strict xfail) until its REQ-PB open point is decided. **HR** is human review at approval.

| Req | Check |
|---|---|
| PB-01 | HR: load table in the report (rating, worst sustained, typical) |
| PB-02 | calc: typical rig input current |
| PB-03 | calc: firmware latch below the LM5069 minimum trip |
| PB-04 | calc: shunt power / rating at 11.5 A; QRP / QOV VDS: input TVS (SMCJ20CA) clamp / rating, at the approved 0.85 (#123, #151) |
| PB-05 | calc: link current per 12 V contact / rating |
| PB-06 | calc: minimum trip / worst draw for the Base and Extension motor eFuses, the Light eFuse and the Fan eFuse |
| PB-07 | calc: 3.3 V worst load / buck capacity; USB-only VBUS current (worst 3.3 V load) |
| PB-08 | calc: inside air, typical rig; inside air, 11.5 A thermal design case; inside air, one motor moving 3 min at the 1.1 A cap, typical rig; inside air, 3 min moves, 1 s moves, one-step moves, moves of both motors in turn and random moves under the ST-14 rule, typical rig (#351); inside air, Extension heat case |
| PB-09 | calc: rail bulk capacitance needed during a hard short |
| PB-10 | calc: spine copper loss, thermal design case |
