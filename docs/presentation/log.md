# Build log for the talk

A running record of how UpBox gets built, one entry per human gate, so the talk ([story.md](story.md)) can be updated from facts written down at the time instead of from memory.

## How an entry is added

The human steps in after each gate (G0–G6, the GitHub milestones) is approved, or after another milestone worth showing. At that point a session:

1. Refreshes `data/issues.json` and `data/prs.json` (commands in [data/README.md](data/README.md)).
2. Takes a snapshot: `python docs/presentation/make_assets.py <YYYY-MM-DD-name> [--pcb <board>]` and `python docs/presentation/make_timeline.py <YYYY-MM-DD-name>`. Add anything new the gate produced (enclosure renders, bring-up photos, scope captures) by hand into the same folder.
3. Appends an entry below, using the template.
4. Updates the matching slide in `story.md`, and the key numbers if they changed.
5. Commits on `docs/presentation`.

Template:

```markdown
## YYYY-MM-DD: <gate or milestone>

- **Gate:** G<n> <name>, approved by <who> on <date> (issue/milestone link), or "not a gate"
- **What the human decided:** the calls only the human made, and any deviations approved
- **What the agents did:** maps, tickets, PRs, sessions in parallel
- **Numbers since the last entry:** issues closed, PRs merged, active days
- **Snapshot:** `snapshots/<folder>/` and what is in it
- **Lessons:** what went wrong or needed a process change
- **For the talk:** the one picture and the one sentence this entry adds
```

---

## 2026-04-12: first attempt, parked

- **Gate:** not a gate
- **What happened:** the repo was bootstrapped with a vendored "bob-core" hardware-agent orchestrator (6 commits). It was left alone until October.
- **For the talk:** optional aside: the first try used a custom orchestrator, the second used plain Claude Code with skills, and the second one worked.

## 2026-10-23: wayfinding the architecture

- **Gate:** not a gate (feeds G1)
- **What the human decided:** v1 scope and port counts, own firmware instead of OnStepX, MCU, host protocol direction, power topology, licences, enclosure approach, the rejection of a smart flat panel
- **What the agents did:** one map issue ("UpBox v1 architecture") with 13 decision tickets (research, grilling, one prototype), all closed the same day, written up as ADRs 0001–0006
- **Numbers:** 16 issues opened, 14 closed, 10 commits
- **For the talk:** slide 5. The map issue with its ticket list is the picture.

## 2026-10-24 to 26: G0 Foundations, mostly done

