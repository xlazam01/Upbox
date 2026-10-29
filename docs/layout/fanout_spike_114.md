# Fine-pitch fan-out spike (#114)

Can pcbgen's scripted fan-out handle the MCU's LQFP64 and the stepper driver's QFN, and does Freerouting 1.9.0 finish the rest? Part of #108 (ticket 6). Two block tests: [`hw/blocktest/mcu`](../../hw/blocktest/mcu/board.toml) and [`hw/blocktest/stepper`](../../hw/blocktest/stepper/board.toml), both on the Base Unit's rules (JLC 4-layer, 0.15/0.15 mm, 0.45/0.2 mm fan-out vias, 0.3 mm on the 12 V and VMOT classes, L2 GND).

## Result

| | MCU (STM32G0B1, LQFP64 0.5 mm) | Stepper (2 × TMC2209 VQFN-28 0.5 mm, TPS259470L VQFN-HR 2 × 2 mm) |
|---|---|---|
| Board | 72 × 72 mm, 30 parts, 81 nets | 80 × 58 mm, 59 parts, 50 nets |
| Fan-out | 19 vias (0.45/0.2), every cap pad 2 | 75 vias (0.45/0.2), 15 GND pins tied to the exposed pad, 8 stepper-supply vias (0.6/0.3) |
| Freerouting | 100 %: 5 s routing, 13 s optimisation, 44 s with start-up | 100 %: 17 s routing, 3 s optimisation, 46 s with start-up |
| Routed | 272 tracks (1.73 m F.Cu, 0.33 m B.Cu), 15 vias (0.6/0.3) | 345 tracks (0.66 m F.Cu, 0.33 m B.Cu), 26 vias (0.6/0.3) |
| `--check` | DRC and schematic parity clean (silk warnings only), all `near` rows, 0/45/90 | DRC and schematic parity clean, carriers, all `near` rows, 0/45/90 |

Freerouting only routes F.Cu and B.Cu here: a fresh pcbgen board makes In1 and In2 power layers. The Base Unit's inner layers are signal layers, so it may also route there (follow-up below).

To make the escape real, each block test brings every signal pin out to a stand-in header: the MCU's 56 to J3–J12, one row of headers per package side in pin order, and the drivers' coils and home lines to J5 and J6. Before this, the sheets' pins were no-connects in the block tests.

## What the fan-out needed

1. **LQFP64: nothing new.** The existing dogbone (a via past the pin tip, a 0/45/90 stub) fits between 0.5 mm pins with 0.3 mm pads. Pin 9 (VSS) gets its own via. The work was in the placement. A 0402 can't sit in a 0.5 mm pin row, so the three 100 nF caps (VBAT, VREF+, VDD) fan out to a column at 1 mm pitch, 2.6 mm off the pin tips, with the signal pad inwards and the GND pad and vias outwards. The bulk caps and ferrites go in a second column 1.4 mm further out. At 1 mm the two GND vias per cap pad (`multi`) only fit with that gap between the columns. Closer together, CREF2 got 0 of 2.
2. **QFN GND pins: tie them to the exposed pad** (`[fanout] ep_ties = true`, new). The TMC2209 has 8 GND pins (3, 7, 9, 10, 13, 17, 18, 20, with MS1/MS2 strapped low). As dogbones they stood 0.5 mm apart outside the pins, right where STEP, DIR and the coils must escape, and pin 3 got none (on the Base Unit, U1601 failed 6 of 8). TMC2209 §21.2 asks for exactly this: "connect all GND pins under the device" to the die pad. Each tie is a straight track no wider than the pin (0.25 mm) to the pad's edge; the pad's 16 vias reach L2.
3. **Exposed pads with footprint vias count as done.** The `…_ThermalVias` footprint's PTH pads are now recognised, so the fan-out no longer reports "U1601.29 got 0 of 1".
4. **12 V and VMOT pins at 0.5 mm need fixed copper.** Freerouting holds the net class's 0.3 mm everywhere; it never sees the `.kicad_dru` exceptions. Next to a VS pin (0.25 mm from its neighbours) the router therefore can't leave BRA or BRB, and can't reach VS itself at any width. New `[placement] copper` kind `track`: a fixed track from a pad, net taken from the pad, which the router keeps.
   - VS (22, 28): the pin's width (0.25 mm) through the pin row, then 0.4 mm under the sense resistor to the 100 nF.
   - BRA (23), BRB (27): a pin-width stub straight onto the sense resistor's pad (MOT-03: short and straight).

   A custom rule allows 0.15 mm inside the drivers' courtyards, like the Base Unit's TPS259470L rule.

   Pours don't work there. KiCad's 0.5 mm default zone clearance cut the neck to the pin, so the new zone `clearance` option is needed. Even with it, Freerouting doesn't see F.Cu pours on a signal net and routed straight through them, so they filled as two islands.
