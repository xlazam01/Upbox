# Traceability: REQ-MCU Controller MCU

Maps each requirement of [REQ-MCU](REQ-MCU-controller.md) to its check (SCH-CAL-05). **calc** is `hw/calc/mcu.py`, asserted by `hw/calc/tests` in CI (job `schematic-rules`); the check names below are the ones in its report. **pin map** is `fw/pinmap/pinmap.py --check` (job `pin-map`). **parts** is `hw/tools/parts`. **HR** is human review at the design-note approval.

| Req | Check |
|---|---|
| MC-01 | calc: VDD min (behind the ferrite) / VDD min; +3V3 max / VDD max; VDD ferrite current / rating |
| MC-02 | calc: CVDD1, CVDD2, CREF1, CREF2 / Figure 15 value; capacitor ratings / +3V3 max |
| MC-03 | calc: VREF+ min; VREF+ minus VDDA (chained ferrites) |
| MC-04 | calc: crystal gm_crit / Gm critical max; HSE frequency error at both ends of the stray range; crystal drive bound / WeAct reference; crystal minimum temperature vs coldest use; CX1 rating. TEST: HSE starts at power-up and after −20 °C (CSS enabled in firmware), USB enumerates |
| MC-05 | calc: CNRST / Figure 27 value; NRST high with the expander on it / VIH |
| MC-06 | calc: BOOT0 without a probe / VIL. HR: option bytes nBOOT_SEL = 0, nBOOT1 = 1 in the firmware's option-byte image; the firmware's update command jumps to the ROM bootloader and never remaps PA13/PA14 |
| MC-07 | calc: source impedance / RAIN max for the Power Output SENSE and the Dew Probe |
| MC-08 | calc: injected current per FT_ea pin / max; injected current, 5 IS pins in fault / total (the pin voltage itself: REQ-PO PO-06) |
| MC-09 | calc: pull-up max / rise-time limit; pull-up min / 3 mA sink limit; pull-up power |
| MC-10 | calc: GPIO sourced current / total. pin map: PC13–PC15 slow inputs only |
| MC-11 | calc: DEN_BASE in reset / BTS7008 VDI(TH) min; DEN driven high through the pull-down / VDI(TH) max |
| MC-15 | calc: UART rise time / 10 % of a bit; MCU pin current with a TMC2209 driving against it |
| MC-12 | pin map: every signal exists on the G0B0, pin 12 never PF2, no PA9/PA10 remap. HR: Y1 fitted on every build |
| MC-13 | HR: topology against DS13560 Figures 15, 20 and 27 and the deviation table |
| MC-14 | parts: `partscheck.py` on the netlist in CI (job `schematic-generator`), `tests/test_parts.py` on parts.toml, `jlc_stock.py` weekly (workflow `parts-stock`); calc test `test_design_parts_are_approved` |
| MC-16 | HR: the firmware start-up code sets UCPD1_STROBE and UCPD2_STROBE before anything else; pin map review of PB15, PA8, PD0 and PD2 for a safe pull-down |
