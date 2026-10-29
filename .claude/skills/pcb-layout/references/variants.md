<!-- Split from the PCB placement and routing rules (MartinLaza, 2026-10-28), Section 6. Tags and tiers: ../SKILL.md. -->

## 6. Variant and optimization protocol

### 6.1 Principles

- VAR-01 [CITED] Tool-using agents with DRC/engine feedback outperform open-loop LLM baselines (PCBWorld, arXiv 2607.05915). PCB-Bench reports substantial gaps in LLM spatial placement reasoning (ICLR 2026 poster). Therefore: propose structured variants (floorplan, orientation, side), compute metrics with deterministic scripts, and verify with kicad-cli. Do not emit coordinates blindly [INFERENCE].
- VAR-02 [CITED] Freerouting's keep/undo gate: reject a candidate if more opens or more clearance violations; otherwise keep only if the scalar score strictly improves; stop at < 1% relative gain. Reuse this accept/reject pattern.
- VAR-03 [INFERENCE] Never overwrite the user's file; write variants to `*_varA.kicad_pcb`, `*_varB.kicad_pcb`; snapshot each (copy file, SVG/PNG via kicad-cli) so reverts are possible. Use one scoring script for all variants.

### 6.2 Generating 2-3 structurally different variants [INFERENCE unless noted]

| Variant | Driver | Structure |
|---|---|---|
| A | Connector/mechanics-driven | Connectors, holes, enclosure openings define the edge layout; ICs follow nearest connector |
| B | Signal-flow-driven (min HPWL) | Blocks ordered along the main signal path; MCU centered; connectors follow |
| C | Thermal/power-loop-first or alternate side/rotation strategy | Power stage and loops designed first (tight hot loops, heat spread); rest fills; or bottom-side passives / 90-degree rotation of the whole block |

- Seeds must differ structurally (different block floorplan, side assignment, rotation), not by small jitter, to avoid local optima.
- Each variant gets local refinement: swap/rotate/nudge a part, accept only if score improves, bounded iterations (3 rounds or < 1% gain).
- Generate fewer than 3 if constraints leave only one sensible floorplan, and say so. No evidence that 3 is optimal [Gap].

### 6.3 Hard gates (must pass or variant is discarded; Tier 0) [INFERENCE]

- All parts inside the outline; fixed items unmoved; mechanical keep-outs respected.
- No courtyard overlap; fab minimums met (Section 3.1).
- After routing: DRC errors = 0 (kicad-cli, zones refilled); 100% connected.
- Datasheet-mandated layout items present; HV clearance for the stated voltage; antenna keepout.
- Polarity/pin-1 sanity; schematic parity clean.

### 6.4 Metrics and how to compute them (all [INFERENCE]: own synthesis, validate on known boards first)

KiCad provides natively: DRC (JSON, exit code), unrouted count, schematic parity, stats/position exports. It does NOT provide HPWL, crossings, congestion, hot-loop area, decoupling distance or thermal spread; compute from footprint/pad/track geometry via pcbnew SWIG or by parsing the .kicad_pcb [CITED/INFERENCE].