6. **The fan-out now avoids block-copper tracks.** Before, its vias landed on the new stubs (3 clearance errors). Script tracks from `[placement] copper` are now obstacles for the fan-out vias and their stubs. No existing table has any, so nothing else changes.
5. **The TPS259470L's pours enclosed its side pins.** The Base Unit's IN and VMOT pours reach 0.3 mm from the package's centre line, so EN, FLT, DVDT, ILM and ITIMER sit inside 12 V copper. Freerouting left all of them unrouted. The block test's copy of the table changes three things:
   - The pours stop at the package edge, with a neck the strip's width under the package (`clearance = 0.15`).
   - The side pins get fixed escapes, bent so that GND pin 8 keeps room for its via.
   - FLT gets a via to L4, which is SS deviation D1's route under the VMOT pour.

   This is SS-3's open item, and #119 needs the same change.

## How it converged

The stepper test needed six place-and-route rounds: 20 → 10 → 3 → 2 → 1 → 0 unconnected, each fixed by the items above in turn. The MCU routed fully on the first placement that cleared its courtyards.

## Via counts

| Board | Fan-out vias | Ties | Script vias 0.6/0.3 | Routed vias 0.6/0.3 |
|---|---|---|---|---|
| MCU | 19 | 0 | 0 | 15 |
| Stepper | 75 | 15 | 9 (TPS259470L IN/OUT 8, FLT 1) | 26 |

The drivers' exposed pads add the footprint's 16 × 0.5/0.2 mm vias each.

## For #117 (MCU placement)

- Start from `[placement.mcu]` in the block test: the 100 nF column on pins 6–8 (2.2–2.4 mm pad to pin), bulk and ferrites behind it, the crystal below at pins 10–11, and the pull resistors at the pin side they serve. The seed table on the Base Unit has CVDD2 7 mm and CVBAT 10.5 mm from their pins.
- Leave 1.4 mm between the cap columns for the GND vias.
- **Add a keep-out under the crystal for signals** (MCU-10). Freerouting ran a signal through Y1's courtyard on the block test; it doesn't know the rule.
- The 56 signal pins escape on F.Cu alone in 5 s. Escape doesn't constrain the MCU's position; the decoupling side (left, pins 6–12) does.

## For the Stepper Channel placement

- Set `ep_ties = true` in the Base Unit's `[fanout]` once the Stepper Channel table is redone. That is the only change that alters Base Unit output; see below.
- Use the block test's `[placement.stepper_channel]`: sense resistors vertical above BRA/BRB with the coils (OA1, OB1) between them, VS 100 nF beside the top corners on a VS pour, the charge pump on the left below ENN/OB2, 5VOUT below pin 8, and the coil caps and home protection at the motor connector.
- VS, BRA and BRB need the fixed copper of item 4. VMOT at 1.0 mm (the Base Unit class) can't reach the 0402 CVCP pad either. The block test uses 0.4 mm branches, and #117 still owns the VMOT copper to the drivers (`pending`).
- The coil nets have no net class on the Base Unit, so they route at 0.2 mm, which is short of the ~1.1 A RMS. A coil class (≥ 0.5 mm) would also need a pin-width stub at the QFN, as in item 4.
- The motor connector's pin order must follow the driver's coil pins: OB2 (left side), OB1 and OA1 (top), OA2 (right side). With the stand-in in OA1, OA2, OB1, OB2 order, every coil crossed another, and one never routed.

## Decisions (MartinLaza, 2026-10-29)

- **D1, thermal rule 6: accepted.** The footprint in the frozen schematic (`VQFN-28-1EP_5x5mm_P0.5mm_EP3.7x3.7mm_ThermalVias`) has 16 × 0.2 mm vias on a 1 mm grid, where rule 6 asked for at least 9 × 0.3 mm. That is more barrel (3.2 against 2.7 mm of circumference), and 0.2 mm is #174's low-wicking drill. Rule 6 in `docs/design/thermal-path.md` now allows either.
- **D2, TPS259470L pours: accepted, in a separate PR.** The Base Unit's `[placement.stepper_supply]` gets the block test's copper (item 5) before #119 routes it.
- **`ep_ties` on the Base Unit:** set by the Stepper Channel PR (#193), which owns the driver placement.
- **VMOT at the drivers:** the 1.0 mm class stays for the trunk. The VS pins and CVCP get fixed `track` copper at pin width (#193).
- **Coil net class:** "Coil", 0.5 mm, 1.1 A, IPC-checked, with pin-width stubs at the QFN (#193).
- **Motor connector pinout:** change request #198 (G2 batch #173). Each coil pair goes in one column of the Micro-Fit 2×3, in driver order: 1/4 OB2/OB1, 2/5 OA1/OA2, 3/6 HOME_CONN/GND. Today's pinout puts the B pair diagonally across the connector, so OB1 crosses both A coils.
- **Datasheet name.** The schematic and the footprint are the TMC2209-LA (the TMC2226 is its second source on another footprint, per the sheet note), so the pcb-layout rules for the TMC2209 apply as written.

## What changes for the other boards

`layout.py` keeps the Base Unit and the Power Output block test byte for byte the same (`--place` on both, then `git status`): `ep_ties`, zone `clearance` and `track` copper are all opt-in, and the fan-out only avoids tracks a table declares. The only visible change is in stdout, where the exposed pads with footprint vias no longer print "got 0 of 1". Branches that re-run pcbgen after this merges see the same boards.
