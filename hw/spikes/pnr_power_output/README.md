# Placement and routing spike: Power Output block test

> **Merged into `hw/tools/pcbgen` by [#109](https://github.com/xlazam01/Upbox/issues/109).** The pipeline `pnr.py` became the tool's `--place`, `--route` and `--check` steps, and `layout.toml` became [`hw/blocktest/power_output/board.toml`](../../blocktest/power_output/board.toml). The board now lives beside its schematic: run `pcbgen.py hw/blocktest/power_output --place --route --check`. This folder keeps the spike's write-up and its renders as they were on 2026-10-27.

Spike for [#105](https://github.com/xlazam01/Upbox/issues/105): how far Claude can take placement and routing on its own. The board is the Power Output block test (`hw/blocktest/power_output`): two BTS7008-1EPP channels, 32 footprints and 28 nets, on a 56 × 44 mm 4-layer board, built with the fab rules answered on #105.

One run took 23–48 s, with no human step: placement, planes, fan-out, autorouting, outer pours, DRC, project checks and renders. The exit code was 0 only when DRC, schematic parity and every project check passed.

![top 3D render](out/render_top.png)

| Layer | View |
|---|---|
| F.Cu (black = copper) | [top.png](out/top.png) |
| In1.Cu, GND plane | [in1_gnd.png](out/in1_gnd.png) |
| In2.Cu, +12V plane | [in2_12v.png](out/in2_12v.png) |
| B.Cu | [bottom.png](out/bottom.png) |

## Result

- **DRC with schematic parity: clean**, three runs out of three ([summary.txt](out/summary.txt), [drc.json](out/drc.json)).
- **Project checks: green.**
  - Every current carrier is wide enough by IPC-2221 and holds its source and sink pads.
  - The decoupling and sense parts sit within their distance limits of the switch pins.

## How it works

| Step | Who | What |
|---|---|---|
| Rules | script, from [layout.toml](layout.toml) | JLC 4-layer 1 oz / 0.5 oz, 0.15 mm tracks and gaps, 0.6/0.3 vias (0.45/0.2 fan-out), 0.3 mm clearance on 12 V classes; written into the `.kicad_pro` and a `.kicad_dru` |
| Placement | script | fixed connectors absolute; each Power Output instance stamped from one role-relative placement (the schematic `Role` field), so a 6-channel board is the same 13 lines |
| Power copper | script | In1 GND plane, In2 +12V plane, an F.Cu OUT pour per channel from the OUT pins to the load connector (solid connections), 8 thermal vias in the exposed pad (VS) to In2 and a B.Cu island, an F.Cu bridge from CVS/CVSGND to VS |
| Fan-out | script | a via per SMD pad of GND and +12V_IN, beside the pad and clear of every other pad, via and pour (19 vias) |
| Signals | Freerouting 1.9.0 | Specctra DSN export from pcbnew, headless route and optimise (about 1 s), SES import |
| Pours | script | GND on F.Cu and B.Cu after routing |
| Checks | script | `kicad-cli pcb drc --schematic-parity`; current carriers by IPC-2221 (10 K rise); part-to-pin distances |

## What took iterations (the human-equivalent work)

1. **Freerouting 2.5.0 is unusable here.** The native Windows CLI crashes on loading any board (a GraalVM serialization error) and then hangs. The 2.x jars need Java 21, and Java 17 is installed. 1.9.0 (2023) works. Its default config has telemetry on, which I switched off in `%APPDATA%/freerouting/freerouting.json`.
2. **The autorouter does not reliably connect pads to planes.** It linked C201 to C202 on F.Cu but never dropped a via to the +12V plane, and it left some GND pads alone. That cost 5 unconnected items. The fix is a scripted fan-out before routing, which is what a professional layouter does first anyway.
3. **The package pitch clashes with the 12 V clearance.** The BTS7008's NC pin 11 sits between OUT pins at 0.20 mm pad gaps, below the 0.3 mm 12 V clearance. A DRC rule allows 0.15 mm next to NC pads.
4. **A pad half inside a pour starves its thermal relief.** The OUT pours use solid connections. The outer GND pours accept one spoke, since every GND pad has its own via.
5. **The first current check was naive.** It flagged the 0.3 mm cap branches on a 3.3 A net. The check now sizes the copper that carries the current (pour or plane) and treats tracks on those nets as branches.
6. **Silkscreen references overlap at 0402.** They moved to F.Fab. Assembly at JLC doesn't need them.
7. **Freerouting output varies between runs** (84–86 tracks). Every run is checked, but a re-run is not bit-identical. The committed board is one run.

Every one of these surfaced as a failing DRC or project check, not by eye. The renders confirmed them.

## Quality, as a layouter would review it

- **Good:**
  - Short OUT path in a 6.3 mm pour.
  - Thermal vias in VS.
  - Solid planes, with In1 GND unbroken except at via holes.
  - A via at every power pad.
  - Signals short and almost all on the top layer, with one +3V3 track on B.Cu.
- **Acceptable, not pretty:**
  - Freerouting's 45° fans from J1.
  - Fan-out via positions picked by a search, not by eye.
  - A few GND pour slivers in the input cluster.
- **Not covered by this spike:**
  - MCU LQFP64 and TMC2226 QFN fan-out.
  - USB pair.
  - Buck converter loop.
  - Block-to-block floorplan.
  - Keep-outs and fixed edge connectors from `pcbgen`.
  - A board with 300+ footprints.

## Finding for the Base Unit: 0.5 oz inner layers

IPC-2221 widths at a 10 K rise (IPC-2221 is conservative for planes; IPC-2152 allows narrower):

| Current | Outer 1 oz | Inner 0.5 oz |
|---|---|---|
| 3.3 A (3 A output trip) | 1.6 mm | 8.1 mm |
| 5.5 A (5 A camera output trip) | 3.2 mm | 16.4 mm |
| 11.5 A (input latch, sustained) | 8.7 mm | 45.4 mm |
| 15 A (input rating) | 12.6 mm | 65.5 mm |

On the 99 mm Base Unit, the 12 V input path (J1 → input protection → bulk) should therefore run as an L1 pour of at least 9 mm, plus L4, and not rely on the 0.5 oz In2 alone. In2 still spreads 12 V to the switches. The other option is ordering 1 oz inner copper.

## Extrapolation to the Base Unit

- **Works as is:**
  - Rules, net classes and the stamped block placement.
  - Plane nets with fan-out.
  - Carrier and distance checks.
  - DRC loop and renders.
  - Repeated channels (Power Output ×3, Dew ×2, Stepper ×2) are one placement each.
- **Needs work:**
  1. Per-block placement specs for MCU, logic power, input protection, steppers and sensors, about 10 blocks at 1–2 iterations each.
  2. A floorplan (block anchors on the board), which goes to the human gate.
  3. Fan-out for fine-pitch ICs (LQFP64, QFN with exposed pads).
  4. Joining with `pcbgen`'s locked edge connectors and keep-outs.
  5. The USB pair as a scripted coupled route instead of autorouted.
- **Risk:**
  - Freerouting's quality on a dense 300-part board is unknown.
  - The fallback is scripting more routes (buses to the MCU) and using the autorouter only for the leftovers.

## Files

- [`out/`](out), the spike's renders, DRC report and summary. The code and the generated project were removed when they were merged into `pcbgen`. They are in the git history before #109.
