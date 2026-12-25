# REQ-FP: Flat Panel Port block contract

Status: **REVIEW** (redesigned by [ADR 0013](../adr/0013-12v-flat-panel-port-sts3215-and-low-side-led-sink.md), change request [#236](https://github.com/xlazam01/Upbox/issues/236), after the G2 freeze #128) · Owner: MartinLaza · Created 2026-10-26 · Issue #60

The contract for two sheets on the Base Unit (SCH-CAL-01):

- `servo_rail.kicad_sch`: the shared TPS259470A eFuse that puts `+12V_IN` on pin 2 for the STS3215 servo and the LED panel's anode, its OVLO backstop, the pin 2 clamp and ESD capacitor, and the SERVO_OUT signal conditioning. The sheet keeps its name so the board references stay put; its contents are now the Flat Panel supply.
- `light_output.kicad_sch`: the low-side linear LED current sink on pin 3 (TLV333, BCP56-16, 1 Ω shunt), its setpoint from the DAC, and the pin 3 voltage divider to PA2.

The 4-pin Micro-Fit connector (1 GND, 2 +12 V, 3 LED−, 4 servo bus; ADR 0013) is chosen at the root ([connector list](CONN-connector-list.md)). Terms follow [`GLOSSARY.md`](../../GLOSSARY.md). Checks are listed in [TRACE-FP](TRACE-FP.md); the numbers live in `hw/calc/flat_panel.py`.

**SHALL** is mandatory. **Check**: **CALC** is an assertion in the calculations, **CI** a script or ERC, **HR** human review at the design-note approval.

## Decided inputs

- Servo: Feetech STS3215 12 V (ST-3215-C047) only, on the Feetech bus at 1 Mbit/s. Rated 4–14 V; it turns its own output off above 14 V and recovers by itself. Stall 2.7 A ±10 %, idle 30 mA. It protects itself: over 2 A for 2 s, over 80 % of stall for 2 s, over 70 °C (specification A/0, `hw/datasheets/feetech-st3215-c047-datasheet.pdf`). RC PWM servos are not supported.
- Pin 2: one TPS259470A eFuse from `+12V_IN`, shared by the servo and the LED anode. OVLO about 14.5 V, above 13.8 V supplies (22 k / 2 k: 13.94–14.95 V). Current limit RILM 2 × 1.5 kΩ (3.96–4.84 A) for the servo stall plus the LED full scale. A servo stall trip also puts the light out (ADR 0013).
- Pin 3: a linear low-side current sink, 150 mA full scale, for LED panels from 2.6 V to 9.5 V. 5 V panels get a 12 V → 5 V buck in the cover; 9 V strings connect straight to pin 2 (ADR 0013). No EL panels.
- Setpoint on PA4: DAC1_OUT1 on a G0B1, TIM14_CH1 PWM through the same RC filter on a G0B0 (ADR 0010).
- Pin 3 voltage on PA2 (ADC1_IN2), which read Servo V+ before. The servo reports its own input voltage over the bus, and the input INA226 reads `+12V_IN`.
- PC1 (TIM15_CH1, LIGHT_PWM before) is unused. The expander lines SERVO_VSEL0, SERVO_VSEL1, LIGHT_CC_EN, LIGHT_EFUSE_EN and LIGHT_EFUSE_FLT are free. SERVO_EFUSE_EN and SERVO_EFUSE_FLT drive and report the shared eFuse (#39).
- The input rail is `+12V_IN`, 11 V up to the OVLO backstop (16.49 V), with transients to the TVS clamp (26.0 V, SMCJ16A since #150) ([REQ-IP](REQ-IP-input-protection.md)). Logic is `+3V3` ([REQ-LP](REQ-LP-logic-power.md)). Maximum ambient inside the box is 50 °C, as in REQ-PO.

## Interface

`servo_rail`:

| Label | Direction | Meaning |
|---|---|---|
| `+12V_IN` | input | Protected rail |
| `SERVO_EN` | input | Shared eFuse enable, high = on (100 kΩ pull-down) |
| `SERVO_FLT` | output | Shared eFuse fault, open drain, 10 kΩ pull-up to `+3V3` |
| `SERVO_TX` | bidirectional | From PB8: the half-duplex Feetech bus |
| `SERVO_VP` | output | +12 V to connector pin 2 (servo and LED anode) |
| `SERVO_SIG` | bidirectional | To connector pin 4 |
| `+3V3`, `GND` | system rails | |

`light_output`:

| Label | Direction | Meaning |
|---|---|---|
| `LIGHT_EN` | input | Expander P10: powers the sink amplifier, high = sink on (100 kΩ pull-down) |
| `LIGHT_SET` | input | PA4 setpoint: DAC or filtered PWM, 0–3.3 V for 0–150 mA |
| `LIGHT_VSENSE` | output | Pin 3 voltage × 0.13 (100 k / 15 k, 100 nF) to PA2, ADC1_IN2 |
| `LIGHT_K` | bidirectional | LED cathode, connector pin 3, into the sink |
| `+3V3`, `GND` | system rails | |

## Requirements

| ID | Summary | Requirement | Check |
|---|---|---|---|
| FP-01 | The eFuse runs across the rail range and survives the TVS clamp; the sink's amplifier and transistor stay within their ratings. | The eFuse SHALL run across the rail range and survive the TVS clamp. The sink amplifier SHALL run from `+3V3`, and the sink transistor SHALL withstand the TVS clamp on pin 3. | CALC |
| FP-02 | Withdrawn by ADR 0013 (Servo Rail settings). | — | — |
| FP-03 | Pin 2 OVLO trips above 13.8 V supplies and at most 15 V; the servo protects itself above 14 V. | The pin 2 OVLO SHALL trip above 13.8 V and at most at 15.0 V over tolerance, and never below the servo's own 14 V protection (1 % band). | CALC |
| FP-04 | Withdrawn by ADR 0013 (TPS5430 power stage). | — | — |
| FP-05 | The shared eFuse carries the servo stall plus the LED full scale; the servo ends its own stalls. | The shared eFuse SHALL carry 1.1 × (servo stall + 10 % plus the LED full scale) without tripping. Stalls are ended by the servo's own protection (2 A or 80 % of stall for 2 s), read by firmware from the servo status. | CALC + HR |
| FP-06 | eFuse stays cool, charges the servo and cover capacitance without limiting, pin 2 up within 200 ms. | The shared eFuse SHALL stay cool at the worst draw, charge the servo and cover capacitance without current-limiting, have pin 2 up within 200 ms, and blank its current limit for 1–10 ms. | CALC |
| FP-07 | Sink full scale 140–160 mA after calibration, within 5 % at 1 mA, near zero with the DAC floating. | The LED sink SHALL reach at least 140 mA at DAC full scale (buffer off) on every board and give 140–160 mA at the firmware's calibrated full scale (FP-14), rise monotonically with the setpoint, be within 5 % at 1 mA, give under 0.1 mA with the DAC floating, and keep a ≥ 40 kHz PWM setpoint (G0B0) within 1 % ripple. | CALC |
| FP-08 | The sink regulates a 9.5 V panel at 11 V, its transistor stays below 80 % of TJ max at the firmware power cap and survives a short until firmware cuts it. | The sink SHALL regulate a 9.5 V panel at the lowest rail, the amplifier SHALL drive the transistor at full scale from `+3V3`, the transistor SHALL stay below 80 % of TJ max at the 0.6 W firmware cap (with the pin 3 readback error), and below TJ max with a shorted panel at the rail maximum for 10 ms. | CALC |
| FP-09 | Withdrawn by ADR 0013 (PWM mode). | — | — |
| FP-10 | With the expander and the MCU in reset the eFuse is off and the sink draws no current. | With the expander and the MCU in reset, the eFuse SHALL be off and the sink SHALL draw under 0.1 mA. The eFuse SHALL turn on from a 3.3 V output. | CALC |
| FP-11 | MCU reads pin 3 on PA2 within ±10 % up to beyond the OVLO maximum; PA2 survives the TVS clamp. | The MCU SHALL read the pin 3 voltage on PA2 within ±10 % without VREFINT correction from 2 V up to beyond the OVLO maximum, and PA2 SHALL survive the TVS clamp on pin 3. | CALC |
| FP-12 | The servo bus driver survives pin 2 on its pin, keeps the MCU pin safe, meets the servo's signal levels with a servo-side pull-up, and is fast enough for 1 Mbit/s. | The servo bus driver SHALL survive pin 2 (up to the OVLO maximum) on pin 4 indefinitely while idle or receiving and for the bursts firmware sends before it gives up (FP-14), keep the MCU pin at or under +3V3, pass every bit of a packet through the loop RRX closes from the buffer output back to its input (a 1 from PB8 SHALL lift the buffer input over its VIH while the output is still low; FP-14 makes PB8 push-pull for this), hold the bus low within the STS3215 low level with at least 1 mA flowing in from the servo, and reach the servo's high level within a quarter bit at 1 Mbit/s. | CALC |
| FP-13 | A clamp diode on pin 2 takes the cable-inductance current at an eFuse trip. | A clamp diode from pin 2 to GND SHALL take the eFuse limit current from cable inductance at turn-off. | CALC |
| FP-14 | Firmware caps the sink power from the pin 3 voltage, cuts a short, keeps the light off until commanded and drives the servo on the bus only. | Firmware SHALL limit the sink current to 0.6 W / V(pin 3), cut the sink within 10 ms of seeing a short (pin 3 near the rail at a set current; near the rail means less than 1.3 V below the input voltage; decided 2026-12-25, [#357](https://github.com/xlazam01/Upbox/issues/357#issuecomment-8050535165)), keep the light off until commanded, run the DAC with its output buffer off (the buffer stops 0.2 V short of each rail, so it cannot set 1 mA), hold a per-board gain calibration of the sink and clamp the setpoint at 150 mA (the hardware reaches 147–171 mA; decided 2026-11-29, review 2.4), run the independent watchdog while the sink is on (a reset leaves the DAC high-Z, so the sink turns off), and drive the servo on the Feetech bus only: PB8 as USART3 TX alternate function with HDSEL (single-wire half-duplex, RM0444 Rev 6 33.5.15 p1018), open-drain while idle and receiving and push-pull while sending (review 2026-12-01 S1: with `SERVO_DE` high, RRX feeds the buffer output back to its input, so an open-drain 1 cannot lift it after a 0 and the packet goes out as one long low). To send: set PB8 push-pull (OTYPER; RM0444 7.3.12 p235: an alternate-function output can be open-drain or push-pull; the idle USART holds it high), raise `SERVO_DE`, send the packet with the receiver off or its echo discarded. In the transmit-complete interrupt: drop `SERVO_DE`, set PB8 back to open-drain, turn the receiver on, all within 2 µs of the end of the last stop bit and before the servo's first start bit (a push-pull high on PB8 would hide the reply behind RRX; RM0444 only promises a released TX pin with open-drain). `SERVO_DE` is high only from before the first start bit to the end of the last stop bit; no further packets after three unanswered ones until the user retries (pin 2 shorted onto pin 4 looks like a silent servo, FP-12). | HR |
| FP-15 | External parts follow the TPS25947 application circuit and the sink topology; deviations listed. | The eFuse external components SHALL follow TPS25947 8.2.2, and the sink SHALL be the op-amp / NPN / shunt current sink described below; every deviation SHALL be listed with its reason in the design note. | HR (SCH-CAL-04) |
| FP-16 | Every part in hw/parts.toml with a stocked LCSC number; each Extended part names a stocked alternative. | Every part SHALL be in `hw/parts.toml` with an LCSC number in stock; Basic parts are preferred, and every Extended part SHALL name a stocked alternative (ADR 0005). | CI |
| FP-17 | Flat Panel connector protected for IEC 61000-4-2 level 4 on all three signal pins. | The connector SHALL be protected for IEC 61000-4-2 level 4 (#81): the servo signal by an ESD clamp at the connector that stays off with pin 2 or the TVS clamp on the pin and keeps FP-12; pin 2 by a capacitor at the eFuse OUT (SLVSFC9C 8.3.1) that keeps the OUT pin within its ratings; pin 3 by an ESD clamp at the connector that stays below the sink transistor's VCEO and keeps PA2 safe. | CALC |

## Application circuit and deviations

`servo_rail`: U2 TPS259470A on `+12V_IN` with CEF 100 nF 50 V 0402 at IN, ROV1 22 kΩ / ROV2 2 kΩ from IN to OVLO, RILMA ‖ RILMB (2 × 1.5 kΩ = 750 Ω), CDVDT and CTMR 4.7 nF, REN 100 kΩ, RFLT 10 kΩ. DOUT SS34 and CEO 4.7 µF 50 V from pin 2 to GND follow (CEO is the eFuse OUT capacitor of SLVSFC9C 8.3.1; #81). Servo bus driver (review 2026-11-29, 1.6): PB8 (`SERVO_OUT`, USART3 half-duplex; push-pull while sending, open-drain otherwise, FP-14) → UB SN74LVC1G126 input; UB is enabled by `SERVO_DE` (PC1, RDE 10 kΩ pull-down, so it is high-Z in reset) and has CBUF 100 nF. UB output → RSM 47 Ω → node N, with RPU 4.7 kΩ to `+3V3` and RRX 2.2 kΩ back to PB8 (the receive path). N → QSW BSS138 (source on N, gate on `+3V3`, drain to the bus side) → RPBA ‖ RPBB (2 × 2.4 kΩ 0805 = 1.2 kΩ) to `+3V3` → RD 47 Ω → pin 4, with DSE PESD24VS1UL from pin 4 to GND at the connector (#81). QSW passes a low in both directions and turns off when pin 4 is above `+3V3`, so no zener is needed and N never exceeds `+3V3`; RD keeps the DSE clamp voltage off the 50 V FET.

`light_output`: UA TLV333 powered from LIGHT_EN (expander P10, REN 100 kΩ pull-down) through RSUP 100 Ω with CDEC 100 nF at V+. LIGHT_SET → RSET1 100 kΩ / RSET2 5.6 kΩ with CSET 470 nF 0603 → UA +IN. UA OUT → RB 470 Ω → Q1 BCP56-16 base. Q1 collector to pin 3 (LIGHT_K), emitter to RS 1 Ω 1206 to GND. RF 1 kΩ from the emitter to UA −IN, CF 10 nF from UA OUT to −IN. RVS1 100 kΩ / RVS2 15 kΩ with CVS 100 nF from pin 3 to LIGHT_VSENSE (PA2). DSK PESD24VS1UL from pin 3 to GND at the connector.

| Item | Source | This design | Reason |
|---|---|---|---|
| Shared eFuse | ADR 0004: a buck-fed Servo Rail and a separate Light eFuse | One TPS259470A on `+12V_IN` for the servo and the LED anode | ADR 0013: the STS3215 runs at 12 V, and the LED sink sits on the low side |
| OVLO | about 14.5 V (ADR 0013) | 22 k / 2 k: 13.94–14.95 V | E24 Basic values. The minimum clears 13.8 V supplies by 0.14 V; between 14 V and the trip the servo's own protection holds it off |
| Sink amplifier | — | TLV333 zero-drift, 15 µV max offset, on `+3V3` | 1 mA within 5 % needs an offset far below the 1 mV a Basic LMV321 has (7 mV max); Extended part, alternative OPA333AIDBVR |
| Sink transistor | — | BCP56-16 NPN in SOT-223, not a MOSFET | Base drive fits under the 3.3 V supply (VBE + 0.15 V shunt + RB drop = 1.92 V), and a bipolar part has a DC safe operating area for linear operation |
| Shunt | — | 1 Ω 1206 Basic, 0.15 V at full scale | The smallest drop leaves the most headroom for a 9.5 V panel at 11 V; the zero-drift amplifier keeps the low end accurate |
| RF / CF | — | 1 kΩ / 10 nF integrator around UA | Keeps the loop stable with the base and layout capacitance; corner 15.9 kHz |
| RSC | 1 kΩ 0603 | 2 × 2.4 kΩ 0805 in parallel (C17526, Basic; MartinLaza 2026-11-29, package audit D4) | With pin 2 at 15 V on pin 4, 1 kΩ 1206 runs at 0.58 of its rating; 1.2 kΩ keeps the 1 Mbit/s edge (0.20 bit) and each 2.4 kΩ 0805 runs at 0.46. The single 1.2 kΩ 1206 used until then was Extended (one fee per order) |
| Pin 3 ESD | — | DSK PESD24VS1UL at the connector | Same part as DSE (no new fee); clamp 70 V below the BCP56 VCEO of 80 V |
| UB fault current | SN74LVC1G126 continuous output current ±50 mA (SCES224S p4 5.1) | 56 mA peak per low bit with pin 2 (OVLO max) on pin 4: QSW follows to +3V3 − VGS(th) and RSM 47 Ω sets the current | Approved deviation (review 2026-12-01 S3, user 2026-12-01). Fault only; each low run lasts at most 9 µs (start bit + a 0x00 byte, PB8 push-pull per FP-14), and firmware stops after three unanswered packets. FP-12 checks the peak against the abs max with a 1.15 limit instead of averaging |
| PA2 | Servo V+ (100 k / 33 k) | Pin 3 voltage (100 k / 15 k) | The firmware power cap needs the sink's headroom; the servo reports its own voltage |

**Transient checks at 100 %.** These checks compare a µs or ns event with an absolute maximum rating, so they are judged at 100 % instead of the 80 % derating (SCH-ELE-01 covers continuous stress): FP-08 Q1 TJ with a shorted panel for 10 ms (136 °C against 150 °C), FP-17 DSE clamp / RSC voltage rating, FP-17 DSK clamp / Q1 VCEO 0.88, FP-17 CEO rating / TVS clamp 1.92 (#150).

## Open points

1. **Sink transistor copper:** the 100 K/W for Q1 assumes ≥ 300 mm² of collector copper on F.Cu and B.Cu. Bench check at the 0.6 W cap.
2. **Supplies above 13.8 V:** a 14.0–14.95 V supply may trip the OVLO or the servo's own protection. The user documentation names 13.8 V as the top.
3. **Panels:** a 2.6–9.5 V panel at up to 150 mA. A bench V-I sweep of the chosen panel (Gemini Lite with its controller removed) confirms its voltage and whether it needs the cover buck.
4. **Cover buck noise:** a 5 V buck in the cover switches near the camera. Shielded module, short leads (ADR 0013).
5. Passive ratings come from the JLCPCB/LCSC listings.
