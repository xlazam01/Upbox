# REQ-FP: Flat Panel Port block contract

Status: **DRAFT** · Owner: MartinLaza · Created 2026-10-26 · Issue #60

The contract for two sheets on the Base Unit (SCH-CAL-01):

- `servo_rail.kicad_sch`: the TPS5430 buck with its switched feedback (5 / 6 / 7.4 V), the TPS259470L eFuse with OVLO, the shunt and INA226, and the SERVO_OUT signal conditioning.
- `light_output.kicad_sch`: the TPS259470L eFuse, the LM3409 constant-current buck in parallel with an AO3401A PWM switch, and the Light+ clamp. No current monitor (#126).

The 4-pin Micro-Fit connector (1 GND, 2 Servo V+, 3 Light+, 4 servo signal; ADR 0004) is chosen at the root ([connector list](CONN-connector-list.md)). Terms follow [`GLOSSARY.md`](../../GLOSSARY.md). Checks are listed in [TRACE-FP](TRACE-FP.md); the numbers live in `hw/calc/flat_panel.py`.

**SHALL** is mandatory. **Check**: **CALC** is an assertion in the calculations, **CI** a script or ERC, **HR** human review at the design-note approval.

## Decided inputs

- Servo Rail: TPS5430DDAR buck (Basic) with FET-switched feedback, default 5 V; then a TPS259470L eFuse with OVLO at about 8.3 V as the backstop against a failed buck; then a 25 mΩ shunt and an INA226. The voltage is a firmware setting, 5 V on a new box. The rail is off at power-up and is turned on once settings are loaded, then kept on ([#35](https://github.com/xlazam01/Upbox/issues/35)).
- Servo Rail load: about 3 A peaks lasting seconds, idle draw tens of mA (#35).
- Light Output: TPS259470L eFuse in front of both paths. Constant-current mode uses an LM3409 P-FET buck with an AO3401A switch and analog dimming from the MCU DAC. PWM mode uses a separate AO3401A with a 2N7002 level shifter at ≥ 20 kHz from one timer pin. Both paths join at Light+. There is no Light Output current monitor: the INA226 and its 25 mΩ shunt were dropped by review decision A5 ([#126](https://github.com/xlazam01/Upbox/issues/126)), since NINA has no way to show the value; the eFuse FLT still reports an overcurrent. Firmware enables one path at a time. The rating is 1 A, and constant-current panels may have Vf up to about 10 V (#35).
- SERVO_OUT on pin 4: series resistor, clamp to 3.3 V and a 10 kΩ pull-up, surviving the servo supply on the pin indefinitely; no buffer IC (#35). It carries RC PWM or the Feetech bus at 1 Mbaud from PB8 (USART3_TX, half-duplex) (#12, pin map).
- Expander lines on the TCA6416A, high-Z in reset: Servo eFuse EN and FLT, Light eFuse EN and FLT, two Servo Rail select lines, LM3409 EN (#39). INA226 address 0x41 (Servo Rail) on the internal I²C (#39); 0x44 is free since #126.
- Light setpoint on PA4: DAC1_OUT1 on a G0B1, TIM14_CH1 PWM through the same RC filter on a G0B0 (ADR 0010). Light PWM on PC1 (TIM15_CH1).
- The input rail is `+12V_IN`, 11 V up to the OVLO backstop (16.49 V), with transients to the TVS clamp (24.4 V) ([REQ-IP](REQ-IP-input-protection.md)). Logic is `+3V3` ([REQ-LP](REQ-LP-logic-power.md)). Maximum ambient inside the box is 50 °C, as in REQ-PO.

## Interface

`servo_rail`:

| Label | Direction | Meaning |
|---|---|---|
| `+12V_IN` | input | Protected rail |
| `SEL_A`, `SEL_B` | input | Expander lines; both low (or high-Z) = 5 V, A = 6 V, A + B = 7.4 V (100 kΩ gate pull-downs) |
| `SERVO_EN` | input | eFuse enable, high = on (100 kΩ pull-down) |
| `SERVO_FLT` | output | eFuse fault, open drain, 10 kΩ pull-up to `+3V3` |
| `SERVO_TX` | bidirectional | From PB8: RC PWM or the half-duplex Feetech bus |
| `SERVO_VP` | output | Servo V+ to connector pin 2 |
| `SERVO_SIG` | bidirectional | To connector pin 4 |
| `I2C_INT_SDA`, `I2C_INT_SCL` | bidirectional | INA226 at 0x41 (A1 = GND, A0 = VS) |
| `+3V3`, `GND` | system rails | |

`light_output`:

| Label | Direction | Meaning |
|---|---|---|
| `+12V_IN` | input | Protected rail |
| `LIGHT_EN` | input | eFuse enable, high = on (100 kΩ pull-down) |
| `LIGHT_FLT` | output | eFuse fault, open drain, 10 kΩ pull-up to `+3V3` |
| `CC_EN` | input | LM3409 EN from the expander, high = constant-current mode (100 kΩ pull-down) |
| `LIGHT_SET` | input | PA4 setpoint: DAC or filtered PWM, 0–3.1 V |
| `LIGHT_PWM` | input | PC1 timer output, high = PWM switch on (100 kΩ pull-down) |
| `LIGHT_P` | output | Light+ to connector pin 3 |
| `+3V3`, `GND` | system rails | |

## Requirements

| ID | Requirement | Check |
|---|---|---|
| FP-01 | The buck, the LED driver, both eFuses and the INA226 SHALL run across the rail range and survive the TVS clamp. The Servo eFuse SHALL survive its input at `+12V_IN` (a failed buck). | CALC |
| FP-02 | Each Servo Rail setting SHALL be within ±7 % of 5 / 6 / 7.4 V over tolerance, and no combination of the select lines (a stuck line included) SHALL give more than the 7.4 V setting. | CALC |
| FP-03 | The Servo Rail SHALL never reach 12 V: the OVLO SHALL trip above the 7.4 V setting plus load-release overshoot and below the servo limit. Because the eFuse does not latch on OVLO and FLT stays high, firmware SHALL detect it from the INA226 bus voltage (EN high, rail near 0 V) and latch the rail off through EN. | CALC + HR |
| FP-04 | The TPS5430 power stage SHALL follow SLVS632L 7.2.1.2: inductor ripple (KIND ≤ 0.3) and saturation at the eFuse limit, duty-cycle limits, crossover 3–30 kHz in every setting with the output-capacitor ESR zero above it, capacitor and catch-diode ratings. The output capacitors SHALL survive a failed (shorted) buck. | CALC |
| FP-05 | The Servo Rail SHALL carry 1.5 A continuously in every setting with the buck and catch diode at ≤ 80 % of TJ max. Above 1.5 A (up to the 3 A peak), firmware SHALL limit the time to 10 s and then cut the rail as a stall. | CALC + HR |
| FP-06 | The Servo eFuse SHALL trip above 1.1× the 3 A peak, stay cool at 3 A, charge a servo's input capacitance without current-limiting, and have the rail up within 200 ms. | CALC |
| FP-07 | The Light eFuse SHALL trip above 1.1× the 1 A rating and below the ratings of the parts after it, stay cool at 1 A, and blank for 1–10 ms (both eFuses). | CALC |
| FP-08 | Constant-current mode SHALL give at most 1.1 A at DAC full scale at the worst corner and at least 0.65 A at the low corner, below the IADJ clamp (review decision A5, #126 option 1: 1 A is not reached on every part). It SHALL give near-zero current with the DAC floating, and keep the LM3409 ripple, timing, PFET, diode, sense resistor, input capacitor and UVLO within SNVS602L 9.1–9.2 for Vf 3–10 V. The setpoint filter SHALL keep a ≥ 40 kHz PWM setpoint (G0B0) within 1 % ripple. | CALC |
| FP-09 | PWM mode SHALL keep the AO3401A gate within its rating at the rail maximum and the TVS clamp, fully on at the rail minimum, below 80 % of TJ max at 1 A and the shared 25 kHz TIM15 PWM (#83, review decision A6), with edges under 10 % of the period. | CALC |
| FP-10 | With the expander and the MCU in reset, both eFuses, the LM3409 and the PWM switch SHALL be off and the Servo Rail selection SHALL be 5 V. Each SHALL turn on from a 3.3 V output. | CALC |
| FP-11 | The Servo Rail INA226 SHALL measure the 3 A peak, the idle current within ±5 % at 50 mA, and the rail voltage within ±1 %. Firmware SHALL average over ≥ 140 µs conversions. The Light Output has no current monitor (#126). | CALC + HR |
| FP-12 | SERVO_OUT SHALL survive the Servo Rail (up to the OVLO maximum) on pin 4 indefinitely, keep the MCU pin within its rating, and reach the 50 % point within a quarter bit at 1 Mbaud. | CALC |
| FP-13 | Clamp diodes from Light+ and Servo V+ to GND SHALL take the eFuse limit current from cable inductance at turn-off. | CALC |
| FP-14 | Firmware SHALL enable one Light path at a time, keep the Light Output off until commanded, and apply the saved Servo Rail voltage only after settings load. | HR |
| FP-15 | The external components SHALL follow TPS5430 Figure 7-1 / 7.2.1.2, LM3409 9.2.2 and TPS25947 8.2.2; every deviation SHALL be listed with its reason in the design note. | HR (SCH-CAL-04) |
| FP-16 | Every part SHALL be in `hw/parts.toml` with an LCSC number in stock; Basic parts are preferred, and every Extended part SHALL name a stocked alternative (ADR 0005). | CI |
| FP-17 | The connector SHALL be protected for IEC 61000-4-2 level 4 (#81): the servo signal by an ESD clamp at the connector that stays off with the Servo Rail and the TVS clamp on the pin and keeps FP-12, Servo V+ by a capacitor at the eFuse OUT (SLVSFC9C 8.3.1) that keeps the OUT pin within its ratings, and Light+ by the Q2 body diode into the LM3409 input capacitors, within their ratings. | CALC |

## Application circuit and deviations

`servo_rail`: U1 TPS5430 with CIN1/CIN2 (2 × 4.7 µF 50 V) on VIN, ENA open (internal pull-up, always on), CBOOT 10 nF BOOT–PH, D1 SS34 PH–GND, L1 15 µH, COUT1/COUT2 (2 × 220 µF 25 V polymer). The feedback is RFB1 10 kΩ (top) and RFB2 3.3 kΩ (bottom); RSELA and RSELB (10 kΩ each) are switched in parallel with RFB2 by QSELA and QSELB (2N7002, gates pulled down by 100 kΩ). U2 TPS259470L takes the buck output: CEF on IN, ROV1 12 kΩ / ROV2 2 kΩ from IN to OVLO, RILMA ‖ RILMB (2 × 1.5 kΩ = 750 Ω), CDVDT and CTMR 4.7 nF, REN 100 kΩ, RFLT 10 kΩ. RSH 25 mΩ and U3 INA226 (CMON 100 nF) follow, then DOUT SS34 and CEO 4.7 µF 50 V from Servo V+ to GND (CEO is the eFuse OUT capacitor of SLVSFC9C 8.3.1 through the 25 mΩ shunt, placed near the eFuse; #81). SERVO_OUT: PB8 → RSM 470 Ω → node with DZ (3.3 V zener) and RPU 10 kΩ to `+3V3` → RSC 1 kΩ 0603 → pin 4, with DSE PESD24VS1UL from pin 4 to GND at the connector (#81).

`light_output`: U1 TPS259470L on `+12V_IN` with RILM 2.2 kΩ, CDVDT/CTMR 4.7 nF, REN, RFLT, OVLO to GND. Its output feeds both paths. Constant current: U2 LM3409 with CIN1/CIN2 (2 × 4.7 µF), CVCC 1 µF from VIN to VCC, RSNS = RSNS1 + (RSNS2 ‖ RSNS3) (100 mΩ parts, 150 mΩ), Q1 AO3401A, D1 SS34, L1 15 µH, ROFF 15 kΩ / COFF 220 pF, RUV2 47 kΩ / RUV1 10 kΩ, RADJ1 15 kΩ / RADJ2 5.1 kΩ with CADJ 220 nF 0805 at IADJ (#126), RENL 100 kΩ pull-down on EN. No output capacitor. PWM: Q2 AO3401A source on the eFuse output and drain on Light+, RG1 1 kΩ 1206 gate–source, RG2 2 kΩ 1206 gate–Q3 drain, Q3 2N7002 driven by LIGHT_PWM with RPWM 100 kΩ pull-down. DOUT SS34 from Light+ to GND at the join; no shunt or INA226 (#126).

The deviations and design choices below were approved by MartinLaza on 2026-10-26 (PR #63), including the 1.5 A continuous Servo Rail rating and the 9 V servo limit assumed for the OVLO (open point 1 stays open for confirmation on the bench).

| Item | Datasheet / #35 | This design | Reason |
|---|---|---|---|
| Servo Rail continuous rating | 3 A peaks lasting seconds | 1.5 A continuous; above that, firmware allows 10 s | At 5 V / 3 A sustained from 16.5 V, the SS34 reaches ~131 °C (125 °C max), and the TPS5430 reaches ~132 °C, near its 135 °C shutdown |
| Feedback values | Equation 12, R1 = 10 kΩ | 10 k / 3.3 k with two 10 kΩ switched legs: 4.92 / 6.14 / 7.36 V | Basic resistors only. Either line alone gives 6.14 V, so a stuck line never exceeds 7.4 V. Tolerance ±6 %; the INA226 reports the real voltage |
| Output capacitor | 220 µF POSCAP, 40 mΩ | 2 × 220 µF 25 V polymer, 28 mΩ | Crossover 4–14 kHz across settings and tolerances with the ESR zero above it. 25 V so they survive a shorted buck |
| OVLO behaviour | #35: cuts and latches | Cuts while the input is over; resumes below VOV(F); FLT stays high | SLVSFC9C 7.3.3 and Table 7-3. Firmware detects OVLO from the INA226 bus voltage and latches through EN (FP-03) |
| OVLO divider | about 8.3 V | 12 k / 2 k: 8.14–8.71 V | Clears the 7.4 V setting's 7.63 V high corner plus 0.2 V overshoot. The upper bound of 9 V is an assumption (open point 1) |
| One inductor | two values (#35) | 15 µH 6 A MHCC10040 in both bucks | One setup fee less. The LM3409 off-time is set for it |
| LM3409 sense resistor | 9.2.2: 0.2 Ω | 150 mΩ from three 100 mΩ 0.5 W parts | 0.2 Ω cannot reach 1 A at the low corner below the 1.19 V IADJ clamp. The 100 mΩ part is already on the Base Unit (stepper), so no new fee |
| LM3409 output capacitor | 9.2.2: 2.2 µF | none | The PWM path would charge and discharge it each cycle (~2.7 W per µF at 20 kHz). SNVS602L 9.1.4 allows no capacitor. Ripple is 0.21–0.60 A p-p |
| IADJ filter | 1 kΩ / 100 nF | 15 k / 5.1 k divider with 220 nF (τ 0.84 ms); was 22 k / 12 k with 100 nF | #126 option 1, approved by MartinLaza 2026-10-27 (STRICT-13): DAC full scale gives 0.77–0.85 V at IADJ, so 0.65–1.09 A (about 0.88 A on a typical part), never above 1.1 A. No divider can hold 1.0–1.1 A, because VCST ±5 %, the VDDA-referenced DAC, RSNS and the ripple spread it by about 1.45×. 220 nF keeps the G0B0 ≥ 40 kHz PWM setpoint ripple under 1 %. A floating DAC gives near-zero current |
| PWM gate drive | #35: 2N7002 level shifter | RG1 1 kΩ / RG2 2 kΩ divider, 1206 | Vgs = Vin / 3: 3.7 V at 11 V, 8.1 V at the 24.4 V clamp (±12 V rating). Edges 0.5 / 1.3 µs, ~0.39 W at 1 A |
| Light eFuse limit | about 1.5 A, min 1.35 A | RILM 2.2 kΩ: 1.27–1.75 A | Equation 5. No table row exists between 1.65 and 3.32 kΩ, so the spread is taken from the wider 3.32 kΩ row. REQ-PB moves to 1.27 A |
| SERVO_OUT clamp | 470 Ω + clamp to 3.3 V | 470 Ω MCU side, 3.3 V zener and 10 kΩ at the node, 1 kΩ 0603 to the pin | The zener is already on the Base Unit, so no BAT54 fee. The series resistor on the MCU side limits drive into the zener |
| Output clamp diodes | not specified | SS34 from Light+ and Servo V+ to GND | Keeps the eFuse outputs and the Servo INA226 inputs from swinging far negative when cable inductance is cut |
| Servo eFuse output capacitor | 8.3.1: > 1 µF at OUT | CEO 4.7 µF 50 V 1206 (added 2026-10-26, #81) | Missing from the first contract. The eFuse blocks reverse current, so it is also where a positive ESD strike on Servo V+ lands: step ~0.4 V. The Light eFuse OUT already has CIN1/CIN2 |
| ESD at the connector (#81) | not specified | DSE PESD24VS1UL on the servo signal; CEO on Servo V+; no part on Light+ | Approved by MartinLaza 2026-10-26 on #81. Light+ uses the Q2 body diode into CIN1/CIN2 (step ~0.2 V, 24 A vs IDM 27 A) |

## Open points

1. **Servo limit for the OVLO:** an OVLO maximum of 8.71 V is accepted against an assumed 9 V servo limit. HV servos are rated for 8.4 V (2S LiPo, fully charged). Confirm, or tighten the divider: 8.4 V would need 0.1 % resistors or a lower 7.4 V setting.
2. **TPS5430 no-load regulation and overshoot:** the OVLO margin assumes ≤ 0.2 V load-release overshoot, and regulation with only the divider load. Bench check.
3. **Light current ripple** without an output capacitor reaches 0.6 A p-p for a 3 V panel. That is invisible at ~400 kHz, but check that the panels accept it.
4. **Servo signal levels:** confirm that the supported RC servos and Feetech STS/SCS read the 3.3 V high level at 5–7.4 V supply (#35).
5. **INA226 input transients:** the Servo V+ SS34 clamp holds the output to about −0.5 V, beyond the INA226's −0.3 V rating, for µs at cable turn-off. Falls under the map's ESD/EMC item. Light+ no longer has an INA226 (#126), so it is moot there.
6. **Thermal path:** the TPS5430 pad and the SS34s need copper, and the Q2 drain is the Light+ node.
7. Passive ratings come from the JLCPCB/LCSC listings; the inductor ratings come from its datasheet.
