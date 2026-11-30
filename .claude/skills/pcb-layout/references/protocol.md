<!-- Split from the PCB placement and routing rules (MartinLaza, 2026-10-28), Sections 2 and 4. Tags and tiers: ../SKILL.md. -->

## 2. Priority tier summary (what goes where)

**T0 (gate)**
- All parts inside outline; fixed parts (connectors, holes, antenna position) unmoved; no courtyard overlap.
- Fab minimums (Section 3.1); 100% connectivity; DRC errors = 0 after zone refill.
- HV clearance/creepage for the stated working voltage (Section 5.8).
- Datasheet-mandated items: exposed-pad vias, sense-resistor layout, antenna keepout figure, crystal load caps.
- Polarity/pin-1 consistent between footprint, silkscreen, BOM and CPL.

**T1 (electrical-critical)**
- Switcher hot loops; decoupling loops; gate-driver and bootstrap loops.
- Return path continuity under fast nets (USB, clocks, RF).
- Antenna keepout; RF 50 ohm path; crystal isolation.
- Feedback and sense nets; TVS at connector; shunt Kelvin routing.

**T2 (thermal / mechanical / assembly)**
- Thermal vias and copper; heat-source spacing; electrolytic distance.
- Tombstoning symmetry; spacing for assembly and rework; fiducials; test points; connector access; strain relief.

**T3 (optimization)**
- Ratsnest length (HPWL), crossings, via count, bends, board area, silkscreen legibility, symmetry/aesthetics.

## 4. Process protocol

### 4.0 Mandatory first step: look up the vendor's recommended layout (user directive, 2026-10-28)

Before placing or routing any IC, module, power stage, connector or other part with layout-sensitive behavior, find and read the manufacturer's recommended layout. This runs before 4.1 and again whenever a new part is added or swapped.

| ID | Tier | Rule |
|---|---|---|
| DS-1 | T0 | For every non-trivial part (regulators, drivers, MCUs, RF modules, sensors, USB/ESD/protection ICs, gate drivers, ADC/DAC, transceivers), look up the datasheet "Layout"/"PCB layout guidelines"/"Layout example" section and any application note named in the datasheet (or published for that part family) BEFORE placing it. |
| DS-2 | T0 | Use web search or fetch tools to retrieve the current datasheet/app note when the PDF is not provided. Prefer the manufacturer's page. Record the document name and revision. |
| DS-3 | T0 | Extract and list as hard constraints: required component positions and distances, mandatory via/thermal-pad patterns, keepouts (antenna, sensor airflow/heat), copper area and layer recommendations, ground connection scheme, trace width/length limits, and the reference layout image/example if one is given. |
| DS-4 | T0 | Where the datasheet gives a layout example or reference design (EVM, Gerber, KiCad files), mirror its topology unless the board constraints prevent it. Say which deviations were made and why. |
| DS-5 | T0 | Datasheet or app-note guidance overrides every generic value in this file. If it conflicts with a rule here, follow the datasheet and note the conflict. |
| DS-6 | T0 | If no layout guidance can be found (part has none, document unreachable, or the section is truncated), say so explicitly, fall back to this file's generic pattern rules tagged [INFERENCE], and ask the user for the document if the part is critical. Never imply a datasheet check happened when it did not. |
| DS-7 | T1 | When several documents exist (datasheet, EVM user guide, layout app note), the more specific and newer one wins; cite it in the placement rationale. |
| DS-8 | T3 | Add each newly found, reusable number to Section 3 or the relevant Section 5 pattern with its source and tag, so the file improves over time (only when the user asks to update the file). |

Known cases where this matters most: TMC2209 (exposed pad, sense resistors, charge pump; Section 21 of the datasheet), ESP32 modules/chips (antenna keepout figures, ground vias), STM32 (hardware development app note), switching regulators and chargers (datasheet layout section and example), gate drivers, USB ESD/protection parts, Sensirion sensors (placement and airflow guide), EL/HV drivers.

### 4.1 Information to request before starting (ask, or state the default and proceed)

