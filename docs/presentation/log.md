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

## 2026-10-26 to now: G3 PCB mechanical baseline, in progress

- **Gate:** G3 Mechanical interface freeze, open
- **Status:** map issue "Base Unit PCB mechanical baseline (G3)" (#91), first-pass board baseline in PR #101 (draft). The PCB images in the snapshot above come from that draft at 954c4c1.
- **Next entry:** when G3 is approved. Snapshot the placed board, the enclosure fit check, and the printed dummy board in the Hammond 1455L1201.
