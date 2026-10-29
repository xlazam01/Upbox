---
name: pcb-layout
description: PCB placement and routing rules for UpBox boards (tiered, source-tagged, JLC 4-layer). Use before writing or changing a `[placement.<block>]` table or other board.toml copper, when comparing block layout variants, when routing, or when reviewing a layout.
---

MartinLaza's collected placement and routing rules, applied through the ADR 0012 pipeline: `board.toml` describes each block, `hw/tools/pcbgen/pcbgen.py --place` places it, and `--check` judges it. A rule counts as followed only when a check passes or a reviewer has it on a list. A placement that merely looks right doesn't count.

## Tiers and tags

Every rule line reads `ID  Tier  [TAG]  rule  (source)`.

| Tier | Contents | Handling |
|---|---|---|
| T0 | Fab limits, fixed mechanics, connectivity, datasheet-mandated layout | Gate: the block is wrong until it passes |
| T1 | Hot loops, decoupling, return paths, sense lines, protection at the connector | Encode as a check; a violation needs an approved deviation |
| T2 | Thermal, mechanical, assembly | Encode when cheap; otherwise review |
| T3 | Length, vias, area, neatness | Tie-breakers between variants |

| Tag | Say it as |
|---|---|
| [CITED] | A sourced value |
| [CONVENTION] | A default or starting point |
| [INFERENCE] | A starting point from reasoning; not validated |
| [VERIFY] | Unconfirmed or conflicting; check before relying on it (`references/open-items.md`) |

Where two sources disagree the rules list both values. Take the stricter one when that's cheap; otherwise ask MartinLaza.

**Precedence:**
1. The part's datasheet or app note (DS-5).
2. The project's own decisions: ADRs, closed #108 tickets, decided values in `board.toml`. Examples: the #105 inputs, the #80 stack, the #111 spine, Freerouting 1.9.0 on Java 17.
3. These rules.

When a lower level loses, the PR says so.

## References

Load only what the block needs.

- `references/patterns/` by block:

  | Block | Patterns |
  |---|---|
  | Input Protection, Stepper Supply, Power Output, Fan Output, Dew Channel, Flat Panel Port | `power.md`, `copper-thermal.md` |
  | Logic Power | `power.md`, `usb.md` |
  | Stepper Channel | `stepper.md` (TMC2209 rules; the board has the TMC2226, so verify pin names) |
  | MCU, IO Expander, EEPROM | `mcu.md` (and `usb.md` for the MCU) |
  | Ambient Sensor, Dew Probe | `analog-sensors.md` |
  | Every block | `general.md`, `dfm.md`, plus `references/anti-patterns.md` |

  `rf.md` and `high-voltage.md` don't apply to the Base Unit (no radio, nothing above 15 V).
- `references/parameters.md`: the number tables (JLC fab and assembly limits, test points, net-class defaults, current, thermal vias, decoupling distances).
- `references/protocol.md`: tier summary, datasheet-first rules DS-1…8, placement and routing order, pre- and post-route checklists, KiCad rule keywords.
- `references/variants.md`: variants, metrics, scoring weights, stop criteria.
- `references/rule-checks.md`: which rule is enforced by which check, and which still has a ticket open. **Read it every time.**
- `references/open-items.md`, `references/sources.md`: conflicts, gaps and URLs.

The #105 inputs (§4.1: outline, stack, fab, assembly, currents) are answered in #105 and #108. Read them there rather than asking again.

## Steps (per block)

1. **Datasheet first.** For every IC, protection part and power part in the block, find the datasheet's layout section and any app note it names (DS-1…DS-7). Write `docs/layout/<block>.md`: document, revision, section, and each constraint as a rule line with its tier. If a part has no layout guidance, record that in the file. Done when every such part has an entry.
2. **Encode.** Write or change the `[placement.<block>]` table in the §4.2 order: protection at the connector, the main IC, then support parts by pin distance. Give every applicable T0/T1 rule one of:
   - a check row from `rule-checks.md` (a `near`, a carrier, a spine, …);
   - a review line in the block's layout doc;
   - a deviation with its reason.

   Done when no applicable T0/T1 rule is left without one of the three.
3. **Variants**, when the block has a real choice of arrangement. Build 2–3 structurally different tables inside the block's floorplan rect (`variants.md` §6.2) and score them with the same `--check`. Report in the §6.7 table and let MartinLaza pick. Until #167 adds `--variant`, place each one in a scratch copy of the project, never the committed board.
4. **Place and check.** Run `--place`, then `--check --unrouted` (or `--check` once routed), then `--render`. Done when it exits 0 and you've read the render.
5. **PR.** Use the `pr` skill. List the checks added, the review items for #120, and the deviations (rule ID, why) for approval. If a new check type was added, move its row in `rule-checks.md`. A constraint that needs a part the schematic doesn't have is a **schematic finding**: record it in the block's layout doc, then file a `change-request` issue under #173, which batches them for one G2 reopen. Placement goes on without it.

## Guardrails

- KiCad is closed during a run.
- Commit hand-moved parts locked before a run.
- Read the board back after every write. Hand-typed coordinates are trusted only after `--check` agrees.
- Say "DRC clean" only after `--check` ran with zones refilled (it does that itself).
