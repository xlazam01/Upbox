# Light Output: layout constraints

`[placement.light_output]` in `hw/base_unit/board.toml`. Floorplan R3 (#119, 2026-11-12): the block sits right of the MCU, U2 at (75.0, 54.0), rects [66.5, 36.5, 91.2, 56.3], [66.5, 56.3, 77.2, 69] and [77.2, 56.3, 84.5, 59.9]. Light+ leaves on J13.3, the Flat Panel Port (Micro-Fit 2×2), at (88.28, 106.93). Status values are as in [input_protection.md](input_protection.md).

**ADR 0013 (#236, 2026-11-24): the block is now the LED sink.** Everything below this paragraph describes the LM3409 and PWM paths and is kept as history. The layout of record is the hand-routed board `hw/base_unit_hand`; `[placement.light_output]` mirrors its positions (anchor UA at (80.3, 73.9) since the compression, `hw/tools/tidy/fp236_compress.py`: the sink above the eFuse and J13, rect [66.5, 60.5, 91.2, 80.0]).

| Part | Role | Document | Layout guidance |
|---|---|---|---|
| TLV333 | UA | TI SBOS751, Dec 2015, §11.1 Layout Guidelines | Yes: bypass at V+, short input traces, ground return |
| BCP56-16 | Q1 | onsemi BCP56T1/D Rev 16, p1 thermal table, note 2 | No layout section. Thermal only: RθJA 83.3 K/W on 0.93 in² of collector copper (FR-4, 2 layers) |
| PESD24VS1UL | DSK | Nexperia, 2 May 2024 (as DSE on the Servo Rail) | At the connector pin |

| ID | Tier | Constraint (source) | Status |
|---|---|---|---|
| LS-1 | T1 | CDEC at V+ (SBOS751 §11.1) | `near` CDEC.1 → UA.5, 1.5 mm |
| LS-2 | T1 | RS at the emitter, its GND straight into the pour; RF from the emitter node (a Kelvin point at RS) | `near` RS.1 → Q1.3, RF.2 lands on RS.1 |
| LS-3 | T2 | Q1 collector copper ≥ 300 mm² on F.Cu + B.Cu (REQ-FP open point 1, the 100 K/W in `hw/calc/flat_panel.py`) | 316 mm² on the hand board after the compression: F.Cu pour 90 mm², B.Cu block and Light+ run 226 mm², 19 vias between them |
| LS-4 | T1 | DSK at J13.3 (#81) | 2.0 mm from J13.3 |
| LS-5 | T2 | Setpoint node short (SBOS751 §11.1) | Deviation: CSET and RSET2 stay on the old IADJ divider's pads, where the MCU's LIGHT_SET trace ends; +IN is 7.5 mm away. The node is DC (τ 2.1 ms), so the length costs nothing measurable |
| LS-6 | T3 | Pin 3 divider at the Light+ run, PA2 run ends there | RVS1 taps the run by one via at y 115.5 (KiCad), under the sink |

**R3 changes** (the image below and the "Variants" and "Spine" sections describe Rev2 and are kept as history):

- The driver cluster (LM3409, hot loop, Q2, DOUT) moved as one piece by (+34.9, −13.8). Its internal offsets, pours and `near` rows are unchanged.
- The eFuse cluster no longer sits 30 mm away in its own rect. It is straight under the LM3409: U1 at (72.9, 63.7), its OUT 7 mm from the L4 feed that goes up the block's left edge to the CINs. Deviation D5 no longer applies.
- CEO stands upright on the `LIGHT_VIN link`, its pad 0.2 mm left of the OUT thermal vias (they moved 0.8 mm right), so no via is in its pad any more. CEO.1 → U1.6 is 2.93 mm (max 3.0).
- Q3 and RPWM sit under RG2, at (81.0, 57.8) and (78.1, 57.8).
- The F.Cu hop over the VMOT strip is gone. Light+ goes to L4 through the 9 vias under Q2's drain only, and the L4 run is about 60 mm instead of 79 mm.
- 2026-11-12: H3 left for the back right corner and the Servo Rail was folded into the right strip, so the block moved 1.5 mm right and the Light+ run became one straight lane.

![before and after](img/light_output_before_after.png)

## Documents

| Part | Role | Document | Layout guidance |
|---|---|---|---|
| LM3409 | U2 | TI SNVS602L, Rev L, June 2016, §11.1 Layout Guidelines, §11.2 Fig 34 | Yes |
| TPS259470L | U1 | TI SLVSFC9C (TPS25947), May 2026, §8.4 (as in [stepper_supply.md](stepper_supply.md)) | Yes: §8.4.1, §8.4.2 example |
| AO3401A | Q1 (buck), Q2 (PWM) | AOS Rev 3.1, Dec 2023, p1 thermal table, notes A and D | No layout section. Thermal only: RθJA 125 K/W max on 1 in² of 2 oz FR-4 (note A), the sum of RθJL (80 K/W max) and lead to ambient (note D) |
| SS34 | D1 (catch), DOUT (clamp) | MDD Rev 2024A5, p1 | No layout section. Thermal only: 70 K/W typical on 5 × 5 mm pads (note 2), `docs/design/thermal-path.md` rule 9 |
| MHCC10040-150M | L1 | Chilisin MHCC10040 datasheet | Land pattern only; molded and shielded, so PW-16/PW-23 don't constrain it |
| FBF05FTPR100 (100 mΩ 0805) | RSNS1–3 | FOJAN datasheet of the listed part | None of its own; SNVS602L §11.1 places RSNS |
| 2N7002 | Q3 | JCET datasheet | None |

## Constraints

| ID | Tier | Constraint (source) | Status |
|---|---|---|---|
| LO-L1 | T1 | Hot loop CIN → RSNS → Q1 → D1 small, its connections short and thick (§11.1; PW-01, PW-50) | check and review: the whole loop is solid F.Cu pours (`SW`, `D1 anode`, `LIGHT_VIN in`/`sense`, `sense X`, `Q1 source`), with no via inside it. Pad-centre polygon CIN1 → D1 → Q1 → RSNS2 → RSNS1 → CIN1 is about 39 mm². Rows: CIN1.2 → D1.2 ≤ 3.0 (2.73), CIN1.1 → RSNS1.1 ≤ 3.0 (2.73), RSNS1.2 → RSNS2.1 ≤ 2.0 (1.68) |
| LO-L2 | T1 | SW node just large enough to carry the current (§11.1; PW-31) | review: the `SW` pour joins D1.K, Q1.D and L1.1, 7.4 × 4.4 mm including the pads. There's no SW copper on other layers |
| LO-L3 | T1 | RSNS as close as possible to CSP and CSN (§11.1) | check: RSNS3.2 → U2.7 (CSN) ≤ 4.0 (3.46), RSNS1.1 → U2.8 (CSP) ≤ 7.0 (6.76): deviation D3 |
| LO-L4 | T1 | COFF close to the COFF and GND pins (§11.1) | check: COFF.1 → U2.4 ≤ 2.5 (2.07), ROFF.1 → COFF.1 ≤ 1.5 (1.05). ROFF's Light+ end is a branch track |
| LO-L5 | T1 | The IADJ parts close to IADJ and GND (§11.1) | check: RADJ1.2 ≤ 3.5 (3.00), RADJ2.1 ≤ 2.5 (2.34), CADJ.1 ≤ 2.5 (2.37), all to U2.2 |
| LO-L6 | T1 | UVLO and EN parts at their pins (placement review 1) | check: RUV1.2 → U2.1 ≤ 4.0 (3.42), RUV2.2 → RUV1.2 ≤ 1.5 (1.05), RENL.1 → U2.3 ≤ 2.5 (2.13) |
| LO-L7 | T1 | VCC cap at VCC/VIN (§11.2 Fig 34, CF) | check: CVCC.2 → U2.9 ≤ 2.0 (1.86) |
| LO-L8 | T1 | CIN and the catch diode on the IC's layer (PW-22) | ok: everything is on F.Cu |
| LO-L9 | T2 | D1: 5 × 5 mm copper on each pad (`thermal-path.md` rule 9) | ok: anode on the `D1 anode` pour, 5.1 × 7.2 mm, with 3 vias into L2; cathode on the `SW` pour. DOUT is a clamp with no sustained loss, so rule 9 doesn't apply to it |
| LO-L10 | T2 | Q2 drain on copper approaching 1 in² (`thermal-path.md` rule 10) | deviation D2 |
| LO-L11 | T1 | eFuse: ≥ 0.1 µF ceramic closest to IN and GND (SLVSFC9C §8.4.1) | check: CEF.1 → U1.5 ≤ 3.0 (2.41), at the IN strip's free end |
| LO-L12 | T1 | eFuse: RILM, CdVdT, CITIMER and the EN resistor close to their pins (§8.4.1) | check: with U1 turned 180°, the pins 7–10 parts form a column on the left and the pins 1/4 parts on the right, all ≤ 2.0 (1.50–1.89). So the Stepper Supply's D1 (EN/FLT 6–7 mm away) doesn't arise |
| LO-L13 | T0 | eFuse GND pins to the plane at the pin (§8.4.1) | ok: the zones stop short of the pin rows, so pins 2 and 8 get their fan-out vias |
| LO-L14 | T1 | eFuse: a separate quiet ground island (§8.4.1) | deviation D1 |
| LO-L15 | T2 | eFuse: 8 thermal vias under the device (`thermal-path.md` rules 7, 11) | ok: 4 IN vias into the L3 +12V plane, 4 OUT vias into an L3 LIGHT_VIN island, as on the Stepper Supply |
| LO-L16 | T1 | eFuse: ≥ 1 µF ceramic at OUT, close to the OUT pins (§8.4.1) | schematic finding S1 |
| LO-L17 | T1 | Light+ to J13 sized for its current (CUR-01, placement review 12) | check: `LightOut` carrier, 1.9 mm on L4, measured along its path: narrowest 1.90 mm at (85.5, 51.9) against IPC-2221's 0.78 mm for 2.0 A |
| LO-L18 | T1 | Protection at the connector (PW-12) | deviation D4 |
| LO-L19 | T1 | Current that changes layer has vias for it (placement review 7) | ok: Light+ goes to L4 through 9 vias under Q2's drain (2 A, 1 A a via). LIGHT_VIN runs on L4 from the eFuse to the CINs, with 3 vias at each end (2 A) |
| LO-L20 | T2 | GP-25: passives face their pins | ok, except where a row has `face = false`: RSNS2/RSNS3 → Q1.2 join through the `Q1 source` pour, and RSNS1.1 → CSP is a Kelvin tap |

## Rule 13: Q2's thermal figure on this stackup

- **The datasheet figure:** 125 K/W (RθJA max, note A) is for 1 in² of 2 oz copper on a bare FR-4 board. Note D splits it into RθJL (80 K/W max) plus 45 K/W from lead to ambient.
- **What it covers here:** `hw/calc/flat_panel.py` uses the 125 K/W to put Q2 at 107.8 °C (0.46 W at 25 kHz, rail max) against the 120 °C rule. The table in `thermal-path.md` still shows the older 99 °C at 0.39 W. The limit allows (120 − 50) / 0.46 = 152 K/W.
- **The target:** RthJA ≤ 125 K/W, which means ≤ 45 K/W from the drain lead to ambient.
- **The copper that has to meet it:** Q2's drain sits on the `Q2 drain` F.Cu pour (5.5 × 10.6 mm). Nine vias join that pour to the same-sized `Light+` pour on L4, and from there to the L4 run to J13 (about 79 mm, 1.6–2 mm wide). That is about 275 mm² of 1 oz copper in all, against 645 mm² of 2 oz on the datasheet board.
- **Why it should still meet the target** [INFERENCE]: the F.Cu pour lies 0.2 mm above the unbroken L2 GND plane, which spreads the heat over the whole board. The datasheet board has no plane. Bring-up measures Q2's case temperature in PWM at 1 A.

## Deviations

All five approved by MartinLaza on 2026-10-29: D4 accepted as is (DOUT stays in rect A), D2 to be measured at bring-up, D3 routed as a Kelvin track.

- **D1: no separate quiet ground island (LO-L14).** Same as Stepper Supply D2 and Fan Output D1: one solid L2 GND plane (#80, GP-03, CU-20). Each GND pin and support part takes its own via.
- **D2: Q2's drain copper is about 275 mm², not the 1 in² of rule 10 (LO-L10).** The rule is restated as a 125 K/W target above. A larger pour doesn't fit: courtyards cover 334 of rect A's 456 mm² (73 %).
- **D3: CSP is 6.8 mm from RSNS1's LIGHT_VIN pad (LO-L3).** U2's CSN, CSP and PGATE pins are on its right, but the sense chain ends under Q1, so RSNS1's input end is on the far side of the X pour. CSP is a no-current Kelvin tap. Route it from RSNS1.1 as its own track (#119).
- **D4: the Light+ protection is about 80 mm of L4 copper from J13 (PW-12, LO-L18).** DOUT (negative strikes and the cable's turn-off current) and Q2's body diode into CIN1/CIN2 (positive strikes, FP-17) sit in rect A. Rev2 put the block there, and J13's area is the Servo Rail's. The run adds about 65 nH between J13.3 and the clamp. For a level-4 strike that inductance raises the voltage on the run, not at the parts, so FP-17's numbers are unchanged. Moving DOUT to J13.3 would have needed a spot in the Servo Rail rect. Accepted as is (MartinLaza, 2026-10-29).
- **D5: the eFuse is in rect B, and LIGHT_VIN crosses the Fan Output rect (LO-L19).** With the whole block in rect A the courtyards fill 82 % of it (376 of 456 mm²), which leaves no room for the hot loop's pours, so the eFuse and the PWM level shifter (Q3, RPWM) go to rect B. Rects A and B only meet at a corner. LIGHT_VIN runs as a 1.2 mm F.Cu strip, `LIGHT_VIN link` and `LIGHT_VIN feed`, through the Fan rect's free left edge, x 32.4–33.6, y 70–75.5. That is copper only, 0.3 mm from the Fan's CIN. RG2's other end runs to Q3 in rect B as a signal track.

## Schematic findings (the schematic is frozen, G2)

- **S1: no ≥ 1 µF ceramic at the eFuse OUT (LO-L16).** SLVSFC9C §8.4.1 asks for one close to the OUT pins. LIGHT_VIN's only ceramics are CIN1 and CIN2 (2 × 4.7 µF), about 14 mm away along the `LIGHT_VIN feed`. It's the same finding as Stepper Supply S1 and Fan Output S1, so it's added to #172; MartinLaza takes it into the #173 batch (2026-10-29). Proposed: C377773 (2.2 µF 50 V X5R 0805, no new fee), from U1001.6 to GND on the `LIGHT_VIN link` above the OUT zone.

## Light+ run to J13, floorplan R3 (`LightOut`)

- **Layer:** L4 all the way, from the `Light+` pour under Q2's drain (x 83.4–90.9, y 40.7–51.3).
- **Path** (board frame, the carrier's `path`): (85.55, 50.0) → (85.55, 104.95) → (88.28, 104.95) → J13.3 (88.28, 106.93).
- **What it passes:** one lane x 84.6–86.5 from the pour to y 106, under the Servo Rail's L1 PH pad, COUT pads and eFuse left column (all SMD; the Servo rail stays on F.Cu), then east at y 103.9–106 into J13.3, left of H2's keep-out [89.5, 98.4, 96.5, 105.4].
- **Clear of vias:** the same strips. A via in the run would cut it below 0.78 mm, and `--check` fails it.
- **Deviation D4** stays: DOUT is now about 60 mm of L4 copper from J13.3.

## Light+ run to J13, Rev2 (history; agreed with the Servo Rail, PR #197)

- **Layers:** F.Cu from Q2's drain to x 66 (`Light hop Light_Output_1`), then L4 (B.Cu, `Light+ run Light_Output_1`). 2.0 mm wide, except in the Servo Rail's lane, where it's 1.6–1.8 mm.
  - The hop crosses Stepper Channel 2's L4 VMOT strip (x 62.5–65, y 27.5–93.3, #193), which the run can't cross on L4.
  - It goes down to L4 through 4 vias in one column at x 65.6, y 60.5–62.9. East of x 66, the J14 spine samples In2 (PB-10), and a via there costs about 1 mm of `link`.
- **Path** (board frame, the carrier's `path`): (55.2, 61.0) → (66.5, 61.0) → (66.5, 85.1) → (85.5, 85.1) → (85.5, 104.95) → (88.28, 104.95) → J13.3 (88.28, 106.93).
- **What it crosses:**
  - the bottom of the MCU rect;
  - the Servo Rail rect [56, 64, 84.5, 80];
  - the top of Stepper Channel 2, at y 84.3–85.9, below J14 pins 1–2 (pad bottom y 83.99);
  - the lane the Servo Rail keeps free of vias and L4 copper: x 84.6–86.4 down to y 106, then east at y 103.9–106 into J13.3.
- **Why this path:**
  - J14's pins close the direct line below y 83.
  - The TPS5430's L4 PowerPAD (x 86.3–89.0) and the Servo eFuse's GND vias (x 89.5–90.6) close everything right of the lane.
  - A first version went down x 90.8; the Servo Rail needs that column for U902's GND vias, so it moved into their lane.
- **Clear of vias:** x 65.3–67.8 (y 60–86.2), y 84.3–85.9 (x 65.3–86.4), x 84.6–86.4 (y 84.3–106) and y 103.9–106 (x 84.6–89.2).
  - A GND via at (82.3, 86.0) narrows the run to 1.00 mm, which still passes.
  - The first L4 leg ran down x 62.5–64.5, on top of the VMOT strip that #193 later drew there; #193's VMOT vias at (63.1, 81–83) cut it to 0.60 mm.
  - A via in the middle of the run would cut it below 0.78 mm, and `--check` fails it.
- **Drop:** about 20 mΩ, so 20 mV and 20 mW at 1 A.

## Routing notes (#119)

- **PGATE (U2.6) to Q1.G:** Q1's gate is inside the hot loop, so the track crosses the loop on L4. Leave room for a 0.45 mm via at about (38.75, 59.7): the `LIGHT_VIN sense` pour stops at x 37.8 for it.
- **CSP:** a Kelvin track from RSNS1.1 to U2.8 (D3). **CSN:** a Kelvin track from the `Q1 source chain` pour at RSNS3.2 to U2.7.
- **LIGHT_VIN to U2.10, RUV2, RG1 and Q2.S:** `LightIn` tracks, 0.8 mm. Q2.S sits next to RG1.1.
- **The eFuse strips:** the "pours at the TPS259470L strips" rule now covers U1001 as well (0.15 mm). Without it, the OUT zone can't reach the OUT strip past the 0.3 mm 12 V clearance to the IN strip.
- **ROFF's Light+ end:** a branch track from the `Q2 drain` pour.

## Variants

Only one arrangement fits, so there is no §6.7 table (`variants.md` §6.2: generate fewer than 3 when the constraints leave one). The others, ruled out by numbers, not by score:

| Arrangement | Why not |
|---|---|
| Whole block in rect A | Courtyards alone are 376 of 456 mm² (82 %). The hot-loop pours and the eFuse zones don't fit |
| L1 upright on A's right edge | Either the SW pad is at the top, which puts the hot loop's GND vias in the J14 spine window (y 36–56), or the Light+ pad is at the top, away from the exit towards J13 |
| L1 on the left, Light+ pad by rect B | The run to J13 then crosses all of rect A on L4 (about 120 mm in total) |
| Q2, DOUT and the gate divider in rect B with the eFuse | Light+ needs a second crossing, B → A, about 25 mm of extra L4 copper, on top of the LIGHT_VIN crossing |

## Spine

The block puts no via in the J14 window (y 36–56): L1 takes the top of rect A, and the D1-anode vias sit at y 56.5. The seed had 13 there.

| | Rev2 board (#192) | This PR |
|---|---|---|
| J14 sampled | 290.9 mm | 289.2 mm |
| role `in` | 70.3 mm | 69.9 mm |
| role `link` | 297.1 mm | 294.8 mm |

Both columns come from the same `--check`, with the end-via fix in this PR. PB-10 is at 0.1325 W of 0.14.

**The end-via fix:** `check.transfers()` used to take the drill of the first via in board order for every via at an end. So the `in` and `link` roles moved by up to 2.6 mm whenever a rebuild reordered the vias, with the sampled copper unchanged. Now each via counts by its own drill, in parallel.
