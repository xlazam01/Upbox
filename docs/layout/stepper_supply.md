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
| SS-3 | T0 | GND pin to the ground plane at the pin with the shortest trace (§8.4.1) | review: fan-out finds no via room at U701.2 and U701.8, because the strip is all IN and VMOT copper. Routing (#119) must give each GND pin a via within about 1 mm, in a gap cut into the pour |
| SS-4 | T1 | A separate quiet ground island, star-connected to power ground (§8.4.1) | deviation D2 |
| SS-5 | T2 | IN and OUT to as much copper as possible on top and bottom, with thermal vias under the device (§8.4.1) | ok: 4 IN vias into the L3 +12V plane, 4 OUT vias into the L3 VMOT island. The per-part check is #112 |
| SS-6 | T1 | RILM, CdVdT, CITIMER and the EN/UVLO resistor close to their pins, other end to GND by the shortest path; ILM node under 50 pF and away from switching signals (§8.4.1) | deviation D1, with new checks: RILMA/B → U.9 ≤ 8.5 (7.81, 7.44), CDVDT → U.7 ≤ 8.5 (7.84), CTMR → U.10 ≤ 9.5 (9.28), REN → U.1 ≤ 7.5 (6.73) |
| SS-7 | T1 | ≥ 1 µF ceramic between OUT and GND close to the OUT pins; a Schottky for inductive loads; small loop (§8.4.1) | schematic finding S1 |
| SS-8 | T2 | GP-25: support parts face their pins | **#177:** RILMA, CDVDT and RFLT turned 180°; new check RFLT.2 → U.4 ≤ 7.5 (5.48). The SS-6 figures are now RILMA 7.55, CDVDT 7.63 |

## Deviations

Approved by MartinLaza on PR #171, 2026-10-29 (IP D4: option A).

- **D1: support parts are 7–9 mm from their pins (SS-6).**
  - **Why:** the approved floorplan gives this block a 4 mm strip (#113). Its full width is IN pour above the eFuse and VMOT pour below it, at the 4 mm the Motor carrier needs (#115). So the support parts sit just below the VMOT pour.
  - **Routing:** the traces go on L4, under the L2 GND plane, away from VMOT on L1 and L3.
  - **Why that's acceptable:** 9 mm of 0.15 mm track over a plane is about 1 pF [INFERENCE], far under the 50 pF ILM limit. VMOT is a DC rail and not a switch node.
- **D2: no separate ground island (SS-4).** Same reason as Input Protection D3: one solid L2 GND plane (#80, GP-03, CU-20). The eFuse's GND pins and support parts each take their own via into it.

## Schematic findings (the schematic is frozen, G2)

- **S1:** no ceramic on VMOT at the eFuse. VMOT's ceramics are the drivers' 100 nF and their 2 × 100 µF electrolytics, in the Stepper Channel blocks, which aren't placed yet (#117). The datasheet asks for ≥ 1 µF ceramic at OUT. A Schottky from OUT to GND is optional for the TMC2209 load, whose bulk caps absorb the motor energy.
