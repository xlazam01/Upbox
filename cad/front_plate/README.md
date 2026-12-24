# Base Unit fronts, v1 draft

Two printed fronts for the Hammond 1455L1201. Each is one part that replaces both the original aluminium end plate and its polycarbonate bezel. A 1.5 mm front wall carries the connector openings. A 6 mm skirt slips over the tube end, as the bezel's does, so the front works as a bumper and covers the aluminium's sharp end edges. Behind the wall, a 4 mm block inside the tube holds the board's edge in a slot and closes round the connectors (see [Board slot, pockets and latch hoods](#board-slot-pockets-and-latch-hoods)).

The two fronts differ only in the Dew Channel option (#188):

| File | Dew Channels | Fitted parts |
|---|---|---|
| `front_rca.*` | RCA, Ø8.7 holes | J9 / J10 RCJ-04 |
| `front_molex.*` | Micro-Fit 2×1 windows | J17 / J18 43045-0200 |

Both also carry Dew Probes 1-2 (J4 / J5), Stepper Channel 2 (J12) and the Flat Panel Port (J13).

`back.*` is the same bumper for the other tube end, with the back-edge openings (see [Back](#back)).

`build_front.py` is the source. Every number is at the top of the script, with its source. It writes:
- the CLI scripts `front_*.json` and `back.json`;
- the designs `front_*.sc`;
- `front_*.step` in the box frame;
- `front_*.3mf`, laid flat and ready to slice, one object with two parts: Base and White.

Rebuild with `python -I cad/front_plate/build_front.py`.

![RCA](front_rca.png)
![Micro-Fit](front_molex.png)
![Inside: RCA above, Micro-Fit below](front_back.png)

## Taken from the original Hammond front (#92)

| | Original | This front |
|---|---|---|
| Outside | bezel 106.13 × 33.63, R5.5 corners | the same |
| Skirt over the tube | 6.00 deep, 1.50 rim, R4 inside | 6.0 deep, 1.415 wall over a 103.30 × 30.81 pocket with R4.15 corners (tube 103.00 × 30.51 with R4 corners, + 0.15 per side) |
| Front | 1.50 aluminium plate in a 1.60 recess, ~1.40 bezel web behind it | 1.5 wall, its inner face on the tube end |
| Screws | 4 × #6 thread-forming, Ø4.2 with 82° countersink to Ø5.84, on 95.00 × 22.48 | the same, into the same corner bosses |

- **The inner face sits on the tube end**, which is where board.toml's panel gap already puts the panel: 1.0 mm from the edge of the 118 mm board, centred in the 120 mm tube. The original bezel web would push a plate 1.4 mm further out, so there is no web here.
- **The radii come from the drawing's vector geometry.** The tube's outer corners measure R4.03. The bezel measures R5.5 outside and R4.04 inside its skirt. So the pocket's R4.15 corners are concentric with the tube's and keep the 0.15 mm gap all round. The drawing gives only the outside sizes as dimensions.

## Openings

The board top sits 6.44 mm below the tube's centre: 27.36 / 2 − 7.24 (board.toml `[counterparts]`). Positions are from the hand board `hw/base_unit_hand`. Its frame is the board.toml frame shifted by (+37.5, +36.3).

| Port | Opening | Centre above the board top |
|---|---|---|
| Dew Channel RCA | Ø8.7 (barrel Ø8.30), Ø9.3 behind the first 0.9 mm | 6.585 |
| Dew Probe | Ø5.3 round the nose (Ø5.01), in the floor of a Ø10.5 step 1.6 deep | 2.585 |
| Micro-Fit (2×1 / 2×2 / 2×3) | the 43025 plug body + 0.25 per side: 4.3 / 7.4 / 10.4 wide, 7.4 tall, centred 3.77 above the board top (the terminal rows) | — |
| Micro-Fit latch | 4.4 wide notch, centred, up to 11.8 above the board top. The 2×1 window is narrower than the notch, so it is one straight 4.3 wide slot up to there | — |

- **Jack holes are stepped, the floor flush with the jack's nose.** A Ø10.5 step from the outside takes the plug body: both the 3.5 and 2.5 mm plugs are 9.0 mm across at the shoulder, and MartinLaza asked for 10.5 so that they go in easily. Its floor sits level with the face of the nose, so the plug seats on the jack itself and clicks in. The first print had the floor 0.45 mm (Ambient Sensor: 0.2 mm) in front of the nose, and the plugs did not click in (MartinLaza, 2026-12-23). The nose ends 1.55 mm behind the outer face on the front and 1.3 mm on the back, so the floor is on the next 0.2 mm layer: 1.6 on the front (`JACK_FLOOR`), 1.4 on the back (`JACK_FLOOR_BACK`). It never stands in front of the nose. The block behind the wall carries the floor; the hole stays tight for 0.6 mm (0.8 on the back) and then opens to Ø5.8. Printed face down, the floor is a ring 2.6 mm wide, held only at its outer edge, so it needs support (see White labels, step 3).

  ![Section through a Dew Probe jack: the step's floor is level with the nose](jack_section.png)

- **Sizes from a section of the STEP.** Axes and outlines are measured by cutting the board STEP at the panel (cad/enclosure): nose Ø5.01 with its axis 2.585 above the board top, RCA barrel Ø8.30 at 6.585. The drawn axes (2.5, 6.5) were 0.085 low.
- **Micro-Fit latch.** The 43025 receptacle's latch arm runs on top of the housing, and its press tab sits just outside the front. The notch above each window leaves room for the arm to pass through the wall and for the tab to be pressed down. The header face is 0.55 mm behind the wall, so the latch catches inside the box. The front never carries plug force: it only locates.
- **Micro-Fit windows fit the plug.** The plug body must pass the wall to reach the header's face, so the window is sized from the plug: 3.8 / 6.9 / 9.9 wide (2×1 / 2×2 / 2×3) and 6.9 tall without the latch, measured by MartinLaza. On the back the 2×1 headers stand 0.18 mm into the wall: a 0.3 mm deep pocket in the inner face, 5.12 wide and 0.38 to 7.80 above the board top, clears their face.
- **RCA engagement.** The barrel sticks out 6.4 mm past the outer face, for a plug shell that grips the barrel.

## Board slot, pockets and latch hoods

On both fronts (MartinLaza, 2026-12-23) and the back (2026-12-24), to hold the board's edge, stop light leaking out round the connectors, and cover the latch holes. The back's own pockets are under [Back](#back).

- **Block.** 4.0 mm thick on the inner face, inside the tube end: 5.5 mm with the wall (2.0 at first; MartinLaza asked for more). Below the board it is 3.0, because the connectors' pegs start at 3.25. It is as wide as the connectors need (93.2 mm above the board, 86 below) and clears the tube's rails and screw bosses by 0.5 mm or more. The outer face did not move, so the plugs seat as before. Making the wall itself thicker would push every plug further out.
- **Slot.** The board's front edge sits 3.0 mm deep under the upper part and 2.0 over the lip. The slot is 2.2 high for the 1.51 board (0.3 below, 0.4 above), because the tube's own slot sets the board's height. Its floor is 0.3 short of the edge, so only the crush ribs touch the board. Only connectors stand within 5 mm of the board's front edge, so nothing else meets the block; at the back edge the LEDs do, and have their own pocket.
- **Pockets.** Each Micro-Fit and RCA body sits in a pocket with 0.25 per side (0.34 over the Micro-Fit housings). The Dew Probe jacks' noses sit in round holes, their wider bodies in a pocket behind them.
- **Latch hoods.** A closed box over each Micro-Fit header, 4.4 wide inside (4.3 over a 2x1), up to 11.8 above the board top. The header's latch catch is 2.9 to 3.4 mm in, so the plug's latch arm has 3.6 mm or more behind it. It is closed at the back, 0.4 mm over the housing, and one part with the front (MartinLaza, 2026-12-23). VERIFY with a plug: it must latch and release.

- **Putting it on.** The hoods' back walls stand 1.0 mm lower than the latch ramps, so a panel does not go on straight. Front first, before the board goes into the tube:
  1. Micro-Fit front: hold it square, lift it 1.1 to 1.2 mm, and move it on until the hoods are past the ramps. RCA front: put it on the RCA barrels and tilt it 8 to 10°, so that its inside is up, and move it on past the ramps.
  2. About 3.7 mm before the end the ramps are passed: let it down level, then push it home. The board enters the slot only now.
  3. Slide the board with its front into the tube.
  4. **The back goes on last, and needs the board 3 mm towards it**, because its skirt must still be clear of the tube while it is lifted. Seat the front on the tube, then pull the board back by 3 mm (its edge then stands 2 mm out of the tube's back end). Hold the back square, lift it 1.1 to 1.2 mm, and move it on over the ramps. About 7 mm before the tube end let it down level, then push it home: it takes the board with it into the front's slot.
  5. To open the box, take the back off first: pull it out with the board by 3 mm, lift it over the ramps, and then slide the front out with the board.

  All three paths were stepped through in the model without contact, the back's also with the tube and the board 3 mm back. The RCA holes are Ø8.7 only for the first 0.9 mm and Ø9.3 behind, so that the barrels allow the tilt.

![Section through Stepper Channel 2: board in the slot, hood over the latch](latch_section.png)

## White labels

Short codes, 6 mm high: the full names at 3 mm were hard to print and to read (MartinLaza, 2026-12-22).

| Panel | Code | Port |
|---|---|---|
| Fronts | `D1`, `D2` | Dew Channels 1-2 |
| | `P1`, `P2` | Dew Probes 1-2 |
| | `M2` | Stepper Channel 2 |
| | `F` | Flat Panel Port |
| Back | `USB` | USB-C |
| | `A` | Ambient Sensor |
| | `M1` | Stepper Channel 1 |
| | `O2`, `O1` | Power Outputs 2 and 1 |
| | `H` | Host Output |
| | `12V` | 12 V input |

The labels are windows cut through the face, with white patches buried behind them (MartinLaza's idea, 2026-12-22). The outside, skirt included, is one colour, and there are **two filament changes per plate**, however many panels are on it.

| Height | Prints |
|---|---|
| 0 to 0.4 | the face in the base colour, letters open |
| 0.4 to 0.6 | base, **change to white**, patches |
| 0.6 to 0.8 | patches, **change to base**, base |
| 0.8 up | base |

The patches are exactly two layers thick because a slicer starts each layer with the filament already loaded: each layer more would add two changes. The white bonds to the face from behind and holds the loose centres of O, A, B, D and P.

To print (OrcaSlicer):

1. Add a second filament (white), then load the back and one front on one plate and arrange them (`A`): they load on top of each other. Check that the part White is on filament 2.
2. 0.2 mm layers, **first layer 0.2 mm too**. A first layer line width of 0.4 to 0.5 works. Prime tower and elephant foot compensation off.
3. **Supports only in the connector recesses**: USB and A on the back, P1 and P2 on a front. The floor there is a ring held only from outside, above the bed by 1.1 mm (USB), 1.4 (A) and 1.6 (P1, P2). Per object: supports on (the 3MF carries them off), type **normal (manual)**, style **Snug**, independent support layer height off; then paint the flat ledge round each hole. Keep other supports off, so none can land in the letters. Not a tree type: in OrcaSlicer 2.5.4 it makes only the top support layer, over air. The preview must show support from the bed up to the floor: 4 layers at USB, 6 at A, 7 at P1 and P2; the fourth is white, with no extra change. Afterwards pull it out and scrape the ledge flat, the plug seats on it.
4. In the printer settings, "Manual filament change" on and "Change filament G-code" set to the printer's pause (`M600` or `PAUSE`). With it empty, OrcaSlicer only writes a comment and the printer does not stop.
5. The preview must show two changes, at 0.6 and 0.8. Purge the white until it is clean.
6. Look at the first layer before going on: the centre of A is the smallest. If a centre is missing, stop there, clean the bed and start again.

Sliced in OrcaSlicer 1.9.3 with the Voron 0.2R2 profile (back with either front): two changes, at 0.6 and 0.8, letters open. All 9 letter centres of a back and front plate are in both face layers of the G-code, with first layer lines of 0.4 and of 0.5. With the recess floors painted (normal manual, snug), support is on every layer from 0.2 to 1.4, still two changes. The back and RCA front were test printed on 2026-12-23; the deeper jack recesses came out of that. The panels with the board slot are not printed yet.

- **Font:** Franklin Gothic Demi Cond, 6.0 mm caps (`LABEL_FONT`; it comes with Microsoft Office). Strokes are about 1.3 wide. The smallest centre, in A, is a 1.2 × 2.4 mm triangle. Letters of one code stand 0.85 apart or more, codes at least 2.4, so they do not run together.
- **Place:** 1.5 mm above the opening's rim. USB and 12V sit right above their own lower openings (MartinLaza); the rest share one row above the latch notches.
- **Patches:** 0.8 past the text all round, neighbours merged; 0.7 of wall behind them.

## Crush ribs

The board is 118 mm long in the 120 mm tube, so it slides 1.0 mm at each end, and the tube's card slot is 2.0 mm high
for the 1.51 mm board: it rattled. Every panel (both fronts and the back) has two ribs on its inner face, at x = ±46.2,
1.2 wide, 1.1 long and 1.8 high. They reach 0.1 mm past the board's end edge, so the two screwed-on panels clamp the
board lengthwise, which also holds it in the slot by friction. The ribs are thin so that they crush to take up the
tube's length tolerance. At x = ±46.2 neither board end has parts (the nearest are the XT60 at 44.8 on the back and
J13 at 42.35 on the front). Each rib stands 0.15 mm above the slot's ledge (z −7.84) and reaches 0.54 mm above the
board top. The panel prints outer face down, so the ribs stand straight up and need no support.

## Edges

Edges are chosen by the print orientation, as print-check advises: edges along the build direction are filleted, edges in the layer plane are chamfered.

- **Fillets:**
  - R5.5 on the outside corners and R4.15 in the pocket corners, as the bezel.
  - R0.5 in every Micro-Fit window and notch corner.
  - R0.3 where a notch meets its window.
- **Chamfers:**
  - C0.6 on the front rim. It is the bumper edge, and it sits on the bed, so it also hides elephant foot.
  - C0.3 on every opening there, which also gives the plugs a lead-in.
  - At the skirt mouth: C0.3 outside, and a C0.4 lead-in onto the tube inside. That leaves 0.7 mm of the 1.415 mm wall at its tip.
- Everything is built in the cad-check order: body, pocket, holes and windows, fillets, letter windows, the chamfers, then the patches.

![Detail](front_molex_detail.png)

## Print

- The 3MFs come laid flat, with the outer face on the bed at Z = 0. The skirt stands up 7.5 mm, the latch hoods 9.5. The hoods' back walls print as 4.4 mm bridges, without support. Supports only in the connector recesses (White labels, step 3). The STEP stays in the box frame.
- printcheck reports the 0.4 mm face over the patches and the 0.4 floor of the USB-C step as "too thin": two layers, intended. It also reports the sharp corners of M, V, A and 2, which taper to zero by their shape. Accepted. The feather edges it finds where a jack's round room meets the slot are 0.05 mm deep, less than a layer. Its small "ledges" are the 45° bed-side chamfer facets, which the mesh makes read as 42-43°.
- cad-check: no feature warnings, 0 open mesh edges, STEP BRepCheck valid, `.sc` opens from its saved model.

## Back

![Back](back.png)

`back.*` (variant `back` of `build_front.py`) is modelled in its own frame, seen from behind: its X is minus the front frame's X. `cad/enclosure` turns it half a turn about Z onto the back tube end. The positions are measured on the hand board's STEP in the enclosure model, from the part bodies and a section 0.7 mm inside the tube end.

| Port | Ref | Opening | Centre above the board top |
|---|---|---|---|
| 12 V input (`12V`) | J1 XT60PW-M | 15.9 × 8.51 window, R1.0: the rectangular 15.50 × 8.11 shell (0.08 to 8.19 above the board top) + 0.2. Its D shape is only the cavity; the XT60H-F body is no bigger than the shell | — |
| Host Output (`H`), Power Outputs 1-2 (`O1`, `O2`) | J6, J7, J8 43045-0200 | Micro-Fit 2×1 slot 4.3 wide, as on the front, and a 0.3 mm pocket inside round the header face | — |
| Stepper Channel 1 (`M1`) | J11 43045-0600 | Micro-Fit 2×3 window 10.4 wide (as the front's J12), latch notch | — |
| Ambient Sensor (`A`) | J3 SJ1-4253x | stepped as the Dew Probes: Ø5.3 hole, Ø10.5 step, here 1.4 deep | 2.585 |
| USB-C (`USB`) | J2 TYPE-C-31-M-12 | 9.34 × 3.59, R1.5 round the 8.94 × 3.19 shell in the 0.4 skin, behind a 12.3 × 6.5 R2 overmold step 1.1 deep | 1.735 |
| Power and status LEDs (no label) | D1903, D1901 (D1902 shows through the USB-C opening) | Ø1.2 pinholes | 0.64 |

- **Pockets behind the wall**, as on the fronts: 0.3 round the XT60 and USB-C shells, 0.2 beside the Ambient Sensor jack's body. The LEDs stand 2.2 to 4.2 mm from the tube end, so they share a pocket of their own. It runs into the USB-C pocket, so the red LED still shows there; 0.8 mm of wall parts it from the jack.

  ![The back from inside](back_inside.png)
- **USB-C: shell-tight, with an overmold step.** The receptacle face sits 0.3 mm inside the tube end, so 1.8 mm behind the outer face. A shell-sized hole through the whole wall would hold the overmold out by that much and the plug would not seat. The 12.3 × 6.5 step (a typical overmold) lets the overmold within 0.7 mm of the receptacle face; the shell window fits round the shell in the skin. VERIFY with the cables in use: a plug whose overmold must touch the receptacle will not seat fully. Large overmolds (15 × 8) do not fit. The web between the step and the lower screw countersink is 1.2 mm (2.0 mm to the Ø4.2 hole).
- **Labels.** Codes, see [White labels](#white-labels). O2 and O1 stand 0.7 mm off their windows, away from each other, and 12V 0.9 mm in from the screw; the others are centred.
- **LED pinholes, not light pipes.** D1903 (power) and D1901 (green status) each get a Ø1.2 pinhole level with the LED, 0.64 above the board top, 2.2 mm in front of its side. D1902 (red status) sits at the USB-C opening's edge and shows through it. The LEDs are 2.0 mm apart, so Ø1.2 leaves 0.8 mm (two nozzle widths) between the holes and 1.1 mm to the USB-C opening. The holes get no rim chamfer: a C0.3 would cut those webs to 0.2. The glow is dim and sideways, which suits a dark observing site. ADR 0006 and REQ-IO planned light pipes in the upper row instead; those would need a light pipe part.

  ![LED pinholes, from behind](../enclosure/back_leds.png)
- Checks as the fronts: no feature warnings, 0 open mesh edges, STEP BRepCheck valid, `.sc` adopted with 0 recomputed. printcheck --up=+z: 0 need support, 14 bridges (the rooms the white patches fill, the 44° chamfer facets at the corners, and the floors over the Ambient Sensor and USB-C steps; printcheck counts these floors as bridges, but they are held on one side only and get painted supports), too thin only at the 0.4 faces and letter corners. `inspect.interference` in `cad/enclosure`: no part touches the back.

## Not covered

- **The Extension belly.** These fronts fit the Base-only box, whose closed profile is the 103.00 × 30.51 tube. With the Extension's taller printed belly (ADR 0006), the belly has its own end panels, and the front needs a taller skirt.

## To verify on a sample (#19 / CONN open point 4)

1. The skirt fit on a real tube (103.30 × 30.81 pocket, R4.15 corners): snug, not loose.
2. The tube wall thickness, and so the board-top height (top and bottom walls taken as equal).
3. The Micro-Fit receptacle latch height and width: 11.8 mm and 4.4 mm were estimated from the counterpart envelope, not a Molex drawing.
4. The RCA, 3.5 and 2.5 mm plug fit, with the largest plugs a builder is likely to use: the 3.5 and 2.5 mm plugs must click in, seated on the jack's nose in the Ø10.5 step. The Ø8.7 RCA hole has 0.2 per side: printed holes come out small, so ream if tight.
5. USB-C cables seat fully through the 0.4 skin (the overmold stops 0.7 mm short of the receptacle).
6. #6 screw length through the 1.5 mm wall into the corner bosses.
7. The crush ribs: the board must not rattle with both panels screwed on, and the panels must still seat flat on the tube ends. The fronts must go on without force (Board slot, Putting it on). If a panel stands off, sand the ribs; if the board still moves, a 0.2 mm shim or longer ribs (`RIB_L`).
8. The labels: the letter centres stay on the bed for two layers (A is the smallest), the strokes stay open, and the white is clean and opaque.

9. The latch hoods: every Micro-Fit plug latches, and its tab still releases it. If the arm hits the hood, lengthen `HOOD_L` or raise `LATCH_TOP`.

Print one front and fit it before a batch.
