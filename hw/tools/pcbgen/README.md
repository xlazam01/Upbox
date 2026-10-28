# pcbgen

Places, routes and checks a project's PCB from `<project>/board.toml` and the project's schematic, per [ADR 0012](../../../docs/adr/0012-scripted-placement-and-power-copper-autorouted-signals.md). It grew out of the [#105](https://github.com/xlazam01/Upbox/issues/105) spike and was merged in [#109](https://github.com/xlazam01/Upbox/issues/109). One tool, one `board.toml` per board: the Base Unit (`hw/base_unit`) and the Power Output block test (`hw/blocktest/power_output`).

```
PY="C:/Program Files/KiCad/10.0/bin/python.exe"
"$PY" hw/tools/pcbgen/pcbgen.py hw/blocktest/power_output --place --route --check --render
```

It needs KiCad 10's Python (`pcbnew`) and `kicad-cli` (`KICAD_CLI`, `KICAD10_FOOTPRINT_DIR`). `--route` needs Java 17 and the Freerouting 1.9.0 jar (`FREEROUTING`; the 2.x builds crash or need Java 21, ADR 0012). `--render` needs a Python with PyMuPDF (`RASTER_PY`).

## Steps

Run one at a time or several in one call. They always run in this order.

| Step | What it does |
|---|---|
| `--place` | Writes `[rules]` and `[[netclass]]` into the `.kicad_pro` and the custom rules into the `.kicad_dru`. Syncs the footprints with the schematic: new parts go off board, removed parts are deleted, a changed footprint is swapped in place. Redraws the outline and keep-outs. Places the fixed parts and holes once, places every `[[block]]` that has an `at`, then redraws the script's power copper. |
| `--route` | Clears the old routing, exports Specctra DSN, runs Freerouting headless, imports the session, then draws the outer `[[pour]]`s. |
| `--check` | Fills the zones, then runs DRC with schematic parity and the project checks: track and carrier widths by IPC-2221, carrier zones holding their pads, `near` distances, and spine cross-sections. Draws the spine samples on the `Spine` layer (`User.2`). Writes `out/summary.txt` and `out/drc.json`. Exit 1 on any DRC error or failed check. |
| `--render` | Writes PNGs of the copper layers, the Spine layer and both 3D sides to `out/`. |
| `--counterparts` | Redraws only the mating-plug envelopes on `User.1`. |

`--out FILE` writes somewhere else and skips the guard, for example to compare a run with the board.

## Who owns what

The script owns placement and copper, but the board keeps hand edits:

- **Locked footprints are never moved.** Lock any part you place by hand in KiCad, then commit.
- **Fixed parts** (`[[part]]`, and `[[hole]]` unless `locked = false`) are placed when they are first created. After that they are only checked. If one sits somewhere other than `board.toml` says, `--place` stops and names it. A hole with `locked = false` keeps only its start position.
- **The script's copper** lives in the group `pcbgen copper`: planes, block copper, spine pours and vias, fan-out. The outer pours live in `pcbgen pours`. Every `--place` rebuilds both. If the result is identical, the old items stay, so an unchanged run leaves the file byte for byte the same.
- **Routing** is every other track and via that isn't locked. `--place` clears it when a footprint moved or the script's copper changed, and says so. `--route` replaces it. A track you lock is kept.
- **The guard.** Before writing, the tool stops if KiCad has the board open (`~<board>.lck`). It also stops if the board changed since the tool's last write (`.pcbgen-stamp`) and its footprint positions or locks differ from HEAD. The fix is to commit the hand edit (locking what you moved) or to check out the board. The guard only compares footprints, so after moving a part by hand, run `--check`: the router doesn't know about the move until you run `--route`.

## board.toml

The board frame has its origin at the board's top-left corner, with x to the right and y down (KiCad sheet axes). `[board] origin` is where that corner sits on the sheet.

| Table | Contents |
|---|---|
| `[board]` | `width`, `length`, `corner_radius`, `thickness`, `copper_layers`, `origin` |
| `[rules]` | `min_track`, `min_clearance`, `via` and `min_via` (pad, drill), `copper_edge`, `resolved_spokes`, and `custom` (the `.kicad_dru` text) |
| `[copper]` | `outer_oz`, `inner_oz`, for the IPC-2221 and spine checks |
| `[[netclass]]` | `name`, `pattern`, `track`, `clearance`, `current`, and an optional `carrier = { zone, width, outer }`: the copper that carries the current. Tracks on a carrier net are branches and aren't sized. |
| `[[plane]]` | `net`, `layer`, `name`: a whole-board pour, drawn by `--place` |
| `[[pour]]` | `net`, `layers`, `name`: a whole-board pour drawn after routing |
| `[fanout]` | `nets`: every SMD pad on these nets gets its own via and a short track before routing |
| `[[spine]]` | `name`, `net`, `oz_mm` (the required Σ width × oz), `path` (the centreline), `layers = { "<layer>" = width }`, `vias = { pitch, across }`, and optional `sample` and `window`. The pours are named `<name> L<n>`. The check samples the net's copper on every layer inside the corridor, skipping half a pour width around each bend. |
| `[[part]]` | `ref`, `at`, `rotation`, `side`: fixed and locked |
| `[[hole]]` + `[holes]` | Board-only footprints. `locked = false` means a start position only. |
| `[[keepout]]` | `name`, `rect`, `layers = "copper"` or `"bottom_parts"`, drawn as rule areas |
| `[counterparts]` + `[[counterpart]]` | Mating-plug envelopes per connector footprint, as a top view and panel views |
| `[[block]]` | One per sheet instance: `sheet`, and `rects`, `anchor` and `refs` for the floorplan (#113). With `at` (and optional `rotation`, in steps of 90°) the instance is placed from its sheet's `[placement]`. |
| `[placement.<sheet file stem>]` | `anchor` (the role of the part at `at`). `place`: each role's offset and rotation relative to the anchor. `copper`: `zone` (pad, layer, rect, priority, solid, no_fanout, name) or `vias` (pad, cols, rows), relative to the anchor, with the net taken from one of the anchor's pads. `near`: max pad-to-anchor-pad distances, checked by `--check`. |

Parts are matched to roles by the schematic `Role` field, inside the block's sheet instance.

## Notes

- Positions are rounded to whole nanometres. The SES import snaps placements to the Specctra grid, and truncated floats would otherwise make every `--place` after a route look like a move.
- Freerouting doesn't give the same result twice (ADR 0012). The committed board is the artifact, and CI checks it (#110) without routing it again.
- `.claude/skills/kicad-regen` runs `--place` on every `board.toml` and compares the boards by content.
