# pcbgen

Places, routes and checks a project's PCB from `<project>/board.toml` and the project's schematic, per [ADR 0012](../../../docs/adr/0012-scripted-placement-and-power-copper-autorouted-signals.md). It grew out of the [#105](https://github.com/xlazam01/Upbox/issues/105) spike and was merged in [#109](https://github.com/xlazam01/Upbox/issues/109). One tool, one `board.toml` per board: the Base Unit (`hw/base_unit`) and the block tests for Power Output (`hw/blocktest/power_output`), the MCU (`hw/blocktest/mcu`) and the Stepper sheets (`hw/blocktest/stepper`, the last two from the #114 fine-pitch fan-out spike, [report](../../../docs/layout/fanout_spike_114.md)).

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
| `--polish` | After `--route` (#208): GND stitching vias (0.45/0.2) every `[stitch] pitch` (5.5 mm) along each `[[pour]]` fill, `edge` (1 mm) inside it, clear of every other net's copper on every layer by its clearance, of other nets' vias by 2 × clearance + `via_web` (so the inner planes keep their web), of via keep-outs and of the `copper_edge` setback; they live in the group `pcbgen stitching`. Teardrops: sets every pad's and via's teardrop parameters (`[teardrops]`: `length` 0.5, `max_length` 1.0, `width` 1.0, `max_width` 2.0, `max_track` 0.9, straight edges, none on a pad in a pour of its own net), then lets `kicad-cli pcb drc --refill-zones --save-board` draw them, since pcbnew's Python cannot. `--check` then reports the stitching vias, the teardrops and each piece of pour farther than the pitch from a via of its net (a finger, listed for review, not deleted). `--route` and `--place` clear the stitching and the teardrops with the routing. |
| `--check` | Fills the zones, then runs DRC with schematic parity and the project checks: track and carrier widths by IPC-2221, carrier zones holding their pads, `near` distances, and spine cross-sections. Draws the spine samples on the `Spine` layer (`User.2`). Writes `out/summary.txt`, `out/drc.json` and `out/spine.json` (the spine role lengths, which `hw/calc/power_budget.py` reads, so they're never copied by hand). Exit 1 on any DRC error or failed check; with `--unrouted`, unconnected items are listed but don't fail (a board that is placed and not routed yet). |
| `--render` | Writes PNGs of the copper layers, the Spine layer and both 3D sides to `out/`. |
| `--counterparts` | Redraws only the mating-plug envelopes on `User.1`. |

`--out FILE` writes somewhere else and skips the guard, for example to compare a run with the board.

`--variant opt.toml` lays a TOML over `board.toml` and works on a scratch copy of the project, `<project>.variant-<name>/` next to it (git ignores it), so the committed board is never written. Tables merge key by key; `[[block]]` entries merge by `sheet`, `[[part]]` and `[[hole]]` by `ref`, and `[[keepout]]`, `[[spine]]`, `[[plane]]` and `[[netclass]]` by `name`. `drop = true` removes an entry. In a variant, fixed parts and holes move to where the overlay puts them. Example: H3 elsewhere is a `[[hole]]` with `ref` and `at` plus its `[[keepout]]` with `name` and `rect`.

## Who owns what

The script owns placement and copper, but the board keeps hand edits:

- **Locked footprints are never moved.** Lock any part you place by hand in KiCad, then commit.
- **Fixed parts** (`[[part]]`, and `[[hole]]` unless `locked = false`) are placed when they are first created. After that they are only checked. If one sits somewhere other than `board.toml` says, `--place` stops and names it. A hole with `locked = false` keeps only its start position.
- **The script's copper** lives in the group `pcbgen copper`: planes, block copper, spine pours and vias, fan-out. The outer pours live in `pcbgen pours`. Every `--place` rebuilds both. If the result is identical, the old items stay, so an unchanged run leaves the file byte for byte the same.
- **Routing** is every other track and via that isn't locked. `--place` clears it when a footprint moved or the script's copper changed, and says so. `--route` replaces it. A track you lock is kept.
- **The guard.** Before writing, the tool stops if KiCad has the board open (`~<board>.lck`). It also stops if the board changed since the tool's last write (`.pcbgen-stamp`) and its footprint positions or locks differ from HEAD. The fix is to commit the hand edit (locking what you moved) or to check out the board. The guard only compares footprints, so after moving a part by hand, run `--check`: the router doesn't know about the move until you run `--route`.

## Merging placement PRs made in parallel

Every placement PR rewrites the same generated files: `<board>.kicad_pcb` and everything in `out/`. After the first one merges, the others conflict. Handle each of them in turn:

1. Merge main into the PR branch. `board.toml` usually merges by itself, since each PR changes its own blocks.
2. Take main's generated files: `git checkout --theirs <board>.kicad_pcb out/`.
3. Carry over the PR's hand moves. For each footprint the PR locked, copy its position, side, rotation and label positions from the PR's board into the merged board, then commit.
4. Run `--place --check --unrouted --render` and commit the result. Compare the DRC counts and spine lengths with both parents. A new warning that the PR's own summary didn't show means the PR's summary was stale, not that the merge broke something.
5. Merge, then do the next PR.


The board frame has its origin at the board's top-left corner, with x to the right and y down (KiCad sheet axes). `[board] origin` is where that corner sits on the sheet.

| Table | Contents |
|---|---|
| `[board]` | `width`, `length`, `corner_radius`, `thickness`, `copper_layers`, `origin` |
| `[rules]` | `min_track`, `min_clearance`, `via` and `min_via` (pad, drill), `copper_edge`, `resolved_spokes`, `min_connection` (DRC `connection_width`), `severities` (DRC rule severities, such as `copper_sliver = "error"`), and `custom` (the `.kicad_dru` text) |
| `[copper]` | `outer_oz`, `inner_oz`, for the IPC-2221 and spine checks; `spine_nominal` (60 oz·mm, #111), the cross-section the spine's equivalent lengths refer to |
| `[[netclass]]` | `name`, `pattern` (one pattern or a list), `track`, `clearance`, `current`, and an optional `carrier = { zone, width, outer }`: the copper that carries the current, or `carrier = { spine = true }` when `[[spine]]` sizes it. Tracks on a carrier net are branches and aren't sized. A carrier zone must hold every switch and connector pad of its net that is on the board. `measure = true` checks the fill's narrowest cross-section between switch and connector; a carrier run through several pours (an L-shaped track to a far connector) gives `path`, the board-frame centreline, and is measured across it within ±`width`, the net's fill on both outer layers summed, so the run can hop to F.Cu over another net's L4 pour (the Light Output's `LightOut`). |
| `[[plane]]` | `net`, `layer`, `name`: a whole-board pour, drawn by `--place` |
| `[[pour]]` | `net`, `layers`, `name`: a whole-board pour drawn after routing |
| `[fanout]` | `nets`: every SMD pad on these nets gets its own via and a short track (0, 45 or 90°) before routing. `multi`: reference prefixes (capacitors, TVS) whose pads get two vias, three on a pad of 4 mm² or more. `--check` fails any track off 0/45/90° and warns about a `multi` pad short of its vias. `ep_ties = true`: a pin on the net of its package's exposed pad (one with vias in it, the footprint's or the script's) gets a straight track in to that pad under the package instead of a via, no wider than the pin, so a QFN's GND vias don't stand 0.5 mm apart where its signal pins escape (#114). |
| `[[spine]]` | `name`, `net`, `oz_mm` (each section's floor), `path` (the centreline the check samples along), `layers = { "<layer>" = width }`, and optional `pour` (rects for every layer, or `{ "<layer>" = [rects] }`; `[]` pours nothing, for copper a plane already gives), `vias = { pitch, across, half }` (stitching vias, at least pad + 2 × the net's clearance + `[copper] via_web` from every via placed before them, #209), `role`, `window`, `skip` and `sample`. Without `pour`, each layer is the centreline buffered to its width. The pours are named `<name> L<n>`. The check sums width × oz of the net's copper on every layer within ±`window` of the centreline (both sides of a hole count), skips `skip` mm around each bend, and reports the copper's resistance as the length of a `spine_nominal` spine, summed per `role`: what `hw/calc/power_budget.py` takes for PB-10. Optional `ends = [{ ref, pads, current, share, pending }]` lists the SMD pads where the current has to be on F.Cu. The check takes the net's vias within `end_radius` (3 mm) of them and adds their resistance (`via_plating`, board `thickness`) to the length as share² × R: an upper bound. Per end (#209): **count**: at least 2 vias, whose capacity (`[copper] via_current` per 0.3 mm drill, `via_current_small` per 0.2 mm) covers `via_margin` (1.25) × the share of the current (the spine's off-F.Cu share of `current`, or the net class current); **pitch**: no two closer than their pads' mean + 2 × the clearance to each `[[plane]]` net + `via_web` (0.3 mm), the plane's web between antipads; **rows** (warning): more than 3 vias in one line along the current. A failing end with `pending` (a ticket) is reported as `pend`, not failed. A block carrier's net class takes the same `ends` in its `carrier` table, with the whole current through the vias unless the end gives `share`. THT ends need no entry. |
| `[metrics]` | Placement metrics that `--check` reports and never fails (#165, pcb-layout §6.4), in `metrics.py`. Signal nets only: no `[[plane]]` nets, no nets with a pour, and nets in `power` (patterns) are reported on their own line. Per block (the sheet holding every pad of the net) and for the inter-block nets: the count of nets, HPWL (half-perimeter of the pads' bounding box; nets matching `critical` count `critical_weight` times, default 3), ratsnest length (minimum spanning tree on pad centres) and ratsnest crossings (segments of different nets that cross properly); the `longest` (10) inter-block nets with their blocks. Congestion: on a 1 mm grid, each ratsnest segment's L-route length is spread over its bounding box in proportion to the free routing capacity of F.Cu + B.Cu (off pads, non-plane pours, tracks and track keep-outs, with clearance), against 1 mm / (Default track + clearance) per free layer. It prints the max, the 95th percentile and the cells over 0.7, board-wide and per `[[block]]` rect, and writes `out/congestion.png` (8 px per mm; white 0, yellow 0.35, red 0.7 and over). Cells with demand and no free copper (pin to pin inside a pin field) are counted and left out. |
| `[[part]]` | `ref`, `at`, `rotation`, `side`: fixed and locked |
| `[[hole]]` + `[holes]` | Board-only footprints. `locked = false` means a start position only. |
| `[[keepout]]` | `name`, `rect`, `layers = "copper"` or `"bottom_parts"`, drawn as rule areas |
| `[counterparts]` + `[[counterpart]]` | Mating-plug envelopes per connector footprint, as a top view and panel views |
| `[[block]]` | One per sheet instance: `sheet`, and `rects`, `anchor` and `refs` for the floorplan (#113). With `at` (and optional `rotation`, in steps of 90°) the instance is placed from its sheet's `[placement]`. |
| `[placement.<sheet file stem>]` | `anchor` (the role of the part at `at`). `place`: each role's offset and rotation relative to the anchor. `anchor_rotation`: the anchor's own rotation. `copper`: `zone` (pad, layer, rect, priority, solid, no_fanout, name, and `clearance` below KiCad's 0.5 mm zone default where a pour meets a fine-pitch pin), `vias` (pad, cols, rows) `track` (pad, path, width, layer: a fixed escape from a pin the router can't reach, #114) or `keepout` (name, rect: no tracks or vias of any net on every copper layer, pads and fills allowed, such as between a crystal's pads, #117), relative to the anchor, with the net taken from a pad of the anchor or of `role`. A block's `keepout` belongs to the script's copper, so it moves with the block; `[[keepout]]` stays board-fixed. `near`: max distances from a role's pad to a pad of the anchor or of `to_role`, checked by `--check`; a two-pad part also has to face the pin (its other pad not closer) unless the row has `face = false`. `--check` warns about each block's two-pad passives on an IC pin that have no `near` row. `loop`: hot and decoupling loops (#165), each `{ name, path, max }` with `path` the "ROLE.pad" steps in loop order (for a buck's input loop CIN.1 → U.VIN → U.GND → CIN.2); `--check` reports the area of the polygon through the pad centres, before routing, and fails above `max` mm². |
| `[[block]] placement` | the name of a `[placement]` table for this instance, when its rects need another shape than the sheet's own table |
| Script pour shapes (#207) | A block `zone` narrower than 4 mm (`TRACK_MAX`) is drawn as a track along its centreline, as wide as the rect and to its ends, in a group named after the zone so `carrier` patterns still find it. It is split at every pad, via and pour of its net it meets, so each holds a track end. It stays a pour, with the reason printed by `--place`, when another net's copper comes within clearance of the track (a pour flows round it, a track would not), when a pad or via of its net sits off the centreline, when it meets a pour of its net along its side, when it is square, or when it has a `clearance` or `pour = true`. Every other script pour of a net on a layer (block copper and spine pours with the same pad connection and clearance) is unioned into one zone per connected piece, named after a `carrier` match inside it or else its largest pour, with the highest priority. Each gets a fillet of a fifth of its mean width (2 × area / perimeter), 0.25–1.0 mm, on its outward corners (KiCad's corner smoothing) and its inward ones (the outline closed by that radius: grown, then shrunk), and island removal Always. The carrier and spine checks count zone fill and these strips, not routed tracks. |
| `[placement.x] extends` | start from another table (`config.py`): `place` and `near` rows replace the parent's rows with the same `role`, `copper` items replace the item with the same `name`, new rows are added, and `drop` lists roles and copper names to remove. PO5 and PO1–3 extend PO4's table |
| `carrier.pending` | refs whose pads the carrier zone doesn't reach yet because a later ticket lays that copper (`pending_note` says which); listed, not failed |

Parts are matched to roles by the schematic `Role` field, inside the block's sheet instance.

## Notes

- Positions are rounded to whole nanometres. The SES import snaps placements to the Specctra grid, and truncated floats would otherwise make every `--place` after a route look like a move.
- Freerouting doesn't give the same result twice (ADR 0012). The committed board is the artifact, and CI checks it (#110) without routing it again.
- Fan-out skips pads that are still off board and pads inside a pour of their own net (the pour has its own vias).
- `.claude/skills/kicad-regen` runs `--place` on every `board.toml` and compares the boards by content.

## Script routes for power nets

`netroute.py` writes `[[route]]` tables for nets the autorouter handles badly (#119): the stepper coils with L4 via-pair hops, the +3V3 trunk mostly on In2, and GND/+12V_IN stitch vias at pads the fan-out cannot reach. It reads a `--place` board and its DRC JSON and routes each open connection by grid A* around everything already placed, keeping clear of the fan-out sites pcbgen adds later. Its docstring lists the options and the #119 runs. The tables go into board.toml; rerun it after a placement change rather than editing them by hand.

## Seed placement

`seed.py <project_dir> [--write]` writes a `[placement]` table and an `at` for every `[[block]]` that has no `at` yet. Per block, tightest first, on a scratch copy of the board, it does three things:

1. It places the block's biggest IC near the block's `anchor` point.
2. It places each other part next to the pad it shares a signal net with, or failing that a rail pin of an IC, facing it, inside the block's rects.
3. It turns any two-pad part that faces away by 180°.

Other instances of the sheet get an `at` and rotation that fit their own rects, or their own table. It writes a `near` row per passive at an IC pin with what it achieved. The tables are a starting point: the pcb-layout datasheet step and placement review still apply.