| # | Item | Default if not given |
|---|---|---|
| 1 | Board outline (dimensions, shape, corner radius) | Ask; do not guess |
| 2 | Mounting holes (positions, screw size) | Ask; treat as locked |
| 3 | Connectors: type, edge, position, cable direction | Ask; locked at edge |
| 4 | Enclosure: height limits, keepouts, antenna window, airflow openings | Assume none; warn |
| 5 | Layer count and stackup | 2-layer unless USB-HS, RF, dense QFN, or > 2 A switcher; then propose 4 |
| 6 | Fab and process (JLCPCB-class, copper weight, finish, impedance control) | JLCPCB, 1 oz, HASL; ENIG if pitch <= 0.5 mm |
| 7 | Assembly: hand / reflow, one or two sides, passive size floor | Reflow, one side, 0402 or larger |
| 8 | Voltage and current per rail and per connector; peak vs RMS; max working voltage | Ask for anything > 2 A or > 50 V |
| 9 | Critical nets/interfaces (USB, RF, crystal, switcher, motor, analog) | Derive from schematic; confirm |
| 10 | Thermal limits and sensor temperature accuracy needs | Ask when sensors present |
| 11 | May the schematic change (pin/gate swaps, part changes)? | No unless approved |
| 12 | Priority: cost vs size vs performance | Performance > cost > size |
| 13 | Existing board/schematic files; whether KiCad has them open | Never edit an open file; write variants to new files |

### 4.2 Placement order (lock each stage before the next)

1. Board outline, mounting holes, edge connectors, switches, LEDs, antenna position (T0, locked).
2. Protection at entry points: TVS/ESD directly at connector, fuse/PTC, reverse-polarity stage (Proto Express; Rohm).
3. Main/critical ICs near their dominant connector or signal group (MCU, RF module, driver, regulator). Keep noisy and sensitive blocks apart.
4. Tightly coupled support parts per IC in pin-distance order: switcher input cap > decoupling > crystal and load caps > RF matching > termination > FB divider/compensation > pull-ups.
5. Remaining passives; rotate so each part's pad faces its net.
6. Test points, fiducials, silkscreen last.

Sources/tags: order from Proto Express [CITED, secondary]; per-IC support order and re-check of ratsnest after each stage [INFERENCE]; later parts must never displace locked parts [INFERENCE].

### 4.3 Routing order

1. Netclasses and custom rules set first so DRC encodes intent [CONVENTION].
2. Critical nets: hot loops (input cap routed first), RF/antenna, crystal, USB pairs, sense/feedback lines, then clocks [CONVENTION; TI SLYT614 for switcher order].
3. Power: pours and wide traces; GND plane or pour completed with stitching.
4. Remaining signals (bus, GPIO).
5. Cleanup: teardrops, silkscreen, pour refill.
6. Freerouting only on non-critical remainder (Section 7.7).

On the Base Unit this is RT-60 (`routing.md`), as `pcbgen` runs it:

```text
--place   rules, net classes, placement, power copper, plane fan-out, script routes (#118), chamfered
--route   per [autoroute] stage: export DSN, prepare_dsn (settings, pour keep-outs), Freerouting -inc <skipped
          classes>, import, lock the stage's copper in `pcbgen routed`
            power    the power classes' open pins at class width
            signals  everything else, every power and GND pour a keep-out
          then the outer GND pours
--polish  stitching, teardrops (#208)
--check   DRC, parity, project checks, routing() (RT-05, RT-10…12, RT-44, RT-50, RT-66)
```

### 4.4 Pre-route checks (all must pass before routing)

- [ ] All fixed items unmoved; all parts inside outline; no courtyard overlap.
- [ ] Every IC has its decoupling, crystal, matching, and FB parts at the required distance (Section 3.7).
- [ ] Hot loops measured (polygon area) and acceptable (Section 7.3).
- [ ] Ratsnest crossings and congestion map reviewed; no cell above 0.7 utilization [INFERENCE].
- [ ] Antenna keepout, HV clearance/creepage, thermal spacing satisfied.
- [ ] Stackup chosen; impedance widths confirmed in JLC calculator if any controlled-impedance net.
- [ ] Netclass table and DRC rules loaded.

### 4.5 Post-route checks and tool commands

KiCad DRC from the command line (flags from the KiCad 10 CLI manual; confirm each flag exists in the installed 9.x version, see Section 8):

