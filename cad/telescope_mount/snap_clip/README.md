# One-piece Vixen rail clip

Holds the Base Unit on a Vixen rail that sits upside down on top of the telescope (see [the decisions](../README.md)), with
one printed part and no screws, nuts or holes. The clip's own spring clicks onto the rail, and the box snaps into the arms on top. Use two clips,
one against each bumper.

**Printed and working.** MartinLaza, 2027-01-01: "it works now as expected". The hold under the box's real weight, over weeks and
in warmth, is not tested. Use a safety strap above the telescope.

![Two clips on the rail, and the end view](rail-clip.png)

## Files

| File | What it is |
|---|---|
| `rail-clip-pair.3mf` | print file, both clips on one 120 mm bed |
| `rail-clip.step` | one clip, in its own frame: Z up, rail from Z 0 to 15 |
| `design/` | source, a 3D Builds design (Partdown text); `clip.part.txt` is the clip, with its sizes as `param` lines |

The STEP and 3MF are exports. After a change in `design/`, export both again.

## Use

1. Hook the clip's fixed jaw over one edge of the rail and push the other side on until the latch clicks.
2. Fit the second clip the same way, one against each bumper of the box.
3. Hook one long side of the box under the arms, then press the other side down.
4. To remove: box off first, then press the latch from below.

The mounted box sits above the latch's post and blocks it, so the latch cannot open. A stop 0.3 mm beside the post limits
its swing the other way, when the latch side of the clip is lifted.

## Print

PETG, 0.2 mm layers, 4 walls, 40 % infill, no supports. About 88 g and 3 h 9 min for the pair (sliced for a Voron 0.2).

- Turn the skirt and brim off, and do not auto-arrange: the pair fills the bed to 1.6 mm from its edge.
- Press the latch from below after printing. If a string of plastic joins the post to the stop, cut it first.

## Checks

- STEP: 1 solid, BRepCheck valid, 48.3 cm³. 3MF: closed mesh.
- printcheck `--up=+z`: 0 need support, 0 thin walls, 2 bridges of 5.6 mm (the arched floor opening).
- Overlap with the box and rail is only the preload: 0.9 mm at the arms, 0.2 mm at the latch.
- Simulated strength of one clip, as a safety factor (target 1.3):

| Load | Factor |
|---|---|
| 30 N on the latch | 1.98 |
| 50 N pull on the box seat | 1.93 |
| 50 N pull through the box arms | 1.35, weakest at the floor opening |

The simulation takes the box as 700 g. It was not weighed.

## To verify

1. **Hang test.** One clip with the box's weight for a day or two in a warm place, over something soft. Then it must still
   click firmly, with no cracks or white marks around the floor opening.
2. **Another rail.** Cut for 43.4 / 36.2 / 15 mm. Change `rail_w` and `rail_n` for a slightly different one.
