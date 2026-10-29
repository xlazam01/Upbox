---
status: accepted
---

# Scripted placement and power copper, autorouted signals, checked in code

The Base Unit layout is produced by a project-owned pipeline on KiCad 10's `pcbnew` Python API, not drawn by hand. A layout spec in the repo (TOML) is the source of truth. The pipeline:

1. Places every block from a role-relative placement (the schematic `Role` field), stamped once per sheet instance.
2. Draws the power copper by script: planes, current-carrying pours, thermal vias, and one fan-out via per plane-net pad.
3. Routes the remaining signals with Freerouting 1.9.0 over Specctra DSN/SES.
4. Checks the result in code: KiCad DRC with schematic parity, current carriers against IPC-2221, and part-to-pin distances.

The [#105](https://github.com/xlazam01/Upbox/issues/105) spike (`hw/spikes/pnr_power_output`) ran this on the two-channel Power Output block test. It came out DRC- and parity-clean in 3 of 3 runs, at about 30 s per run with no hand step. Every fault it hit (unconnected plane pads, a pitch-versus-clearance clash, starved thermals) surfaced as a failing check rather than by eye.

## Ownership of the board

Unlike the schematic (ADR 0008: regenerated whole, never hand-edited), the board accepts hand edits:

- The script owns placement and copper.
- Anything MartinLaza moves in KiCad gets locked, and the script never moves a locked item.
- Before every batch the board is diffed against HEAD, and it stays closed in KiCad while a batch runs. This rule comes from #91, where a stale KiCad save overwrote script commits.

## Considered Options

- **Hand layout by MartinLaza**: the best quality on dense spots, but it is the slowest path and leaves nothing re-runnable when the schematic changes.
- **Every net routed by script**: deterministic and tidy, but far too much code for 300+ footprints. Scripts take the nets whose geometry is known (power, USB pair, crystal) and the autorouter takes the rest.
- **Freerouting alone, power nets included**: it linked pads to each other but skipped vias to the planes (5 unconnected items in the spike). Power fan-out is placed before routing.
- **Freerouting 2.x**: the 2.5.0 native Windows CLI crashes on loading a board (GraalVM serialization error) and then hangs, and the 2.x jars need Java 21. 1.9.0 runs on the installed Java 17.
- **Extending the schematic S-expression writer to boards** (#94 option): KiCad's own API loads the footprint libraries, nets and design rules, and its DRC needs real board objects. A board writer of our own would re-implement all of that.

## Consequences

- **Freerouting output is not bit-identical between runs** (84–86 tracks). The committed `.kicad_pcb` is the artifact. CI checks the committed board (DRC with parity, project checks) and does not re-route it. A re-route happens only when the spec or the schematic changes.
- **High current rides on outer pours.** With 0.5 oz inner copper (#105), IPC-2221 needs 45 mm of inner plane for the 11.5 A input but only 8.7 mm of 1 oz outer copper. Current paths are declared as carriers per net class and checked.
- **One TOML file per board.** The spike's `layout.toml` (rules, net classes, blocks) was merged into `pcbgen`'s `board.toml` (outline, fixed connectors, holes, keep-outs) in #109. The tool and its spec format are described in `hw/tools/pcbgen/README.md`.
- **Silkscreen references of SMD parts go to F.Fab.** At 0402 there is no room for them, and JLC assembly does not need them.
- **The router setup is pinned:** Freerouting 1.9.0 jar, Java 17, telemetry off in its `freerouting.json`. It lives outside the repo, and its path is passed in by the `FREEROUTING` environment variable.
