# Ambient Sensor: layout constraints

`[placement.ambient_sensor]` in `hw/base_unit/board.toml`, block rects [79, 4, 84.5, 8.8] and [77.1, 8.8, 84.6, 15], right of J3 and under its tail (Same Sky SJ1-42534-SMT-TR, 2.5 mm TRRS, #194). The SJ1's pads span ±5.75 mm, so J3 moved to x 72.9 (J11's courtyard ends at 66.68), the block 2.8 mm right, and the LEDs D1903/D1901/D1902 2.2/0.5/0.5 mm right. Status values as in [input_protection.md](input_protection.md).

## Documents

| Part | Role | Document | Layout guidance |
|---|---|---|---|
| USBLC6-2SC6 | UESD | ST Doc ID 11265 Rev 5 (as in [logic_power.md](logic_power.md)) | Yes: Fig. 18 only (flow-through lines, part close to the connector, 100 nF at VBUS) |
| AO3401A | QAMB | AOS AO3401A datasheet | None |
| Resistors, capacitor (0402, RLIM 1206) | RGATE, RLIM, RPSDA, RPSCL, CAMB | — | None; §3.7 and GP-25 apply |
| SHT40 (on the cable, not on the board) | — | Sensirion SHT4x datasheet | Not on this board; AN-07/AN-10 apply to the probe head, not here |

## Constraints

| ID | Tier | Constraint (source) | Status |
|---|---|---|---|
| AS-1 | T1 | ESD array at the connector, in the path jack → USBLC6 → MCU, flow-through (Fig. 18, PW-12, GP-02) | review: UESD turned 180° so its jack-side pins (4 SCL, 5 VDD, 6 SDA) face J3. UESD (81.1, 6.6) sits right of J3's ring pads: UESD.6 (AMB_SDA) is 3.1 mm from J3 R1 (#3), UESD.4 (AMB_SCL) 3.2 mm from the right R2 (#4); the two courtyards are 0.1 mm apart. J3 is a root part, so no `near` row can name it |
| AS-2 | T1 | 100 nF at the USBLC6 VBUS pin (Fig. 18) | review: VBUS is AMB_VDD. CAMB (1 µF) sits on that net at RLIM.2, 6.4 mm from UESD.5, because UESD.5 is boxed in between the SCL and SDA pins on the jack side. Same gap as Logic Power S1; no new part asked for |
| AS-3 | T1 | I2C pull-ups at the MCU-side pins, after the current limit (block note) | check: RPSCL.1 → UESD.3 ≤ 2.0, RPSDA.2 → UESD.1 ≤ 2.0 (1.65 each) |
| AS-4 | T1 | Supply switch chain short: QAMB drain → RLIM → AMB_VDD; gate pull-up at the gate | check: RLIM.1 → QAMB.3 ≤ 3.0 (2.26), RGATE.2 → QAMB.1 ≤ 2.5 (1.72) |
| AS-5 | T1 | Hold-up cap on AMB_VDD where it leaves the limit resistor | check: CAMB.1 → RLIM.2 ≤ 3.0 (2.63) |
| AS-6 | T2 | GP-25: passives face their pins | ok: every row is facing |
| AS-7 | T1 | PW-12, PW-50: CAMB to the plane through two vias | fan-out (`[fanout] multi`) |

## Routing notes (#119)

- SJ1-42534 (#194): SDA (R1) and one SCL pad (R2) face UESD on the right; VDD (T) is on the far side of the jack and SCL's second R2 pad too. AMB_VDD reaches UESD.5 and RLIM.2 through a via (under the body or on In2); the two R2 pads join under the body. GND is the rear centre pad (S).
- The pull-ups stand upright at x 83.75 (J2 starts at 84.5), CAMB sits under UESD with pad 1 at RLIM.2, RLIM between RPSDA and Logic Power's TP302.
- The I2C pair leaves the MCU-side pins towards the MCU block below; QAMB and RLIM sit in the way on top, so the pair drops to L4.
