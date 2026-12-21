# Base Unit front plate, v1 draft

Two printed front plates for the Hammond 1455L1201. They differ only in the Dew Channel option (#188):

| File | Dew Channels | Fitted parts |
|---|---|---|
| `front_rca.*` | RCA, Ø8.8 holes | J9 / J10 RCJ-04 |
| `front_molex.*` | Micro-Fit 2×1 windows | J17 / J18 43045-0200 |

Both plates also carry Dew Probes 1-2 (J4 / J5), Stepper Channel 2 (J12, labelled MOTOR 2) and the Flat Panel Port (J13, labelled FLAT).

`build_front.py` is the source. It writes the CLI scripts `front_*.json`, the designs `front_*.sc`, and `front_*.step` and `front_*.3mf`. Every number is at the top of the script, with its source. Rebuild with `python -I cad/front_plate/build_front.py`.

![RCA](front_rca.png)
![Micro-Fit](front_molex.png)

## Taken from the original Hammond end plate (#92)

- 102.87 × 30.48 × 1.50 mm, sitting in the bezel's 1.60 mm recess.
- 4 × Ø4.2 holes on 95.00 × 22.48 for the original #6 screws.
- All openings and labels stay inside the bezel window (100.13 × 27.63).
- R1 corners. The original plate is otherwise plain, so the plate adds nothing on the inside: the board stops 1.0 mm short of the inner face.

## Openings

The board top sits at 8.80 mm above the plate's bottom edge: 1.56 mm wall + 7.24 mm (board.toml `[counterparts]`). Positions are from the hand board `hw/base_unit_hand`. Its frame is the board.toml frame shifted by (+37.5, +36.3).

| Port | Opening | Centre above the board top |
|---|---|---|
| Dew Channel RCA | Ø8.8 (barrel Ø8.3) | 6.5 |
| Dew Probe | Ø6.5 (nose Ø5.0) | 2.5 |
| Micro-Fit (2×1 / 2×2 / 2×3) | housing width + 0.3 per side, from 0.3 below the board top to 9.07 above it | — |
| Micro-Fit latch | 4.4 wide notch, centred, up to 11.8 above the board top | — |

- **Dew Probe holes are Ø6.5, not Ø5.** The jack's nose ends 0.05 mm behind the plate. A tight hole would hold the plug body 1.5 mm out, and the plug would lose that much engagement. Ø6.5 lets a plug's neck into the plate.
- **Micro-Fit latch.** The 43025 receptacle's latch arm runs on top of the housing, and its press tab sits just outside the plate. The notch above each window leaves room for the arm to pass through the plate and for the tab to be pressed down. The header face is 0.55 mm behind the plate, so the latch catches inside the box. The plate never carries plug force: it only locates.
- **RCA engagement.** The barrel sticks out 6.4 mm past the outer face, for a plug shell that grips the barrel.

## Edges

The edges follow the print orientation, as print-check advises: edges that run through the plate are filleted, and the rims of both faces are chamfered.

- **Fillets:** R0.5 in every Micro-Fit window and notch corner, and R0.3 where a notch meets its window. R0.5 still clears a housing corner, which sits 0.3 mm in from the window corner (up to R1.0 would). The plate's own corners stay R1.
- **Chamfers:** C0.4 on the outer face's rim, which sits on the bed and so hides elephant foot. C0.3 on every opening there, which also gives the plugs a lead-in. C0.3 on the inner face's rim, which eases the plate into the bezel recess. That leaves 0.8 mm of straight edge.
- Everything is built in the cad-check order: body, holes and windows, fillets, labels, then the chamfers.

![Detail](front_molex_detail.png)

## Print

- The 3MFs come laid flat, with the labelled outer face on the bed at Z = 0, for a smooth front. No supports. The STEP stays in the box frame.
- The labels are debossed 0.4 mm into the bed face (Arial Bold, 2.6 mm caps), leaving 1.1 mm of plate behind them. Their roofs are 30 bridges, all under 0.8 mm wide.
- printcheck reports "too thin" groups at the letter tips: the acute inside corners of M, W, A, N and 2. Those wedges taper to zero by their shape, and a slicer drops the last fraction of a millimetre. Accepted.
- printcheck's small "ledges" (184 on the RCA plate, 252 on the Micro-Fit one) are all the 45° bed-side chamfer facets, 0.04 to 0.32 mm above the bed. The mesh makes them read as 42-43°.
- cad-check: no feature warnings, 0 open mesh edges, STEP BRepCheck valid, `.sc` opens from its saved model.

## To verify on a sample (#19 / CONN open point 4)

1. The 1455L wall thickness, and so the board-top height (taken as 1.56 mm, top and bottom walls equal).
2. The Micro-Fit receptacle latch height and width: 11.8 mm and 4.4 mm were estimated from the counterpart envelope, not a Molex drawing.
3. The RCA and 3.5 mm plug fit, with the largest plugs a builder is likely to use.
4. Hole positions against the board in the tube: print one plate and fit it before the batch.
