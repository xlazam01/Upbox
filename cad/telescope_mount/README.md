# Snap-on Vixen mount, v2 draft

Holds the Base Unit (Hammond 1455L1201 with the printed bumpers of [`../front_plate/`](../front_plate/)) on a Vixen bar
that sits **upside down on top of the telescope**, its wide face towards the box. The box itself is not changed: no
screws, no holes, and Hammond's aluminium bottom plate stays.

**A one-piece clip without screws is in [`snap_clip/`](snap_clip/), printed and working.** This page is the older version
with screws.

**Not printed or tested yet.** Print one clip first (see [To verify](#to-verify)).

![Mount](mount.png)
![From below](mount_below.png)
![Section through a clip](mount_section.png)

## Parts

| File | Count | What it does |
|---|---|---|
| `clip.*` | 2 | snaps around the tube, one against each bumper, so the box cannot slide |
| `clamp.*` | 1 | bolts to both clips, carries the fixed jaw |
| `jaw.*` | 1 | loose jaw, pushed against the rail by two M5 screws |

`build_mount.py` is the source; every number is at the top. Rebuild with `python -I cad/telescope_mount/build_mount.py`.
The `.step` files are in the box frame, the `.3mf` files are laid for printing.

Hardware:
- clamp to clips, one screw per clip, either size:
  - 2 × M6×12 countersunk (ISO 10642) and 2 × M6 nut (ISO 4032), or
  - 2 × 1/4"-20 × 1/2" flat head and 2 × 1/4"-20 hex nut (7/16" across flats)
- 2 × M5×25 with a head of at most Ø16 (thumb screw or socket head) and 2 × M5 nut: jaw

## Decisions (MartinLaza, 2026-12-25)

- "Vixen only", "separted clamp which can be snaped on the enclosure, no scres noe holes".
- Screws: first 4 × M4 + 1/4"-20, then "If clip could be attached to vixen or similar by 1/4 or m6 screw....even better".
  They kept this draft over a one-piece clip: "I keep its two clips and change the screws to 1/4"-20 or M6".
- Rail: "15mm, rail is mounted on the top of the socepe upside deown".

This replaces the printed belly plate with 1/4"-20 + M6 of ADR 0006 for the Base-only box. The ADR is not amended yet.

## Screw pattern

Each clip has an M6 hole and a 1/4"-20 hole, 18 mm apart, each with its own nut pocket. The two M6 are 87 mm apart along
the box, and so are the two 1/4"-20. One screw per clip is enough: two screws 87 mm apart stop the box turning.

The clips also fit another clamp or plate with 6.8 mm holes 87 mm apart, or slots that reach it. No bought clamp has been
checked. The screw may reach at most 7.8 mm into the clip (8.3 mm to the box), or it presses on the box.

## How it works

- **Snap.** Each arm is 2.8 mm thick and flexes about 3.9 mm while the hook passes the tube's corner. By the cantilever
  formula that is about 2.4 % strain, which suits PETG; ASA has less reserve. The hook's underside slopes 10°, below
  the friction angle of plastic on aluminium, so a pull on the box should not cam it open. It presses 0.1 mm into the tube
  to stop rattling.
- **Off.** Push the two tabs on one side outwards and lift that side.
- **Clamp.** The jaw opens to 44.7 mm at its tips, so the 43.4 mm rail goes in from below without sliding on from the end. The slanted
  flanks pull the rail up against the roof. The jaws end 2 mm above the rail's lower face, clear of the tube rings.
- **Height.** Box bottom to rail: 14.3 mm (8.3 clip, 6 roof).
- **Air.** The top stays open. The clips cover 40 of the 120 mm of each side wall.

## Assembly

1. Put the M6 or 1/4"-20 nuts into their pockets in the clips from the tube side, and the M5 nuts into the clamp wall from the jaw side.
2. Bolt both clips to the clamp with one screw each, heads in the rail channel. They must sit below the channel's face.
3. Turn the M5 screws in from outside and set the jaw on their tips.
4. Hook the box under the clips' arms on one side, then press the other side down until both hooks click.
5. Back the jaw off, set the mount on the rail with the box's front towards the sky, and tighten the M5 by hand.

The jaw is held only by the two screw tips: it can fall off when they are backed right out. Keep a hand under it.

## Print

PETG, or ASA with care for the snap; not PLA. No supports. All parts fit a 120 mm bed.

| Part | On the bed | Height | Solid volume |
|---|---|---|---|
| clip | on its end, so the arms bend within the layers | 20 | 21.7 cm³ each |
| clamp | on its end, with a brim | 107 | 83.0 cm³ |
| jaw | on its outer face | 12.2 | 13.3 cm³ |

## Checks

- Volumes match the calculated ones, no feature failed, 0 open mesh edges, STEP BRepCheck valid, `.sc` adopted with 0 recomputed.
- printcheck `--up=+z`: 0 need support, 0 thin walls. The "bridges" are the tops of the horizontal nut pockets and
  screw holes, up to 5.9 mm. The clamp was checked on a coarse mesh (chord 0.2).
- Interference with the tube and both bumpers: only the 0.1 mm hook preload (3.7 mm³ per clip). The plugs, cables and
  M5 heads are not modelled.
- Screws, by calculation: M6×12 engages 4.3 of the 5.0 mm nut and ends 1.6 mm below the box; 1/4"-20 × 1/2" engages 4.7 of
  5.56 mm and ends 1.2 mm below it.

## To verify

1. **Another rail.** The clamp and jaw are cut for the measured rail: 43.4 mm wide face, 36.2 mm narrow face, 15 mm thick
   (MartinLaza, 2026-12-25), so flanks 13.5° from vertical. For another rail change `RAIL_W`, `RAIL_N` and `RAIL_T`.
2. **Clip fit.** Print one clip: it must click on, hold when the box is pulled, and come off without whitening.
3. **Clearance below the rail.** The M5 heads reach 14.5 mm below the rail's wide face at Ø16.
4. **Load.** The box was not weighed, and holding strength is not tested. Try it at a table, upside down, with the cables
   plugged, before it goes above a telescope. Use a safety strap for the first nights.