| Metric | Definition / computation | Direction | Used at |
|---|---|---|---|
| HPWL | Per net: half-perimeter of pad-centre bounding box; total = sum w_n * HPWL_n; weight critical nets x3-5; exclude GND (plane) and handle power separately. MST length is closer to routing | lower | pre-route |
| Critical-net length | Estimated (MST) or routed length of critical nets (clocks, USB, RF, FB, sense) | lower | both |
| Ratsnest crossings | Count pairwise intersections of MST segments of different nets on the same side; report raw | lower | pre-route |
| Congestion | Grid 1-2 mm; demand per cell / (cell width / (track + clearance) x signal layers); report max, 95th percentile, count of cells > 0.7 | lower | pre-route |
| Hot-loop area | Polygon area through Cin pad - IC VIN - IC PGND - Cin return (buck); SW - diode - Cout - GND (boost); gate-driver and half-bridge loops. Pre-route from pad coordinates; post-route from track polylines | lower | both |
| Decoupling distance | Per IC power pin, distance to nearest decoupling cap pad; also loop polygon (cap pad1 - Vpin - GND pin - cap pad2) | lower | both |
| Via count | Total vias, plus vias on critical nets (should be 0 on crystal/RF/hot loops) | lower | post-route |
| DRC violations | `kicad-cli pcb drc --format json` count by severity | 0 | post-route |
| Unrouted items | From DRC JSON | 0 | post-route |
| Board area | Edge.Cuts polygon area (or `kicad-cli pcb export stats` [VERIFY 9.x]) | lower | both |
| Layer count/cost class | Layers, min feature class, via type vs fab capability | lower | both |
| Thermal spread | Min pairwise distance between parts > X W, or Gaussian-kernel heat sum on grid; copper/vias under exposed pads present | lower peak | pre-route |
| Freerouting-style router score | 1000 minus penalties (opens ~333 first half / ~667 second half; clearance violations 25 pts/pair + 300 pts per mm overlap, divided by D = max(1, pins x signal layers)); optimizer score 1000 minus excess length vs MST (weight 1000), excess vias (2000 each/D), excess bends (500 each/D) | higher | router quality [CITED Freerouting scoring.md] |

Note Freerouting weights vias as the most expensive efficiency cost (2000 vs 1000 length vs 500 bends) [CITED].

### 6.5 Default soft-score weights [INFERENCE, UNVALIDATED STARTING POINT]

S = sum_i w_i * norm_i, lower is better. norm_i = (x - min) / (max - min) across the variants, so weights are comparable. Always show raw values.

| Metric | Default weight |
|---|---|
| Critical-net length | 0.25 |
| Hot-loop area / decoupling distance | 0.25 |
| Congestion | 0.20 |
| HPWL | 0.15 |
| Board area | 0.10 |
| Via count | 0.05 |
| Sum | 1.00 |

- Adjust weights to the project: raise hot-loop weight for switchers > 1 A; raise congestion for dense QFN; raise area for a tight enclosure. State changes to the user.
- Normalized min-max exaggerates small differences when variants are nearly equal: also report raw deltas and treat differences < 5% raw as ties [INFERENCE].

### 6.6 Tie-breakers (in order) [INFERENCE]

1. Fewer layers.
2. Fewer vias (and zero vias on critical nets).
3. Hand-assembly friendliness and silkscreen legibility.
4. Symmetry and aesthetics.

### 6.7 Worked example (illustrative numbers, not from a real board)

Both variants pass all hard gates (DRC 0, 100% connected). Variant C failed gate (4 DRC errors) and is discarded before scoring.

| Metric (raw) | Weight | Var A | Var B | norm A | norm B | A weighted | B weighted |
|---|---|---|---|---|---|---|---|
| Critical-net length (mm) | 0.25 | 142 | 118 | 1 | 0 | 0.25 | 0.00 |
| Hot-loop area (mm2) | 0.25 | 9.5 | 14.0 | 0 | 1 | 0.00 | 0.25 |
| Congestion (cells > 0.7) | 0.20 | 3 | 9 | 0 | 1 | 0.00 | 0.20 |
| HPWL (mm) | 0.15 | 1260 | 1105 | 1 | 0 | 0.15 | 0.00 |
| Board area (mm2) | 0.10 | 2400 | 2600 | 0 | 1 | 0.00 | 0.10 |
| Via count | 0.05 | 38 | 52 | 0 | 1 | 0.00 | 0.05 |
| Total S (lower is better) | 1.00 | | | | | 0.40 | 0.60 |

Reading: A wins (0.40 vs 0.60). B is better on critical-net length and HPWL (signal-flow driven) but has a 47% larger hot loop and worse congestion. Sensitivity: B overtakes A only if (w_critical + w_HPWL) exceeds (w_loop + w_congestion + w_area + w_via). The question that would change the answer: is the switcher > 1 A? If not, raise signal weights and B may win. Report format: table of variants x metrics, winner, why, what each loser is better at, and the one question that would change the answer [INFERENCE].

