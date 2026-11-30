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
  | Every block, when routing or reviewing a route | `routing.md` (layers, corners, buses, spacing, return paths, router settings) |

  `rf.md` and `high-voltage.md` don't apply to the Base Unit (no radio, nothing above 15 V).
- `references/parameters.md`: the number tables (JLC fab and assembly limits, test points, net-class defaults, current, thermal vias, decoupling distances).
- `references/protocol.md`: tier summary, datasheet-first rules DS-1…8, placement and routing order, pre- and post-route checklists, KiCad rule keywords.
- `references/variants.md`: variants, metrics, scoring weights, stop criteria.
- `references/rule-checks.md`: which rule is enforced by which check, and which still has a ticket open. **Read it every time.**
- `references/open-items.md`, `references/sources.md`: conflicts, gaps and URLs.

The #105 inputs (§4.1: outline, stack, fab, assembly, currents) are answered in #105 and #108. Read them there rather than asking again.

## Steps (per block)

1. **Datasheet first.** For every IC, protection part and power part in the block, find the datasheet's layout section and any app note it names (DS-1…DS-7). Write `docs/layout/<block>.md`: document, revision, section, and each constraint as a rule line with its tier. If a part has no layout guidance, record that in the file. Done when every such part has an entry.
2. **Encode.** Write or change the `[placement.<block>]` table in the §4.2 order (a block that has only the `seed.py` table starts from it): protection at the connector, the main IC, then support parts by pin distance. Give every applicable T0/T1 rule one of:
   - a check row from `rule-checks.md` (a `near`, a carrier, a spine, …);
   - a review line in the block's layout doc;
   - a deviation with its reason.

   Done when no applicable T0/T1 rule is left without one of the three.
3. **Variants**, when the block has a real choice of arrangement. Build 2–3 structurally different tables inside the block's floorplan rect (`variants.md` §6.2). Each variant passes the placement review below before it is scored; score them with the same `--check`. Report in the §6.7 table and let MartinLaza pick. Write each one as a variant TOML (a few `[[block]]`, `[[hole]]` or `[placement.x]` entries) and run `pcbgen --variant <file>`. It works in a scratch `<project>.variant-<name>/` and never writes the committed board.
4. **Place and check.** Run `--place`, then `--check --unrouted` (or `--check` once routed), then `--render`. Read `out/top.png` (the per-block PNGs in `out/` are from #115 and stale). Done when it exits 0, prints no `warn near`, and every item of the placement review holds.
5. **PR.** Use the `pr` skill. List the checks added, the review items for #120, and the deviations (rule ID, why) for approval. If a new check type was added, move its row in `rule-checks.md`. A constraint that needs a part the schematic doesn't have is a **schematic finding**: record it in the block's layout doc, then file a `change-request` issue under #173, which batches them for one G2 reopen. Placement goes on without it.

## Placement review (every block, every variant)

What the #168 audit and the passes after it found, kept as checks. Each item names how it is verified.

1. **Every passive on an IC pin has a `near` row.** `--check` prints `warn near … no row for …` for any that hasn't; zero warnings before the PR. Bypass caps ≤ 3 mm (§3.7), divider, timing and feedback parts ≤ 3 mm where the pin side allows.
2. **Passives face their pin.** A `near` row on a two-pad part fails when its other pad is closer to the pin (GP-25). `face = false` only with a reason in the comment.
3. **Support parts sit on the pin's side of the IC.** A part on the far side of the package forces a long trace round it (RPWR and RPGD sat under the LM5069's left pins for right-side pins 7–8).
4. **Sensitive nodes stay short and out of the power copper.** FB, UVLO/OVLO, OV, ILM, timer and Kelvin nodes; and the parts that drive them sit at the node, not where space is free (the UVLO latch was 23 mm away, inside the +12V_IN pour).
5. **Sense ICs face the shunt.** Turn the IC so IN+/IN− (or SENSE/VIN) point at their pads. A hot-swap controller's VIN bypass goes at the shunt's input pad (LM5069 §11.1.1).
6. **Protection decoupling sits at the clamped node** (the TVS cathode, the connector pin), not at the free end of the part.
7. **Current that changes layer has vias for it.** Every SMD pad on a spine gets an `ends` entry: ≤ `[copper] via_current` per via, the vias ≥ 0.25 mm off the pad, ⌈1.25 · I / `via_current`⌉ of them and never fewer than 2 (CUR-08). They sit in rows across the current flow at the pad end, at most 2–3 rows deep (add vias by widening the block), at a pitch ≥ via pad + 2 × plane clearance + 0.3 mm: 1.5 mm for 0.6/0.3 vias on 12 V nets, so the L2 GND web between antipads stays ≥ 0.3 mm. Then feed the role lengths from `--check` into `hw/calc/power_budget.py` and keep PB-08 and PB-10 green.
8. **No vias in soldered pads** unless #174 decides filled-and-capped.
9. **Tracks run at 0, 45 or 90 degrees**, like a person routes, never on a straight diagonal from pad to via. `--check` fails any track off those angles (GP-30).
10. **Capacitors and TVS reach the plane through at least two vias a pad** (three on a large pad, such as an SMC TVS), never one: one via's inductance is in series with the clamp or bypass current (PW-12, MOT-41). The fan-out does this for `[fanout] multi` prefixes; `--check` warns about a short pad.
11. **Schematic gaps** (a missing bypass, test pad, clamp) go to #173 as `change-request` issues, as step 5 says.
12. **A power block faces its connector.** The switch's output pins point at the connector, and the output copper runs straight to the connector's power pin. The PR states that pin distance. A block rect starts from the connector's column and from what sits in it: holes, spine pours, a GND pin between the power pin and the switch. The R1 rects put PO1–3 11 mm to the side of J6–J8, and no check caught it (#184). Mounting holes and rects are variables, so move them rather than route round them. The Extension supports (H2, H3, J14) only need to stay spread enough to carry the Extension's loads.
13. **Datasheet thermal rules are translated to this stackup.** A figure for a board with no planes (1s0p, a copper area on 2 oz) or for JEDEC 2s2p doesn't carry over as an area. Restate it as an RthJA target the calc checks, and say which path meets it here (exposed-pad vias into which plane, 0.5 oz inner copper). See the BTS7008 in `docs/design/thermal-path.md` rule 2 (#116).

