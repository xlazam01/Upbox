# Hammond 1455L1201 slot and fit geometry: research

Answers [#92](https://github.com/xlazam01/Upbox/issues/92) (child of map #91, Base Unit PCB mechanical baseline). Question: what can a slide-in board in the 1455L1201 be? Slot heights, slot width and depth, maximum board width, board thickness, usable length between the end plates, clearances, and slot-end features.

Researched 2026-10-26. Source tags: **[P]** primary (Hammond drawing). **[M]** measured by me from the vector geometry of that drawing, not printed on it. **[I]** inferred. Section 6 lists what could not be verified.

## Sources

| Tag | Document | Notes |
|---|---|---|
| D1 | Hammond drawing 1455L1201 (clear anodized), 1 page. https://www.hammfg.com/files/parts/pdf/1455L1201.pdf | Fetched 2026-10-26, 495 kB. Views: EXTRUSION section, END PLATE, OPEN BEZEL (front view and side view), top view, notes. |
| D2 | Hammond drawing 1455L1201BK (black anodized), 1 page. https://www.hammfg.com/files/parts/pdf/1455L1201BK.pdf | Same extrusion and bezel numbers as D1. Its end plate numbers differ (see 4.1). |
| D3 | Hammond drawing 1455LF (optional flange end panels), 1 page. https://www.hammfg.com/files/parts/pdf/1455LF.pdf | Only used to cross-check the end-plate hole pitch. |

Not reachable: the Hammond product and part web pages (`hammfg.com/electronics/small-case/extruded/1455`, `hammfg.com/part/1455L1201`) return HTTP 403 to scripted fetches. Guessed PDF names for separate bezel, end-plate or gasket drawings (`1455LPLAIN`, `1455LBK`, `1455LGSK`, `1455LBZ`, `1455L1201EP`) return 404. D1 says the STEP/IGES solid model is available, but only by contacting the factory, so it was not used. The 1455 series uses a bezel and no separate gasket on these drawings.

### How [M] values were measured

D1 is a vector PDF. I read the line endpoints of the EXTRUSION section with PyMuPDF and scaled them with the drawing's own dimensions:

- Horizontal: the `100.00 ± 0.51` extension lines sit at x = 83.16 pt and 281.52 pt, so 1.9836 pt/mm.
- Vertical: the `27.36 ± 0.38` extension lines (inside top, inside bottom) sit at y = 105.84 pt and 160.02 pt, so 1.9803 pt/mm.
- Cross-check: the measured 5.69 dimension comes out at 5.64 mm. The measured 2.50 comes out at 2.45 to 2.54 mm, and the 1.50 TYP at 1.45 to 1.55 mm. **Treat [M] values as ±0.1 mm on top of the extrusion tolerance.** The drawing is not a toleranced slot drawing.

## 1. Answer in one table

Heights are above the **inside bottom** (inner face of the bottom wall). Widths are from the **slot root** (the bottom of the groove in the side wall). "Root-to-root" is the 100.00 dimension.

| Quantity | Value | Tag | Source |
|---|---|---|---|
| Inside width, slot root to slot root | **100.00 ± 0.51 mm** | [P] | D1 p1, EXTRUSION, `100.00 ± 0.51 mm`. Extension lines end on the groove roots ([M] check: x = 83.16 / 281.52 pt are the groove-root lines). |
| Inside height | **27.36 ± 0.38 mm** | [P] | D1 p1, EXTRUSION, `27.36 ± 0.38 mm` |
| Outside height / width | 30.51 mm / 103.00 mm | [P] | D1 p1, EXTRUSION `30.51 mm`. Top view `103.00 mm`. |
| Extrusion length | **120.00 ± 0.50 mm** | [P] | D1 p1, top view, `120.00 ± 0.50 mm` |
| Slot (groove) width | **2.00 mm TYP** | [P] | D1 p1, EXTRUSION, `2.00 mm TYP`, dimensioned on the lowest slot |
| Rib (fin) thickness between slots | 1.50 mm TYP | [P] | D1 p1, EXTRUSION, `1.50 mm TYP` |
| Slot depth (root to rib tip), each side | **2.50 mm** | [P] | D1 p1, EXTRUSION, `2.50 mm`, bottom right |
| Rib tip to rib tip (free width between the ribs) | 95.00 mm | [I] | 100.00 − 2 × 2.50. Matches the end-plate hole pitch, but that is a coincidence of design, not a dimension. |
| Number of slot levels per side | 5 | [M] | D1 p1, EXTRUSION contour |
| Lowest slot, lower flank (board bottom face when resting) | **5.64 mm** | [M] | D1 p1, EXTRUSION, y = 148.86 pt |
| Lowest slot, upper flank | **7.64 mm** | [M] | D1 p1, y = 144.90 pt (= lower flank + the 2.00 TYP) |
| Top slot upper flank to inside top | 5.69 mm | [P] | D1 p1, EXTRUSION, `5.69 mm` ([M] gives 5.64) |
| Maximum board width | **≤ 99.49 mm** (100.00 − 0.51) | [I] | Worst-case narrow extrusion, from D1 tolerance |
| Board thickness that fits | ≤ 2.00 mm. 1.6 mm board leaves 0.40 mm nominal play; 1.6 + 10 % = 1.76 mm still leaves 0.24 mm. | [I] | From `2.00 mm TYP`. No tolerance is printed on the 2.00. |
| End plate | **102.87 × 30.48 × 1.50 mm**, 4 × Ø0.165 in thru, countersunk Ø0.230 in × 82°, hole pitch **95.00 × 22.48 mm** | [P] | D1 p1, END PLATE (`102.87`, `30.48`, `1.50`, `95.00`, `22.48`) |
| Bezel | outside 106.13 × 33.63 mm, window **100.13 × 27.63 mm**, rim 1.50 mm, depth **9.00 mm**: **6.00 mm** skirt + 1.60 mm plate recess + about 1.40 mm web | [P] + [I] | D1 p1, OPEN BEZEL (`106.13`, `33.63`, `100.13`, `27.63`, `1.50`, `6.00`, `9.00`, `1.60`). The 1.40 web is 9.00 − 6.00 − 1.60 [I]. |
| Usable board length | **≤ 119.5 mm** if the board stays inside the tube (recommended). In theory up to about 122.3 mm into the bezel webs. | [I] | 120.00 − 0.50. The second figure adds 2 × 1.40 web; see 3.2. |

Corrections to earlier notes:

- Issue #41 lists "end plate 95.00 × 30.48 × 1.5 mm". On D1, **95.00 is the hole pitch**. The plate is **102.87 × 30.48 × 1.50**.
- Issue #80 says the board is ~18 mm below the top wall. From D1 the board's **top face** is 7.24 to 7.64 mm above the inside bottom, so the gap to the inside top is **19.7 to 20.1 mm** [M]. The ~18 mm in #80 looks like 27.36 − 7.64 − 1.6, which counts the board thickness twice. 18 mm is the conservative figure, so nothing that relied on it breaks.

## 2. The section, slot by slot

From D1 p1, EXTRUSION. Values are [M] except where noted. Both sides are symmetric: the right-hand lines mirror the left at the same y values.

| Slot (bottom up) | Lower flank | Upper flank | Rib above it |
|---|---|---|---|
| 1 (lowest, the Base Unit slot) | 5.64 | 7.64 | 1.55 |
| 2 | 9.18 | 11.18 | 1.45 |
| 3 | 12.73 | 14.73 | 1.55 |
| 4 | 16.18 | 18.18 | 1.55 |
| 5 (top) | 19.72 | 21.72 | (top corner boss) |

Slot pitch is about 3.5 mm. Every slot is 2.00 wide [P] and 2.50 deep [P].

### 2.1 Lowest slot specifics (the Base Unit slot)

- **Engagement per side** = (board width − 95.00) / 2 [I]. A 99.0 mm board engages 2.0 mm per side when centred. Worst case: extrusion at +0.51 and the board pushed to one side. Then the other side engages 99.0 − 100.51 + 2.50 = **0.99 mm** [I].
- **Board rests on the lower flank.** Its bottom face is at 5.64 and its top face at 7.24 (1.6 mm board). If it lifts to the upper flank, the faces are at 6.04 and 7.64. Vertical play is 0.40 mm [M]/[I].
- **The lower flank is longer than the slot.** The lowest slot's lower flank is the top face of the bottom corner boss. It runs flat **4.72 mm in from the root** (x = 92.52 pt left, 272.16 pt right) before it rounds down [M]. The board bottom face therefore lies on aluminium for the outer ~4.7 mm from the root. That is ~4.2 mm from the board edge for a 99.0 board [I]. This is a bottom-side keep-out for anything except bare board.
- **Above the board**, the rib over the lowest slot reaches only 2.50 mm in from the root [P]. Top-side parts must keep clear of the rib-tip line, which is 2.50 mm from the root and 2.0 mm from the edge of a centred 99.0 board [I]. Add margin for side play.

## 3. Clearances and slot-end features

### 3.1 Clearances from the lowest slot

| From | To | Value | Tag |
|---|---|---|---|
| Board top face (7.24 to 7.64) | Inside top wall (27.36 ± 0.38) | **19.7 to 20.1 mm** nominal. Worst case 19.3 mm (extrusion −0.38, board up). | [M]/[I] |
| Board top face | Underside of top corner boss (21.65 to 21.72 above inside bottom, reaching 6.58 mm in from the root) | **about 14.0 mm** within 6.6 mm of the root | [M] |
| Board bottom face (5.64) | Inside bottom (0) | 5.64 mm in the middle of the board | [M] |
| Board bottom face | Bottom corner boss, which spans the full height under the board near the walls | Boss reaches in from the root ≤ 6.26 mm for heights 3.7 to 5.6 mm, ≤ 7.43 mm at 2.5 to 3.7 mm, ≤ 7.89 mm at 1.0 to 2.5 mm, ≤ 8.35 mm at 0 to 1.0 mm | [M] |

For the Base Unit: the only bottom-side part is the 2×20 link socket. Keep it more than ~8.4 mm from the slot root (~7.9 mm from a 99.0 board's edge) and it clears the bottom corner bosses at any height [I]. In this project the stock bottom plate is replaced by the printed belly (ADR 0006). The aluminium corner bosses belong to the side walls in D1's section, so they stay [I]. Confirm in the fit check.

### 3.2 Length, end plates and bezels

- The extrusion is 120.00 ± 0.50 long [P, D1 top view].
- Each end has a polycarbonate open bezel [P, D1 notes: "Bezels made with polycarbonate"]. The bezel is 9.00 deep [P]. Its 6.00 skirt slips over the extrusion end (106.13 outside > 103.00 extrusion) [I]. The 1.50 end plate sits in a 1.60 recess on its outer face [P/I]. The ~1.40 web between them separates the plate's inner face from the extrusion end face [I].
- **Plate inner face to extrusion end face ≈ 1.40 mm per end** [I]. So, with the extrusion at its shortest:
  - Board kept inside the tube: **≤ 119.5 mm** [I].
  - Board allowed to poke through the bezel window to touch the plates: ≤ 119.5 + 2 × 1.40 ≈ **122.3 mm** [I]. Not recommended. The window corners bulge around the screw holes (D1 OPEN BEZEL front view), and the bottom screw sits near the lowest slot (3.3).
- The planned ~118 mm board leaves 1.0 mm (nominal) to 0.75 mm (short tube) between each board end and each tube end. That makes **board end to plate inner face ≈ 2.2 to 2.4 mm + any connector overhang** [I]. Use this for the REQ-MECH panel datum.
- **Board-to-plate distance needs a positive stop.** Nothing in the slot fixes the board's position along the tube. The board is located by the connectors bearing on the plates, or by its own stops [I]. Not stated by Hammond.

### 3.3 Slot-end features

- **No chamfers, notches or end features on the slots are shown.** The top view in D1 shows a plain cut tube, 120.00 long [P, absence in D1]. A small lead-in chamfer on the board corners is ordinary practice for slide-in boards [I], not a Hammond requirement.
- **End-plate screws:** 4 × #6 thread-forming screws ("#6 Taptight screws", D1 notes). They go through the plate's countersunk holes (Ø0.165 in thru, Ø0.230 × 82°) into the four corner screw bosses of the extrusion [P]. The bore runs axially in the boss and does not cross the slots [M: boss centres are outside the slot rows]. The screw length is not given, so the boss depth taken is unknown [gap].
- **Screw centre positions** relative to the extrusion: hole pitch 95.00 × 22.48 [P] on a plate centred on the 30.51 outside height [I]. That gives centres **2.5 mm in from each slot root** horizontally [I], and about **2.4 mm** (bottom pair) and **24.9 mm** (top pair) above the inside bottom [I]. The [M] boss circles on the section agree (left bottom boss ≈ 2.3 mm from the root, ≈ 2.5 mm up).
- **Bezel window bulges** around these four holes reduce the window near the corners. The bottom pair sits ~2.4 mm up and the lowest slot's lower flank is at 5.64 mm. This only matters for a board that extends past the tube end, which is one more reason to keep the board ≤ 119.5 [I].

## 4. Discrepancies between Hammond drawings

### 4.1 End plate dimensions differ between the clear and black drawings

| Dimension | D1 (1455L1201, clear) | D2 (1455L1201BK, black) | D3 (1455LF flange panel) |
|---|---|---|---|
| Plate width | 102.87 | 103.00 | 103.00 |
| Plate height | 30.48 | 30.50 | n/a |
| Hole pitch, horizontal | 95.00 | 95.02 | 95.02 |
| Hole pitch, vertical | 22.48 | 22.52 | 22.52 |

All extrusion and bezel numbers on D1 and D2 are identical. The differences are 0.02 to 0.13 mm: drawing rounding, not a real part difference [I]. For the project's FR4 end plates, use **hole pitch 95.0 × 22.5, Ø4.2 (0.165 in)**. Size the plate to **≤ 102.9 × 30.5** so it sits in the bezel's 1.60 recess (≈ 103.13 × 30.63 from 106.13 − 2 × 1.50 and 33.63 − 2 × 1.50) [I]. The project plates are 1.6 mm FR4 against Hammond's 1.50 mm aluminium, and the recess is 1.60 deep. **A 1.6 mm FR4 plate fills the recess exactly** [I], so a JLCPCB FR4 thickness of +10 % would stand 0.16 mm proud. That is harmless, but check the screw countersink depth.

## 5. Recommended board numbers for REQ-MECH (all [I], for the outline ticket to decide)

| Item | Suggested | Why |
|---|---|---|
| Board width | 99.0 mm (≤ 99.3 mm) | ≤ 99.49 worst-case slot root-to-root. Keeps ≥ 1.0 mm engagement at worst-case side shift. |
| Board thickness | 1.6 mm nominal (≤ 1.76 max) | 2.00 slot |
| Board length | ≤ 119.0 mm (118 planned) | Stays inside the 119.5 minimum tube. 0.5 mm margin. |
| Top-side keep-out along both long edges | ≥ 2.5 mm from the board edge (rib tip at 2.0 mm for a 99.0 board, + 0.5 side play) | rib over the lowest slot |
| Bottom-side keep-out along both long edges | ≥ 8.0 mm from the board edge for parts. Bare copper or mask only in the outer 4.2 mm, where the board rests on the ledge. | bottom corner boss and the ledge |
| Top-side height limit near the edges | ≤ 14 mm within 6.6 mm of the root (top corner boss). Else ≤ 19.3 mm worst case to the top wall, before gap pads. | sections 3.1 |

## 6. Open uncertainties

1. **Slot heights are measured, not dimensioned.** Only the 2.00 slot width, 1.50 rib, 2.50 depth and 5.69 top dimension are printed. The 5.64 / 7.64 lowest-slot flanks come from scaling the vector drawing. They agree with the printed dimensions to about 0.05 mm, but Hammond does not guarantee the drawing is to scale. Confirm with the STEP model (factory request, D1) or calipers on a real tube during the G3 fit check.
2. **No tolerance on the 2.00 slot, 2.50 depth or rib positions.** Only the overall 100.00 ± 0.51, 27.36 ± 0.38 and 120.00 ± 0.50 are toleranced.
3. **Bezel internal layout is inferred.** The 6.00 skirt / 1.60 recess / ~1.40 web split comes from the side view, which only gives 9.00, 6.00 and 1.60. Which face the 1.60 belongs to (plate recess) is read from the drawing geometry, not stated.
4. **Corner bosses under the belly.** Whether the bottom corner bosses are part of the side walls (stay) or of the stock bottom plate (gone when the printed belly replaces it) is read from the section contour, not stated. ADR 0006 assumes a sliding bottom plate. Check in the fit check.
5. **Screw length and boss depth** (#6 Taptight) are not given on D1, so the axial keep-out at each tube end inside the boss is unknown. It does not intersect the slots in any case.
6. **Hammond web pages were blocked (HTTP 403)**, so any separate accessory drawings (spare bezels, gaskets, plain panels) or PCB-width guidance published only there could not be checked.
