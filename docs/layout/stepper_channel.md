# Stepper Channel: layout constraints

`[placement.stepper_channel]` (Stepper Channel 1, J11, rect [51.5, 13, 65, 44]) and `[placement.stepper_channel_2]` (Stepper Channel 2, J12, rect [62, 80, 84.5, 104]) in `hw/base_unit/board.toml`. Channel 2 extends Channel 1's table with block rotation 180°, so both drivers have the same neighbourhood; only the bulk capacitors and the VMOT copper differ. Status values as in [input_protection.md](input_protection.md).

The board's part is the **TMC2209-LA-T** (QFN-28 5 × 5, footprint `VQFN-28-1EP_5x5mm_P0.5mm_EP3.7x3.7mm_ThermalVias`). The TMC2226-SA-T (HTSSOP-28) in `hw/parts.toml` is only a second source on another footprint, so the pin names below are the TMC2209's.

## Documents

| Part | Role | Document | Layout guidance |
|---|---|---|---|
| TMC2209-LA-T | U1 | Trinamic TMC2209 datasheet Rev 1.03 (2019-06-26), `hw/datasheets/trinamic-tmc2209-datasheet.pdf`: §3.1 basic layout hints, §3.5 high motor current, Table 20.1, §21.1–21.4 | Yes: §21 text, and the §21.4 layout example (TMC2208-EVAL excerpt: motor side faces the connector, bulk caps beside it, die-pad vias) |
| 0.1 Ω 0805 0.5 W | RSA, RSB | Datasheet of the listed part | None; §21.2 places them |
| 100 µF 35 V electrolytic | CVS1, CVS4 | Datasheet of the listed part | None; §21.3 places them |
| X7R/X5R ceramics | CVS2, CVS3, C5V1, C5V2, CIO, CCP, CVCP, CMA1-CMB2, CH | — | None; §21.3, Fig. 3.1 and Fig. 3.4 place them |
| PESD24VS1UL | DHE | Nexperia datasheet | None |
| 3.3 V zener (SOD-123) | DH | Datasheet of the listed part | None |

## Constraints

Pins: top row 28 VS, 27 BRB, 26 OB1, 25 NC, 24 OA1, 23 BRA, 22 VS (facing the connector); left 1 OB2 … 7 SPREAD; bottom 8 5VOUT … 14 PDN_UART; right 15 VCC_IO … 21 OA2. Distances are from `--check` (ST1; ST2 is the same table).

