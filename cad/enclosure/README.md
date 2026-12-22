# Base Unit enclosure model

The whole Base Unit in its box: the Hammond 1455L1201 tube and sliding bottom plate, the front from
[`../front_plate/`](../front_plate/), the back from the same folder, and the hand board ([`hw/base_unit_hand`](../../hw/base_unit_hand/),
the layout of record) with its parts. It is for fit checks, not production: the Hammond parts are bought.

![Base Unit, RCA front](enclosure_rca.png)

![Base Unit from the back](enclosure_back.png)

![Section through J1 at Y = 109.5, from the front](enclosure_rca_section.png)

## Build

    python -I cad/enclosure/trace_section.py <1455L1201.pdf>    # only when the drawing changes
    python -I cad/enclosure/build_enclosure.py [--variant rca|molex] [--no-board]

- `trace_section.py` reads Hammond's drawing ([1455L1201.pdf](https://www.hammfg.com/files/parts/pdf/1455L1201.pdf),
  page 1, EXTRUSION view) and writes [`1455L1201_section.json`](1455L1201_section.json): two closed outlines, the
  U-shaped shell (top, finned walls, corner screw bosses, board slots) and the bottom plate in its grooves. The
  script scales the drawn 0.54 pt outline to the printed 103.00 × 30.51 and chains it by nearest free end, because
  segment ends miss each other by up to 0.15 mm. It also removes the spikes where an end overshoots and refuses an
  outline that crosses itself.
- `build_enclosure.py` extrudes both outlines 120.00 into [`1455L1201_traced.step`](1455L1201_traced.step)
  (committed, 2 solids). It then inserts `front_plate/front_<variant>.step` and `front_plate/back.step` (build them
  first with `build_front.py`) and exports the board with kicad-cli (`--subst-models --no-dnp`). The label strips are built in place from `build_front.py`'s `strip()`, their letters as separate light bodies on dark panels (preview colours only). It assembles everything into `out/enclosure_<variant>.sc` and `.step`
  (about 25 MB, not committed).
- The board's project 3D models are fetched, not committed (`hw/lib/UpBox.3dshapes`). In a fresh worktree, copy them
  from the main checkout or fetch them; the build lists any that are missing.

Frame (as `front_plate`): X across, Z up, origin at the tube's centre, Y along the tube with 0 at the front tube end
and 120 at the back. The board is centred in X, front edge 1.0 inside the tube end (Y 1 to 119), top face at
Z = −6.44 (7.24 above the inside bottom, #92).

## Accuracy

The section is traced from a PDF drawing, good to about ±0.1 mm. Its curves become short straight segments
(786 faces on the shell). Hammond's STEP ([part page](https://www.hammfg.com/part/1455L1201), "Download 3D CAD",
1455L1201.zip) would be exact. The download could not be scripted; with the zip saved, replace the traced tube.
Checks against the drawing:

| | drawing | traced |
| --- | --- | --- |
| outside | 103.00 × 30.51 | 102.92 × 30.53 |
| inside height | 27.36 | 27.27 (13.73 to −13.54) |
| shell + plate section | | 355.8 + 157.6 mm² |

## Interference (RCA build, `inspect.interference`)

| parts | overlap | why |
| --- | --- | --- |
| board × tube slot | 0.11 mm along both edges | the traced slot flank is 0.1 mm above #92's 5.64: tracing error |
| J1 (XT60) leads × screw boss | 0.4 mm at x −44, under the board | **real**: J1's left lead sits at the inner face of the rear-left screw boss and scrapes it when the board slides in. Trim it flush, or check on a prototype board |

The Molex build shows the two RCA jacks in its front: the board is always exported as the RCA build (`--no-dnp`). No part touches the front or the back: the back connectors stand 1.2 mm past the board's back edge, 0.2 mm past the
tube end, into the back's openings. The Extension belly (ADR 0006) is not modelled:
the plate here is Hammond's flat one.

## Checks

- `stepcheck`: 1455L1201_traced.step is BRepCheck valid, 0 faces badly meshed (the front and back: see `front_plate`).
- `bench-open`: both assemblies are `adopted: true, recomputed: 0`.
- The Board import warns that some vendor part models have edge tolerances up to 0.002 mm (KiCad library STEPs, not
  ours).
