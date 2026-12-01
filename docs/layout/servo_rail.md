# Servo Rail: layout constraints

`[placement.servo_rail]` in `hw/base_unit/board.toml`. Floorplan Rev2 rects (#192): A [56, 64, 84.5, 80], B [84.5, 85, 96.5, 104], C [91.2, 56, 96.5, 85], D [56, 80, 62, 94]. The output goes to J13.

**ADR 0013 (#236, 2026-11-24): no buck any more.** The shared eFuse U2 is the anchor and keeps its R3 place and its OUT copper to J13.2; its old IN pour (the buck rail) now carries +12V_IN with four vias into the In2 plane. The SERVO_OUT clamp (RSM, RPU, DZ, RSC) moved into the freed buck area because the 1206 RSC (1.2 kΩ, FP-12) did not fit beside D902, D903 and H2; the bus line goes on L4 down the column SERVO_OUT used before into the J13.4 run. The Servo V+ divider moved to the Light Output (it now reads pin 3). Everything below describes the buck and is kept as history. The layout of record is `hw/base_unit_hand`; `[placement.servo_rail]` mirrors it (anchor U2 at (88.5, 88.8)).

**eFuse copper at the trip current (2026-11-30, hand board U902).** The pin 2 worst draw is 3.13 A since ADR 0013 (servo stall +10 % plus the LED full scale, REQ-FP FP-05), and the eFuse passes up to 4.84 A before it trips. A DC solve with `hw/tools/copper` (0.1 mm grid, 4.84 A into U902.5 and out of U902.6 to J13.2) showed two weak spots, fixed on the hand board:

- **IN:** the 4 +12V_IN vias sat 2.8–3.8 mm from pad 5's end, and the current crowded into about 1 mm of the F.Cu strip. Three more vias (0.6/0.3 mm) now sit at pad 5's top end, at (124.9, 122.5), (124.9, 123.3) and (125.7, 123.35). Copper loss from the vias to the pad falls from 39.5 to 21.9 mW at 4.84 A.
- **OUT:** the run to J13.2 was a single 2.4 mm F.Cu strip. B.Cu under it carries Light+ to J13.3, so the In2 Servo V+ island now runs under the strip down to J13.2's barrel, as rectangles: x 122.6–124.4 to y 140.6, then x 119.3–124.0 from y 140.3 to y 147.6. The left edge sits at 122.6, not at the F.Cu edge (122.0), because the F.Cu edge left the +12V plane 0.08 mm wide beside the HOME_CONN2, GND and +3V3 vias at x 121.2–121.6. Two more F.Cu↔In2 vias at (125.2, 128.4) and (126.2, 128.4) make 4 OUT vias. Loss along the run falls from 100 to 68 mW at 4.84 A; the F.Cu current density falls from 2.41 to 1.67 A/mm and the drop to J13.2 from 27.8 to 19.9 mV.

The pad-end necks onto the 0.3 mm IN and OUT bars are part of the package: they are 0.2–0.4 mm long and warm by less than 1 K, even at 2 × ILIM during the blanking time. DRC is unchanged by the fix (same violations as before, none new).

**Floorplan R3 (#119, 2026-11-12).** The sections below describe Rev2 and are kept as history where they name rects A–D, J14 or the rail column. What changed:

- Rects are now [77.2, 59.9, 84.5, 86.2] (buck column), [84.5, 56.3, 96.5, 98.4] (right strip) and [84.5, 98.4, 89.5, 105.5] (beside H2). U1 is at (80.0, 72.0); the column's internal offsets, PH pours and `near` rows are unchanged.
- Right strip, top to bottom: COUT1 where H3 was, L1, COUT2, the eFuse cluster (moved 8.7 mm up as one piece), the signal clamp row, then H2's keep-out [89.5, 98.4, 96.5, 105.4] with the sense divider and DSE left of it.
- The rail is F.Cu only: COUT1 +, L1 pin 2, down the right edge, west under L1 into COUT2 + and straight into the eFuse IN strip. The B.Cu rail column and its vias are gone, so L4 keeps x 84.6–86.5 free for Light+ from y 49 to y 106. Deviation D3 no longer applies.
- SR-5: COUT1.1 → L1.2 is 9.85 mm between centres (row limit raised from 7.5 to 10.5); the pad edges are 6.6 mm apart on the rail strip. COUT2.1 → U2.5 is within its 8.5 mm.
- D1's GND pour is 26 mm² with 6 vias (was 48 mm², 9 vias): it ends above Stepper Channel 2's CH. Thermal-path rule 9 asks for 5 × 5 mm.
- The Servo V+ strip to J13.2 is 8.7 mm longer (narrowest 2.00 mm against 1.37 mm).
- RVS1 has `face = false`: it taps the Servo V+ strip beside it.
- DSE's GND pad has its own pour and two vias, since CEO moved up with the eFuse.2 (Flat Panel Port, Micro-Fit 2x2 at (88.3, 109.9): 1 GND, 2 Servo V+, 3 Light+, 4 servo signal). Status values as in [input_protection.md](input_protection.md).

![before and after](img/servo_rail_before_after.png)

## Documents

| Part | Role | Document | Layout guidance |
|---|---|---|---|
| TPS5430DDA | U1 | TI SLVS632L, Apr 2026, §7.4, DDA0008J land pattern | Yes: §7.4.1 list, Fig. 7-12 layout |
| TPS259470L | U2 | TI SLVSFC9C (TPS25947), May 2026, §8.4 (as [stepper_supply.md](stepper_supply.md)) | Yes: §8.4.1 list |
| SS34 | D1 (catch), DOUT (OUT clamp) | MDD SS32–SS3200 Rev 2024A5, `hw/datasheets/mdd-ss34-datasheet.pdf` | Thermal only: the ratings are for 5.0 × 5.0 mm copper pads (note 2). SLVS632L §7.4.1 places D1; SLVSFC9C §8.4.1 places DOUT |
| 15 µH 6 A (BMRF00101040) | L1 | Chilisin datasheet | None; SLVS632L §7.4.1 places it at PH |
| 220 µF 35 V polymer, CP_Elec_8x10 | COUT1, COUT2 | Listed part | None; SLVS632L §7.4.1 sets the PH–L–COUT–GND loop |
| 4.7 µF 50 V X7R 1206 | CIN1, CIN2, CEO | Generic | None; SLVS632L (CIN) and SLVSFC9C (CEO) place them |
| PESD24VS1UL | DSE | Nexperia product data sheet, 2 May 2024, `hw/datasheets/nexperia-pesd24vs1ul-datasheet.pdf` | Yes: "Circuit board layout and protection device placement", item 1: as close to the connector as possible |
| 2N7002 | QSELA, QSELB | JCET datasheet | None |
| 3.3 V zener (SOD-123) | DZ | Datasheet of the listed part | None |

## Constraints

| ID | Tier | Constraint (source) | Status |
|---|---|---|---|
| SR-1 | T1 | Low-ESR ceramic (≥ 4.7 µF) at VIN with a small loop CIN–VIN–GND; extend the top ground from under the device next to VIN (SLVS632L §7.4.1) | check: CIN1.1 → U1.7 ≤ 3.5 (3.08). U1 is turned 270° so VIN faces down into rect D, CIN1 straight under it. Review: CIN1's GND pad returns through its 2 vias into L2 right under it; the top GND pour covers the DAP and pin 6 but cannot reach CIN1.2 (D1 sits between). U1.7 gets no fan-out via (no room between pins 6 and 8); routing joins it to CIN1.1 with a short wide track |
| SR-2 | T2 | Top-layer GND area under the IC, vias to the inner ground plane; more vias at the GND side of the input and output caps (SLVS632L §7.4.1) | ok: `GND DAP` pour round the DAP and pin 6; the footprint's 8 DAP vias into L2; caps get 2–3 fan-out vias a pad, D1/CIN2 GND sit on a pour with 9 vias |
| SR-3 | T1 | PH to the inductor, catch diode and boot cap; inductor very close to PH; PH copper small (SLVS632L §7.4.1) | check: L1.1 → U1.8 ≤ 5.5 (5.13 pad centre to pad centre, about 1.7 mm edge to edge), D1.1 → U1.8 ≤ 3.5 (2.80; the cathode pad is 0.7 mm below pin 8). The `PH` pours join pin 8, L1.1 and the D1 cathode and stop there |
| SR-4 | T1 | Boot cap close to the IC, short traces (SLVS632L §7.4.1) | check: CBOOT.2 → U1.1 ≤ 2.0 (1.73). Its PH pad is about 2 mm from the PH pour over L1.1 (routing) |
| SR-5 | T1 | Small PH–L–COUT–GND loop (SLVS632L §7.4.1) | check: COUT1.1 → L1.2 ≤ 7.5 (7.36 centres; the `rail` pour joins the pads, 3.5 mm apart). COUT1's GND pad has 3 vias. COUT2 is in rect B: deviation D2 |
| SR-6 | T1 | VSENSE divider at VSENSE, kept away from PH; the top end from VOUT under the output cap or on another layer (SLVS632L §7.4.1) | check: RFB2, RFB1, RSELA, RSELB ≤ 2.5–3.5 of U1.4 (1.63, 1.76, 2.44, 3.36), all facing; the ladder and the select FETs sit above pin 4, the far corner from PH. Routing: RFB1.1 from COUT1 + on L4 |
| SR-7 | T2 | TPS5430 PowerPAD soldered with thermal vias into the GND planes, as on the EVM (thermal-path rule 8) | ok: 8 footprint vias (0.3 mm) in the DAP into L2, plus the top pour. U1 sits at x 56–61.6, outside the J14 spine window (x 66–86), so the vias don't cut the link. See SR-13 and deviation D6 |
| SR-8 | T2 | 5 × 5 mm copper on each SS34 pad (thermal-path rule 9; MDD note 2) | anode: ok, a 3.5 × 9.5 mm GND pour plus CIN2's pad on 2.5 × 5.8 mm, 9 vias into L2. Cathode (PH): deviation D1 |
| EF-1 | T1 | ≥ 0.1 µF ceramic closest to IN and GND, small loop (SLVSFC9C §8.4.1) | check: CEF.1 → U2.5 ≤ 3.0 (2.58), pad 1 above the IN strip's top end |
| EF-2 | T1 | Power path short and sized for twice the full-load current (§8.4.1) | deviation D7 (hand board, 2026-11-30): the full load is 3.13 A (ADR 0013), so twice is 6.3 A, about 3.9 mm of 1 oz outer copper at 10 K. The OUT run is 2.4 mm of F.Cu plus the In2 island under it (about 2.9 mm of outer copper by current density): about 3 K above the board at 3.13 A and 9 K at the 4.84 A trip maximum (IPC-2221). IN: 7 vias into the In2 plane, 3 of them 0.6–1.6 mm from pad 5's end. History: the generated board was checked at 1.5 A continuous (the `ServoOut` carrier, 1.45 mm against 1.37 mm) |
| EF-3 | T0 | GND pin to the plane at the pin, shortest trace (§8.4.1) | ok: U2.8 gets its fan-out via between U2 and the right column |
| EF-4 | T1 | Separate quiet ground island, star-connected (§8.4.1) | deviation D4 |
| EF-5 | T2 | IN and OUT on as much copper as possible, thermal vias under the device (§8.4.1; thermal-path rule 11: 8 vias) | ok: on the hand board, 7 vias on IN into the L3 +12V plane (3 at pad 5's end since 2026-11-30) and 4 on OUT into the L3 Servo V+ island, beside the package: deviation D5 |
| EF-6 | T1 | RILM, CdVdT, CITIMER and the EN, OVLO resistors close to their pins, other end to GND short (§8.4.1) | check: the Stepper Supply column on the right (CTMR 1.83, RILMA 1.59, RILMB 1.95, CDVDT 2.11, all ≤ 2.5), REN 1.59, ROV2 1.73, RFLT 1.80 on the left (≤ 2.0), ROV1 2.55 (≤ 3.5). The right column's GND pads share one strip with 2 vias |
| EF-7 | T1 | ≥ 1 µF ceramic at OUT, Schottky for an inductive load, small loop (§8.4.1) | check: CEO.1 → U2.6 ≤ 3.0 (2.44, right under the OUT strip), DOUT.1 → U2.6 ≤ 6.5 (5.82) on the same pour |
| SG-1 | T1 | Signal ESD clamp as close to the connector as possible (PESD24VS1UL datasheet; #81) | ok: DSE sits above the J13.4 / J13.3 gap, signal pad 2.5 mm above J13.4's pad; the track runs straight down the gap into J13.4. GND pad on a pour with CEO's GND and 2 vias |
| SG-2 | T2 | Clamp node parts at the zener (REQ-FP FP-12) | check: RSC, RSM, RPU ≤ 2.5 of DZ.1 (1.85, 1.69, 2.04) in rect C |
| SN-1 | T2 | Servo V+ sense filter at the divider tap | check: CVS.1 → RVS2.1 ≤ 2.0 (1.20). The divider is in rect C, 24 mm from U2.6 (100 kΩ, no current) |
| GP-25 | T2 | Passives face their pins | ok: every row faces |
| PB | T1 | Spine lengths (PB-10, about 7 mW headroom) | ok: J14 sampled section 290.9 mm, as before. The role totals read 72.2 / 299.2 on this rebuild (69.9 / 296.5 before): `check.transfers()` takes the first via's drill for every via at an end, and the first via at Q202 and C207 is now a 0.2 mm fan-out via instead of a 0.3 mm one. Same vias, same copper; PB-10 still passes |

## Placement review (pcb-layout, items 1–13)

1. Every passive on an IC pin has a `near` row: no `warn near` for this block.
2. All rows face their pin; no `face = false`.
3. Support parts sit on their pin's side: the VSENSE ladder above pin 4; the eFuse's EN/OVLO/FLT column on its left pins, ILM/dV/dt/timer on its right.
4. Sensitive nodes: VSENSE at the far corner from PH; the OVLO divider at pin 2; ILM, timer and dV/dt at 1.6–2.1 mm. None sits in a power pour.
5. Sense ICs: none in this block (no INA226, #126).
6. Protection decoupling at the clamped node: DSE on the J13.4 line at the connector; CEO and DOUT on the Servo V+ pour that runs to J13.2; DZ at the clamp node.
7. Layer changes: the rail's B.Cu half has 4 vias at the A end and 2 at the B end (≤ 1 A each). Spine unchanged; `pytest hw/calc/tests` passes.
8. Vias in soldered pads: U1's DAP vias (deviation D6).
9. Tracks: only fan-out so far; `--check` reports no off-angle track.
10. Caps and diodes reach the plane through ≥ 2 vias a pad: fan-out for most; the pads on pours share the pour's vias (D1 9, ESD 2, right column 2).
11. Schematic gaps: none found.
12. The block faces its connector: U2's OUT strip end points down at J13. The Servo V+ copper runs from it down the left of rect B, past J13.4 on its left, into J13.2. U2.6 to J13.2 is 12.9 mm centre to centre.
13. Thermal rules on this stackup: see SR-13 below.

### SR-13: thermal figures on this board

- **TPS5430 (45 K/W, the TPS5430EVM; SLVS632L §5.4 note 3).** 132 °C at 3 A sustained against 135 °C shutdown, 79 °C at 1.5 A continuous (firmware ends a stall after 10 s). The EVM's layer count and copper are [VERIFY] (its user's guide is not in `hw/datasheets`). This board gives the DAP 8 vias into a solid L2 GND plane, plus top GND round the package. Bring-up measures it, as #80 says.
- **SS34 D1 (70 K/W on 5 × 5 mm pads, a board without planes).** 0.58 W at 1.5 A, 91 °C against 100 °C. Here the anode pad sits on more than 25 mm² of top GND with 9 vias into L2, a better path than the note's bare pad. The cathode is the PH node (D1).
- **TPS259470L U2 (41.7 K/W, 4-layer with 8 vias, SLVSFC9C §6.4).** 0.44 W at the 3.13 A worst draw (RON 45 mΩ max), 68 °C. The vias here sit beside the package (D5); even at twice the figure the junction stays at 87 °C against 100 °C. At the 4.84 A trip maximum, 1.05 W: 94 °C at the datasheet figure. The servo ends its own stalls within 2 s (REQ-FP FP-05). Bring-up measures it.

## Deviations (for MartinLaza's approval)

- **D1: the D1 cathode is not on 5 × 5 mm of copper (SR-8, thermal-path rule 9).** It is the PH switch node, which SLVS632L §7.4.1 says to keep small (the datasheet wins, pcb-layout precedence). The PH copper is L1.1's pad plus about 20 mm². The anode side has the full area.
- **D2: COUT2 sits in rect B, about 15 mm of rail from L1 (SR-5).** Rect A is one row, U1 | L1 | COUT1, 28.1 of its 28.5 mm. COUT1 carries the switching loop; COUT2 is bulk on the rail where it reaches the eFuse.
- **D3: rail copper between rects A and B.** The rects don't touch, so the rail runs down the free column left of J14 (x 84.5–85.55, y 75–88), on F.Cu and B.Cu. No parts there. The J13 path also takes Servo V+ copper at x 81.8–84.6, y 104–111.
- **D4: no separate eFuse ground island (EF-4).** As Stepper Supply D2 and Fan Output D1: one solid L2 GND plane (#80, GP-03). U2.8 and the support parts each take their own via.
- **D5: the eFuse's 8 thermal vias are beside the package, not under it (EF-5).** The 2 × 2 mm package is all strips and pins. On the hand board (2026-11-30): 7 IN vias, 3 of them 0.6–1.6 mm from pad 5's end and 4 at 2.8–3.8 mm; 4 OUT vias, 3.3–5.0 mm from the package centre. The Stepper Supply does the same.
- **D7: the Servo V+ path is not sized for twice the 3.13 A worst draw (EF-2).** Twice is 6.3 A, about 3.9 mm of 1 oz outer copper at 10 K. Beside H2's keep-out, J13.4 and the Light+ run on B.Cu, the F.Cu strip can't widen past 2.4 mm. The In2 island under it brings it to about 2.9 mm equivalent: about 3 K at 3.13 A and 9 K at the 4.84 A trip maximum.
- **D6: U1's DAP vias are in a soldered pad (placement review 8, #174).** TI's own DDA0008J land pattern puts vias in the DAP; the KiCad footprint has 8 × 0.3 mm. Whatever #174 decides for the FET tabs applies here (0.2 mm drill or filled vias).

## Board-wide change

The `[rules]` custom rule "pours at the TPS259470L strips" now covers U902 as well as U701. Without it the pours keep KiCad's 0.5 mm zone clearance, and the IN and OUT necks at the strip ends never fill. It changes nothing outside U902's courtyard.

## Routing notes (#119)

- U1.7 (VIN) to CIN1.1: short and wide; U1.7 has no fan-out via.
- CBOOT.1 to the PH pour over L1.1 (about 2 mm).
- RFB1.1 from COUT1 + on L4, away from PH.
- The servo signal: RSC.2 (rect C) down the right edge of rect B to DSE.1, then down the J13.4 / J13.3 gap into J13.4 from the right.
- REN, ROV2, RFLT escape to the left on L4.

## Light Output and J13.3

Light+ (J13.3, #195) runs on L4. J13.3 is not reachable on F.Cu from above: the Servo V+ pour, the DSE / CEO GND pour and the J13 leg (x 81.8–84.6) are there. The eFuse cluster needs GND vias at x 89.5–90.6 (U902.8, CEF.2), so an L4 run down x 90.8 through rect B cannot stay clear of vias. This block keeps an L4 lane free of vias and B.Cu copper instead:

- across y 83.3–85.9 west of x 86.4: the rail's B.Cu half stops at y 83 (vias at y 81.6 and 82.5), and the F.Cu rail widens below J14 instead;
- down the left of rect B, x 84.6–86.4, y 83.3–106;
- east above J13's first row, y 103.9–106, x 84.6–89.2, into J13.3 (the clamp's GND vias moved to x 90.0 and 90.9).

## Variants

One arrangement. The rects leave no structural choice:

- Rect A is 28.5 mm wide, and U1 (5.6) + L1 (13.6) + COUT1 (8.9) need 28.1 in a row. L1 turned 90° frees 2.9 mm, too little for COUT2 (8.9).
- Rect B is 19 mm tall. COUT2 (8.9), the eFuse with its columns (about 6.5) and CEO/DOUT (about 4) stack with no slack, and only in this order.
- J13 puts Servo V+ on the far pin behind the signal pin. The Servo V+ copper has to pass J13.4 on its left, so the signal must come in down the J13.4 / J13.3 gap or between the rows. The gap keeps DSE 2.5 mm from the pin.
