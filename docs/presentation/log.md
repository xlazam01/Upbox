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

- **Gate:** G2 Base Unit schematic freeze, gate issue "G2: Base Unit schematic freeze" (#128), **awaiting the human's approval**. Two checklist items are left: accept the known open items into layout (I²C rise time at 97 %, the PJ-242 pad mapping that needs a sample), and set every sheet's status from DRAFT to FROZEN. _When #128 is closed, add the date here._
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

## 2026-10-26 to now: G3 mechanical baseline and G4 placement, in progress

- **Gate:** G3 Mechanical interface freeze, open
- **Status:**
  - The board baseline (outline, edge connectors, holes) is merged (PR #101).
  - The approved floorplan (option A) is in `board.toml` (PR #145).
  - Placement and routing has its own map, "Base Unit placement and routing (G4 entry)" (#108), with 12 tickets.
  - Still open from G3: the enclosure fit check (#99, #100).
- **Next entry:** when G2 #128 is closed (one line in the entry above), then at G3: the placed board, the fit check, and the printed dummy board in the Hammond 1455L1201.