### 6.8 Local-optimum avoidance [INFERENCE unless noted]

- Structurally different seeds (6.2); do not iterate on one seed only.
- Freerouting offers greedy/global/hybrid update strategies and sequential/random/prioritized item selection because greedy hill-climbing gets stuck [CITED CLI args]. For manual refinement: allow a worse move only if it unlocks a Tier 1 rule.
- Swap partner positions of symmetric parts; rotate parts to face their nets; re-run the ratsnest metric after each stage.
- If the best variant's weak metric stays bad after 3 rounds, change the structure (6.9), not the nudge.

### 6.9 When to change layer count, package, or pins (cheapest first) [INFERENCE]

1. Rotate/flip passives.
2. Swap equivalent pins/gates and re-assign GPIOs (needs schematic change and user approval; pin/gate swap uses "Update PCB"; KiCad swap tooling not verified here [VERIFY]). Candidates: GPIO, FPGA banks, resistor-network pins, multi-gate logic, op-amp units.
3. Move part to the other side.
4. Change package/pitch (e.g., 0402 to 0603 for hand assembly; QFN to larger-pitch variant).
5. Add a layer: 2 to 4 usually cuts area, via count and length problems; triggers: USB HS, RF with controlled impedance, dense QFN, > 2 A switcher loop, congestion > 0.7 after 3 rounds. Weigh fab cost.
6. Enlarge the board last.

### 6.10 Freerouting versus manual routing

| Situation | Choice | Tag |
|---|---|---|
| Critical nets (hot loops, RF, crystal, USB pair, sense, FB, shunt Kelvin) | Manual, lock afterwards | [INFERENCE] |
| Power distribution | Pour/manual; exclude with `-inc GND,VCC...` | [CITED option] |
| Low-speed digital remainder, simple 2-layer | Freerouting, then DRC in KiCad (do not trust its own DRC) | [INFERENCE] |
| Dense QFN escape, bus planning, diff pairs, length match, impedance | Manual; Freerouting weaknesses here unconfirmed | [VERIFY] |
| Rework after an autoroute | Remove existing tracks first, per docs | [CITED integrations.md] |

Freerouting facts [CITED]: DSN/SES workflow; CLI `-de`, `-do`, `-mp` max passes, `-mt` optimizer threads (0 disables), `-oit` improvement threshold default 0.1%, `-inc` ignore net classes, `-us greedy|global|hybrid`, `-is sequential|random|prioritized`, `--router.via_costs=150`, `--gui.enabled=false`, `-drc` JSON; requires Java JRE 25; routing can take minutes to hours; KiCad plugin from PCM; API/MCP in beta. tscircuit autorouter, DeepPCB and RL/LLM research code are experimental (DeepPCB claims unverified; tscircuit outputs still had DRC issues in 37 dataset cases). Treat all as [VERIFY] for production use.

### 6.11 Iteration loop and stop criteria [INFERENCE]

1. Collect constraints (4.1). Set netclasses/rules.
2. Floorplan blocks; generate 2-3 variants (6.2).
3. Check hard gates on placement (6.3).
4. Score pre-route metrics (6.4) with the single scorer.
5. Quick-route only critical nets for feasibility (hot loops, clocks, USB, RF).
6. Pick the best; refine locally (swap/rotate/nudge).
7. Full route; DRC (4.5); re-score.
8. Review checklists per pattern; report.

Stop when ALL are true:
- Hard gates pass (DRC 0, 100% connected).
- All Tier 1 checklist items pass or have a stated, accepted exception.
- Score improvement < 1% over the last round, or 3 refinement rounds done.
- Congestion max <= 0.7 (or user accepts).
Otherwise: escalate to a structural change (6.9) or ask the user the one deciding question.
