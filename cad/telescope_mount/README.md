# Telescope mount for the Base Unit

Holds the Base Unit (Hammond 1455L1201 with the printed bumpers of [`../front_plate/`](../front_plate/)) on a Vixen rail
that sits **upside down on top of the telescope**, its wide face towards the box. The box itself is not changed: no
screws, no holes, and Hammond's aluminium bottom plate stays.

The mount is a one-piece printed clip, used in pairs: [`snap_clip/`](snap_clip/).

## Decisions (MartinLaza)

- 2026-12-25, rail type and box side: "Vixen only", "separted clamp which can be snaped on the enclosure, no scres noe holes".
- 2026-12-25, rail: "15mm, rail is mounted on the top of the socepe upside deown". Measured: 43.4 mm wide face, 36.2 mm
  narrow face, 15 mm thick, so flanks 13.5° from vertical.
- 2026-12-31, no tightening screw: "maybe we can avoid the tighnteding screw compleetly and use just preload compresion to
  click in in the rail".
- 2027-01-01, the earlier draft with a clamp, a loose jaw and screws is removed. It was never printed. Its files are in
  commit `2c3d1d1` of pull request 499.

This would replace the printed belly plate with 1/4"-20 + M6 of ADR 0006 for the Base-only box. The ADR is not amended yet.
