# How we built UpBox: an AI-agent hardware workflow

Material for a ~20 minute talk to colleagues. The main theme is the agent workflow: how Claude Code was set up and how the work was split between agents and a human. UpBox is the worked example. Numbers are from the repository on 2026-11-04. [log.md](log.md) records each gate as it happens; `snapshots/<date>-<name>/` holds the images taken at that point and `data/` the raw exports.

## The one-line story

Between **23 and 28 October 2026**, one engineer and Claude Code agents took UpBox from "loose idea" to a **complete, CI-checked v1 Base Unit schematic** (20 sheets), put it through two rounds of review by agent reviewers, brought it to the G2 schematic freeze, and approved a board floorplan. By **4 November** the agents had placed the whole board and routed all but 61 connections; by **6 November** a visual finish loop had brought that to 38. The engineer made the decisions and approved them. Agents did the research, the writing, the calculations and the code that generates the schematic.

## Key numbers

| | |
|---|---|
| Active days | 12 (23 Oct–4 Nov): 4 to a complete schematic, 2 to review it and reach G2, 6 to place the board and push the router until the hand-off |
| Issues | 117 (81 closed), most of them decision tickets; change requests from the reviews and the layout |
| Pull requests | 117 merged |
| Commits on main | 265 non-merge, 315 co-authored by Claude across all branches |
| ADRs | 12 architecture decisions |
| Design reviews | 2 rounds × 2 reviewer agents (strict engineer, DIY cost), 83 findings, 14 human decisions |
| Block contracts | 10 (`REQ-*`) with 10 traceability tables (`TRACE-*`) |
| Schematic style rules | 55 (`REQ-SCH`), checked in CI by our own checker |
| Python written for hardware | ~2,000 lines of block code, ~3,000 tools, ~3,500 calculations |
| Datasheets cited by calculations | 37, stored in the repo |
| Claude sessions | ~75 sessions, 36 git worktrees open at the hand-off |
| Routing | 421 open connections on the first autoroute → 61 at the hand-off → 38 after the agent's visual finish loop |
| Schematic | 20 sheets: 1 root + 19 block instances (Power Output ×5, Stepper ×2, Dew Probe ×2…) |

`lines_added` in `snapshots/2026-10-27-schematic-v1/timeline.csv` is mostly generated KiCad files, so don't use it as a "lines of code" figure.

Chart: `snapshots/2026-10-27-schematic-v1/timeline.svg` (commits, issues closed and PRs merged per day).

---

## Slide plan (≈20 min)

### 1. What is UpBox? (1 min)

An open-source controller box for one astronomy rig: 12 V in, switched and metered power outputs, dew heaters, two stepper focusers, a flat panel port, sensors, all over one USB link to the PC (ASCOM Alpaca / INDI). It replaces my V3 box, which ran as plugins on OnStepX at 93% flash.

- Visual: `snapshots/2026-10-27-schematic-v1/schematic/base_unit-01.png` (root sheet: every block on one page) or `snapshots/2026-10-27-schematic-v1/pcb/render_top.png`.

### 2. The experiment (1 min)

Can a single engineer run a hardware project like a small team, with AI agents doing most of the typing, *without* losing engineering rigour?

The answer we aimed for: yes, if **the process is in the repo** and **every claim has a check**.

### 3. How Claude Code is set up (2.5 min)

Three layers of instructions, all plain files:

| Layer | Where | What it holds |
|---|---|---|
| Global | `~/.claude/CLAUDE.md` | Anti-patterns (no speculative changes, verify before done, no tool-call loops), code conventions for STM32/KiCad, git conventions, model strategy (Opus for architecture, Sonnet for implementation, Haiku for small edits), agents always in an isolated worktree |
| Project | `CLAUDE.md` + `docs/agents/` | Issue tracker is GitHub via `gh`, the five triage labels, read `GLOSSARY.md` and `docs/adr/` before working |
| Memory | `~/.claude/projects/<repo>/memory/` | ~20 short notes Claude writes itself: decisions, approvals ("deviations approved"), lessons learned, what is next |

Plus tooling:

