# Copper polish: research

Rules for the "copper polish" pass that follows autorouting on the Base Unit board (ADR 0012, #119): smoothing pour outlines, turning thin pour necks into tracks, fixing slivers and islands, and placing via arrays where current changes layer. The board is JLC 4-layer 1.6 mm, 1 oz outer / 0.5 oz inner. L1 carries signals and pours, L2 is solid GND, L3 is the +12 V plane and L4 carries signals. Tracks and gaps are 0.15 mm, with 0.3 mm on the 12 V nets. Vias are 0.6/0.3, or 0.45/0.2 for fan-out, and up to 15 A enters on 12 V.

Researched 2026-10-30. Source tags follow the pcb-layout skill: **[CITED]** means I opened the owning source; **[VERIFY]** means the source was secondary, paywalled or conflicting; **[INFERENCE]** means I derived it, with the arithmetic shown; **[CONVENTION]** marks a chosen default. **[SECONDARY]** marks a blog or other non-owning page, never used as the only support for a rule. Each rule says whether it **agrees with**, **extends** or **contradicts** the current skill (`.claude/skills/pcb-layout/`) or pcbgen (`hw/tools/pcbgen/layout.py`, `board.toml`).

Sources that were read are listed in §8. The KiCad numbers were checked against the `10.0` branch of the KiCad source on 2026-10-30, not only `master`.

## 0. Summary

1. **Current-carrying pads connect solid, never with spokes.** Four 0.25 mm spokes on 1 oz carry about 2.4 A at a 10 K rise, and the 12 V pads see 11.5–15 A. TI also requires solid plane connections under exposed pads (SLMA004B). pcbgen's `solid = true` already does this; the polish pass must keep it. (R1)
2. **A 0.3 mm via carries about 1 A** at 18 µm plating and a 20 K rise (internal-layer IPC-2221 fit), which matches `board.toml` `via_current = 1.0`. A layer change of I amps needs at least ⌈1.25 · I⌉ vias, and never fewer than 2. A full 15 A hand-over needs about 19, or about 10 if the 2 A outer-layer figure is used. (V2)
3. **Put vias in rows across the current flow, at the pad end, at a pitch of at least 1.5 mm.** With 0.6/0.3 vias at the 12 V clearance, the antipad on L2 is 1.2 mm, so a closer pitch merges the antipads into a slot in the GND plane. (V3, V4)
4. **KiCad's copper-sliver check only finds acute wedges**: angles under 20° whose base is wider than 0.08 mm. These are advanced-config keys, not Board Setup fields. Thin necks are caught by the zone's *Minimum width* at fill time and by the *Minimum connection width* DRC, which the project has at 0 (off). (K1–K3)
5. **Teardrops are now sourced.** The KiCad defaults (best length 50 %, max 1 mm, width 100 %, max 2 mm, skip when the track is wider than 90 % of the pad) fit 0.15 mm tracks into 0.45/0.2 vias and small pads. That closes the CU-32 [VERIFY]. (T1)
6. **Exposed pads take 0.3 mm vias at a 1.0–1.2 mm pitch with a solid connection.** Size the via count so that barrel copper is about 1 % of the land area (TI SLMA002H). The two TI notes disagree on tenting the far side; the decision is to leave them open. (E1–E4)
7. **No primary source gives numbers** for pour versus track, 45° versus round outlines, acid traps, or a λ/20 stitching pitch. Those rules are marked [INFERENCE] or [CONVENTION]; §7 lists them.

Figures 1–6 (in `img/copper-polish/`) show each rule as a dimensioned template drawn with this project's numbers. They are my drawings, not copies of vendor figures.

## Decisions (MartinLaza, 2026-10-30)

Settled in the review questionnaire on PR #206. Where a decision differs from the research proposal, the rule below follows the decision and says so.

| Topic | Decision | Rules |
|---|---|---|
| Current per 0.6/0.3 via | 1.0 A; `board.toml` `via_current` stays | V2 |
| Sharing margin | ×1.25 on top: ⌈1.25 · I / 1 A⌉ vias, ≥ 2 | V2 |
| Via pitch on 12 V | ≥ 1.5 mm, keeping a 0.3 mm GND web between L2 antipads | V4 |
| Outer GND stitching pitch | **5.5 mm**, looser than the 3–5 mm proposed: λ/20 at about 1.4 GHz | S1 |
| Stitching extras | edge via row and stitching of long fingers. Deleting fingers that cannot take a via was **not** chosen; such fingers go to review | S2, S3 |
| Teardrops | on all vias and pads, KiCad defaults | T1 |
| Pour outline corners | **fillet**, not the proposed chamfer | P6, K7 |
| Zone minimum width | 0.2 mm, pcbgen's current value | P3, K1 |
| DRC | `min_connection` 0.15 mm; `copper_sliver` to error once the In2.Cu warning is fixed; island removal *Always* set explicitly; at least 2 thermal spokes. Per-carrier `connection_width` rules were **not** chosen | K2, K3, K5, K6 |
| 12 V input THT pins | solid; preheat when hand soldering | R3 |
| Exposed-pad thermal vias | **open** (untented), relying on the 0.3 mm drill (≤ 0.33 mm per TI SLMA002H) | E3 |
| Via-in-pad | POFV allowed if the 4-layer price is acceptable; decided in #174 | V5 |

## 1. Pour versus track; necks, slivers, islands, reliefs

| ID | Rule | Tag | Relation to current rules |
|---|---|---|---|
| P1 | **Use a pour** for a plane net (GND, +12V), for a net carrying more than about 2 A where a track of the IPC width would not fit or would run hot, for copper that spreads heat from a part, and where one net has many pads in one area. **Use a track** for a point-to-point connection that a track of the required width fits, and for every signal net. | [INFERENCE] (no primary source gives a switch-over number); current sizing per IPC-2221/2152 [VERIFY] | Agrees with parameters.md §3.4 "use pours > 2 A" [CONVENTION] |
| P2 | **Necks.** On a carrier net, no section of a pour may be narrower than the net's carrier width. Where an obstacle makes one narrower, move the obstacle (send the foreign track down a via before it reaches the pour, Fig. 1). If it cannot move, replace the neck with an explicit track sized for the current, or fold that run into the spine. On a GND or other non-current pour, a neck narrower than 0.5 mm with copper beyond it either gets a stitching via beyond the neck or that copper is deleted. | [INFERENCE]; KiCad zone *Minimum width* removes necks below its value at fill time [CITED KiCad 10 manual] | Extends `carrier … measure = true`, which already measures the Power Output pours; a neck check on GND pours is new |
| P3 | **Slivers.** Zone minimum width is at least 0.2 mm (pcbgen) and preferably 0.25 mm, JLC's same-net spacing. No copper strip narrower than that survives the fill. | [CITED] JLC same-net spacing 0.25 mm (parameters.md); fab floor 0.09 mm on 4-layer 1 oz [CITED JLC capabilities] | Agrees with CU-22/CU-24. pcbgen sets 0.2 mm (`layout.py` `zone()`), and KiCad's default is 0.25 mm |
| P4 | **Acute angles.** No pour corner under 45°. Tracks at 0/45/90° (GP-30) already keep pour edges at 45° or 135° where they meet; a wedge appears only where a track or outline runs off-angle. KiCad flags wedges under 20° as *copper sliver* (K2). | [INFERENCE] for 45°; [CITED] KiCad sliver algorithm. "Acid trap" has no owning primary source [VERIFY] | Extends GP-30 to pour outlines |
| P5 | **Islands.** Island removal is set to *Always* on every pour. A copper area with a via to its net is not an island. A GND island too small for two stitching vias is deleted. | [CITED] KiCad island modes and default *Always*, 10 mm² below-area limit (KiCad 10 source `zone_settings.cpp`) | Agrees with CU-22. pcbgen relies on the KiCad default and should set it explicitly (proposal 3) |
| P6 | **Outline.** Drawn pour outlines take fillets at their corners, about 0.5 mm radius (decided; the research proposed chamfers). The fill keeps the same net-class gap to every obstacle along its whole edge, with no local clearance below the net class except the documented fine-pitch exceptions. | [CITED] KiCad corner smoothing none/chamfer/fillet, applied to outer corners only unless *Allow fillets outside zone outline* is on; [CONVENTION] fillet (decision 2026-10-30) | Extends CU-22. Clearance consistency agrees with PR #201 (`SetLocalClearance(0)`) |
| P7 | **Ending a pour at a fine-pitch pin.** The pour stops outside the pin row. A track at the pin's own width leaves the pin straight out, past the toe of the row, before it widens or joins the pour (Fig. 6). Where a pour has to reach the pin, use a per-pad connection override, not a lower clearance for the whole zone. | [INFERENCE]; per-pad *Pad connection*, *Relief gap* and *Spoke width* overrides exist [CITED KiCad 10 manual: since KiCad 9, 0 means 0 and blank inherits] | Agrees with the #114 fixed escapes "at the pin's width" |

**Thermal reliefs versus solid connections**

| ID | Rule | Tag | Relation |
|---|---|---|---|
| R1 | **Solid connection** for every pad that carries current: the 12 V spine, the switch and connector pins of Power Output, exposed pads, FET tabs, and the vias under them. Four 0.25 mm spokes on 35 µm copper have a 0.035 mm² cross-section, good for about 2.4 A at 10 K or 3.2 A at 20 K (IPC-2221 fit, external), which is far below 11.5–15 A. | [CITED] TI SLMA004B step 5 (solid plane connection under thermal pads; no web or spoke); [INFERENCE] spoke arithmetic; JLC blog "solid above 3 A" [SECONDARY] | Agrees with CU-21 and pcbgen `solid = true` |
| R2 | **Thermal relief** for small passives and signal pins that sit in a pour, with **the same connection on both pads** of a 0402/0603. Spokes ≥ 0.2 mm, gap ≥ 0.2 mm, at least 2 (4 preferred). | [CITED] Eurocircuits relief gap 0.20 mm and spoke 0.20 mm; KiCad 10 defaults 0.5 / 0.5 mm (`pcbnew/zones.h`); spoke floor 0.2 mm and max 4 attributed to IPC-2221B/2222 §9.1.2 [VERIFY, paywalled] | Agrees with CU-10. pcbgen uses gap 0.3 and spoke 0.4, which fits inside both |
| R3 | **THT pins on planes.** Signal THT pins use reliefs ("Reliefs for PTH" mode) so they can be hand soldered. A THT power pin (the 12 V input) connects solid on the layers that carry its current, and assembly preheats. | [CITED] KiCad 10 manual (reliefs help hand soldering; PTH-only relief mode); [INFERENCE] power-pin choice | Agrees with CU-22 "solid for THT high-current" |

## 2. What a polished pour looks like

![Fig. 1: unpolished vs polished pour](img/copper-polish/01-pour-before-after.svg)

*Fig. 1: rules P2–P6. The obstacle moves off the current path, the outline corners get fillets, a sub-minimum neck to the bypass cap becomes a 0.5 mm track, and the sliver and island are deleted. [INFERENCE] layout; [CITED] KiCad fill behaviour.*

A polished pour, in one list:

- **Outline:** segments at 0/45/90° with about 0.5 mm fillets at the corners (P6). Corner smoothing changes only the drawn outline; corners in the fill around pads and vias come from the clearance shapes. [INFERENCE from the KiCad manual's description]
- **Minimum feature:** zone minimum width 0.2–0.25 mm (P3), no necks below the carrier width on current nets (P2).
- **Clearance:** the net-class value all round, with no zone-local override (P6, #201).
- **No islands** (P5) and no wedges under 45° (P4).
- **At fine-pitch pins:** stops outside the pin row, joined by a pad-width track (P7, Fig. 6).
- **Teardrops** on thin tracks into vias and pads (T1, Fig. 3).
- **Stitched** to its plane (S1–S3, Fig. 4).

![Fig. 3: teardrops](img/copper-polish/03-teardrops.svg)

*Fig. 3: rule T1. [CITED] KiCad 10 teardrop purpose and defaults.*

| ID | Rule | Tag | Relation |
|---|---|---|---|
| T1 | **Teardrops** on every track-to-via and track-to-pad joint where the track is narrower than 90 % of the pad's smaller dimension, which covers all 0.15 mm signals into 0.45/0.2 vias, 0.6/0.3 vias and small SMD pads. Use KiCad's defaults: best length 50 % of the pad (max 1.0 mm), best width 100 % (max 2.0 mm), straight edges, two track segments allowed, none on pads inside a zone of their own net. Teardrops guard against a misregistered drill cutting the track off and stiffen the joint. KiCad draws them as zones, so they need a refill. | [CITED] KiCad 10 manual (Teardrops), `pcbnew/teardrop/teardrop_parameters.h` @ 10.0; JLC states no teardrop rule [CITED as not stated]; IPC breakout/tangency wording [VERIFY] | Replaces CU-32's "geometry numbers: no source" |
| S1 | **GND stitching on outer pours.** Stitch outer GND pours to L2 at a **5.5 mm** pitch (decided). λ/20 at an effective εr of 3.5 is about 80 mm at 100 MHz and about 8 mm at 1 GHz, so 5.5 mm holds to about 1.4 GHz, and a 3 mm pitch to about 2.7 GHz. On this board the pitch is set by current, heat and leftover copper, not by wavelength. | [INFERENCE]; the λ/10–λ/20 rule was found only on blogs [SECONDARY], with no TI/ADI/Infineon note found | Narrows CU-27 (5–10 mm) to 5.5 mm. The spine keeps its own 3 mm `vias.pitch` for current |
| S2 | **Edge row.** A row of GND vias runs along the board edge inside each outer GND pour, at the S1 pitch, within about 1 mm of the pour edge. The pour itself stays `copper_edge` (0.3 mm) from the edge. | [INFERENCE] pitch; [CITED] JLC routed-edge copper ≥ 0.2 mm (project uses 0.3) | Extends CU-27 |
| S3 | **Fingers.** Any outer pour finger longer than the S1 pitch gets a via at its free end and at least one per pitch along it. A finger that cannot take a via is listed for review; it is not deleted automatically (decided). | [INFERENCE] (an unterminated finger is a stub) | New |

![Fig. 4: GND stitching](img/copper-polish/04-gnd-stitching.svg)

*Fig. 4: rules S1–S3, drawn at the decided 5.5 mm pitch. [INFERENCE].*

## 3. Vias on power tracks

![Fig. 2: power via array](img/copper-polish/02-power-via-array.svg)

*Fig. 2: rules V1–V4. Left: two rows of three vias at a 1.5 mm pitch, ≥ 0.25 mm from the pad, with a 0.3 mm GND web left between the 1.2 mm L2 antipads. Middle: a line of vias along the flow, where the via nearest the pad takes most of the current. Right: a 1.0 mm pitch merges the antipads into a 4 mm slot in L2. [INFERENCE] geometry; [CITED] JLC plating and hole rules.*

**Via current, worked out.** JLC states an average hole plating of 18 µm (capabilities page). A JLC blog says 20–25 µm, and KiCad's `HoleWallPlatingThickness` default is 0.020 mm. Take 18 µm for margin. Treat the barrel as a conductor of cross-section A = π(d + t)t. The IPC-2221 chart fit is I = k · ΔT^0.44 · A^0.725, with A in mil² and k = 0.048 external or 0.024 internal. The fit is widely restated, but IPC-2221B itself was not opened [VERIFY].

| Via | Barrel A | ≈ 1 oz track | I at 10 K, int / ext | I at 20 K, int / ext | R (1.6 mm) |
|---|---|---|---|---|---|
| 0.6/0.3, 18 µm | 0.0180 mm² | 0.51 mm | 0.74 / 1.5 A | 1.0 / 2.0 A | 1.5 mΩ |
| 0.6/0.3, 25 µm | 0.0255 mm² | 0.73 mm | 0.95 / 1.9 A | 1.3 / 2.6 A | 1.1 mΩ |
| 0.45/0.2, 18 µm | 0.0123 mm² | 0.35 mm | 0.56 / 1.1 A | 0.76 / 1.5 A | 2.2 mΩ |

[INFERENCE] The internal-coefficient values match the TI list already in the skill (CUR-07: a 12 mil via carries 0.84 A at 10 K). The fit's internal coefficient is the conservative choice for a barrel buried in the board.

| ID | Rule | Tag | Relation |
|---|---|---|---|
| V1 | **Where the vias go.** Put them at the pad end of the copper, where the current has to be on the pad's layer, 0.25–0.5 mm off the pad edge, never along the run "somewhere". A via 0.35 mm or more from the pad can still be ink-plugged at JLC; one closer than 0.35 mm can only be tented, epoxy-filled or copper-filled. | [CITED] JLC via-covering article (no ink plugging within 0.35 mm of a pad); Eurocircuits ≥ 0.25 mm (GP-42) | Agrees with placement review 7 (≥ 0.25 mm). Adds the 0.35 mm plugging limit |
| V2 | **How many.** At least ⌈1.25 · I / 1.0 A⌉ vias of 0.6/0.3 for a current I that changes layer, and never fewer than 2. For 0.45/0.2 vias use 0.7 A per via. The 1.25 allows for uneven sharing. Examples: a 3 A Power Output hand-over needs 4; the 15 A input, if it all left F.Cu at one pad, needs 19. A spine that keeps part of the current on F.Cu counts only the share that changes layer, which is what `ends` already does. | [INFERENCE] from the table; CUR-08 conflict (1 via per 0.2 A vs per 1 A) [VERIFY] | Agrees with `via_current = 1.0`. The 25 % margin and the 0.2 mm figure are new; CUR-08's "1 via per 0.5 A" default can be relaxed to 1 A for 0.3 mm vias |
| V3 | **Arrangement.** Rows across the current flow that fill the width of the copper, with at most two or three rows deep along the flow. To add vias, widen the block rather than lengthen it, because the rows nearest the pad carry the most current. | [INFERENCE] (parallel paths share by resistance) | New; it gives placement review 7 a shape |
| V4 | **Pitch.** Pitch ≥ antipad + web = (via pad + 2 × plane clearance) + max(zone min width, 0.3 mm). For a 0.6/0.3 via on a 12 V net through L2 GND: (0.6 + 0.6) + 0.3 = **1.5 mm**. For a 0.6/0.3 GND via through the L3 +12V plane the result is the same, because the 12 V clearance governs. For 0.45/0.2 GND vias crossing 0.15 mm signal-class copper it is 0.75 + 0.3 ≈ **1.1 mm**. JLC hole-to-hole (≥ 0.2 mm) is never the limit. | [INFERENCE]; [CITED] JLC hole-to-hole 0.2 mm | New. It guards the L2-unbroken rule (CU-20) against via arrays |
| V5 | **Via-in-pad.** Only with JLC POFV (epoxy- or copper-filled, capped and plated over; IPC-4761 type VII; 0.15–0.55 mm), which is the default on 6+ layers and an extra-cost option on 4-layer. The 4-layer price was not found. An open via in an SMD pad wicks solder away from the joint. KiCad 10 assigns IPC-4761 types I–VII per via and says via-in-pad needs at least type IV (plugged and tented) or VII. | [CITED] JLC capabilities and POFV guide; KiCad 10 manual (Via protection); 4-layer fee [VERIFY] | Agrees with placement review 8 and #174 |
| V6 | **Tenting.** Tent both project vias on both sides by default: JLC asks for tented holes of 0.4 mm or less (0.5 mm maximum), and 0.3 and 0.2 mm drills qualify. | [CITED] JLC via-covering article (the limit is the hole size) | Answers DFM-41's tenting question |

## 4. Thermal and stitching vias under exposed pads and FET tabs

![Fig. 5: exposed pad vias](img/copper-polish/05-epad-thermal-vias.svg)

*Fig. 5: rules E1–E4, with open vias as decided. [CITED] TI SLMA002H / SLMA004B, AN-1229 pitch (parameters.md §3.6); [INFERENCE] count arithmetic.*

| ID | Rule | Tag | Relation |
|---|---|---|---|
| E1 | **Datasheet land pattern first.** Use the part's exposed-pad via pattern when the datasheet gives one. | [CITED] DS-1…DS-5 | Agrees |
| E2 | **Solid** pad and via connection to the plane, with no spokes, on every layer the heat should reach. | [CITED] TI SLMA004B step 5 | Agrees with CU-30 |
| E3 | **Drill ≤ 0.33 mm** (the project's 0.3 mm qualifies) at a **1.0–1.2 mm pitch**. Wicking stays acceptable at that drill with 1 oz plating. The TI notes disagree on how to cover the vias: SLMA004B says to cover the bottom side with solder mask to stop wicking, while SLMA002H says an unplugged via can be capped with mask on the component side (via diameter + 0.1 mm) and that tenting the opposite side increases voiding. **Decided: leave the vias open** and rely on the 0.3 mm drill (SLMA002H), with the paste split into windows that miss the vias. | [CITED] SLMA002H §2.4 p. 8–9; SLMA004B step 7; TI AN-1229 1–1.2 mm grid; the tenting conflict is [VERIFY] | **Contradicts** CU-30's "tented/plugged/filled" for this board, by decision; CU-30 needs an exception |
| E4 | **Count.** Make the barrel copper about 1 % of the land area (TI's 0.33 mm / 1 oz pattern). With 0.3 mm / 18 µm barrels (0.018 mm²) that is N ≈ 0.56 × land area in mm². Examples: a 3.1 × 3.1 mm QFN pad (9.6 mm²) needs 6, so use the 3 × 3 grid; a 25 mm² FET tab needs about 14. TI calls 5–9 vias adequate for a small die, with diminishing returns beyond. | [CITED] SLMA002H §2.4 (1 %, 5–9 vias); [INFERENCE] scaling to 18 µm | Extends §3.6 with a count rule |
| E5 | **FET tabs** (LFPAK, TO-252, PowerPAK). Use the same grid across the drain tab, solid, into the layers named by the block's thermal path (`docs/design/thermal-path.md`). | Nexperia AN90003 and AN90019 could not be fetched (403/timeout) [VERIFY] | Agrees with placement review 13 |

## 5. KiCad 10 settings that do the work

![Fig. 6: fine-pitch pour end and pad connections](img/copper-polish/06-finepitch-and-pad-connections.svg)

*Fig. 6: rules P7, R1–R3. [INFERENCE] layout; [CITED] Eurocircuits symmetric pad connection (CU-10).*

| ID | Setting | KiCad 10 default | Project now | Proposal | Tag |
|---|---|---|---|---|---|
| K1 | Zone *Minimum width* (removes necks and slivers below it at fill) | 0.25 mm (`zones.h`) | 0.2 mm (`layout.py`) | keep 0.2; 0.25 where it fits | [CITED] |
| K2 | **Copper sliver** DRC: advanced-config `DRCSliverWidthTolerance` 0.08 mm (0.01–0.25), `DRCSliverAngleTolerance` 20° (1–90), `DRCSliverMinimumLength` 0.0008 mm. It flags a vertex with an interior angle under the tolerance, pointing into copper, whose base is wider than the width tolerance, and skips polygons of 5 points or fewer. It is not in Board Setup. | as stated | severity *warning* (`.kicad_pro`); one warning on In2.Cu | keep defaults, raise severity to error once the known In2.Cu warning is fixed | [CITED] `common/advanced_config.cpp` and `drc_test_provider_sliver_checker.cpp` @ 10.0 |
| K3 | *Minimum connection width* (`connection_width`): flags necks in fills, tracks and pads narrower than the value | — | `min_connection` 0.0, i.e. off | board 0.15 mm (decided; no per-carrier rules) | [CITED] manual constraint reference; `drc_test_provider_connection_width.cpp` |
| K4 | Thermal relief gap / spoke | 0.5 / 0.5 mm | 0.3 / 0.4 mm | keep | [CITED] |
| K5 | *Minimum thermal relief spoke count* (Board Setup > Constraints), DRC *starved thermal* | — | `resolved_spokes = 1` | 2 (decided). Plane-net pads that have their own via and one spoke into the outer pour will flag, so scope it with a custom rule or check the count first | [CITED] manual; `drc_test_provider_zone_connections.cpp` |
| K6 | Island removal (*Always / Never / Below area*) | Always, 10 mm² | KiCad default | set *Always* explicitly | [CITED] `zone_settings.cpp` @ 10.0 |
| K7 | Corner smoothing (*None / Chamfer / Fillet*) | None | None | fillet 0.5 mm on drawn outlines (decided) | [CITED] manual |
| K8 | Teardrops (Board Setup > Teardrops; Edit > Edit Teardrops) | see T1 | none | add after routing | [CITED]; whether the pcbnew Python API can add them headless is unverified [VERIFY] |
| K9 | Via protection IPC-4761 per via; board tenting default | — | — | type I (tented) by default; exposed-pad thermal vias untented (E3); VII only with POFV | [CITED] manual |
| K10 | Zone priority from the Zone Manager's list order | — | numeric priorities in `board.toml` | check that pcbgen's numbers survive a KiCad 10 save | [CITED] manual; which of these are new in 10.0 [VERIFY] |

**The known In2.Cu copper_sliver warning.** By the algorithm in K2, the warning is a fill vertex sharper than 20° with a base wider than 0.08 mm on L3. The likely cause is an island rect (VMOT, LIGHT_VIN or eFuse) meeting a via antipad or an obstacle at an angle. Fix it by chamfering that island's rect or moving the via that cuts it, not by loosening the tolerance. [INFERENCE]

## 6. Where this agrees with, extends or contradicts the existing rules

- **Agrees:**
  - CU-10 and CU-21/22 (reliefs, solid connections, islands)
  - CU-30 and §3.6 (exposed-pad grid)
  - placement review 7, 8 and 10
  - pcbgen `solid = true`, `SetLocalClearance(0)` (#201) and zone minimum width 0.2 mm
  - `via_current = 1.0` A
- **Extends:**
  - via count with margin, arrangement and pitch (V2–V4)
  - JLC's 0.35 mm plugging distance and 0.4 mm tenting limit (V1, V6)
  - neck rules for GND pours (P2)
  - pour-finger stitching (S3)
  - the exposed-pad count rule (E4)
  - every KiCad 10 setting number (K1–K10)
- **Resolves [VERIFY] items:**
  - CU-32 teardrop geometry, now KiCad defaults
  - G22 island threshold (10 mm²) and sliver angle (20°)
  - DFM-41 tenting: JLC limits it by hole size, and both project drills qualify
  - G8 per-via ampacity, now derived and agreeing with TI's list, still [INFERENCE] until IPC-2152 is read
- **Contradicts:**
  - The 0.45/0.2 fan-out via is not below a JLC minimum. JLC's via rule is pad ≥ hole + 0.1 mm (0.15 preferred), which 0.45 − 0.2 = 0.25 meets. The 0.15 mm annular-ring minimum is the *PTH* row. JLC charges extra only for a 0.2/0.25 mm hole with a pad *under* 0.45 mm. This corrects the research agent's first reading, not the skill.
  - CUR-08's default of 1 via per 0.5 A is stricter than the derived 1 A per 0.3 mm via; pcbgen already uses 1 A.
  - CU-27's 5–10 mm stitching pitch: the decided 5.5 mm sits at its tight end. Neither has a primary source.
  - CU-30 asks for tented, plugged or filled thermal vias; the decision is open vias at 0.3 mm (E3).

## 7. Draft changes to the pcb-layout skill

Applied to the skill in the follow-up PR stacked on #206 (branch `docs/pcb-layout-copper-polish`); new open-items rows were renumbered C18 and G38–G41 because C17 and G34–G37 were taken. Each block is ready to paste into the named file and follows the decisions above. Rule IDs CU-40 to CU-58 are new; the others replace existing lines.

**`references/patterns/copper-thermal.md`: replace CU-27 and CU-32, add an exception to CU-30**

```markdown
- CU-27 T2 [INFERENCE] Stitch outer GND pours to L2 at 5.5 mm pitch (decided 2026-10-30; λ/20 ≈ 1.4 GHz at εr,eff 3.5), plus an edge row inside each outer GND pour within ~1 mm of its edge. Spines keep their own 3 mm pitch. (docs/research/copper-polish.md S1, S2)
- CU-32 T2 [CITED] Teardrops on every track-to-via and track-to-pad joint where the track is < 90 % of the pad's smaller size: KiCad 10 defaults, best length 50 % (max 1.0 mm), best width 100 % (max 2.0 mm), straight edges, none on pads in a zone of their own net. (KiCad 10 manual; teardrop_parameters.h @ 10.0)
- CU-30 exception (Base Unit, decided 2026-10-30): exposed-pad thermal vias stay open (untented) at 0.3 mm drill, which TI SLMA002H §2.4 finds acceptable for wicking (≤ 0.33 mm, 1 oz). Paste windows miss the vias.
```

**`references/patterns/copper-thermal.md`: new section after "Via rules (thermal)"**

```markdown
**Copper polish (after routing)**: pictures in docs/research/img/copper-polish/ (Fig. 1–6)
- CU-40 T2 [INFERENCE] Pour for plane nets, nets > ~2 A where an IPC-width track won't fit, heat spreading, and many same-net pads in one area; a track for point-to-point connections and every signal. (P1)
- CU-41 T1 [INFERENCE] No pour section on a carrier net narrower than its carrier width: move the obstacle (via the foreign track down before the pour), else replace the neck with a track sized for the current. A GND neck < 0.5 mm with copper beyond it gets a stitching via beyond it. (P2)
- CU-42 T2 [CITED] Zone minimum width 0.2 mm (pcbgen; KiCad default 0.25); no strip narrower survives the fill. (P3, K1)
- CU-43 T2 [INFERENCE] No pour corner < 45°; tracks at 0/45/90° keep pour edges at 45°/135°. KiCad flags wedges < 20° with a base > 0.08 mm as copper sliver. (P4, K2)
- CU-44 T2 [CITED] Island removal Always, set explicitly on every zone. (P5, K6)
- CU-45 T3 [CONVENTION] Drawn pour outlines take ~0.5 mm fillets at their corners (decided 2026-10-30); same net-class gap all round, no zone-local clearance (#201). (P6, K7)
- CU-46 T1 [INFERENCE] A pour ends outside a fine-pitch pin row; a pad-width track leaves the pin straight out past the toe before widening. Use per-pad connection overrides, not a lower zone clearance. (P7)
- CU-47 T1 [CITED] Solid connection for every current pad (12 V spine, switch and connector pins, exposed pads, FET tabs, their vias): 4 × 0.25 mm spokes carry ~2.4 A at 10 K. 12 V input THT pins solid, preheat when hand soldering (decided). (R1, R3; TI SLMA004B)
- CU-48 T2 [CITED] Small passives and signal pins in a pour: thermal relief, same on both pads, spokes ≥ 0.2 mm, gap ≥ 0.2 mm, at least 2 spokes. (R2; Eurocircuits)
- CU-49 T2 [INFERENCE] An outer pour finger longer than the 5.5 mm stitch pitch gets a via at its free end and one per pitch; a finger that can't take one is listed for review, not deleted. (S3)
```

**`references/parameters.md`: replace CUR-08**

```markdown
- CUR-08 T1 [INFERENCE] Vias per layer change: ⌈1.25 · I / 1.0 A⌉ of 0.6/0.3 (0.7 A each for 0.45/0.2), never fewer than 2. From the barrel cross-section π(d+t)t at JLC's 18 µm plating and the IPC-2221 internal fit at 20 K; matches the TI list (CUR-07). Decided 2026-10-30; replaces "1 via per 0.5 A". (docs/research/copper-polish.md V2)
```

**`SKILL.md`: placement review item 7, append**

```markdown
   Vias sit in rows across the current flow at the pad end, at most 2–3 rows deep (add vias by widening the block), at a pitch ≥ via pad + 2 × plane clearance + 0.3 mm: 1.5 mm for 0.6/0.3 vias on 12 V nets, so the L2 GND web between antipads stays ≥ 0.3 mm (V3, V4).
```

**`references/rule-checks.md`: new rows**

```markdown
| CU-41, CU-42 | Pour necks and slivers | zone minimum width 0.2 mm at fill; `min_connection` 0.15 mm → DRC `connection_width` | Missing #207 |
| CU-43 | Acute pour wedges | DRC `copper_sliver`, severity error once the In2.Cu warning is fixed | Warned → Enforced #207 |
| CU-44, CU-45 | Islands Always, filleted outlines | `zone()` in `layout.py` | Missing #207 |
| CU-32 | Teardrops | polish step after `--route` | Missing #208 |
| CU-27, CU-49 | Edge row and finger stitching at 5.5 mm | polish step after `--route`; unstitchable fingers listed | Missing #208 |
| CUR-08, review 7 | Via count with ×1.25, pitch ≥ 1.5 mm on 12 V | `ends` count; new pitch check | Count enforced (margin missing); pitch missing #209 |
| CU-48 | ≥ 2 thermal spokes | `resolved_spokes = 2`, scoped so plane-net pads with their own via don't flag | Missing #207 |
```

**`references/open-items.md`: new rows**

```markdown
| C17 | Thermal via covering | TI SLMA004B: mask on the bottom; TI SLMA002H: cap the top, bottom tenting adds voids | Measure voiding at bring-up | Open vias (decided 2026-10-30) |
| G34 | Via ampacity | Derived from IPC-2221 fit, not IPC-2152 via data | IPC-2152 (paywalled) | 1 A per 0.3 mm via |
| G35 | Stitching pitch | No vendor note for λ/10–λ/20 | TI/ADI EMI app notes | 5.5 mm (decided) |
| G36 | JLC POFV on 4-layer | Price not published | Order form | Decide in #174 |
| G37 | LFPAK/FET tab vias | Nexperia AN90003/AN90019 not reached | Nexperia site | E4 count rule |
```

## 8. Sources

Read in full or in the cited section:

1. KiCad 10 PCB Editor manual: zones, teardrops, constraints, DRC list, via protection. https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html
2. KiCad source, `10.0` branch: `common/advanced_config.cpp` (sliver defaults, hole-wall plating 0.020), `pcbnew/zones.h` (relief 0.5/0.5, minimum width 0.25, clearance 0.5), `pcbnew/zone_settings.cpp` (islands *Always*, 10 mm², no smoothing), `pcbnew/teardrop/teardrop_parameters.h`. https://gitlab.com/kicad/code/kicad/-/tree/10.0
3. KiCad source, `master`: `pcbnew/drc/drc_test_provider_sliver_checker.cpp`, `drc_test_provider_connection_width.cpp`, `drc_test_provider_zone_connections.cpp`.
4. JLCPCB PCB capabilities (18 µm hole plating, via rules, PTH annular ring, POFV, trace/space). https://jlcpcb.com/capabilities/pcb-capabilities
5. JLCPCB via covering (tenting ≤ 0.4 mm hole, no ink plugging within 0.35 mm of a pad, plug/fill ≤ 0.5 mm). https://jlcpcb.com/help/article/pcb-via-covering
6. JLCPCB via-in-pad (POFV) guide. https://jlcpcb.com/help/article/via-in-pad-pofv-guide
7. JLCPCB plating thickness blog (20–25 µm). https://jlcpcb.com/blog/pcb-plating-thickness
8. Eurocircuits, Copper layers (relief 0.2/0.2, edge clearance, hatching). https://www.eurocircuits.com/technical-guidelines/pcb-design-guidelines/copper-layers/
9. Eurocircuits, Drilled holes and Via filling (IPC-4761 type VII limits). https://www.eurocircuits.com/technical-guidelines/pcb-design-guidelines/drilled-holes/ ; https://www.eurocircuits.com/pcb-design-guidelines/via-filling/
10. TI SLMA002H, *PowerPAD Thermally Enhanced Package*, §2.4 p. 8–9. https://ti.com/lit/pdf/slma002
11. TI SLMA004B, *PowerPAD Made Easy*. https://ti.com/lit/pdf/slma004
12. Already cited by the skill and used here: TI AN-1229 (thermal via grid), TI motor-driver via list (CUR-07), Eurocircuits tombstoning (CU-10, GP-42).

Secondary (context only): JLCPCB thermal relief blog https://jlcpcb.com/blog/thermal-relief-pad-design.

**Could not verify:**
- IPC-2221B, IPC-2222 and IPC-2152 normative text (paywalled)
- any vendor note giving a λ/10 or λ/20 stitching or via-fence pitch
- Nexperia AN90003/AN90019 (403)
- SLMA002H Figure 10's exact pitch (a drawing only)
- the JLC POFV fee on 4-layer
- whether teardrops can be added from pcbnew's Python API without the GUI

Example vendor figures can be found in TI SLMA002H Fig. 10 (exposed-pad via patterns) and the KiCad 10 manual's teardrop section. They are linked here, not copied.
