# IO Expander and EEPROM: layout constraints

`[placement.io_expander]` and `[placement.eeprom]` in `hw/base_unit/board.toml`. Both blocks share the floorplan row `[32, 44, 56, 51]` (#113 R1), which lies inside the J14 link spine's corridor (In2, y 36–56). Status values as in [input_protection.md](input_protection.md).

## Documents

| Part | Role | Document | Layout guidance |
|---|---|---|---|
| TCA6416A (RTW, WQFN-24) | U1901 | TI SCPS194F, Jan 2023, §11; RTW0024B land pattern | Yes: §11.1 list, Fig. 11-1 (PW package); the RTW land pattern shows Ø0.2 mm vias in pad 25 |
| AT24C256C (SOIC-8) | U2001 | Atmel-8568F (01/2015), §2 pin descriptions | None. §2: tie A2–A0 and WP to a known level (GND here) rather than floating |
| 100 nF 0402, 0402 resistors | CVCCI, CVCCP, C1, RINT, RSTG, RSTR, RSP1, RSP2, RPWR | — | None; MCU-07, MCU-30, MCU-47 and the § Placement review apply |

The I2C pull-ups (RSCL, RSDA) are on the MCU sheet (MC-09), so there's nothing on the bus to place in this row.

## Constraints

| ID | Tier | Constraint (source) | Status |
|---|---|---|---|
| IE-1 | T1 | TCA6416A: bypass caps on VCCP (and VCCI) as close to the IC as possible (§11.1; MCU-07 ≤ 3 mm, MCU-30 power pad to the pin) | check: CVCCI.1 → U1901.23 ≤ 2.5 (1.37), CVCCP.1 → U1901.21 ≤ 2.5 (1.96), both facing |
| IE-2 | T1 | AT24C256C VCC bypass at the pin (MCU-07) | check: C1.1 → U2001.8 ≤ 2.5 (1.75), facing |
| IE-3 | T1 | Caps reach the GND plane through ≥ 2 vias a pad (PW-12) | ok: fan-out gives CVCCI, CVCCP and C1 two vias each on pad 2, no short-pad warning |
| IE-4 | T2 | Support parts at their pins, on the pin's side (§ Placement review 1–3) | check: RINT.2 → U1901.22 ≤ 3.5 (3.31), RSTG.2 → .12 ≤ 2.5 (1.18), RSTR.2 → .13 ≤ 2.5 (1.92), RSP1.1 → .16 ≤ 2.0 (1.27), RSP2.1 → .17 ≤ 2.5 (1.96). RINT sits past the bypass caps (INT runs between them), hence 3.5 mm. INT is a slow open-drain line, and item 1's 3 mm list doesn't name pull-ups |
| IE-5 | T2 | A2–A0 and WP to GND, not floating (Atmel §2) | ok: pins 1–4 share one F.Cu GND pour with one via (`straps` zone); WP has its own fan-out via |
| IE-6 | T2 | Fan signal traces out from the IC and avoid right angles (§11.1) | review (#118/#119): the pin sides are arranged so each group leaves towards its destination: P00–P05 up, P06–P12 left, P13–P17 down, MCU side right. TI's "avoid right angles" is met by the 45° bends of GP-30 |
| IE-7 | T1 | I2C: one bus, daisy-chained, not stubbed; bus capacitance within MC-09; rise time (#39, REQ-IO open point 1) (MCU-47) | review: route MCU → EEPROM → expander, about 40–50 mm in all, against the 15 cm `L_TRACE` that `hw/calc/storage_io.py` assumes for the Base Unit. Layout keeps the rise-time estimate conservative. See R1 for the one crossing |
| IE-8 | T1 | Keep the J14 spine above its floor and its equivalent length from growing (#121, PB-10) | ok: see "J14 spine" below |
| IE-9 | T2 | No vias in soldered pads (§ Placement review 8, #174) | ok: pad 25 (EP) has none. Its GND connection is left to routing, see R2 |

## J14 spine

The whole row is inside the J14 corridor, so every GND via here perforates the In2 plane. This layout has 13 vias for the two blocks; the seed placement had 15, and two pads (EP and RSP2) still lacked their vias.

| | main 8314b66 | this layout |
|---|---|---|
| `--check` J14, 1 mm samples | 286.9 mm, narrowest 9.1 oz·mm | 287.0 mm, narrowest 9.2 oz·mm (floor 8.2) |
| Leg 1 (x 32.5–71), 0.1 mm samples, same fill | 236.61 mm | 236.38 mm |
| `spine role link` as printed | 295.2 mm | 292.6 mm |

- The fine-sampled integral is lower: the copper actually got slightly better.
- The 1 mm sampler reads 0.1 mm more: a via's 1.05 mm antipad costs more where it straddles one of the integer-x sample lines.
- The printed link fell by 2.6 mm mainly because of the J14 end-via term (8.3 → 5.5 mm), and that term isn't about this row. `check.transfers()` takes the drill of the first via it finds near Q202 (`near[0]`) for all of them. A different via order made that a 0.3 mm drill instead of a 0.2 mm one, and 0.2/0.3 is exactly 5.5/8.3. With main's end-via term, the comparable link is 295.3 mm.
- PB-10 doesn't depend on the link length (0.1354 W at 292.6, 295.2 and 295.3 mm). The Extension heat case allows up to 584 mm.

## Routing notes

- **R1: one crossing on the I2C bus.** EEPROM pins 5/6 face the MCU (SCL above SDA). The expander's SDA/SCL leave its right side below the bypass caps and run under the EEPROM. With all three ends fixed, one of SCL/SDA has to change layer once near the EEPROM: two vias, about 1 pF. Every arrangement I worked through on paper for this row (expander or EEPROM nearer the MCU, the expander turned 0/90/270°) has one crossing, either on the bus or on RESET/INT. None was built as a variant.
- **R2: EP (pad 25).** The fan-out can't place a via between the pin rows (on main too). A pour can't make the link either: zone clearance cuts the neck between pins 8 and 10. Routing should join pad 25 to pin 9 (GND) on F.Cu, a 0.3 mm stub, or #174 decides on a 0.2 mm via in the pad as the RTW land pattern shows.
- **R3: RESET and INT** leave above and between the bypass caps and go over the EEPROM to the MCU.

## Deviations

None.

## Schematic findings

None. TCA6416A §11.1 mentions a larger capacitor beside the small one on VCCP. The +3V3 bulk sits at Logic Power, and the 100 nF parts are the schematic's (REQ-IO).