| ID | Tier | Constraint (source) | Status |
|---|---|---|---|
| SC-1 | T0 | Exposed die pad to the GND plane with a reasonable number of solid thermal vias; solid GND plane under it (§21.1). #80 rule 6: ≥ 9 × 0.3 mm vias to L2, top GND pour round the driver | deviation D1 (16 × 0.2 mm footprint vias). The top pour is the F.Cu `GND` zone round the bulk caps (ST1) or between driver and the L4 bar (ST2); L4 has a 5.2 × 6 mm GND island under each pad (`GND heat`) |
| SC-2 | T0 | All GND pins to the common GND area under the device; the plane below the die pad is the star point (§21.2) | ok: `[fanout] ep_ties` (#114) ties every GND pin to the exposed pad under the package instead of a dogbone via; DRC shows no GND pin of either driver unconnected |
| SC-3 | T0 | Sense resistors close to the IC, each with its own via(s) to the GND plane, no shared GND trace or vias; no other current on their connections (§21.2, MOT-02/03/10) | check: RSB.1 → U.27, RSA.1 → U.23 ≤ 5.5 (5.30 each), mirror-symmetric about the driver's centreline, pad 1 towards its pin, pad 2 with its own fan-out via. Each line is a fixed track at the pin's width (0.25 mm), straight up from the pin and onto the pad (`BRA to RSA`, `BRB to RSB`). Longer than the datasheet's "close": deviation D3 |
| SC-4 | T0 | 5VOUT 2.2-4.7 µF as close as possible to the pin, GND straight to the die pad or nearest GND pin, not shared (§21.3) | check: C5V1.1 → U.8 ≤ 2.0 (1.74), C5V2.1 → U.8 ≤ 2.5 (2.19). C5V1's GND pad has its own two fan-out vias into L2 under the pad (the star point) |
| SC-5 | T0 | VS: electrolytic ≥ 47 µF plus a ceramic, close to the device (§21.3); MOT-04: ≥ 100 µF near the driver | check: CVS3.1 → U.28 and CVS2.1 → U.22 ≤ 2.0 (1.75): a 100 nF at each VS pin, its VMOT side on the pin. Bulk: CVS1 11.6 mm, CVS4 19.0 mm from U.22 on ST1 (15.8 and 9.5 on ST2): deviation D2 |
| SC-6 | T0 | Charge pump: 22 nF CPO-CPI, 100 nF VCP-VS (Fig. 3.1, MOT-05) | check: CCP.1 → U.4 ≤ 1.5 (1.28), CVCP.2 → U.6 ≤ 2.0 (1.83); CVCP's VS pad has its own VMOT island and a fixed 0.4 mm track to its via on the L4 feed |
| SC-7 | T1 | VCC_IO 100 nF at the pin (MOT-05) | check: CIO.1 → U.15 ≤ 2.0 (1.50) |
| SC-8 | T1 | Motor outputs have a high dV/dt: keep them away from high-impedance signals (§21.3); motor side towards the connector (§21.4 example, MOT-11, placement review 12) | ok: the top row faces J11 (J12), and the logic pins (right and bottom) face away. Straight-line pin → connector-pin distances ST1: OB2 10.9, OA1 13.4, OB1 13.5, OA2 14.1 mm; ST2: 13.1, 14.5, 16.6, 15.6 mm. Each coil pin has a fixed 0.35 mm stub out of the pin row; routing plan in R2 |
| SC-9 | T2 | Output ESD 470 pF per coil line and the home clamp next to the motor connector (Fig. 3.4, #81) | review: CMA1, CMB1, CMB2, CMA2 and DHE sit in the strip between the sense resistors and J11 (J12), within 1 mm of the connector courtyard. Their rows to the driver pins are `face = false` (the cap sits on the line, not at the pin) |
| SC-10 | T2 | Thermal at ≥ 1.4 A RMS; Rds(on) rises with temperature (§3.5, MOT-07). #80 rule 6: drivers not next to each other or the switch row | ok: the drivers are 72 mm apart. ST1 is 13.6 mm from PO3's BTS7008, as far as the rect allows: deviation D4. RthJA: review item 13 below |
| SC-11 | T1 | VMOT carrier for 4.0 A (the TPS259470L limit), vias ≤ 1 A each (CUR-07/08, placement review 7) | ok: see VMOT below |

### VMOT, Stepper Supply to both drivers (#117)

- **ST1:** U701's F.Cu VMOT pour (x 65-69, y 27.3-32) runs straight into the F.Cu `VMOT caps` column (x 60.3-65.5, y 28.5-41) under the two 100 µF + pads. It is 3.5 mm of overlap wide, against 2.03 mm for 4 A by IPC-2221.
- **L4 bar:** the `VMOT bar` (x 54-69, y 27.5-30) sits under U701's four existing VMOT vias and the column's four vias. Two `VMOT feed` columns run up it either side of the driver to the VS corner islands, each with two vias.
- **ST2:** the L4 `VMOT strip` (x 62.5-65, 2.5 mm, y 27.5-92.7) runs down to Stepper Channel 2's bar and feeds, and to the two 100 µF + pads (F.Cu islands with 3 and 2 vias). The strip is on L4, so it doesn't touch the L3 +12V plane or the J14 link.
- **Via current:** U701's four vias carry what goes to L4 (≤ 4 A: 1 A each); the caps column has four. Each VS pin has two vias: at the 4 A limit through one driver, ≤ 1 A each.
- **Carrier check:** the Motor class no longer has `pending`; every VMOT zone holds 5/5 pads.
- **At the pins (#114):** each VS pin has a fixed track, 0.25 mm through the pin row, then 0.4 mm onto its 100 nF. The corner islands keep a 0.15 mm zone clearance, so their fill reaches the pin between its 0.5 mm-pitch neighbours. A custom rule allows 0.15 mm inside the TMC2209 courtyards, as on the #196 block test.
- **Logic pin escapes (#119, deviation approved by MartinLaza 2026-11-08):** the L4 feed R column and the GND heat spreader left no via site for the logic pins (MCU nets stayed open on every routed variant). Feed R steps out to x 3.85 beside pins 15-19 (y -1.2 to 2.2), leaving 1.55 mm for one VS pin's ≤ 2 A (IPC-2221 ~0.8 mm, 1 oz outer); the heat spreader stops at y 2.75 under pins 11-14 (x -0.45 to 1.95), 1.6 of 31.2 mm², outside the exposed pad, so RthJA (rule 13) is taken as unchanged. The escape vias sit in the step and the strip and cross under the feed on L3. Applies to both channels (Channel 2 inherits these rects).
- **L4 feeds:** the feed columns overlap the bar by 1 mm, and the left one is 3.4 mm wide (x -6.6 to -3.2 from the driver), so C5V1's GND fan-out vias can't cut it. DRC shows no VMOT item unconnected on either channel.

### Placement review 13: thermal translated to this stack

- **The datasheet figure:** RthJA = 30 K/W (Table 20.1) is for a JEDEC 2s2p board with 35 µm (1 oz) inner planes. ST-03 uses it: TJ at the 1.1 A cap is 99.2 °C against 100 °C, so the target is **RthJA ≤ 30.5 K/W**.
- **The path here:**
  - 16 × 0.2 mm die-pad vias into L2 GND, which is 0.5 oz, half the JEDEC plane;
  - a 1 oz L4 GND island under the pad (5.2 × 6 mm);
  - the top GND pour beside the driver (ST1 8 × 15 mm; ST2 8 × 2.8 mm, smaller because the J14 window forbids vias right of x 76).
- **Not demonstrated:** with thinner inner copper the real RthJA is likely above 30 K/W, so continuous running at 1.1 A would reach the overtemperature prewarning.
- **What covers it:** firmware already moves one motor at a time, for at most 3 minutes at the cap (PB-08), and acts on the prewarning. Open item R3.

## Deviations

Approved by MartinLaza on PR #193, 2026-10-29 (D1-D4; the thermal risk is accepted and measured at bring-up, R3).

- **D1: 16 × 0.2 mm die-pad vias instead of ≥ 9 × 0.3 mm (#80 rule 6, SC-1).** These are the footprint's own vias, 4 × 4 at 1 mm.
  - Barrel copper: 16 × π × 0.2 = 10.1 mm of barrel circumference, against 8.5 mm for 9 × 0.3, so more plated copper for heat.
  - Wicking: 0.2 mm is #174's low-wicking option 2 for vias in a soldered pad. Adding 0.3 mm vias between them would raise the risk.
- **D2: bulk capacitors 9.5-19 mm from a VS pin (SC-5).** The rect is 13.5 mm wide and the two 6.3 mm electrolytics (9.5 × 7.2 mm courtyards) can't stand beside the driver. They go on the VMOT copper below it (ST1) or beside it (ST2). A 100 nF X7R at each VS pin, 1.75 mm away, takes the chopper edges; the bulk sees a 4.7 mm-wide F.Cu path plus the L4 bar.
- **D3: Kelvin sense lines 5.3 mm (SC-3).** The VS ceramics take the pin-side spot at each top corner, so the sense resistors sit one row further up. Their lines are straight, mirror-symmetric, and share nothing with other GND current: each resistor has its own via.
- **D4: ST1 is 13.6 mm from PO3, not further (SC-10, #80 rule 6).**
  - The driver is at the rect's right limit: the OA2 line has to pass between the VS22 vias and U701's IN pour at x 65.
  - Moving ST1 5 mm lower (`pcbgen --variant`, below) gains only 2.2 mm of distance and costs too much: CVS4 leaves the rect and overlaps a courtyard, and the J14 link grows to 298.1 mm, over the 298 mm PB-10 margin.

## Variants

| Variant | ST1 U1 | To PO3 | Spine in / link (mm) | DRC | Result |
|---|---|---|---|---|---|
| A (committed) | (59.5, 23.5) | 13.6 mm | 69.9 / 296.5 (clean Rev2 run: 69.9 / 296.5) | unconnected only | passes |
| ST1 5 mm lower | (59.5, 28.5) | 15.8 mm | 69.9 / 298.1 | 1 courtyard overlap; CVS4 out of the rect | over the link margin |

A low driver with the bulk caps above it was drawn by hand and not run: the VS/Kelvin fan-out, four coil lines and two 9.5 mm caps don't fit in the 13.5 mm width above the driver, and the coil lines would need L4 for 17 mm.

## Open items (routing, #114, #119)

- **R1, fine-pitch fan-out (#114): done.** The VS, BRA/BRB, CVCP and coil-pin tracks, `ep_ties`, and the 0.15 mm island clearance are in the tables (see the VMOT section and SC-2/3/6/8).
- **R2, coil routing:**
  - **Pinout (#198, 2026-10-30):** J11/J12 now use the pinout of the earlier UpBox boards: 1 GND, 2 OB2, 3 OA2 (outer row), 4 HOME, 5 OB1, 6 OA1 (inner row). Each coil pair sits in one column, B in the middle and A on the right, which matches the driver's order along its top edge (OB2, OB1, OA1, OA2). No coil line crosses the other pair. Within a pair, the outer-row line (OB2 to pin 2, OA2 to pin 3) passes beside its inner-row pin. HOME is in the left column, on the home clamp's side. The 470 pF caps moved under their columns: CMB2/CMB1 under pins 2/5, CMA1/CMA2 under pins 3/6, right of RSA's courtyard. Ratsnest −15 mm and 6 fewer crossings board-wide.
  - J12 is turned 180° with the same pinout, so a motor cable fits either channel and the earlier boxes.
  - The `Coil` net class (track 0.5 mm, 1.1 A RMS, IPC-2221 0.34 mm) sizes the coil tracks, so `--check` fails a thin one. The pin stubs are 0.35 mm, the class's IPC-2221 minimum, with 0.2 mm to the neighbouring pad.
- **R3, RthJA:** measure TJ at bring-up at 1.1 A, or lower the run cap if it reaches the prewarning (ST-03).

## Schematic findings

None. Every datasheet part (Fig. 3.1, 3.4, §21.3) is on the sheet.
