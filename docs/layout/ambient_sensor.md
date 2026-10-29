# Ambient Sensor: layout constraints

`[placement.ambient_sensor]` in `hw/base_unit/board.toml`, block rect [76, 4, 84.5, 15] right of J3 (PJ-242, 2.5 mm TRRS). Status values as in [input_protection.md](input_protection.md).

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
| AS-1 | T1 | ESD array at the connector, in the path jack → USBLC6 → MCU, flow-through (Fig. 18, PW-12, GP-02) | review: UESD turned 180° so its jack-side pins (4 SCL, 5 VDD, 6 SDA) face J3. UESD.4 is 2.33 mm from J3.2 (AMB_SCL), as close as the rect edge (x 76) lets it go. J3 is a root part, so no `near` row can name it |
| AS-2 | T1 | 100 nF at the USBLC6 VBUS pin (Fig. 18) | review: VBUS is AMB_VDD. CAMB (1 µF) sits on that net at RLIM.2, 6.4 mm from UESD.5, because UESD.5 is boxed in between the SCL and SDA pins on the jack side. Same gap as Logic Power S1; no new part asked for |
| AS-3 | T1 | I2C pull-ups at the MCU-side pins, after the current limit (block note) | check: RPSCL.1 → UESD.3 ≤ 2.0, RPSDA.2 → UESD.1 ≤ 2.0 (1.65 each) |
| AS-4 | T1 | Supply switch chain short: QAMB drain → RLIM → AMB_VDD; gate pull-up at the gate | check: RLIM.1 → QAMB.3 ≤ 3.0 (2.26), RGATE.2 → QAMB.1 ≤ 2.5 (1.72) |
| AS-5 | T1 | Hold-up cap on AMB_VDD where it leaves the limit resistor | check: CAMB.1 → RLIM.2 ≤ 3.0 (2.63) |
| AS-6 | T2 | GP-25: passives face their pins | ok: every row is facing |
| AS-7 | T1 | PW-12, PW-50: CAMB to the plane through two vias | fan-out (`[fanout] multi`) |

## Routing notes (#119)

- The jack's pin order (VDD and SCL in the right column, SDA in the left one) and the USBLC6's (VBUS between the two I/O lines) cannot be joined on one layer: AMB_VDD reaches UESD.5 through a via. J3.1G joins the VDD node over the top of the block (y ≈ 4.3, below the LEDs), SCL goes straight across from J3.2, and SDA runs from J3.5 under the jack body.
- The I2C pair leaves the MCU-side pins towards the MCU block below; QAMB and RLIM sit in the way on top, so the pair drops to L4.
