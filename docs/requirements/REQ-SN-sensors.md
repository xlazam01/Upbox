# REQ-SN: Ambient Sensor and Dew Probes block contract

Status: **REVIEW** (schematic frozen at G2 #128, 2026-10-28) · Owner: MartinLaza · Created 2026-10-26 · Issue #38

The contract for three sheets (SCH-CAL-01):

- `ambient_sensor.kicad_sch` (Base Unit): the switched and current-limited 3.3 V feed, the I²C pull-ups and the ESD array for the cabled Ambient Sensor.
- `probe_head.kicad_sch`: the SHT40 on the break-off tab at the far end of the cable.
- `dew_probe.kicad_sch`: one NTC input, instantiated per Dew Probe. There are two on the Base Unit into MCU ADC pins, and two on the Extension Module into the TLA2528.

The jacks (SJ1-42534-SMT-TR; MJ1-3510-SMT-TR, #194) are chosen at the root ([connector list](CONN-connector-list.md)). Terms follow [`GLOSSARY.md`](../../GLOSSARY.md). Checks are listed in [TRACE-SN](TRACE-SN.md); the numbers live in `hw/calc/sensors.py`.

**SHALL** is mandatory. **Check**: **CALC** is an assertion in the calculations, **CI** a script or ERC, **HR** human review at the design-note approval.

## Decided inputs

- The Ambient Sensor is an SHT40-AD1F on a break-off probe PCB, with the SHT40-AD1B as second source. It connects over a 2.5 mm TRRS jack: Tip 3.3 V, R1 SDA, R2 SCL, Sleeve GND. Cable up to 3 m, on its own I²C bus at 100 kHz ([#38](https://github.com/xlazam01/Upbox/issues/38)).
- An AO3401A switches the probe supply, driven by the expander line `AMB_PWR_EN_N` (off at reset), followed by a 100 Ω 1206 current limit. The pull-ups are 2.2 kΩ on the switched supply, and a USBLC6-2SC6 protects the lines. Only the low heater setting is used (#38).
- Each Dew Probe is a builder-supplied 2-wire 10 kΩ B3950 NTC on a 3.5 mm jack with every contact but the tip grounded. A 10 kΩ 1 % pull-up goes to the filtered reference, ratiometric with the ADC. A reading colder than −40 °C means unplugged, hotter than +125 °C means shorted (#38).
- Accuracy targets: dew point ±1 °C at 50–95 %RH and −20 to +30 °C air; optic temperature ±1 °C over the same range (#38).
- ESD: a low-capacitance array on the cabled I²C (SCH-ELE-05). NTC inputs get a series resistor and a capacitor at the MCU side (SCH-ELE-06).
- `+3V3` is 3.22–3.42 V ([REQ-LP](REQ-LP-logic-power.md)). VREF+ comes from the MCU sheet ([REQ-MCU](REQ-MCU-controller.md)), and the USB-only budget is 200 mA.

## Interface

`ambient_sensor`:

| Label | Direction | Meaning |
|---|---|---|
| `AMB_PWR_EN_N` | input | Expander output, low turns the probe supply on (100 kΩ gate pull-up keeps it off in reset) |
| `I2C_AMB_SDA`, `I2C_AMB_SCL` | bidirectional | To MCU I2C3 (PB4, PB3), through RSSDA/RSSCL 100 Ω |
| `AMB_VDD`, `AMB_SDA`, `AMB_SCL` | output / bidirectional | To the SJ1-42534 jack: Tip, R1, R2 (Sleeve = GND) |
| `+3V3`, `GND` | system rails | |

`dew_probe` (per probe):

| Label | Direction | Meaning |
|---|---|---|
| `VREF_PROBE` | input | Pull-up reference: VREF+ from the MCU sheet on the Base Unit, the TLA2528 reference on the Extension Module |
| `PROBE` | bidirectional | To the 3.5 mm jack's tip (sleeve, and a stereo jack's ring, at the root to GND) |
| `ADC` | output | Filtered probe voltage to the ADC input |
| `GND` | system rail | |

`probe_head`: `VDD`, `SDA`, `SCL`, `GND` to the cable.

`internal_sensor` (#188): `I2C_INT_SDA`, `I2C_INT_SCL` on the internal bus; `+3V3`, `GND`.

## Requirements

| ID | Summary | Requirement | Check |
|---|---|---|---|
| SN-01 | SHT40 gets at least 1.5 × its minimum supply over 3 m of cable, and never more than its maximum. | The SHT40 SHALL get at least 1.5× its minimum supply while measuring and with the low heater on, through the switch, the current limit and 3 m of cable, and never more than its maximum. | CALC |
| SN-02 | No SHT40 pin rises more than 0.3 V above its VDD; the bus high level still reads high at the MCU. | No SHT40 pin SHALL rise more than 0.3 V above its own VDD in any state, and the bus high level SHALL still read as high at the MCU. | CALC |
| SN-03 | A short at the jack keeps the current-limit resistor within 50 % of rating and fits the USB budget. | A short at the jack SHALL keep the current-limit resistor within 50 % of its rating and SHALL fit the USB-only budget. | CALC |
| SN-04 | Ambient Sensor bus under 400 pF over 3 m; Standard-mode rise time and sink limits met. | The Ambient Sensor bus SHALL stay under 400 pF over 3 m including the ESD array, and meet the Standard-mode rise time and the sink limits of the MCU and the SHT40. | CALC |
| SN-05 | Probe supply off while the expander is in reset, fully on when enabled. | The probe supply SHALL be off while the expander is in reset and fully on when enabled. | CALC |
| SN-06 | The ESD array does not conduct at the probe supply voltage. | The ESD array SHALL not conduct at the probe supply voltage. | CALC |
| SN-07 | Dew point within ±1 °C at 50–95 %RH and −20 to +30 °C. | The dew point SHALL be within ±1 °C at 50–95 %RH and −20 to +30 °C with the SHT40's typical accuracy. The figure from the datasheet maxima SHALL be reported. | CALC |
| SN-08 | Dew Probe temperature within ±1 °C from −20 to +30 °C (root-sum-square of the tolerances). | The Dew Probe temperature SHALL be within ±1 °C from −20 to +30 °C, taking the root-sum-square of the NTC, pull-up and ADC tolerances plus self-heating; the worst case with all tolerances stacked SHALL be reported. | CALC |
| SN-09 | Unplugged and shorted Dew Probes read at least 4 × the ADC error away from any real reading. | An unplugged and a shorted Dew Probe SHALL each be at least 4× the ADC's total error away from any real reading. | CALC |
| SN-10 | Dew Probe input within the ADC source-impedance limit; VREF+ stays valid; jack current limited. | Each Dew Probe input SHALL be within the ADC's source-impedance limit, its filter capacitor SHALL swamp the sample capacitor, VREF+ SHALL stay valid with the probes on it, and each jack SHALL limit the 3.3 V leaving the box. | CALC |
| SN-11 | Every part meets the SCH-ELE-01 derating at 50 °C ambient. | Every part SHALL meet the SCH-ELE-01 derating at the maximum ambient. | CALC |
| SN-12 | External parts follow SHT4x Figure 1 and SCH-ELE-05/06; deviations listed with reasons. | The external components SHALL follow SHT4x Figure 1 and SCH-ELE-05/06; every deviation SHALL be listed with its reason in the design note. | HR (SCH-CAL-04) |
| SN-13 | Every part in hw/parts.toml with a stocked LCSC number; each Extended part names a stocked alternative. | Every part SHALL be in `hw/parts.toml` with an LCSC number in stock; Basic parts are preferred, and every Extended part SHALL name a stocked alternative (ADR 0005). | CI |
| SN-14 | Dew Probe tip ESD clamp for IEC 61000-4-2 level 4, off up to +3V3, leakage counted in SN-08. | Each Dew Probe tip SHALL have an ESD clamp at the jack for IEC 61000-4-2 level 4 (#81) that stays off up to `+3V3`; its leakage SHALL be counted in SN-08, and a strike SHALL not move the ADC pin out of its rails. | CALC |
| SN-15 | An SHT40 reads the Base Unit's inside air on the internal I²C, placed away from the hot groups; firmware reports it, warns and feeds the motor thermal-budget model. | The Base Unit SHALL measure its inside air with an SHT40 at 0x44 on the internal I²C (#188), placed away from the hot groups (thermal-path rule 12). Firmware SHALL report the reading, warn above a configurable limit, and use it in the motor thermal-budget model (REQ-ST open point 8). Bring-up SHALL compare it with the PB-08 model. | HR |

## Application circuit and deviations

`ambient_sensor`: `+3V3 → QAMB (AO3401A, gate on AMB_PWR_EN_N with RGATE to +3V3) → RLIM 100 Ω → AMB_VDD` with CAMB 1 µF. RPSDA/RPSCL (2.2 kΩ) pull AMB_SDA/AMB_SCL up to AMB_VDD. UESD (USBLC6-2SC6) sits on AMB_SDA/AMB_SCL with its VBUS pin on AMB_VDD. The MCU's I2C3 pins reach AMB_SDA/AMB_SCL through RSSDA/RSSCL (100 Ω, between UESD and the MCU; review 2026-11-29, 1.4).

`probe_head`: SHT40 with C1 100 nF across VDD/GND at the chip (SHT4x Figure 1). There are no pull-ups on the head; the box provides them.

`dew_probe`: `VREF_PROBE → RPU 10 kΩ → PROBE (jack tip) → RS 1 kΩ → ADC` with CF 100 nF to GND at the ADC end. UESD (USBLC6-2SC6) sits on PROBE with I/O1 (pins 1 and 6), its VBUS pin on `+3V3` and I/O2 not connected (#81).

The deviations below were approved by MartinLaza on 2026-10-26 (PR #62).

| Item | #38 | This design | Reason |
|---|---|---|---|
| I²C pull-ups | to the switched node, before the 100 Ω | **after the 100 Ω**, on AMB_VDD | With the low heater on, the 100 Ω drops about 0.67 V. Pull-ups before it leave SDA/SCL above the SHT40's VDD + 0.3 V absolute maximum (SHT4x Table 5). On AMB_VDD the bus follows the sensor supply, and only the cable's few millivolts remain. Switching the supply off still removes them |
| Probe-supply capacitor | not shown | 1 µF on AMB_VDD | Holds the node through the heater's current steps (SHT4x 4.8 warns of dips that reset the sensor) |
| Dew Probe filter | series R + C (SCH-ELE-06) | 1 kΩ + 100 nF | 11 kΩ source stays under the ADC's 15 kΩ at 39.5 cycles; 100 nF is 20 000 × the sample capacitor |
| Dew Probe ESD (#81, approved 2026-10-26) | RC only (SCH-ELE-06 before #81) | USBLC6-2SC6 per probe at the jack, one line used | Level 4 on the tip. The part is already on the Base Unit, so no new fee; its 150 nA maximum leakage costs at most 0.09 K (SN-14) and is inside SN-08. PESD5V0S1BL (5 nA) and TPD1E10B06 (100 nA) were rejected for the new fee |
| Dew Probe reference | ferrite-filtered 3.3 V (#37) | VREF+ node of the MCU sheet, exported as `VREF_PROBE` | Pull-up and ADC share the reference, so supply changes cancel. Two probes add 0.68 mA through the VREF+ ferrite, and VREF+ stays at 3.21 V or above |

## Open points

1. **Optic temperature (decided 2026-10-26):** SN-08 is judged on the root-sum-square of the tolerances, 0.62 K with the ESD clamp's leakage (#81; 0.61 K before). With every tolerance stacked at −20 °C, the worst case is 1.19 K (1.10 K before); it is accepted and reported, and there is no firmware calibration. A one-point calibration against the Ambient Sensor stays possible as a firmware feature later.
2. **Dew point at the datasheet maxima:** SN-07 passes on the SHT40's typical figures (0.77 K). With the maximum figures (±3.5 %RH, ±0.7 °C at −20 °C) it is 1.52 K. The ±1 °C target is a typical figure.
3. **NTC tolerances** are the builder's (±1 % assumed). The user documentation names the probe to buy.
4. **Extension Module Dew Probes:** the same sheet feeds the TLA2528, with `VREF_PROBE` on its filtered AVDD. [REQ-IO](REQ-IO-storage-io.md) IO-09 and IO-10 check its reference, error bound and charge sharing, so SN-08 and SN-09 hold for Dew Probes 3–4. The sheet's USBLC6 (#81) comes along, one setup fee on that board.
5. **MCU sheet:** `VREF_PROBE` adds an exported net on the MCU sheet (the VREF+ node). REQ-MCU's VREF+ check already holds with the probe current (SN-10).
6. **Cable figures** (100 pF/m, 0.1 Ω/m) are assumptions until the probe cable is chosen.
7. Passive ratings come from the JLCPCB/LCSC listings, not manufacturer datasheets.