```
kicad-cli pcb drc --format json --units mm --severity-all --all-track-errors \
  --schematic-parity --refill-zones --exit-code-violations \
  --output drc.json board.kicad_pcb
```
- Exit code 0 = clean, 5 = violations [CITED, KiCad 10 CLI manual]. `--output` is not named in the notes [VERIFY].
- `--refill-zones` ensures zone-dependent clearances are fresh; `--save-board` works only with refill [CITED].
- `--schematic-parity` catches schematic/PCB drift [CITED].
- `kicad-cli pcb export` subcommands include gerber, drill, pos, stats, step, stl, glb, vrml, svg, pdf, dxf, ipc2581, odb++, ipc-d-356, gencad, brep [CITED, KiCad 10 manual]. Availability of `stats` in 9.x [VERIFY].
- `kicad-cli jobset run -f file.kicad_jobset [--stop-on-error]` batches checks and exports [CITED, KiCad 10 manual]; availability in 9.x [VERIFY].
- Automation surface: file-based edit (parse .kicad_pcb S-expression or pcbnew SWIG headless) then `kicad-cli` is most robust [INFERENCE]. IPC API since KiCad 9 needs a running GUI in 9 and 10; headless planned for 11 [CITED]. Never have the file open in the GUI while editing [INFERENCE].
- Custom rules: `.kicad_dru` starts `(version 1)`; custom rules are applied only if the file has no syntax errors [CITED]. Keyword list in Section 4.6.

Post-route checklist:
- [ ] DRC: 0 errors with zones refilled; every warning reviewed and justified.
- [ ] ERC and schematic parity clean.
- [ ] 100% connected; no unrouted nets in the JSON report.
- [ ] Gerber and drill view (KiCad viewer or JLC viewer); layer order and outline correct.
- [ ] BOM/CPL in JLC DFM preview; pin-1 and polarity rotations checked (KiCad and JLC rotation conventions differ).
- [ ] Order form: stackup, finish, via option (tent/plug/fill), impedance control, copper weight match the design.
- [ ] 3D viewer height/collision check (enclosure, connectors).
- [ ] Re-score metrics (Section 7.3) and compare to the pre-route estimate.

What DRC does NOT catch [CONVENTION unless noted]:
- Electrical intent beyond connectivity (wrong pin function, wrong net).
- Hot-loop area, decoupling distance, return-path continuity under fast nets, split-plane crossings (partially via zones).
- Stackup impedance and differential geometry correctness.
- Thermal adequacy; copper balance; mask-plug eligibility; solder paste.
- DFA items: fiducials, tombstoning symmetry, CPL rotation, orientation consistency, test-point side.
- Creepage across slots, unless the creepage constraint is in use [VERIFY keyword].
- Antenna keepout compliance with the module figure.
- Stale zone fills (KiCad warns before DRC but refill explicitly) [CITED].
- A via's net, in KiCad 10 [project, #244]. A via saved by python into a stale or empty zone fill takes that zone's net: call `UnFill()` on the zones before `SaveBoard`, then refill with `kicad-cli pcb drc --refill-zones --save-board`. A via over another net's zone outline (an In2 island) takes that net when the board is saved in pcbnew: keep vias out of other nets' zone outlines, and count via nets after every manual save (`hw/tools/tidy/board_diff.py`).

### 4.6 KiCad custom-rule keywords

| Item | Detail | Tag |
|---|---|---|
| Constraint keywords seen in docs | clearance, track_width, diff_pair_gap, diff_pair_width, length, skew, creepage, disallow | [CITED] KiCad source-docs mirror (unofficial) |
| Condition properties/functions seen | A.NetClass, A.NetName, A.Layer, A.Type, B.Type, A.inDiffPair('/USB*'), A.isPlated(), A.hasProperty(), A.getProperty() | [CITED] same mirror |
| Example HV rule | `(rule "HV clearance" (condition "A.NetClass == 'HV' \|\| B.NetClass == 'HV'") (constraint clearance (min "2.0mm")))` | [CITED] mirror; syntax of advanced examples inconsistent [VERIFY] |
| Example power width | `(rule "power width" (condition "A.NetClass == 'Power'") (constraint track_width (min "0.5mm")))` | [CITED] mirror |
| Example no-via region | `(rule "no vias under BGA" (condition "B.Reference == 'U1'") (constraint disallow via))` | [CITED] mirror [VERIFY] |
| Other keywords: edge_clearance, hole_clearance, silk_clearance, annular_width, via_diameter, hole_size, text_height, text_thickness | from memory only | [VERIFY] against docs.kicad.org |
| Suggested JLC rule values | clearance 0.15 (0.2 preferred); track 0.15; via hole 0.2; PTH hole 0.5 recommended; via diameter 0.45; annular ring 0.15 (0.18-0.25 preferred); hole-to-hole 0.2 (via) / 0.45 (pad); copper-to-edge 0.3; silk-to-pad 0.15; text height >= 1.0 and thickness >= 0.15; mask web 0.10 | [CONVENTION] |
| Board Setup | Minimum thermal relief spoke count raises DRC violations; teardrop defaults for round, rectangular, track-to-track in Board Setup | [CITED] KiCad 9 manual |
