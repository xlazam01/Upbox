# Rule → check map

Which rules the UpBox pipeline enforces, and where. **Enforced** means `pcbgen --check` or DRC fails on a violation. **Declared** means the check exists but each block has to declare it in its `[placement]` table. **Review** means a human looks at it at #120. **Missing** means a ticket will add it. Keep this map current: a PR that adds a check moves its row here.

| Rules | What | How | Status |
|---|---|---|---|
| §3.1, §3.4, §4.6 | JLC fab minimums: track, gap, via, annular ring, copper to edge | `[rules]` and `[[netclass]]` in `board.toml` → `.kicad_pro` and `.kicad_dru` → DRC | Enforced |
| §2 T0, §6.3 | Courtyard overlap, schematic parity, 100 % connected | `--check` runs DRC with `--schematic-parity`; `--unrouted` tolerates opens before routing | Enforced |
| §2 T0, GP-01 | Fixed parts unmoved: connectors, holes, J14 pins | `[[part]]` / `[[hole]]` placed once, then `mechanical()` errors on a moved locked part | Enforced |
| §2 T0 | Every placed part inside the outline | Parts still waiting for their block sit off board on purpose; nothing checks a placed part against the outline beyond DRC edge clearance | Partly (DRC) |
| CUR-01…06, PW-30, MOT-35 | Copper width for current | `carriers()`: track and carrier width by IPC-2221 per net-class `current`; the 12 V spine by `[[spine]]` loss | Enforced (IPC-2221 only; §3.5 says don't mix it with 2152) |
| CUR-01, placement review 12 | A carrier pour's real width between switch and connector, where another net's pad narrows it | `carrier = { …, measure = true }`: `narrowest()` samples the fill across the pour from the switch pads to the connector pad (the Power Output OUT pours, `PowerOut`); with a `path`, `narrowest_along()` samples across a multi-pour run along its centreline, summing both outer layers so a hop to F.Cu over another net's L4 pour counts (the Light+ run to J13, `LightOut`) | Enforced on the OUT pours and the Light+ run. VMOT reaches both drivers (#117): holding checked; not measured, since VMOT has no connector pad |
| Placement review 12 | A power block faces its connector | The OUT carrier must hold the connector pad and its measured width passes; the pin distance is in the PR | Partly enforced, review |
| CUR-07, CUR-08, PW-53 | Vias per amp at a layer change | `ends` in each `[[spine]]` and block `carrier`: ≥ 2 vias covering 1.25 × the share at `via_current` (0.7 A for 0.2 mm), pitch ≥ pad + 2 × plane clearance + 0.3 mm, a warning for > 3 in line along the current; resistance added to the spine length | Enforced (#209): every 12 V spine and VMOT end passes; spine stitching vias keep the same pitch |
| §3.7, MCU-07, PW-06/07/10, MOT-04/05, USB-01, PW-12 | Decoupling cap, TVS and ESD part close to their pin or connector | `near` (pad → pad, `max` mm) in `[placement.<block>]` | Declared, so every block must declare one per cap/protection part |
| MOT-02/03/10, BLDC-08, AN-33 | Kelvin and sense routing, sense resistors symmetric | `near` for placement; the sense routes in the block's `copper` | Declared, review |
| PW-01/08, MOT-04, BLDC-02 | Hot-loop area | `loop` rows in a block's `[placement]`: pad-centre polygon area against `max`, pre-route | Enforced where declared (Logic Power buck input, #165); other converters still to declare |
| MCU-30, §3.7 loop | Decoupling loop polygon | `loop` rows (cap pad → supply pin → VSS → cap GND pad) beside `near` | Enforced where declared (MCU VDD, VREF+, VBAT, #165) |
| §6.4 | HPWL, ratsnest crossings, congestion ≤ 0.7 | `--check` reports them per block and board-wide (`[metrics]`, `metrics.py`) and writes `out/congestion.png`; a `warn` line when cells exceed 0.7 | Reported, not failed (#165) |
| §6 | Block variants scored by one scorer | `pcbgen --variant opt.toml` runs one variant through the same `--check` on a scratch copy; scoring and the §6.7 table are by hand | Partly; metrics #165, scorer #167 |
| MOT-01, MOT-40, §3.6, PW-55 | Thermal vias and copper under hot parts, L2 unbroken under them | — | Missing #112 |
| CU-20, AN-01, PW-35, GP-03 | Ground plane ≥ 75 % intact, no splits under loops | L2 is a solid GND `[[plane]]`; #112 checks it under hot parts only | Partly #112, review |
| DFM-03 | Active parts ≥ 3 mm from the board edge | — | Missing #166 |
| DFM-01, DFM-02 | Fiducials, rails | — | Missing #166 |
| GP-20, GP-23, MCU-31 | Orientation and polarity consistency | — | Missing #166 (warning) |
| GP-25, §4.2 | Passives face their pin and sit at it | `near` fails when the other pad of a two-pad part is closer; `--check` warns on passives on an IC pin without a `near` row | Enforced (facing), warned (coverage) |
| MCU-10 | No signals under the crystal | `keepout` copper in the block's table between the crystal's pads: a rule area that forbids tracks and vias on every layer, which DRC enforces and the router gets as a DSN keep-out | Enforced (the MCU, #117) |
| USB-20…28, MCU-09/44/50, MCU-18 | USB pair, crystal and SWD routing | Scripted routes | Missing #118 |
| §4.5 | DRC on every committed board | CI job `board-checks`: `pcbgen --check` on each board in the KiCad 10.0.0 container, and the committed `out/summary.txt` and `out/spine.json` must match (a stale summary fails) | Enforced |
| DS-1…DS-7 | Datasheet layout looked up and followed | Skill step 1, `docs/layout/<block>.md` | Review; #168 for the #115 blocks |
| PW-03/21/31/32/33, PW-20, GP-24, PW-23 | Buck order, inductor and SW node, FB away from noise | Placement order in the table, `near` for the parts | Declared, review |
| GP-09/10/11, GP-15, AN-07 | Heat sources apart; electrolytics, crystal and sensors away from heat | #80 thermal calcs; no distance check | Review |
| §3.3, MCU-19 | Test points | Not decided (#108 lists silkscreen; test points are not on it yet) | Review |
| DFM-20/21/33, §3.2 | Silkscreen, pin-1 marks, CPL rotation | KiCad silk DRC warnings; CPL at G4 | Review |
| GP-30…33, PW-37 | Bends and angles | `--check` fails any track off 0/45/90°; the fan-out stubs are snapped to those angles | Enforced |
| CU-41, CU-42 | Pour necks and slivers | zone minimum width 0.2 mm at fill; `[rules] min_connection = 0.15` → DRC `connection_width` | Enforced (warning; 2 tangent contacts listed on #207) |
| CU-43 | Acute pour wedges | DRC `copper_sliver`, `[rules] severities` sets it to error | Enforced (#207) |
| CU-44, CU-45 | Islands Always, filleted outlines | `zone()` sets island removal Always; `merge_pours()` unions a net's script pours per layer and `fillet()` rounds each with a radius from its mean width (0.25–1.0 mm) | Enforced (#207) |
| CU-48 | ≥ 2 thermal spokes | `[rules] resolved_spokes = 2`; no pad flagged on the Base Unit, so no scoping rule was needed | Enforced (#207) |
| CU-32 | Teardrops | polish step after `--route` | Missing #208 |
| CU-27, CU-49 | Edge row and finger stitching at 5.5 mm | Hand board: `hw/tools/tidy/stitch_hand.py` (edge fence, GP-40 return vias, RT-24/USB-26 shield vias, pour cover, ≥ 2 vias a piece), drops every via DRC names or that took another net, lists unstitched fingers and new +12V-plane necks. Generated board: polish step after `--route` | Hand board enforced (#244); generated board missing #208 |
| CUR-08, review 7 | Via count ×1.25, pitch ≥ 1.5 mm on 12 V, rows across the flow | `ends` count; new pitch and arrangement check | Count enforced without the margin; margin, pitch and VMOT ends missing #209 |
| PW-12, MOT-41, CUR-08 | Bypass and clamp parts reach the plane through more than one via | `[fanout] multi`: 2 vias a pad (3 on ≥ 4 mm²); `--check` warns about a short pad | Enforced (fan-out), warned (check) |
| HV-*, RF-* | High voltage, antennas | The Base Unit has no net above 15 V and no radio; HV-04's < 15 V row (0.13 mm) is below the fab minimum | n/a |
| STK-*, USB-20 impedance | Controlled impedance | #105: no impedance control, so USB FS follows USB-28 (short pair over unbroken GND) | n/a, review |
| RT-05, RT-40 | No signal track on L2/L3 | `[autoroute]`: In1/In2 inactive in the DSN (`prepare_dsn`); `routing()` fails a routed track there | Enforced (#119) |
| RT-10, RT-11 | No 90-degree or acute corner | Script paths chamfered on drawing (`layout.chamfer()`); `routing()` fails any two-segment node of 90 degrees or sharper, or an acute junction, away from pads and vias | Enforced (#119) |
| RT-12 | Chamfer ≥ 1.5 × width | `routing()` warns | Reported (#119) |
| RT-44 | Class B/D nets stay on L1 | `[autoroute] l1_only`; `routing()` fails router copper of those nets with a via or off L1 | Enforced on router copper (#119); the router isn't told yet |
| RT-66, RT-82 | Routed tracks at their class width | `routing()` fails a narrower routed track | Enforced (#119) |
| RT-50 | ≤ 2 vias per signal net | `routing()` warns | Reported (#119) |
| RT-81, RT-61, RT-62 | Router keeps off pours, skips plane classes, keeps earlier copper | `prepare_dsn` pour keep-outs; stage `skip` → `-inc`; each stage's copper locked in `pcbgen routed` | Enforced in the pipeline (#119) |
| RT-20…RT-25 | Bus corridors and cohesion | — | Missing #119 follow-up |
| RT-30…RT-36 | Class spacing and parallel length | — | Missing #119 follow-up (keep-outs around class A copper) |
| RT-42, RT-43 | Plane-jumper cap at L4 vias; no L4 track over an L3 gap | — | Missing #119 follow-up |
| RT-64 | Neck ≤ 1.5 mm | Script taps and necks in `[placement]` copper (`track` kind); the current check skips script copper | Reviewed by hand (#119) |
