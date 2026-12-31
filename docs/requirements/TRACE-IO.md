# Traceability: REQ-IO Storage and I/O

Maps each requirement of [REQ-IO](REQ-IO-storage-io.md) to its check (SCH-CAL-05). **calc** is `hw/calc/storage_io.py`, asserted by `hw/calc/tests` in CI (job `schematic-rules`); the check names below are the ones in its report. **parts** is `hw/tools/parts`. **HR** is human review at the design-note approval.

| Req | Check |
|---|---|
| IO-01 | calc: lifetime moves / required moves; years at heavy use / product life; data retention / product life |
| IO-02 | calc: wait for the write cycle / tWR max; marker commit time / move-start budget. UNIT: `fw/test/test_positions`. HR: record format (CRC, sequence number, marker) in the firmware spec |
| IO-03 | calc: +3V3 min / AT24C256C VCC min; +3V3 max / AT24C256C VCC max |
| IO-04 | calc: shortest external reset the MCU acts on / TCA6416A tW; TCA6416A RESET leakage / MC-05 allowance; +3V3 / TCA6416A VCC min and max |
| IO-05 | calc: eFuse EN in expander reset / shutdown threshold; Ambient Sensor switch VGS in expander reset; expander outputs without a reset bias. HR: bootloader jump in the firmware spec |
| IO-06 | calc: FLT high / VIH and FLT low / VIL at the expander; INT pull-up current; INT rise time |
| IO-07 | calc: per LED, current at the low and high corner and against the LED rating; LED sink per expander pin, at the TLA2528 pin, expander GND current |
| IO-08 | calc: TCA6416A lines used; TCA6416A spare lines (read from `fw/pinmap/board_pins.toml`); test `test_design_parts_match_the_pin_map` |
| IO-09 | calc: AVDD min and max; FBA current; CAVDD, CDVDD, CDECAP / Figure 51; TLA2528 total error / MCU ADC ET max |
| IO-10 | calc: IS settling / acquisition window; Dew Probe charge-sharing step; Dew Probe droop at the IS rate; IS clamp vs AINx max; IS fault current / pin limit |
| IO-11 | calc: FLT high and low at the TLA2528; FLT high above AVDD. HR: TLA2528 reset at start in the firmware spec |
| IO-12 | calc: duplicate addresses; bootloader address; address range; bus clock / slowest device; bus capacitance / MC-09 assumption; rise time / TLA2528 tR; pull-up current / weakest sink; bus load |
| IO-13 | calc: resistor power and capacitor ratings |
| IO-14 | HR: topology against TCA6416A Figure 9-1, TLA2528 Figure 51, AT24C256C section 4, and the deviation table |
| IO-15 | parts: `partscheck.py` on the netlist in CI (job `schematic-generator`), `tests/test_parts.py` on parts.toml, `jlc_stock.py` weekly (workflow `parts-stock`); calc test `test_design_parts_are_approved` |