- **Skills** (`.claude/skills/`, 27 project skills from Matt Pocock's skill set, plus our own `kicad-regen`, which checks whether the generated KiCad files are stale and regenerates them): `wayfinder` (plan big work as a map of decision tickets), `grilling` (interview the human until a decision is made), `research`, `prototype`, `domain-modeling` (glossary + ADRs), `to-tickets`, `tdd`, `code-review`, `pr`, `handoff`. Global skills add KiCad, STM32, brainstorming and plan writing; commands add `/kicad-bom`, `/commit`, `/journal`.
- **Project agents** (`.claude/agents/`): two schematic reviewers with opposite briefs, `hw-reviewer-strict` and `hw-reviewer-diy` (slide 9).
- **Hooks** (`~/.claude/settings.json`): every shell command is logged, and `rm -rf` / force-push / Home-Assistant-config edits raise a warning.
- **Claude Code desktop app**: sessions in parallel, each in its own git worktree, a task list the human can follow, and new sessions started from a running one.
- **GitHub** is the shared memory between sessions: issues are the plan, PRs are the work, CI is the referee.

Speaker note: the important part is not any one tool. Everything an agent needs to know lives in files it reads at the start, so a fresh session with no history can pick up any ticket.

### 4. How the project is set up (1.5 min)

```
docs/adr/            12 decisions (why X over Y)
docs/reviews/        review reports and the triage tables the human decides from
docs/requirements/   REQ-* block contracts + TRACE-* tables, REQ-SCH style rules
docs/process/        block-contract.md: the method, reusable in other projects
GLOSSARY.md          one name per concept, agents must use it
hw/blocks/*.py       one Python module per schematic sheet
hw/calc/*.py         calculations as code, every number cites a datasheet page
hw/parts.toml        approved parts with LCSC numbers and stocked alternatives
hw/tools/            schgen (generator), schcheck (rule checker), parts checks, pcbgen
fw/  sw/  cad/       firmware, host software, enclosure
.github/workflows/   CI: firmware, pin map, schematic-rules, schematic-generator, host-software
```

Gates G0–G6 are GitHub milestones: foundations → architecture freeze → schematic freeze → mechanical freeze → fab release → bring-up → release. A gate issue is closed by the human, never by an agent.

### 5. Phase 1: wayfinding, day 1 (2 min)

One **map issue** ("UpBox v1 architecture") with 13 child tickets, each a *decision*, not a task:

- `wayfinder:research`: mine the V3 design, survey prior art, ASCOM and INDI facts, aluminium enclosures
- `wayfinder:grilling`: scope and port counts, firmware framework, MCU, driver architecture, host protocol, power topology, licences, steppers, enclosure
- `wayfinder:prototype`: flat panel mechanism (a smart RS-485 panel was prototyped and *rejected*, see ADR 0004)

All 13 closed the same day. The output is ADRs 0001–0006: own STM32Cube firmware instead of OnStepX, Alpaca + native INDI, licences per directory, a dumb flat panel port, JLCPCB drives part choice, Base Unit + Extension Module.

Speaker note: "grilling" means the agent asks me questions one at a time until there is nothing left to decide, then writes the ADR. I answered a lot of them by voice from the car.

### 6. Phase 2: foundations (G0), day 2 (2 min)

- **Tool spike** (#18): the same two-channel Power Output was built in five code-first schematic tools (atopile, SKiDL, circuit-synth, tscircuit, kicad-sch-api). Only explicit placement met our readability rules, and even that needed six text patches on the output. Decision (ADR 0008): **our own generator**, ~300 lines of S-expression writer, byte-identical rebuilds.
- **Schematic readability research → 55 rules** (`REQ-SCH`), then a **rule checker** in CI that enforces them (text overlap, decoupling cap on its IC's sheet, MPN + LCSC on every part, hierarchy…).
- **Part research**: BTS7008-1EPP for all eight switched outputs (ADR 0007), MCU second source when JLCPCB stock ran out (ADR 0010).

Visual: code from `hw/blocks/power_output.py` next to `snapshots/2026-10-27-schematic-v1/blocktest_power_output/power_output_test-02.png`.

### 7. Phase 3: block contracts and calculations as code, days 3–4 (2.5 min)

A second map ("UpBox v1 block design") with 10 grilling tickets, one per block. Each block then goes through the same pipeline (`docs/process/block-contract.md`):

1. **Contract** `REQ-PO`: numbered SHALL lines at the block's boundary, e.g. *PO-01: carry 6 A continuous at max ambient*, each with a check type (CALC, CI, human review).
2. **Calculations as code** `hw/calc/power_output.py`: every input is a `Param` citing datasheet, revision, page and parameter; every requirement is an assertion. No SPICE.
3. **Parts** in `parts.toml`, checked against live JLCPCB stock.
4. **Generated sheet**: the design note on the sheet cites the contract IDs.
5. **CI**: KiCad ERC (0 errors, 0 warnings), schcheck, calculations, parts check, regenerate-and-diff.
6. **Human approval**: I approve the contract and any *deviation*; the agent records that in memory.
7. **Bring-up**: the same lines become the measurement checklist.

Speaker note: this is "design by contract" from software, moved onto a schematic sheet. Review becomes "does it meet PO-01?" instead of "does it look right?".

### 8. Phase 4: the schematic in one afternoon, day 4 (1.5 min)

On 26 Oct, six sessions generated their sheets in parallel (PRs opened 16:41–18:22), and all were merged within two minutes of each other (18:37–18:38) once CI was green and I had reviewed them. Then another seven parallel PRs (ESD, fan output, DFU button, SWD connector, thermal path, flat panel / storage sheets) landed by 20:07.

Visuals: `snapshots/2026-10-27-schematic-v1/schematic/base_unit-*.png` (all 20 sheets), the full `snapshots/2026-10-27-schematic-v1/schematic/base_unit.pdf`, `snapshots/2026-10-27-schematic-v1/timeline.svg`.

### 9. Phase 5: agents review agents, the road to G2, days 5–6 (2.5 min)

Before freezing, two **reviewer agents** with opposite briefs read the whole schematic:

- `hw-reviewer-strict`: a picky senior hardware engineer who re-derives every calculation from the datasheets, checks worst-case corners and derating, and asks why each part exists.
- `hw-reviewer-diy`: a builder who wants a cheaper JLCPCB box: parts to merge, downgrade to Basic, or drop, with $/box and the requirement each cut would relax.

An orchestrator session spot-checks their claims in the repo and merges both reports into **one triage table**. Each row shows what each reviewer says and how the findings interact (for example, adding overvoltage protection makes a cost cut on the same part moot). The human decides each row, each decision becomes a `change-request` issue, and parallel sessions do one PR each.

| Round | Findings | Human decisions | Change requests |
|---|---|---|---|
| 1 (27 Oct) | strict 0 blockers / 5 major / 9 minor / 6 nits, DIY 24 cost items | A1–A9 | 5 |
| 2 (28 Oct, re-review of the changed design) | strict **1 blocker** / 2 major / 7 minor / 6 nits, DIY 23 | B1–B5 | 7 |

Two moments worth telling:

- **A decision reversed by its own calculation.** A2 ("gate the Host start from the hot-swap power-good") was approved, then the calculation showed it would fail above about 75 µF of Host capacitance. The human reversed it and the start stays ungated, sized for a 2.2 mF Host.
- **The second round still found a blocker:** the BTS7008 turn-on into a large Host capacitance. It was accepted as a named risk, to be measured at bring-up, rather than redesigned blind.

The G2 gate issue is a checklist the human closes; G2 was approved on 28 Oct, six days after the first ticket. Freezing means every later circuit change needs a change-request issue.

Visuals:
- The Input Protection sheet before and after the review: `snapshots/2026-10-27-schematic-v1/schematic/base_unit-02.png` against `snapshots/2026-10-28-g2-review/schematic/base_unit-02.png`. The after version shows the overvoltage cut-off and the new Function / Requirements side columns.
- One row of `docs/reviews/2026-10-27-triage.md`.

Speaker note: one reviewer only adds parts, and the other only removes them. Together they surface the real trade-offs, and the human only has to judge the conflicts.

### 10. Phase 6: a placement script that learns from review, ongoing (2 min)

Same method, one level down. ADR 0012: placement and power copper are scripted, signals are autorouted, and everything is checked in code. A routing spike on the two-channel Power Output test board became **`pcbgen --place / --route / --check`**, about 1,800 lines on KiCad's `pcbnew` API, with `board.toml` as the only source of truth. Two block floorplans were proposed, the human approved option A, and then a revision R1.

How the script got better:

- **The human's rulebook became a skill.** 1,171 lines of placement and routing rules (tiered, each with its source) became the `pcb-layout` skill, plus a *rule → check map*. Each rule is enforced (the build fails), declared per block, left to review, or missing, and every missing check has a ticket.
- **Datasheet first.** An audit compared every IC with its datasheet's layout section, for example the LM5069 bypass capacitor belongs at the sense resistor, not at VIN.
- **Every review comment becomes a check.** The human spotted a diagonal fan-out stub and a TVS with a single ground via. Both are now checks that fail the board, so they can't come back. A via-current check on the 12 V spine then found a loss over budget, which went back to the human.
- **Restate a rule as its physics.** "300 mm² of copper per switch" did not fit, so it became "RthJA ≤ 70 K/W", met with vias into the +12 V plane.

Visuals:
- The empty outline on 27 Oct (`snapshots/2026-10-27-schematic-v1/pcb/render_top.png`) against every block placed on 29 Oct (`snapshots/2026-10-29-blocks-laid-out/pcb/render_top.png`).
- `snapshots/2026-10-28-g2-review/floorplan/option_A_approved.png`.
- `snapshots/2026-10-29-blocks-laid-out/pcb/copper_top-01.png` (spine pours and fan-out).

### 11. Where the agents stop, and how far eyes take them (2 min) ⚠ key point

The first time in the project that the agents could not finish a step.

- Placement was done by the agents: every block placed from rules and checks, power copper and the 12 V spine scripted, and the USB pair, crystal and SWD routed by script.
- The remaining signal routing went to a staged autorouter (Freerouting driven by `pcbgen --route`: power, then each block's own nets, then the signals between blocks).
- Its first pass left **421** connections open. Each improvement lowered the count (typed power layers, block-local stages, 12 V taps, freezing the Input Protection cluster), and after **30 passes and 1 h 34 min** it plateaued at **84**. Two signal layers on a 4-layer board are too few for the channels around the MCU, the board link and Input Protection.
- The agent then wrote its own router for the power nets the autorouter handled badly (`netroute.py`: stepper coils, a +3V3 trunk on In2, stitch vias), which took it to **61**. That was still not done, and the last three attempts moved the count by single digits.
- **The human decided to stop tuning and route the remaining 61 by hand** in KiCad (4 Nov, PR #235 merged), starting from the router's best result. The agents handed over a failure list (an open net, a necked track, a spine 0.1 oz·mm short, corners) and 90 routing rules that `pcbgen --check` enforces, so the same checks say when the hand-routed board is done.
- **Then the human changed their mind and gave the agent eyes** (5–6 Nov): "take the role of a PCB designer, look at the board, make space for the remaining tracks, and wire the 12 V and GND planes smartly." The agent ran a visual loop: render each open connection layer by layer, rip what walls a pin in, bridge cut pours, apply, then recheck DRC, plane pieces and spines, rolling back any batch that made things worse. It went from **61 to 38**, with no new DRC errors and every plane in one piece. On the way it found that its own signal runs on the 12 V layer were fencing off islands of the plane (142 mm² once), and it added a check for that.
- **It stopped at 38:** pins walled in on the top layer, where the next move is to move a part. That is a placement decision, and it went back to the human.

Speaker note: this is the honest part of the talk. The agents are very good at the parts that can be written down as rules and checks: decisions, contracts, calculations, generated schematics, placement. Dense routing is still craft. The skill is spotting the plateau early and handing over cleanly, with the open list and the checks, instead of tuning for another day.

Visuals:
- `snapshots/2026-11-06-agent-finish-loop/open_connections.svg` (the whole history: 421 → 84 by tuning, → 61 by scripting, → 38 by the visual loop)
- `snapshots/2026-11-06-agent-finish-loop/visual_loop/before_after.png` and `visual_loop/c_u1901.png` (what the agent looks at: a walled-in pin with its ratsnest lines)
- `snapshots/2026-11-06-agent-finish-loop/visual_loop/isl12.png` (a signal fencing off an island of the 12 V plane)
- `snapshots/2026-11-04-handoff-to-human-routing/routed_final/copper_all-01.png` (the board handed to the human)
- `snapshots/2026-11-01-autoroute-limit/placed/render_top.png` (what the agents delivered: fully placed)

### 12. What worked, what didn't (1.5 min)

Worked:

- **Decisions as tickets.** Small, closable questions kept the agents from inventing scope.
- **Everything checkable in CI.** Agents are fast and confident; CI makes them honest.
- **Parallel sessions in worktrees.** Independent blocks really were independent.
- **Memory + ADRs.** A new session reads the decisions instead of reopening them.
- **Reviewers with opposite goals.** Rigour against cost, merged into one table, made the review decisions fast.
- **Review comments turned into checks.** A layout comment fixed by hand comes back; one encoded as a failing check does not.

Didn't, or needed a fix:

- Sessions sharing one checkout overwrite each other's work → separate worktree per session, always check the branch before committing.
- Stacked PRs merged out of order left one branch behind its base (#58/#61) → explicit merge order.
- Agents can't download most datasheets (sites block scripts) → the human fetches them, the agent cites them.
- One review round was not enough: the re-review before the freeze still found a blocker.
- Dense signal routing: the autorouter plateaued at 84 open connections, the agent's own power router got it to 61, and a visual finish loop got it to 38. The walled-in pins that are left need a part moved (slide 11).
- Footprints and pad mappings for new parts still need a human check before layout (#79). Agents verify against datasheets, but nobody has held the part yet.

### 13. What's next (1 min)

From here the human steps in where placement has to change, and the agents check.

1. **Finish routing:** the last 38 connections. The human moves or rips up around the walled-in pins, or approves the agent moving parts, until `pcbgen --check` passes with 0 FAIL.
2. **Agents review the human's layout:** the same checks plus a review against the `pcb-layout` rules, ending at the G4 layout review gate.
3. **Before fab:** thermal vias, the ENIG finish, DFM checks, the Extension link position, a fit check of a printed dummy board in the Hammond enclosure, and footprints verified against real samples.
4. **G4 fab release:** a live JLCPCB stock check, then the human orders.
5. **G5 bring-up:** every block contract line becomes a measurement. The named risks come first: the Host turn-on into 2.2 mF, box heat, and stepper ripple.
6. **In parallel:** firmware and host software (USB identity, switching and metering from the UpBox Server, NINA and Ekos), run by the agents between gates.

Visual: the gate ladder G0–G6, with G2 done and the board between G3 and G4, plus `snapshots/2026-11-04-handoff-to-human-routing/routed_final/render_top.png`.

### 14. Takeaways (1 min)

1. Put the process in the repo, not in your head: agents follow files.
2. Turn every requirement into a check that can fail.
3. Keep the human on the decisions and the gates, and let agents do the volume, including reviewing each other.
4. Know where the agents stop, and hand over with the open list and the checks still running.

Q&A.

---

## Asset index

Each gate has its own snapshot folder; [log.md](log.md) says what each one shows. Newest: `snapshots/2026-11-04-handoff-to-human-routing/` (the board handed to the human, the full routing chart, the 12-day timeline). The G2 snapshot `snapshots/2026-10-28-g2-review/` adds `floorplan/` (options A and B) and `pnr_spike/` (the routed Power Output test board) to the same structure as below.

### Snapshot 2026-10-27-schematic-v1

| File | Use |
|---|---|
| `snapshots/2026-10-27-schematic-v1/timeline.svg` | Activity per day (slide 8); the G2 snapshot has the 6-day version |
| `snapshots/2026-10-27-schematic-v1/schematic/base_unit-01.png` | Root sheet, the whole system on one page |
| `snapshots/2026-10-27-schematic-v1/schematic/base_unit-NN.png` | One PNG per sheet instance, 200 dpi; order follows the PDF |
| `snapshots/2026-10-27-schematic-v1/schematic/base_unit.pdf` | Full vector schematic |
| `snapshots/2026-10-27-schematic-v1/blocktest_power_output/*` | Power Output block test project: root + 2 channel instances |
| `snapshots/2026-10-27-schematic-v1/pcb/render_top.png`, `render_bottom.png`, `render_iso.png` | 3D renders of the board baseline (draft, PR #101) |
| `snapshots/2026-10-27-schematic-v1/pcb/outline_fab-01.png`, `outline_fab.pdf` | Outline, fab and silkscreen: placed edge parts vs parts not placed yet |
| `data/issues.json`, `data/prs.json`, `snapshots/2026-10-27-schematic-v1/timeline.csv` | Raw numbers |

Regenerate: `python docs/presentation/make_assets.py <snapshot> --pcb <path to base_unit.kicad_pcb>` and `python docs/presentation/make_timeline.py <snapshot>`. The PCB snapshot was taken from `feat/pcb-baseline-draft` at 954c4c1.