## Guardrails

- KiCad is closed during a run.
- Commit hand-moved parts locked before a run.
- Stage board files by name. Never `git add hw/base_unit` as a whole: KiCad's history and backup folders sit there (they are in `.gitignore`, but name the files anyway).
- Read the board back after every write. Hand-typed coordinates are trusted only after `--check` agrees.
- Say "DRC clean" only after `--check` ran with zones refilled (it does that itself).

## Scripting the hand board

The hand board (`hw/base_unit_hand`) is the layout of record, and pcbgen doesn't write it. A script that moves its parts
or copper (`hw/tools/tidy/`, KiCad's python) breaks in these ways without an error:

- **Refill before saving, then set the nets back.** KiCad 10 gives a moved via the net of the plane it lands on when the
  board was saved with a stale fill: 20 collector vias came back as GND (#236). Record `GetNetCode()` before each
  `Move`, set it again after every zone edit, then `pcbnew.ZONE_FILLER(b).Fill(b.Zones())` before `b.Save`.
- **Track items by `t.m_Uuid.AsString()`, never `id(t)`.** Each `GetTracks()` call returns new wrappers, so an
  `id()` set moves items twice and misses others.
- **Nets are named with a `/` prefix** (`/LIGHT_SET`): `b.FindNet("LIGHT_SET")` returns None. Take the net code from a pad.
- **Run a move script once, from the committed board.** Moves are relative, so a second run moves everything again.
  Commit MartinLaza's hand edits first, and close KiCad.
- **DRC a copy only with its `.kicad_pro` and `.kicad_dru` beside it.** Without them the counts are bogus.
  Compare before and after with the same files: `kicad-cli pcb drc --refill-zones --schematic-parity --format json`.

Tools: `hw/tools/tidy/region.py` (`map`: parts and zones in a box; `drc`: a DRC JSON summed up and filtered to a box;
`cmp`: part positions on two boards), `dump.py` and `plot.py` (a before/after picture of a region). After parts move
on the hand board, `region.py cmp` against `hw/base_unit/base_unit.kicad_pcb` shows which `board.toml` rows to follow.
