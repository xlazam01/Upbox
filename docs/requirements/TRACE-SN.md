# Traceability: REQ-SN Ambient Sensor and Dew Probes

Maps each requirement of [REQ-SN](REQ-SN-sensors.md) to its check (SCH-CAL-05). **calc** is `hw/calc/sensors.py`, asserted by `hw/calc/tests` in CI (job `schematic-rules`); the check names below are the ones in its report. **parts** is `hw/tools/parts`. **HR** is human review at the design-note approval.

| Req | Check |
|---|---|
| SN-01 | calc: SHT40 VDD while measuring / VDD min; SHT40 VDD with the low heater on / VDD min; SHT40 VDD max |
| SN-02 | calc: bus high minus SHT40 VDD, low heater on; bus high at the MCU, low heater on / MCU VIH |
| SN-03 | calc: RLIM power with the jack shorted / rating; short current / USB-only headroom |
| SN-04 | calc: bus capacitance / 400 pF; rise time / Standard-mode limit; pull-up / SHT40 minimum; pull-up / 3 mA sink limit |
| SN-05 | calc: QAMB VGS on minus VGS(th) max; QAMB VGS in reset; RGATE power |
| SN-06 | calc: probe supply max vs USBLC6 VRM |
| SN-07 | calc: dew point error, SHT40 typical (maximum-figure result in the note) |
| SN-08 | calc: optic temperature error (root-sum-square), -20..30 °C; worst case in the note |
| SN-09 | calc: open margin; short margin |
| SN-10 | calc: Dew Probe source impedance / RAIN max; CF / ADC sample capacitor; VREF+ with the Dew Probes on it; off-board current per Dew Probe jack |
| SN-11 | calc: resistor power and capacitor ratings |
| SN-12 | HR: topology against SHT4x Figure 1 and SCH-ELE-05/06, and the deviation table |
| SN-13 | parts: `partscheck.py` on the netlist in CI (job `schematic-generator`), `tests/test_parts.py` on parts.toml, `jlc_stock.py` weekly (workflow `parts-stock`); calc test `test_design_parts_are_approved` |
| SN-14 | calc: UESD VBUS vs USBLC6 VRM; optic error from the UESD leakage alone; strike step on CF behind RS at the USBLC6 clamp |
| SN-15 | HR: placement away from the hot groups (pcb-layout thermal-path rule 12) in the layout review; address 0x44 unique in `hw/calc/storage_io.py` (IO-12); firmware reporting and the thermal-budget use in the firmware review; reading vs PB-08 at bring-up |
