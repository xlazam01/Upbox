# Traceability: REQ-LP Logic power and USB interface protection

Maps each requirement of [REQ-LP](REQ-LP-logic-power.md) to its check (SCH-CAL-05). **calc** is `hw/calc/logic_power.py`, asserted by `hw/calc/tests` in CI (job `schematic-rules`); the check names below are the ones in its report. **parts** is `hw/tools/parts`. **HR** is human review at the design-note approval.

| Req | Check |
|---|---|
| LP-01 | calc: +3V3 max / MCU VDD max; +3V3 min and max vs the values REQ-PO derated against |
| LP-02 | calc: tap voltage (OVLO backstop max) / buck VIN max; TVS clamp vs buck VIN abs max; +3V3 max / (VS min - DTAP - RTAP drop) duty |
| LP-03 | calc: buck input from VBUS min / UVLO rising max; buck input from VBUS min / dropout limit |
| LP-04 | calc (REQ-PB): PB-07 uses `logic_power.vbus_current` |
| LP-05 | calc: QUSB turn-on margin with 12 V present; Host current with 12 V present; QUSB VDS, VGS and turn-on checks, including the gate lifted by DTAP and DQG leakage on USB alone; QUSB VGS on USB vs DQG leakage test point; QUSB \|VGS\| on a 12 V hot-plug / DQG VZ min; QUSB VGS clamped by DQG (VZ max at TA max, and forward) / rating; DQG current at the TVS clamp through RQG / VF test current |
| LP-06 | calc: VBUS with no Host (P-FET leakage into the sense divider) |
| LP-07 | calc: VBUS sense high at VBUS min / VIH; VBUS sense at VBUS max / +3V3 min; VBUS sense with no Host / VIL |
| LP-08 | calc: tap current / fuse continuous rating at 50 °C; plug-in charge of CIN / fuse melting I²t; tap short current / fuse interrupting rating; RTAP energy and power; TVS clamp / fuse voltage rating |
| LP-09 | calc: VBUS max vs USBLC6 VRM; CC pull-down tolerance vs Rd ±20 % |
| LP-10 | calc: worst USB-only current / PTC hold at 50 °C; VBUS max / PTC voltage rating |
| LP-11 | calc: ripple ratio at the highest tap voltage, min and max; LBUCK saturation / buck peak current limit max; LBUCK RMS rating / full load |
| LP-12 | calc: +3V3 ripple / rail; COUT rating / working voltage |
| LP-13 | calc: CIN1 nominal / datasheet minimum; CIN1, CIN2, CBOOT and CSH ratings |
| LP-14 | calc: buck TJ; DTAP current and reverse voltage; VBUS divider resistor power |
| LP-15 | HR: topology against SLVSE22B Figure 18 / Table 1 and the deviation table |
| LP-16 | parts: `partscheck.py` on the netlist in CI (job `schematic-generator`), `tests/test_parts.py` on parts.toml, `jlc_stock.py` weekly (workflow `parts-stock`); calc test `test_design_parts_are_approved` |
