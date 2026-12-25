# REQ-FN: Fan Output block contract

Status: **REVIEW** (schematic frozen at G2 #128, 2026-10-28) · Owner: MartinLaza · Created 2026-10-26 · Issue #83

The contract for the Fan Output sheet on the Base Unit (`fan_output.kicad_sch`), written before the circuit (SCH-CAL-01). The Fan Output is optional active cooling for the box: PB-08 passes with only 0.5 K of margin, and that margin rests on assumptions the bring-up measurement confirms (#80, #83). The 4-pin JST PH connector is chosen at the root ([connector list](CONN-connector-list.md)). Terms follow [`GLOSSARY.md`](../../GLOSSARY.md). Checks are listed in [TRACE-FN](TRACE-FN.md); the numbers live in `hw/calc/fan_output.py`.

**SHALL** is mandatory. **Check**: **CALC** is an assertion in the calculations, **CI** a script or ERC, **HR** human review at the design-note approval.

## Decided inputs

Decided on #83, 2026-10-26:

- **Placement:** a 12 V fan on the outside of the aluminium top wall (printed clip or shroud), blowing onto it. The box stays sealed: no vent, no dew or dust inside. The cable enters through a notch or grommet in the front end plate (about 22 mm of it is free) to a header inside, near the front plate. The notch belongs to the layout gate (#79).
- **Fan type:** 4-wire, with PWM and tach. 3-wire and 2-wire fans plug in too and run at full speed.
- **Connector:** JST PH 2.0 mm, 4 pins, vertical (B4B-PH-K-S, C131334; alternative WAFER-PH2.0-4PZZ, C5359601), with the PC fan pinout: 1 GND, 2 +12 V, 3 tach, 4 PWM. The builder shortens the fan cable and crimps a PH housing on it.
- **Output stage:** TPS259470A eFuse (already on the Base Unit) on the fan's 12 V, latched off on a fault by firmware (EN low on FLT), EN and FLT on TCA6416A P14 and P15 (#39). A low-side switch is not used: a 4-wire fan's tach and PWM are referenced to its ground.
- **PWM:** PA3, TIM15_CH2 at 25 kHz, sharing TIM15's counter with the Light PWM on PC1 (REQ-FP needs ≥ 20 kHz). It drives a 2N7002 open-drain sink with a 330 Ω source resistor, which limits the sink current (option 1, decided 2026-10-26). Supported fans pull their PWM input up through ≥ 3.3 kΩ.
- **Tach:** PB10, counted on EXTI10 (PB10 has no timer on the G0B0, and EXTI2/EXTI3 are taken). The input circuit is the stepper home input's (REQ-ST ST-07).
- **Rating:** 0.3 A run current. In REQ-PB the fan is a load with 0.3 A worst and 0.1 A typical. Its heat is outside the box, and PB-08 takes no cooling credit for it.
- **Firmware defaults:** see FN-08.
- Rail and logic: `+12V_IN` 11 V up to the OVLO backstop (16.49 V), transients to the TVS clamp (26.0 V, SMCJ16A since #150) ([REQ-IP](REQ-IP-input-protection.md)); `+3V3` 3.22–3.42 V ([REQ-LP](REQ-LP-logic-power.md)). Maximum ambient inside the box is 50 °C, as in REQ-PO.

## Interface

| Label | Direction | Meaning |
|---|---|---|
| `FAN_EN` | input | eFuse enable from TCA6416A P14, high = on (100 kΩ pull-down) |
| `FAN_PWM` | input | PA3 timer output, high = sink on (PWM pin low); 10 kΩ pull-up to `+3V3` (bootloader probe pin at the UART idle level) |
| `FAN_TACH_CONN` | input | Tach from connector pin 3 |
| `FAN_FLT` | output | eFuse fault to TCA6416A P15, open drain, 10 kΩ pull-up to `+3V3` |
| `FAN_TACH` | output | Conditioned tach to PB10 |
| `FAN_VP` | output | Switched 12 V to connector pin 2 |
| `FAN_PWM_CONN` | output | Sink to connector pin 4 |
| `+12V_IN`, `+3V3`, `GND` | system rails | |

## Requirements

| ID | Summary | Requirement | Check |
|---|---|---|---|
| FN-01 | eFuse runs across the rail range and survives the TVS clamp. | The eFuse SHALL run across the rail range and survive the TVS clamp. | CALC |
| FN-02 | eFuse trips above 1.1 × 0.3 A, lets a fan start at 1.5 × its rating, fan up within 200 ms, short cut within 10 ms. | The eFuse SHALL trip above 1.1× the 0.3 A rating, let a fan start at up to 1.5× its rating without tripping, stay cool at its limit, survive the start ramp, bring the fan up within 200 ms and cut a short within 10 ms. | CALC |
| FN-03 | Fan off with the expander in reset; EN turns it on from 3.3 V; FLT readable by the expander. | With the expander in reset the fan SHALL be off; EN SHALL turn it on from a 3.3 V output; FLT SHALL be readable by the expander. | CALC |
| FN-04 | PWM at 21–28 kHz (Intel 4-wire spec); the fan's PWM pin held at ≤ 0.8 V when sinking. | The PWM SHALL run at 21–28 kHz (Intel 4-wire fan spec) and hold the fan's PWM pin at ≤ 0.8 V when sinking for a fan whose pull-up is ≥ 3.3 kΩ to 5.25 V. | CALC |
| FN-05 | Every fan pin survives 12 V on it indefinitely (miswired cable), MCU pins within their limits. | Every fan pin SHALL survive the fan's 12 V (up to the OVLO maximum) on it indefinitely, for example a cable crimped with pins swapped, with every part inside its rating and the MCU pins within the FT pin limit. | CALC |
| FN-06 | Tach input reads the fan's open collector and follows fans up to 12 000 rpm. | The tach input SHALL read the fan's open collector at the MCU thresholds and follow the fastest supported fan (12 000 rpm, 2 pulses per revolution). | CALC |
| FN-07 | SCH-ELE-01 derating at 50 °C; each connector contact carries the eFuse limit at ≤ 80 %. | Every part SHALL meet the SCH-ELE-01 derating at the maximum ambient, and each connector contact SHALL carry the eFuse limit at ≤ 80 % of its rating (CONN-01). | CALC |
| FN-08 | Firmware: fan off unless fitted; temperature ramp, stall alarm, at most three restarts after a latch. | Firmware SHALL keep the fan off unless the setting "fan fitted" is on (default off). With it on, by default: the fan starts at 40 °C board temperature (MCU sensor, `fan.start`) and stops 2 °C below it, in between it runs at `fan.min`; duty ramping to 100 % at 48 °C, full speed on a TMC2209 overtemperature prewarning; each start at full speed until the tach has read at least 10 % of nominal for 2 s without a break, but for at least 4 s and at most 10 s, and a stall alarm if the fan does not turn then (MartinLaza, 2026-12-25, #358: "Yes, up to 10 s"); after the start, a stall alarm when the tach reads below 10 % of nominal for 2 s while the duty is above the minimum; after an eFuse latch or a stall, at most three restarts through EN before the fan is reported failed. Without a valid temperature the last duty SHALL stay for 10 s, then the fan SHALL run at full speed. A fault read twice in a row SHALL switch the fan off at once. It SHALL count only if 12 V stayed present for the next 250 ms (MartinLaza, 2026-12-25, #358: "Accept all 13"). Every threshold is a setting. The PWM duty is inverted (high = sink on). | HR |
| FN-09 | External parts follow the TPS25947 application circuit; deviations listed with reasons. | The external components SHALL follow TPS25947 SLVSFC9C 8.2.2; every deviation SHALL be listed with its reason in the design note. | HR (SCH-CAL-04) |
| FN-10 | Every part in hw/parts.toml with a stocked LCSC number; each Extended part names a stocked alternative. | Every part SHALL be in `hw/parts.toml` with an LCSC number in stock; Basic parts are preferred, and every Extended part SHALL name a stocked alternative (ADR 0005). | CI |

## Application circuit and deviations

U1 TPS259470A on `+12V_IN` with CIN (100 nF 50 V 0402) at IN, REN 100 kΩ pull-down on EN, OVLO to GND (input over-voltage is REQ-IP's), RILM = RILMA 4.7 kΩ + RILMB 1.5 kΩ in series (6.2 kΩ, 0.45–0.62 A), CDVDT and CTMR 4.7 nF, RFLT 10 kΩ to `+3V3`, AUXOFF unconnected. On the output: COUT 4.7 µF 50 V X7R 1206 (≥ 1 µF at OUT per SLVSFC9C §8.3.1 after DC bias, #172) and DOUT SS14 from `FAN_VP` to GND. PWM: RPU 10 kΩ from `FAN_PWM` to `+3V3`, Q1 2N7002 with its gate on `FAN_PWM`, its drain on `FAN_PWM_CONN` and its source through RS 330 Ω to GND. Tach: RTPU 10 kΩ from `FAN_TACH_CONN` to `+3V3`, RTS 10 kΩ in series, DT MMSZ5226B (C19077421, Preferred; BZT52C3V3 alternative, #152) and CT 10 nF at the MCU side, `FAN_TACH` out.

The deviations and design choices below were approved by MartinLaza on 2026-10-26 (#83), including the current-limited PWM sink (option 1) and its ≥ 3.3 kΩ fan pull-up limit.

| Item | Datasheet / #83 | This design | Reason |
|---|---|---|---|
| RILM | 8.2.2: one resistor; the table row nearest the need is 6.65 kΩ | 4.7 kΩ + 1.5 kΩ in series (6.2 kΩ): 0.45–0.62 A | 6.65 kΩ and 6.8 kΩ are not usable (6.65 kΩ is not Basic, 6.8 kΩ is above the 6.65 kΩ RILM maximum). Both parts are already on the Base Unit. The spread is taken from the 6.65 kΩ row, as REQ-FP does for its 2.2 kΩ |
| Fan start | — | start current ≤ 1.5× rating, against a 0.45 A minimum trip (ratio 0.997) | The margin is thin. A fan that trips on start latches the eFuse; firmware restarts it (FN-08). The dV/dt ramp (20–116 ms) limits the start current |
| PWM drive | Intel spec: open drain sinking up to 5 mA at ≤ 0.8 V | 2N7002 with a 330 Ω source resistor: sinks at most 7.4 mA | Decided 2026-10-26 (option 1). It survives 16.5 V on the pin indefinitely (Q1 108 °C, limit 120 °C), but it guarantees ≤ 0.8 V only for a fan pull-up ≥ 3.3 kΩ, not the full 5 mA of the spec |
| PWM default | — | 10 kΩ pull-up on PA3: sink on, fan PWM low, at reset | PA3 is the bootloader's USART2_RX probe pin, kept at the UART idle level (pin-map rule). The eFuse is off at reset, so the fan does not run |
| Tach input | — | the stepper home input circuit (10 k pull-up, 10 k series, 6.2 V zener, 10 nF) | Survives 12 V on the pin and reuses parts and checks already on the Base Unit (ST-07) |
| Output clamp | not specified | B5819W (SOD-123, Basic; SS14 in SMA until the package audit of 2026-11-29) from `FAN_VP` to GND, COUT 4.7 µF | Holds the eFuse output above about −0.5 V when cable inductance is cut, as REQ-FP's SS34 clamps do; COUT is the output's ESD measure, as on the Power Outputs |

## Open points

1. **2N7002 datasheet:** stored (`jcet-2n7002-datasheet.pdf`, STRICT-14). It gives no RDS(on) limit below VGS = 5 V, so the calc scales the 5 V maximum (7.5 Ω) by the overdrive over VGS(th) max. With the gate at +3V3 min less the RS drop, that is about 100 Ω, and FN-04 is at 0.68 V of 0.8 V (was 0.54 V with 7.5 Ω). Approved by MartinLaza 2026-10-28; measure the low level at bring-up with the strongest fan pull-up.
2. **Fan PWM pull-up:** the ≥ 3.3 kΩ assumption covers typical fans. Measure the fans you intend to use (PWM pin short-circuit current ≤ 1.6 mA at 5.25 V).
3. **ESD on the fan cable:** the cable leaves the box. The tach series resistor and zener, the 60 V sink and COUT are the only measures. Align them with the #81 approach (PR #87) once it merges.
4. **Cooling effect:** the 2 K/W box resistance with the fan is an estimate (REQ-PB report, 45.5 °C in the design case). The bring-up measurement replaces it.
5. **Intel 4-wire fan specification** (rev 1.3, 2005) is quoted for the PWM frequency and levels but not stored in `hw/datasheets/`.
6. Passive and connector ratings come from the JLCPCB/LCSC listings.
