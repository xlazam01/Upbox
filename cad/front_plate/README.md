# Base Unit fronts, v1 draft

Two printed fronts for the Hammond 1455L1201. Each is one part that replaces both the original aluminium end plate and its polycarbonate bezel. A 1.5 mm front wall carries the connector openings. A 6 mm skirt slips over the tube end, as the bezel's does, so the front works as a bumper and covers the aluminium's sharp end edges.

The two fronts differ only in the Dew Channel option (#188):

| File | Dew Channels | Fitted parts |
|---|---|---|
| `front_rca.*` | RCA, Ø8.8 holes | J9 / J10 RCJ-04 |
| `front_molex.*` | Micro-Fit 2×1 windows | J17 / J18 43045-0200 |

Both also carry Dew Probes 1-2 (J4 / J5), Stepper Channel 2 (J12, labelled MOTOR 2) and the Flat Panel Port (J13, labelled FLAT).

`build_front.py` is the source. Every number is at the top of the script, with its source. It writes:
- the CLI scripts `front_*.json`;
- the designs `front_*.sc`;
- `front_*.step` in the box frame;
- `front_*.3mf`, laid flat and ready to slice.

Rebuild with `python -I cad/front_plate/build_front.py`.

![RCA](front_rca.png)
![Micro-Fit](front_molex.png)
![Back, skirt](front_back.png)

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
| Dew Channel RCA | Ø8.8 (barrel Ø8.3) | 6.5 |
| Dew Probe | Ø6.5 (nose Ø5.0) | 2.5 |
| Micro-Fit (2×1 / 2×2 / 2×3) | housing width + 0.3 per side, from 0.3 below the board top to 9.07 above it | — |
| Micro-Fit latch | 4.4 wide notch, centred, up to 11.8 above the board top | — |

- **Dew Probe holes are Ø6.5, not Ø5.** The jack's nose ends 0.05 mm behind the wall. A tight hole would hold the plug body 1.5 mm out, and the plug would lose that much engagement. Ø6.5 lets a plug's neck into the wall.
- **Micro-Fit latch.** The 43025 receptacle's latch arm runs on top of the housing, and its press tab sits just outside the front. The notch above each window leaves room for the arm to pass through the wall and for the tab to be pressed down. The header face is 0.55 mm behind the wall, so the latch catches inside the box. The front never carries plug force: it only locates.
- **RCA engagement.** The barrel sticks out 6.4 mm past the outer face, for a plug shell that grips the barrel.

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
- Everything is built in the cad-check order: body, pocket, holes and windows, fillets, labels, then the chamfers.

![Detail](front_molex_detail.png)

## Print

- The 3MFs come laid flat, with the labelled outer face on the bed at Z = 0. The skirt stands up, 7.5 mm tall. No supports. The STEP stays in the box frame.
- The labels are debossed 0.4 mm into the bed face (Arial Bold, 2.6 mm caps), leaving 1.1 mm of wall behind them. Their roofs are 30 bridges, all under 0.8 mm wide.
- printcheck reports "too thin" groups at the letter tips: the acute inside corners of M, W, A, N and 2. Those wedges taper to zero by their shape, and a slicer drops the last fraction of a millimetre. Accepted. Its small "ledges" are the 45° bed-side chamfer facets, which the mesh makes read as 42-43°.
- cad-check: no feature warnings, 0 open mesh edges, STEP BRepCheck valid, `.sc` opens from its saved model.

## Not covered

- **The Extension belly.** These fronts fit the Base-only box, whose closed profile is the 103.00 × 30.51 tube. With the Extension's taller printed belly (ADR 0006), the belly has its own end panels, and the front needs a taller skirt.

## To verify on a sample (#19 / CONN open point 4)

1. The skirt fit on a real tube (103.30 × 30.81 pocket, R4.15 corners): snug, not loose.
2. The tube wall thickness, and so the board-top height (top and bottom walls taken as equal).
3. The Micro-Fit receptacle latch height and width: 11.8 mm and 4.4 mm were estimated from the counterpart envelope, not a Molex drawing.
4. The RCA and 3.5 mm plug fit, with the largest plugs a builder is likely to use.
5. #6 screw length through the 1.5 mm wall into the corner bosses.

Print one front and fit it before a batch.