- **Gate:** G0 Foundations, **still open**: 3 of 4 issues closed, "Order physical samples and list dev boards on hand" (#19) waits on the human
- **What the human decided:** the process (gates, block contracts, calculations instead of SPICE, who merges what), the schematic tool after the spike (ADR 0008), the BTS7008-1EPP switch (ADR 0007)
- **What the agents did:** repo layout and CI, the five-candidate schematic tool spike, schematic readability research, 55 rules (`REQ-SCH`), the schcheck rule checker
- **For the talk:** slide 6

## 2026-10-26: v1 Base Unit schematic complete

- **Gate:** G2 Schematic freeze, **not yet formally closed**: its milestone has 2 of 2 issues closed and the full schematic is on `main`. G1 Architecture and interface freeze is also still open (2 of 9 closed: pin map, power budget; the host protocol, the connector list and the end-to-end slices remain).
- **What the human decided:** each block contract and its deviations (Power Output, Input Protection, Logic Power, MCU, Stepper, Sensors, Flat Panel, Storage/IO, Fan Output, ESD), plus who merges the hardware PRs (always the human)
- **What the agents did:** 10 block contracts with calculations and traceability, then the generated sheets: six sessions in parallel, followed by seven more PRs for ESD, fan, DFU, SWD and thermal
- **Numbers:** 35 PRs merged over 23–26 Oct, 46 issues closed
- **Snapshot:** [`snapshots/2026-10-27-schematic-v1/`](snapshots/2026-10-27-schematic-v1/): all 20 sheets (PNG + PDF), the Power Output block test, the PCB draft renders, the timeline chart
- **Lessons:** sessions sharing one checkout overwrote each other's work, so each session now gets its own worktree; stacked PRs need an explicit merge order; the agents cannot download datasheets
- **For the talk:** slides 7–8. The root sheet and the timeline chart are the pictures.

## 2026-10-27 to 28: G2 Schematic freeze, review by agent reviewers

- **Gate:** G2 Base Unit schematic freeze, gate issue "G2: Base Unit schematic freeze" (#128), **approved by the human on 2026-10-28** (closed 19:22 UTC, right after PR #162 set every sheet and block contract to REVIEW). From here a circuit change needs a `change-request` issue. Carried into layout as accepted open items: the I²C rise time at 97 %, and the PJ-242 pad mapping, which needs a sample (#79).
- **What the human decided:**
  - Round 1 (27 Oct), decisions A1–A9 in `docs/reviews/2026-10-27-triage.md`:
    - add an input overvoltage cut-off;
    - J6 becomes the 5 A Host output;
    - keep the G0B1 MCU and the Fan Output;
    - drop the Light Output INA226;
    - cap stepper run current at 1.1 A;
    - the cost model is JLCPCB Economic PCBA.
  - A2 was decided, then **reversed by the human after the calculation**: gating the Host start would have dropped PGD above about 75 µF, so the start stays ungated with CTIMER sized for a 2.2 mF Host. DIY-02 was rejected on SOA.
  - Round 2 (28 Oct), decisions B1–B5 in `docs/reviews/2026-10-28-triage.md`:
    - the BTS7008 turn-on into a large Host capacitance is accepted as a risk, to be measured at bring-up;
    - stepper hold current is capped at 0.33 A;
    - a UCPD STROBE start-up rule is added;
    - the DIY savings are taken.
- **What the agents did:**
  - Two **reviewer agents** with opposite briefs, both in `.claude/agents/`:
    - `hw-reviewer-strict`: a picky senior engineer who re-derives every calculation from the datasheets;
    - `hw-reviewer-diy`: a builder who cuts JLCPCB cost per box.
  - Round 1 found 20 strict and 24 DIY findings (0 blockers, 5 major).
  - An orchestrator session spot-checked the claims and merged both reviews into one triage table of decisions for the human.
  - Every decision became a `change-request` issue: 5 in round 1, 7 in round 2. Each was done as its own PR in parallel sessions.
  - Round 2 re-reviewed the changed design and found 1 blocker, 2 major and 7 minor issues, all closed by the round-2 change requests.
  - The agents also:
    - added Function and Requirements side columns to every sheet;
    - wrote ADR 0012 (scripted placement and power copper, autorouted signals);
    - ran a placement-and-routing spike on the Power Output block test;
    - proposed two block floorplans (option A approved);
    - wrote a `kicad-regen` skill that checks and regenerates stale KiCad files.
- **Numbers since the last entry (27–28 Oct):** 20 issues closed, 30 PRs merged, 52 commits on main. Totals: 96 issues (66 closed), 65 PRs merged, 12 ADRs. Estimated cost per box: about $79 before the reviews, about $77 after.
- **Snapshot:** [`snapshots/2026-10-28-g2-review/`](snapshots/2026-10-28-g2-review/):
  - all 20 sheets with the new side columns;
  - board renders after the floorplan;
  - `floorplan/option_A_approved.png` and `option_B.png`;
  - `pnr_spike/` (the routed two-channel Power Output test board);
  - the timeline.
- **Lessons:**
  - Two reviewers with conflicting goals (rigour against cost) bring out the real trade-offs; one reviewer would only have added parts.
  - The human must see each finding next to its interaction with the other findings, not as two separate lists.
  - A decision can flip once the calculation exists (A2), so decide after the numbers, not before.
  - The second round still found a blocker, so one review round is not enough before a freeze.
- **For the talk:** a new slide, "Agents review agents". Pictures: the Input Protection sheet before (`2026-10-27-schematic-v1/schematic/base_unit-02.png`) and after (`2026-10-28-g2-review/schematic/base_unit-02.png`), plus one row of the triage table.

## 2026-10-28 to 29: building the placement script (not a gate)

- **Gate:** not a gate. This is a progress snippet on the way to the G4 layout review.
- **What the human decided:**
  - Floorplan revision R1 and the H3 standoff position: four positions were compared and P3 was chosen.
  - Six audit deviations approved.
  - The 12 V spine loss result (PB-10).
  - The thermal rule for the BTS7008 switches is restated as a target: RthJA ≤ 70 K/W per switch, met by at least 8 vias into the +12 V plane, instead of 300 mm² of top copper.
- **What the agents built:**
  - **`pcbgen --place / --route / --check`** (PR #163) grew out of the routing spike. It is about 1,800 lines of Python on KiCad's `pcbnew` API, and `board.toml` is the only source:
    - fixed parts (connectors, holes, board link) are checked and never moved;
    - blocks are placed into their floorplan rectangles;
    - power copper and the 12 V spine are scripted;
    - signals are autorouted;
    - DRC, schematic parity and the project's own checks run on every build.
  - **Your rules became a skill** (PR #169): your 1,171-line placement and routing rulebook, tiered T0–T3 with a source for each rule, is now the `pcb-layout` skill. It comes with a *rule → check map* that marks each rule as enforced (the build fails), declared per block, human review, or missing. Every missing check has a ticket (#112, #165, #167).
  - **Datasheet-first audit** (PR #171): every IC's layout section in its datasheet was compared with the placement, and the results were written to `docs/layout/<block>.md`. For example, the LM5069 bypass capacitor moved from the VIN pin to the sense resistor, as its datasheet says.
  - **Seed placement of every block** (PR #181), then block-by-block layout (PRs #182–#187): the Power Output switches, Dew Probes, Ambient Sensor, Fan Output, IO expander and EEPROM.
- **The improvement loop worth telling:** every comment from your review became a check that fails the board, so the same mistake cannot come back:
  - you saw a diagonal fan-out stub, so tracks must now run at 0/45/90°;
  - you saw a TVS with a single ground via, so capacitors and TVS diodes now get 2–3 vias each;
  - the rules pass found too few vias where the spine changes layer at SMD pads, so a via-current check now counts them (PR #177). That check then showed the spine loss over its budget, which went back to you to decide.
  - The placement review checklist now runs on every placement and every variant.
- **Numbers since the G2 entry:** 15 PRs merged (28 Oct evening to 29 Oct), 16 blocks with placement tables in `board.toml`.
- **Snapshots:**
  - [`snapshots/2026-10-29-placement-seed/`](snapshots/2026-10-29-placement-seed/) (main at PR #181): every block on the board for the first time, the spine pours on F.Cu and In2, the spine check's cross-sections, the floorplan before and after R1, the H3 options.
  - [`snapshots/2026-10-29-blocks-laid-out/`](snapshots/2026-10-29-blocks-laid-out/) (main at PR #187): board renders and top copper after the block-by-block layout.
- **Lessons:**
  - A human review comment fixed by hand comes back, but one turned into a check does not.
  - Rules written down with their sources (datasheet section, application note) let the agent argue from the datasheet instead of from habit.
  - When a rule can't be met as written (300 mm² of copper per switch), restating it as the physics it stands for (RthJA) found a layout that meets it.
- **For the talk:** a before/after of the board, the empty outline on 27 Oct (`2026-10-27-schematic-v1/pcb/render_top.png`) against every block placed on 29 Oct (`2026-10-29-blocks-laid-out/pcb/render_top.png`), plus the line "every review comment becomes a check".

## 2026-11-01: the autorouter hits its limit, the human takes over routing

- **Gate:** routing hand-off on the way to G4 ("Full-board autoroute, cleanup and all checks green" #119, then "Layout review gate (G4 entry)" #120, both open). **This is the first point in the project where the agents could not finish a step, and the plan changed to "human finishes by hand".**
- **What happened:**
  - Placement finished, with every block off its seed position, and the agents scripted the critical routes: USB pair, crystal and SWD (PR #233).
  - The rest went to a staged autorouter (Freerouting driven by `pcbgen --route`): power first, then each block's own nets, then the signals between blocks (PR #235).
  - Its first pass left 421 connections unrouted and cut through the planes. Each fix brought the count down: typed power layers, block-local stages, 12 V taps, and freezing the Input Protection cluster as script copper.
  - It stalled at **84 open connections after 30 passes (1 h 34 min)**.
  - A pin swap cut ratsnest crossings by 15 % but not the open count, so it was dropped.
- **What the human decided:** stop tuning the router, open the PR, and **hand-finish the routing in KiCad**, starting from the 30-pass routed variant. The router's copper is locked in its own group so the hand work builds on it. The 0.15 mm 12 V clearance area around the Input Protection controllers was approved.
- **Why the agent stopped:** with signals limited to two layers (L1/L4, because L2 is GND and L3 is the 12 V plane), the router runs out of channels around the MCU, the board link (J14) and Input Protection. Every further change moved the open count by a few connections, not tens.
- **What the agents left the human:**
  - **A known-failure list** for the routed variant: the J14 spine at 8.1 against 8.2 oz·mm, FP_LIGHT open, a 0.25 mm neck on STEPPER2_OB1, 3 nets off their required layer, and 17 sharp corners.
  - **Routing rules RT-01…RT-90** in the `pcb-layout` skill, with checks, so `pcbgen --check` still judges the hand-routed board.
- **Also since the last entry (29 Oct evening to 1 Nov), 36 PRs merged:**
  - placement of the Stepper, Light, Servo and MCU blocks;
  - placement metrics (HPWL, crossings, congestion) and loop-area checks;
  - copper polish (merged pours, fillets, teardrops, GND stitching) and via-block checks;
  - a reopened G2 batch (#173: datasheet capacitors, bring-up test pads, an inside-air sensor);
  - new front jacks;
  - 3D models for every footprint;
  - CI moved to self-hosted WSL runners.
- **Snapshot:** [`snapshots/2026-11-01-autoroute-limit/`](snapshots/2026-11-01-autoroute-limit/):
  - `placed/`: `main`, fully placed, unrouted;
  - `routed_30_passes/`: the router's best result, with `copper_all-01.png` showing F.Cu + B.Cu;
  - `open_connections.svg/.csv`: the open count after each router change.
- **Lessons:**
  - **Know where the agent stops.** The agents took the board from an empty outline to fully placed, with scripted power copper and critical routes. Dense signal routing on a 4-layer board with two signal layers is where autorouting plus rules stopped converging.
  - The right move was to recognise the plateau (−24 over the last steps against −274 at the start) and hand over with a failure list and checks, instead of tuning for another day.
  - The hand-off is cheap because the checks stay. The human routes, and the same `--check` tells them when the board is done.
  - Freezing a cluster that is hard to route (Input Protection) as script copper helped more than any router setting.
- **For the talk:** an **important point**, its own slide. Pictures: `open_connections.svg` (the plateau) and `routed_30_passes/copper_all-01.png`. One line: "The agents placed the board and drew the critical routes; the dense signal routing came back to the human, with a list of what's open and the checks to prove it's finished."

## 2026-11-04: hand-off to human routing, the end of the talk's story

- **Gate:** routing hand-off before the G4 "Layout review gate (G4 entry)" (#120). PR #235 merged on 4 Nov. **The talk ends here: from now on the human routes, and the agents check.**
- **What happened after 1 Nov:** one more push, three days with only a handful of commits but long agent sessions:
  - Tried and dropped: JLC's 0.127 mm signal rules gave 80 open, and pin-facing swaps made it worse at 92.
  - **The agent scripted the power nets itself** (`hw/tools/pcbgen/netroute.py`): the stepper coils with via-pair hops on L4, a +3V3 trunk mostly on In2, and GND / +12 V stitch vias. That brought the count from 90 to 69, then 64.
  - The full run from the committed `board.toml` leaves **61 open connections**.
  - The committed board passes `pcbgen --check --unrouted` with 0 FAIL.
  - CI had to skip the board-only spike archives before the merge.
- **What the human decided:** merge the router and the scripted power routes, and **finish the remaining 61 connections by hand in KiCad**, starting from the routed copy `hw/base_unit.variant-final` (autoroute worktree, untracked). The routed copper sits in the locked group `pcbgen routed`. Approved along the way: the 0.15 mm DRU rule that adds U1801 to the TPS259470L.
- **The whole router story in one chart:** 421 → 84 by tuning Freerouting, then 84 → 61 by having the agent script the power nets the router handled badly. The last ~60 are dense signal escapes around the MCU, the board link (J14) and the frozen Input Protection cluster, where two signal layers run out of channels.
- **Numbers at the hand-off:**
  - 12 days of work (23 Oct–4 Nov);
  - 117 issues (81 closed), 117 PRs merged;
  - 265 commits on main, 315 co-authored by Claude;
  - 12 ADRs;
  - about 75 Claude sessions in 36 worktrees.
- **Snapshot:** [`snapshots/2026-11-04-handoff-to-human-routing/`](snapshots/2026-11-04-handoff-to-human-routing/):
  - `routed_final/`: renders, top copper, F.Cu + B.Cu of the board handed to the human;
  - `open_connections.svg/.csv`: the full 421 → 61 history, coloured by router tuning, tried, scripted, handed over;
  - `timeline.svg`: activity per day; the last three days show the routing grind.
- **Lessons:**
  - When the general tool plateaus, an agent writing a *specific* tool for the hard part (scripted power nets) still gains ground (−29). It doesn't close the gap.
  - Stop on a plateau, not on a deadline: the last three attempts moved the count by single digits.
  - What the human gets is not just a half-routed board. It comes with a list of what's open, locked agent copper, and the same checks that will judge the finished board.

## 2026-11-05 to 06: the agent as PCB designer, a visual finish loop

- **Gate:** not a gate. The hand-off plan changed: instead of routing the 61 open connections by hand, the human asked Claude to **take the role of a PCB designer** and finish the board itself: look at the board, make space for the remaining tracks, and wire the 12 V and GND planes smartly.
- **What the agent did:** a loop on a working copy of the board (`hw/base_unit.variant-finish`, from the routed variant):
  1. **Look:** render a window around each open connection, one image per layer, with the ratsnest lines drawn in.
  2. **Decide:** rip the router tracks that wall in a pin or cut a pour into islands, move a jumper, or add a route to the board's route table.
  3. **Apply** with the agent's own scripts (`apply.py`, `rip.py`, `bridge.py`, `islands.py`, plus new `netroute.py` options for fills, soft vias, layer boxes and spine cost).
  4. **Check:** refill the planes, run DRC and the spine check, and count how many pieces each plane is in. A batch that made things worse was thrown away.
- **Result:** 61 → 55 (checkpoint 4, 5 Nov) → **38 open connections** (checkpoint 6, 6 Nov), with no new DRC errors, every plane still in one piece, and the 12 V spines passing.
- **What it found on the way:**
  - Freerouting can't do a finishing pass on an already routed board (a zero-length track hangs it, and the prepared design file loads empty), so the finishing has to be done by the agent's own tools.
  - **Signal runs on the 12 V plane layer can fence off islands of the plane:** one INA_ALERT run cut off 142 mm². Plane pieces are now counted after every batch, and In2 got a routing cost.
  - Two servo nets whose pours had been cut into islands were moved to the ServoOut net class. Ripping three crossing signals rejoined the U902 input rail.
  - The J14 12 V spine strip on In2 runs under the MCU with only 0.5–1.8 oz·mm of margin, which is little room for anything else to cross.
- **What's left (38):** pins walled in on the top layer:
  - U1901 (left pins);
  - U1601 (pins 11/14/16/19);
  - U1701 (+3V3);
  - J2 (CC2, VBUS);
  - three GND pads (C808, R216, U203.7).

  These need targeted rip-up or a part moved. The agent stopped at this point instead of moving parts on its own.
- **Not committed:** the `netroute.py` options and the ServoOut class change sit uncommitted on `feat/finish-route-119` in the autoroute worktree. The checkpoints are in that session's scratchpad.
- **Snapshot:** [`snapshots/2026-11-06-agent-finish-loop/`](snapshots/2026-11-06-agent-finish-loop/):
  - `board_38_open/`: renders and copper of checkpoint 6;
  - `visual_loop/`: frames the agent looked at: the before/after of the whole board, close-ups of the walled-in pins at U1901, U1601 and J2, a GND pad at C808, and `isl12.png`, the In2 +12 V plane with a signal fencing off an island;
  - `open_connections.svg/.csv`: the full history, now 421 → 38.
- **Lessons:**
  - **Giving the agent eyes changed what it could do.** The general router had stalled. With a render of each problem, the agent made local, designer-style moves (rip this, bridge that, recheck the planes) and took the count down another 23.
  - The loop works because every step is checked: DRC, plane pieces and spines after each batch, and rollback to the last checkpoint.
  - It still stops where a designer would start moving parts. Walled-in pins are a placement question, and placement belongs to the human.
- **For the talk:** slide 11 gets a second half, "then we gave it eyes", with `visual_loop/before_after.png` and one close-up (`c_u1901.png`), and the chart now ends at 38.

## Next steps after the talk (the plan as of 2026-11-06)

1. **Finish routing** (#119): the last 38 open connections in `base_unit.variant-finish`. Either the human moves or rips up around the walled-in pins (U1901, U1601, U1701, J2, three GND pads), or approves the agent moving parts. Then commit the finish tools and board and get `pcbgen --check` to 0 FAIL with no unrouted nets.
2. **Agents review the human's routing:** the same `--check`, DRC, the spine and thermal checks, and a layout review against the `pcb-layout` rules, ending at the "Layout review gate (G4 entry)" (#120). The roles from the schematic stage are reversed.
3. **Open layout tickets before fab:**
   - thermal vias in the FET tab pads (#174);
   - the board finish, ENIG for the 0.5 mm pitch parts (#176);
   - DFM checks: part-to-edge, fiducials, orientation (#166);
   - copper polish zone settings (#207);
   - Stepper 2 VMOT cap (#229);
   - the Extension link J14 and standoff holes (#228, #230);
   - the open change requests (#173 G2 reopen batch, #188, #194).
4. **G3 Mechanical:** order a Hammond 1455L1201 (#99) and fit-check a printed dummy board in it (#100).
5. **Layout gate #79:** check the project footprints and pad mappings against real samples (needs #19, order samples).
6. **G4 Fab release:** a live JLCPCB stock check of the BOM (buy the TPS259470L and STM32G0B1 ahead), then the human places the order.
7. **G5 Bring-up:** the block contracts become the measurement checklist. The named risks get measured first: the BTS7008 turning on into a 2.2 mF Host, box heat, and stepper ripple.
8. **Firmware and host software** (the G1 slices #22–#27: USB identity, switch and meter a Power Output from the UpBox Server, NINA and Ekos, short-circuit reporting, host protocol v0). Under the agreed process these run unattended between gates, with Claude merging on green CI.
9. **G6 Release.**

- **Next log entry:** when the routing passes `--check`, or at the G4 layout review gate (#120), whichever comes first.
