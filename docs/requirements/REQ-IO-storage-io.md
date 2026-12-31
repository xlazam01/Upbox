# REQ-IO: Storage and I/O block contract

Status: **REVIEW** (schematic frozen at G2 #128, 2026-10-28) · Owner: MartinLaza · Created 2026-10-26 · Issue #39

The contract for three sheets (SCH-CAL-01), plus the internal I²C bus as a whole:

- `eeprom.kicad_sch` (Base Unit): the AT24C256C that holds the settings, the Box Name and all three Stepper Channel positions.
- `io_expander.kicad_sch` (Base Unit): the TCA6416A, its INT pull-up, and the three panel LEDs (power, status green, status red).
- `ext_io.kicad_sch` (Extension Module): the TLA2528 with its supply filter and decoupling, and the Extension status LED.

The line assignment of both expanders is `fw/pinmap/board_pins.toml` (ADR 0009). Every expander line's bias resistor sits on the sheet of the part it drives (REQ-MCU), so the eFuse, servo-select and Ambient Sensor biases are in REQ-ST, REQ-FP and REQ-SN. The I²C pull-ups are on the MCU sheet (MC-09). Terms follow [`GLOSSARY.md`](../../GLOSSARY.md). Checks are listed in [TRACE-IO](TRACE-IO.md); the numbers live in `hw/calc/storage_io.py`.

**SHALL** is mandatory. **Check**: **CALC** is an assertion in the calculations, **CI** a script or ERC, **HR** human review at the design-note approval.

## Decided inputs

- One **AT24C256C-SSHL-T** (32 KB, Preferred Extended, no fee) on the Base Unit only, at 0x50, with WP and A2–A0 tied to GND. The Extension Module stores nothing. Firmware writes a "moving" marker at move start and the position at move end (2 writes per move), in CRC'd, sequence-numbered records in a wear-levelled ring; settings and the Box Name keep two copies ([#39](https://github.com/xlazam01/Upbox/issues/39)). Flash emulation was rejected (#39).
- Base Unit expander **TCA6416ARTWR** at 0x20, RESET tied to NRST, INT to an MCU pin (`EXP_INT`, PD8). 12 of 16 lines used. PCAL6416AHF is the second source (#39).
- Extension Module I/O is one **TLA2528IRTER** at 0x10: three Power Output IS inputs, two Dew Probe inputs, the stepper eFuse FLT polled as a digital input, the status LED as a digital output, one spare. ADS7138 is the second source. The Extension stepper eFuse EN comes from an MCU pin over the link, pulled down on the Extension Module (#39, REQ-ST ST-09).
- LEDs: on the Base Unit a hard-wired power LED and a red/green status indication on the expander; on the Extension Module one status LED. No per-output LEDs. They sit behind the back panel's light pipes ([#41](https://github.com/xlazam01/Upbox/issues/41)). No presence-sense lines (#39).
- Internal I²C at 400 kHz with 2.2 kΩ pull-ups on the MCU sheet. Addresses: TLA2528 0x10, TCA6416A 0x20, INA226 0x40 (0x41 free since #126), SHT40 inside-air sensor 0x44 (#188), AT24C256C 0x50; the ROM bootloader's 0x5D stays free. The TLA2528 reads the three Extension IS channels in auto-sequence at 1 kHz (#39).
- `+3V3` is 3.22–3.42 V ([REQ-LP](REQ-LP-logic-power.md)), and it reaches the Extension Module over the link. Maximum ambient inside the box is 50 °C, as in REQ-PO.

## Interface

`eeprom`:

| Label | Direction | Meaning |
|---|---|---|
| `I2C_INT_SCL`, `I2C_INT_SDA` | bidirectional | Internal I²C (pull-ups on the MCU sheet) |
| `+3V3`, `GND` | system rails | |

`io_expander`:

| Label | Direction | Meaning |
|---|---|---|
| `I2C_INT_SCL`, `I2C_INT_SDA` | bidirectional | Internal I²C |
| `NRST` | input | MCU reset to the TCA6416A RESET |
| `EXP_INT` | output | Open-drain interrupt to PD8, 10 kΩ pull-up on this sheet |
| P00–P17 nets | output / input | As `board_pins.toml` `[expander.base]`: eFuse EN/FLT for the stepper, Flat Panel and fan supplies, `LIGHT_EN` (the LED sink amplifier supply, ADR 0013), `AMB_PWR_EN_N`, six spares (P04–P07 freed by ADR 0013, P16, P17) pulled down by 100 kΩ so they do not float while NRST holds the reset (SCPS194F Figure 9-1 note E; review STRICT-08). The two LED lines stay on this sheet |
| `+3V3`, `GND` | system rails | |

`ext_io`:

| Label | Direction | Meaning |
|---|---|---|
| `I2C_INT_SCL`, `I2C_INT_SDA` | bidirectional | Internal I²C over the link |
| `IS_PO6_EXT`, `IS_DEW3`, `IS_DEW4` | input | SENSE nodes of the Extension Power Output sheets |
| `DEW_PROBE3`, `DEW_PROBE4` | input | `ADC` outputs of the Extension `dew_probe` sheets |
| `VREF_PROBE` | output | The filtered AVDD node, pull-up reference for the Extension Dew Probes (REQ-SN) |
| `STEP_EFUSE_FLT_EXT` | input | Extension stepper eFuse FLT (open drain, pull-up on `stepper_supply`) |
| `+3V3`, `GND` | system rails | |

## Requirements

| ID | Summary | Requirement | Check |
|---|---|---|---|
| IO-01 | EEPROM ring lasts at least 1 million moves and outlasts the product life; retention beyond it. | The EEPROM ring SHALL reach at least 1 million moves at 2 writes per move, counting every record write as a full page cycle, and SHALL outlast the product life at heavy use; data retention SHALL exceed the product life. | CALC |
| IO-02 | A move cut by power loss is detectable; a torn record falls back to the previous one (CRC, sequence). | A move interrupted by power loss SHALL be detectable: firmware commits the "moving" marker and reads it back before the first step, within the move-start budget. A torn record SHALL fall back to the previous one (CRC and sequence number). What a restart finds after a record that could not be stored: the rule under "Stored positions" in [PROTOCOL](../PROTOCOL.md) (FW-54). | CALC + HR |
| IO-03 | EEPROM runs within its supply range on +3V3. | The EEPROM SHALL run within its supply range on `+3V3`. | CALC |
| IO-04 | Every MCU reset also resets the TCA6416A, so all its lines return to high-Z inputs. | Every MCU reset SHALL reset the TCA6416A (all lines high-Z inputs): the shortest reset the MCU acts on SHALL exceed the expander's reset pulse width, and the expander's RESET leakage SHALL stay within the MC-05 allowance. | CALC |
| IO-05 | In expander reset every power-switching line is held off by its bias resistor. | While the expander is in reset, every power-switching line SHALL be held off by its bias resistor against the expander's leakage, and every expander output except the LEDs SHALL have a bias. Before jumping to the ROM bootloader without a reset, firmware SHALL return the expander lines to inputs. | CALC + HR |
| IO-06 | Fault inputs read with margin at the expander; the INT pull-up rises well inside 10 µs. | Fault inputs SHALL read high and low with margin at the expander, and the INT pull-up SHALL stay within the INT sink and rise well inside 10 µs. | CALC |
| IO-07 | Panel LEDs visible at the low corner and dim enough for night use at the high corner. | Every panel LED SHALL be visible at the low corner and dim enough for night use at the high corner, within the LED's and its driver's ratings. | CALC |
| IO-08 | The TCA6416A keeps at least 2 spare lines. | The TCA6416A SHALL keep at least 2 spare lines (`board_pins.toml`). | CALC |
| IO-09 | TLA2528 reference in range and decoupled; its error counted no better than the MCU ADC's. | The TLA2528 AVDD (its reference) SHALL stay in range behind its filter, be decoupled as Figure 51 shows, and the TLA2528's total error SHALL be taken no better than the MCU ADC's, so SN-08 and SN-09 hold for the Extension Dew Probes. | CALC |
| IO-10 | TLA2528 inputs settle within the acquisition window; the IS fault clamp keeps the pins in their limits. | Each TLA2528 IS input SHALL settle to ½ LSB within the auto-sequence acquisition window; each Dew Probe input SHALL lose less than 1 LSB to charge sharing; the IS fault clamp SHALL keep the pin within its voltage and current limits. | CALC |
| IO-11 | Extension stepper eFuse FLT reads with margin at the TLA2528; firmware resets the TLA2528 at start. | The Extension stepper eFuse FLT SHALL read high and low with margin at the TLA2528 GPIO and stay within AVDD + 0.3 V. The TLA2528 has no reset pin: firmware SHALL reset it (RST bit) when it starts. | CALC + HR |
| IO-12 | Internal I²C: unique addresses, speed, capacitance, rise time and sink current within every device's limits. | The internal I²C SHALL have unique addresses, none at 0x5D; run no faster than its slowest device; stay within MC-09's bus capacitance; meet the strictest device's rise time; keep the pull-up current within the weakest sink; and stay below 50 % bus load. | CALC |
| IO-13 | Every part meets the SCH-ELE-01 derating at 50 °C ambient. | Every part SHALL meet the SCH-ELE-01 derating at the maximum ambient. | CALC |
| IO-14 | External parts follow the TCA6416A, TLA2528 and AT24C256C application circuits; deviations listed. | The external components SHALL follow TCA6416A Figure 9-1, TLA2528 Figure 51 and AT24C256C section 4; every deviation SHALL be listed with its reason in the design note. | HR (SCH-CAL-04) |
| IO-15 | Every part in hw/parts.toml with a stocked LCSC number; each Extended part names a stocked alternative. | Every part SHALL be in `hw/parts.toml` with an LCSC number in stock; Basic parts are preferred, and every Extended part SHALL name a stocked alternative (ADR 0005). | CI |

## Application circuit and deviations

`eeprom`: AT24C256C with C1 100 nF across VCC/GND; A0, A1, A2 and WP to GND (address 0x50, writes always enabled).

`io_expander`: TCA6416A with VCCI and VCCP both on `+3V3` (CVCCI, CVCCP 100 nF), ADDR to GND (0x20), RESET to `NRST`, INT to `EXP_INT` with RINT 10 kΩ to `+3V3`. LEDs sink into the expander, anode at `+3V3`: `+3V3 → DSTG (KT-0805G) → RSTG 470 Ω → P12` and `+3V3 → DSTR (KT-0603R) → RSTR 1.5 kΩ → P13`. The power LED is `+3V3 → DPWR (KT-0805G) → RPWR 470 Ω → GND`.

`ext_io`: `+3V3 → FBA (GZ1608D601TF) → AVDD` with CAVDD 1 µF; DVDD on `+3V3` with CDVDD 1 µF; CDECAP 1 µF on DECAP. ADDR has no resistors (0x10). The AVDD node is exported as `VREF_PROBE`. The status LED sinks into AIN6 set as an open-drain output: `+3V3 → DEXT (KT-0603R) → REXT 1.5 kΩ → AIN6`.

The deviations below were approved by MartinLaza on 2026-10-26 (PR #64).

| Item | Datasheet / ticket | This design | Reason |
|---|---|---|---|
| Status LED | #39: one bicolour LED (green running / red fault) | **Two Basic LEDs under one light pipe**: KT-0805G green and KT-0603R red | Every stocked bicolour LED is Extended (LTST-C195KGJRKT C125104, 19-22SURSYGC), a $0.60/box fee. The issue's cost already assumed Basic LED parts |
| LED drive | not decided | Sink into the driver, anode at `+3V3`; 0.2–2.4 mA | High-Z at reset means off, with no extra part. About 1 mA keeps the LEDs dim at night; the green LED's 3.1 V maximum forward voltage still leaves 0.24 mA at the low corner |
| Extension status LED colour | not decided | Red (KT-0603R) | Through the TLA2528's open-drain sink (0.2 × AVDD at 2 mA), a green LED could drop to 0.15 mA at the low corner. Red is also the night-friendly colour |
| Power LED colour | not decided | Green (KT-0805G) | Tells power apart from the red fault indication |
| TLA2528 AVDD | Figure 51: AVDD and DVDD each decoupled, may share a source | **Ferrite FBA** from `+3V3` to AVDD | AVDD is the ADC reference and the Dew Probe pull-up reference (ratiometric). The ferrite keeps link-borne digital noise off it, as on the MCU's VREF+ (#37). It drops under 1 mV |
| TLA2528 total error | SBAS961A gives typical figures only | Taken as 6.5 LSB, the STM32's ET maximum | Typical offset + INL + gain is 2.8 LSB. With the same bound, SN-08 and SN-09 carry over to Dew Probes 3–4 unchanged (REQ-SN open point 4) |

## Open points

1. **Internal I²C rise time:** the TLA2528 lists one timing column for Standard, Fast and Fast-plus modes, with SCL rise time ≤ 120 ns (SBAS961A 6.6), which is the Fast-plus figure. At the estimated 56 pF, the MCU sheet's 2.2 kΩ gives 105 ns (88 % of it; 62 pF and 117 ns before #126 removed two INA226s, refreshed on #151). If bring-up measures more than about 60 pF, or the rise time exceeds 120 ns, drop RSCL/RSDA to 1.5 kΩ: that still meets the 3 mA sink of the TCA6416A and TLA2528, but the AT24C256C specifies VOL only at 2.1 mA (2.3 mA with 1.5 kΩ). The estimate also confirms MC-09's 150 pF assumption with margin.
2. **EEPROM endurance temperature:** the 1 million cycles are specified at 25 °C. The ring has 256 pages (REQ-FW, EEPROM), and its margin (128× the requirement) covers any reasonable derating at 50 °C.
3. **Status LED light pipe:** two LEDs (0805 + 0603) under one pipe need the pipe's entry over both. Confirm on the enclosure drawing (#41); if they do not fit, the bicolour LTST-C195KGJRKT costs one Extended fee.
4. **Firmware duties** (IO-02, IO-05, IO-11): marker before the first step, expander lines to inputs before a bootloader jump, TLA2528 RST at start. They go into the firmware spec.
5. **Assumptions** listed in the report: product life, usage, bus wiring capacitance, the TLA2528 pin capacitance, polling rates, LED visibility limits.
6. Passive ratings come from the JLCPCB/LCSC listings, not manufacturer datasheets.
7. **LED cathode pins in reset (accepted on #151, review STRICT-08 / STRICT2-16):** during reset the TCA6416A pins are inputs, and P12/P13 sit at about 3.3 V − Vf of the status LEDs, a mid-level input that raises the expander's ΔICC. It lasts only until firmware configures the expander after reset, so it is accepted. LED forward voltages at about 1 mA are read from the typical curves.
