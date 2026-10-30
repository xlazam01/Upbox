# Stepper Supply: layout constraints

`[placement.stepper_supply]` in `hw/base_unit/board.toml`. Audited in #168. Status values as in [input_protection.md](input_protection.md).

## Documents

| Part | Role | Document | Layout guidance |
|---|---|---|---|
| TPS259470L | U1 | TI SLVSFC9C (TPS25947), May 2026, §8.4 | Yes: §8.4.1, §8.4.2 example |

## Constraints

| ID | Tier | Constraint (source) | Status |
|---|---|---|---|
| SS-1 | T1 | ≥ 0.1 µF ceramic closest to IN and GND, with a small loop (§8.4.1) | check: CIN.1 → U.5 ≤ 3 (2.56). Review: the GND side, see SS-3 |
| SS-2 | T1 | Power path short and sized for twice the full-load current (§8.4.1) | ok: the worst draw is 2.8 A (ST-08: 3.96 A minimum trip at 1.414× margin). Twice that, 5.6 A, needs 3.2 mm of 1 oz outer copper by IPC-2221 at 10 K; the IN and VMOT pours are 4 mm, and VMOT also has the L3 island |
| SS-3 | T0 | GND pin to the ground plane at the pin with the shortest trace (§8.4.1) | partly fixed (#114 triage D2): the IN and VMOT pours stop at the package edge (y ±1.35) with a strip-wide neck onto pads 5 and 6, and the side-pin escapes bend away from pin 8, so U701.8 gets its fan-out via 0.77 mm out. Review: U701.2 still gets none, because Stepper Channel 1's C1611 GND via sits at (−2.27, −0.04) from U701, where the block test put pin 2's via (−2.03, −0.22). Recheck when Stepper Channel 1 is re-placed (#193, #117) |
| SS-4 | T1 | A separate quiet ground island, star-connected to power ground (§8.4.1) | deviation D2 |
| SS-5 | T2 | IN and OUT to as much copper as possible on top and bottom, with thermal vias under the device (§8.4.1) | ok: 4 IN vias into the L3 +12V plane, 4 OUT vias into the L3 VMOT island. The per-part check is #112 |
| SS-6 | T1 | RILM, CdVdT, CITIMER and the EN/UVLO resistor close to their pins, other end to GND by the shortest path; ILM node under 50 pF and away from switching signals (§8.4.1) | **fixed in the R1 floorplan (#113):** the strip is 6 mm, so CTMR, RILMA, RILMB and CDVDT sit in a column beside pins 7–10, checks ≤ 2.5 mm (2.12, 1.71, 1.67, 1.88), each with its own GND via. REN and RFLT (left-side pins 1 and 4) stay below the VMOT pour: deviation D1, narrowed. **#114 (triage D2):** pins 1, 4, 7, 9 and 10 leave on fixed escapes in the table, past the package edge, so the router can now leave the side pins (it holds the 12 V classes' 0.3 mm and never sees the .kicad_dru exceptions). FLT drops through a via to L4 at x −2.0 (the block test's −2.6 lands on Stepper Channel 1's C1609 at −3.05) |
| SS-7 | T1 | ≥ 1 µF ceramic between OUT and GND close to the OUT pins; a Schottky for inductive loads; small loop (§8.4.1) | **#172:** check COUT.1 → U.6 ≤ 2.5 (2.46), facing: COUT (C704, 4.7 µF 50 V X7R 1206) stands on the VMOT pour under the package, VMOT pad up, GND pad down with 2 vias. Deviation D3 for the 2.5. The 4 OUT vias moved left of it (2 × 2 at x −1.4/−0.6), REN and RFLT 0.75 mm down (D1 rows: 7.47 and 6.21 mm, max 7.5). No Schottky: the TMC2209 bulk caps absorb the motor energy |
| SS-8 | T2 | GP-25: support parts face their pins | ok: the beside-the-eFuse column has its signal pads on the left, towards the pins; RFLT and REN as in #177 |

## Deviations

Approved by MartinLaza on PR #171, 2026-10-29 (IP D4: option A).

- **D1: REN and RFLT are 6–7 mm from EN and FLT (SS-6).** Narrowed by the R1 floorplan (#113, 2026-10-29): the ILM, dV/dt and timer parts moved beside the eFuse. EN and FLT are on the left-side pins, and the left of the strip is all IN and VMOT pour. They are slow logic lines (a 100 kΩ pull-down and a 10 kΩ pull-up), routed on L4 under L2.
- **D3 (new, #172, for approval): COUT's VMOT pad is 2.46 mm from pin 6, not ≤ 2.0 (SS-7).** Pin 6's pad centre sits 1.5 mm inside the package courtyard and a 1206's pad centre 0.8 mm inside its own, so 2.3 mm is the closest a 1206 gets. The VMOT pour joins the pad to the OUT strip directly; the loop to GND is the cap's two vias into L2.
- **D2: no separate ground island (SS-4).** Same reason as Input Protection D3: one solid L2 GND plane (#80, GP-03, CU-20). The eFuse's GND pins and support parts each take their own via into it.

## Schematic findings (the schematic is frozen, G2)

- **S1 (closed by #172):** no ceramic on VMOT at the eFuse. VMOT's ceramics are the drivers' 100 nF and their 2 × 100 µF electrolytics, in the Stepper Channel blocks. The datasheet asks for ≥ 1 µF ceramic at OUT. Added as COUT (C29823, 4.7 µF 50 V X7R 1206: ≥ 2.96 µF after tolerance and DC bias, ST-08) and checked under SS-7. A Schottky from OUT to GND is optional for the TMC2209 load, whose bulk caps absorb the motor energy.
