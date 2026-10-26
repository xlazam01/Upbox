# Edge connector mechanical data: research

Input for the Base Unit PCB mechanical baseline (G3, map #91), question #93. The board slides into a Hammond 1455L1201; the connectors face 1.6 mm FR4 end plates (#41). Connector list: [`hw/connectors/connectors.toml`](../../hw/connectors/connectors.toml), [`CONN-connector-list.md`](../requirements/CONN-connector-list.md).

Researched 2026-10-26. All dimensions in mm.

## Source tags

- **[DS]**: read from the manufacturer drawing (cited by page and view).
- **[ALT]**: read from the drawing of the stocked alternative part, not the board part. Used only for Micro-Fit, where the Molex drawing could not be fetched.
- **[FP]**: from the footprint only. No drawing confirms it.
- **[SC]**: scaled off the drawing. The drawing shows the feature but gives no dimension; expect ±0.2.
- **[SUG]**: our suggestion. The manufacturer gives no value.

Coordinates are footprint coordinates (origin = pad 1 unless noted). +y points into the board, so the mating face is at -y. "Behind the face" means into the board.

## Drawings used

| Part | Drawing | In repo? |
|---|---|---|
| Amass XT60PW-M (C98732) | Amass product specification XT60PW-M30.G.Y.T, version 2025V0, page 2 (dimension, PCB layout, mating views) | **No.** LCSC copy: https://datasheet.lcsc.com/datasheet/pdf/e258adf1ce44622bb05a5787d35fc0fa.pdf?productCode=C98732 (2.6 MB) |
| Molex 43045-0200/-0400/-0600 | Molex sales drawing 430450200_sd (KiCad footprints cite 430450201_sd) | **No.** https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/salesdrawingpdf/430/43045/430450200_sd.pdf timed out from here (as did molex.com/pdm_docs). The repo's `molex-ps-43045-micro-fit-dual-row.pdf` is the product spec (ratings), not a drawing. |
| CJT C3030WR-2xXP (alt C239459 / C239461 / C5362472) | CJT C3030 series catalogue, page C-88 (PDF page 17), "C3030WR-2xXP 3.00mm pitch 90° Dual Row Wafer With Foot" | **No.** https://datasheet.lcsc.com/datasheet/pdf/9ffeb56df24e09235a7d644adfc84a66.pdf?productCode=C239459 |
| HRO TYPE-C-31-M-12 (C165948) | HRO drawing TYPE-C-31-M-12, 2020-12-08, sheet 1 of 1 | **No.** https://datasheet.lcsc.com/datasheet/pdf/9e56b777c022540fcce7c7f67825f55e.pdf?productCode=C165948 (118 kB) |
| BOOMELE AV-5 (C18080) | AVK83.662.0005, 2006-10-23, single sheet | Yes, `hw/datasheets/boomele-av-5-rca-datasheet.pdf` |
| SHOU HAN PJ-320D (C431535) | SHOU HAN PJ-320D drawing (model box reads HJ-320D), page 1 | **No.** https://datasheet.lcsc.com/datasheet/pdf/50aca6c1750ca25d6422baa81dc852bf.pdf?productCode=C431535 (2.2 MB) |
| XUNPU PJ-242 (C49284719) | XUNPU PJ-242 customer copy, REV A, sheet 1 | Yes, `hw/datasheets/xunpu-pj-242-datasheet.pdf` |
| HanElectricity 2541FV-2x20P-B (C25503128) | 2541FV-2xXXP-B, REV A, 2015-05-03 | **No.** https://datasheet.lcsc.com/datasheet/pdf/dcbcb5d36553a0f3a2dd820911fef326.pdf?productCode=C25503128 (200 kB) |

Footprints in use (Footprint fields in `hw/base_unit/base_unit.kicad_sch`): KiCad 10 library `Connector_AMASS:AMASS_XT60PW-M_1x02_P7.20mm_Horizontal`, `Connector_Molex:Molex_Micro-Fit_3.0_43045-0{2,4,6}00_2x0{1,2,3}_P3.00mm_Horizontal`, `Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12`, `Connector_Audio:Jack_3.5mm_PJ320D_Horizontal`, `Connector_PinSocket_2.54mm:PinSocket_2x20_P2.54mm_Vertical`; project footprints `UpBox:RCA_BOOMELE_AV-5_Horizontal` and `UpBox:Jack_2.5mm_XUNPU_PJ-242_Horizontal`. The KiCad install has no STEP models for the right-angle connectors, so no heights come from 3D models.

## Summary table

W = body width along the board edge. D = body depth into the board, measured from the mating face of the body (barrels and noses excluded). Overhang = what sticks out past the body's front face; where the layout puts the board edge is a layout choice, except for USB-C (its drawing fixes the edge).

| Connector (panel) | W × D on board | Mating face / overhang | Mating axis above board top | Overall height | Pin 1 / pad 1 | Pegs, board locks | Panel cut-out |
|---|---|---|---|---|---|---|---|
| **XT60PW-M** (back) | 15.50 × 18.20 [DS p2 top view] | Flat housing face, no barrel. Face 16.35 ahead of the pin row (6.00 + 10.35) [DS p2 PCB layout]; FP agrees (-16.35). | ≈4.2: centre of the 8.40 face; contacts drawn symmetric, not dimensioned [SC] | 8.40 [DS p2 side view] | Pad 1 at origin; body spans x -4.15…11.35, so pad 1 sits 4.15 from the left body edge (top view, face up) [FP]. Pads at 7.20 pitch [DS]. | 2 board-lock slots 0.80 × 1.90, 13.50 apart, 6.00 ahead of the pin row [DS p2]. No peg. | The drawing labels its face view "Recommended Panel Cutout" but only dimensions the housing: 15.50 × 8.40 [DS p2]. No clearance given; add ≈0.3 per side [SUG]. |
| **Micro-Fit 43045-0200** 2×1 (back, ×3) | 7.15 × 9.91 [FP]; CJT alt 6.85 × 9.89 [ALT] | Face 8.92 ahead of row 1 [FP]; CJT: 4.60 face-to-peg + 4.32 peg-to-row 1 = 8.92 [ALT]. Row 2 tails 3.00 behind row 1, about 2.0 behind the body rear. | Rows ≈2.4 and ≈5.4; pair centre ≈3.9 [SC, ALT side view] | 7.36 housing + latch ramp ≈1.4 → ≈8.8 [ALT] | Pad 1 = row nearest the face, at origin; body x ±3.575 [FP]. CJT marks "Circuit 1" on the right, looking into the face [ALT]. | 1 snap-in peg ø3.00 hole on the centreline, 4.32 ahead of row 1 [FP and ALT]; peg 1.80 below the board [ALT]. Tails 0.64 sq into ø1.02 [ALT, FP]. | None published for the header. Face outline + latch [SUG]. |
| **Micro-Fit 43045-0400** 2×2 (front) | 10.15 × 9.91 [FP]; CJT 9.85 [ALT] | As 2×1 | As 2×1 | As 2×1 | Pad 1 at origin, row 1 left; pads 3.00 pitch [FP] | 1 peg ø3.00 at x = 1.50 (centred), 4.32 ahead of row 1 [FP, ALT] | As 2×1 |
| **Micro-Fit 43045-0600** 2×3 (back, ×2) | 13.15 × 9.91 [FP]; CJT 12.85 [ALT] | As 2×1 | As 2×1 | As 2×1 | Pad 1 at origin, row 1 left [FP] | 1 peg ø3.00 at x = 3.00 (centred), 4.32 ahead of row 1 [FP, ALT] | As 2×1 |
| **TYPE-C-31-M-12** (back) | 8.94 × 7.35 [DS top view]; shell face 8.34 wide [DS front view] | The drawing puts the **PCB edge 5.79 ahead of the ø0.60 peg holes** [DS PCB layout]. FP: pegs at y -2.60, so the edge is at y +3.19; body front at +3.65 [FP] → **shell overhangs the board edge by ≈0.46**. | ≈1.6–1.7: centre of the 2.56 shell [SC front view] | 3.26 [DS side view]; shell 2.56 × 8.34 [DS front view] | A1 at x -3.25 (left, top view, face down); signal pads on the rear row y -4.045 [FP; DS pad table] | 2 NPTH ø0.60 [DS] (FP ø0.65), 5.78 apart; 4 shell THT legs, 8.65 apart: rear pair (beside the signal pads) drill 1.70 × 0.60, pad 2.00 × 0.90; front pair drill 1.40 × 0.60, pad 1.70 × 0.90 [DS PCB layout]. FP front drill is 1.20. | None given. The cut-out must clear the plug overmold, not the receptacle [SUG]. |
| **BOOMELE AV-5 RCA** (front, ×2) | 10.0 × 10.0 (19.3 total − 9.3 barrel) [DS side and front views] | Barrel ø8.4 sticks out **9.3** past the body face [DS side view]. Body face 8.3 ahead of pad 1 (3.9 + 4.4) [DS PCB layout]; FP agrees (-8.3). | 8.0 [DS front view] | 13.1 (5.1 + 8.0) [DS front view] | Pad 1 = centre contact, slot 2.2 × 1, at the rear; pad 2 = shell, slot 2.5 × 1.5, 3.9 ahead of it and 4.4 behind the face [DS PCB layout] | None. The body stands on moulded feet; tails 3.2 / 4.5 below the seating plane [DS]. | None given. ø8.4 barrel through the plate: hole ø8.8–9.0 [SUG]. |
| **SHOU HAN PJ-320D** 3.5 mm (front, ×2) | 6.10 × 12.10; 8.30 across the SMD tabs; pads span 9.30 [DS p1] | Nose ø5.00 sticks out **2.00** past the body face [DS p1 side view] | 2.5: nose ø5.00 and body height 5.00 are equal, so the axis is at mid-height [DS front view, inferred] | 5.00 [DS front view] | No pin 1: contacts A, B, C, D. B, C, D on one side at 10.30 / 6.30 / 3.30 behind the face; A alone on the other side at 11.40 [DS PCB layout]. FP names them T, R1, R2, S. | 2 pegs ø0.75 × 0.65 into ø1.00 holes, 7.00 apart on the axis [DS p1]; first hole ≈1.7 behind the face [SC] | None given. Hole ≥ ø5.0 for the nose [SUG]. |
| **XUNPU PJ-242** 2.5 mm TRRS (front) | 5.0 × 10.60 (6.20 across the SMD tabs) [DS front and side views] | Nose ø4.00 sticks out **1.50** past the body face [DS side view]; the land pattern draws the nose outline about 1.7 long [SC] | ≈1.6 [SC front view] | 3.20 [DS front view] | Pad "1" (sleeve) front-left, "1G" front-right, both 1.7 behind the face; 5/2 at 5.4; 4 at 9.2, 3 at 9.0 [DS land pattern; FP matches] | 2 pegs ø1.20 × 0.60 into 2 × ø1.50 holes on the axis, 2.8 and 7.8 behind the face [DS] | None given. Hole ≥ ø4.0 [SUG]. |
| **2541FV-2x20P-B** link socket (internal, vertical) | 51.2 ± 0.5 (N × 2.54 + 0.4) × 5.0 [DS] | n/a (vertical; mates upward) | n/a | 8.5 ± 0.2; tails 3.0 ± 0.2 [DS] | The drawing marks no pin 1. FP: square pad 1 at origin, pad 2 at x -2.54 [FP] | None. Holes ø1.1 recommended [DS PCB layout]; FP drill is ø1.0. | n/a |

## Notes

### XT60PW-M

- The LCSC drawing for C98732 is for **XT60PW-M30.G.Y.T** (Amass 2025V0: gold, yellow, 3.0 mm tails). `connectors.toml` says "XT60PW-M". The body dimensions match the KiCad footprint, but the drawing is for one plating/tail variant.
- **Hole sizes disagree with the footprint.** The drawing recommends contact holes ø2.90 (+0.10/0) and lock slots 0.80 × 1.90 (+0.10/0) [DS p2]. The KiCad footprint drills ø2.70 and 0.60 × 1.70 slots. Fix in the PCB step, or use a project copy of the footprint.
- **Polarity:** the KiCad footprint silk prints "−" beside pad 1 and "+" beside pad 2. CONN-connector-list.md's approved pinout is 1 = +, 2 = −. The drawing gives no pad polarity. Check against the housing's chamfer before layout.
- Mated length with the XT60H-F plug is 27.60 [DS p2 mating view], so the cable plug sits ≈9.4 beyond the board connector's face.
- Tails are 3.50 ± 0.20 below the board [DS p2].

### Micro-Fit 3.0 43045 right angle

- The Molex sales drawing could not be fetched (molex.com timed out twice). Width, depth, face-to-row and peg numbers come from the KiCad footprints, which the KiCad generator built from Molex 430450201_sd. The CJT C3030WR-2xXP drawing (the stocked alternative) confirms face-to-row-1 8.92, peg ø3.00 at 4.32, rows 3.00 apart, and one centred peg for 2×1 to 2×3 (two pegs only from 2×4 up) [ALT p. C-88].
- **Width differs by 0.30** between the KiCad body (7.15 / 10.15 / 13.15) and CJT (6.85 / 9.85 / 12.85). Plan the panel layout with the larger value until a Molex drawing confirms it.
- **Height and mating axis come only from the CJT drawing** (7.36 housing, latch ramp ≈1.4, cavity rows ≈2.4 / 5.4 above the board, scaled). They are not confirmed for Molex 43045. The ticket's pad 1 / pad 2 mapping: pad 1 (row nearest the face) is the lower cavity; pad 2's tail bends further back and comes from the upper cavity [ALT side view].
- The repo's PS-43045 is the product spec; it has ratings, not dimensions.

### USB-C (TYPE-C-31-M-12)

- This is the one part whose drawing fixes the board edge. Its PCB EDGE line is 5.79 ahead of the peg holes, which puts the shell face about 0.46 past the board edge (KiCad Fab body ±3.65). A 1.6 mm plate against the board edge would leave the receptacle face ≈1.1 behind the plate's outer surface, so the plug's overmold has to enter the plate. Size the cut-out to the plug overmold, not the receptacle. The plug overmold limit in the USB Type-C specification was not checked here.
- Legs go 1.01 below the board (4 × 1.01) [DS side view].

### BOOMELE AV-5 RCA

- The drawing does not say which pin is which by name. By material: part 3 (钳口针, centre contact, t = 0.3) is the rear tab; part 2 (外导体, outer conductor, t = 0.4) is the zig-zag tab 4.4 behind the face [DS parts list and side view]. The project footprint maps pad 1 = centre (2.2 × 1 slot) and pad 2 = shell (2.5 × 1.5 slot), which matches the drawing.
- The project footprint's body rear is at +1.8; the drawing gives 10.0 − 8.3 = 1.7. That is a Fab line only and harmless.
- With the body face at the plate's inner surface, 7.7 of barrel sticks out of a 1.6 plate.

### SHOU HAN PJ-320D

- The footprint is KiCad's `Jack_3.5mm_PJ320D_Horizontal`, which its description says is for the **Qingpu** WQP-PJ320D, not SHOU HAN. Pad-to-hole spacing matches (pad D, i.e. R2, 1.60 ahead of the first hole in both), but:
  - KiCad's Fab body is 11.8 long and puts the face 3.05 ahead of R2; SHOU HAN draws 12.10 and 3.30. **The real SHOU HAN face sits about 0.25 further back than the KiCad Fab outline.** Use the drawing when placing the jack against the plate.
  - Pads: SHOU HAN 1.5 × 1.6, rows 7.8 apart (9.30 overall); KiCad 1.2 × 2.5, rows 6.5 apart (9.0 overall). The pads overlap, so the footprint is probably usable, but this is unverified (#19 sample check).
- Its 2.00 nose is longer than the 1.6 plate, so the nose can sit flush with or 0.4 proud of the outer face.

### XUNPU PJ-242

- The project footprint matches the land pattern (pads, two ø1.50 holes at 2.8 / 7.8, Fab body −1.5…10.6).
- The nose (1.50) is shorter than the plate (1.6): even with the body face hard against the plate's inner surface, the nose ends 0.1 inside the plate. The 2.5 mm plug's shank has to enter the plate hole.
- The mating-axis height (≈1.6 of 3.20) is not dimensioned. Measure it on a sample (#19).

### 2541FV-2x20P-B

- Internal and vertical, so no panel data applies. The drawing's hole callout reads "26-ø1.1" (generic for the series); KiCad drills ø1.0. Pins are 0.6 × 0.4, so either works; ø1.0 is tighter.
- The KiCad body is 50.8 × 5.08; the drawing gives 51.2 ± 0.5 × 5.0 ± 0.2.

## Open uncertainties

1. **Molex 43045 drawing not obtained.** Micro-Fit height, mating-axis height and the 0.30 width difference rest on the CJT alternative's drawing and the KiCad footprint.
2. **XT60 pad polarity**: KiCad silk ("−" on pad 1) contradicts the approved pinout (pad 1 = +).
3. **XT60 hole sizes**: the footprint drills 0.2 smaller than the drawing recommends.
4. **Mating-axis heights scaled, not dimensioned**: XT60 (≈4.2), USB-C (≈1.6–1.7), PJ-242 (≈1.6), Micro-Fit (≈3.9). PJ-320D (2.5) is inferred from equal nose and body sizes.
5. **No manufacturer panel cut-out** for any part except XT60 (which only shows the housing face). Every other cut-out in the table is a suggestion.
6. **PJ-320D footprint is for a different vendor** (Qingpu): about a 0.25 face offset and different pads.
7. **Short noses**: the PJ-242 nose (1.50) is shorter than the 1.6 plate, and the USB-C face sits ≈1.1 inside the plate's outer surface. The plate cut-outs for these two have to pass the plug.
