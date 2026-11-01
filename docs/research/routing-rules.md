# Routing rules: research

Rules for routing the Base Unit board, and for the routing stage of `pcbgen` (ADR 0012, #119): which layer carries what, corners, buses, crosstalk spacing, return paths, vias, routing order, neck-downs at fine-pitch pins, and how to drive Freerouting 1.9.0 over Specctra DSN so it follows them.

The board is 99 × 118 mm, JLC 4-layer 1.6 mm (JLC04161H-7628: L1–L2 and L3–L4 prepreg about 0.21 mm, a core of about 1.07 mm between L2 and L3; 1 oz outer, 0.5 oz inner). The #80 stack: L1 parts, signals and pours; L2 solid GND, never routed; L3 the +12 V plane; L4 signals. SMT is on top only. Tracks and gaps are 0.15 mm (0.3 mm on 12 V nets), vias 0.6/0.3 (fan-out 0.45/0.2). No impedance control is ordered.

Researched 2026-10-31. Tags follow the pcb-layout skill: **[CITED]** means I opened the owning source; **[VERIFY]** means the source was secondary, paywalled or conflicting; **[INFERENCE]** means I derived it, with the arithmetic shown; **[CONVENTION]** marks a chosen default. **[SECONDARY]** marks a blog, forum or other non-owning page, never the only support for a rule. Freerouting facts were read in the `v1.9.0` tag of its source; KiCad facts in the `10.0` branch of `pcbnew/specctra_import_export/`. Proposed rule IDs use the free prefix **RT-** (routing); each row says whether it **agrees with**, **extends** or **contradicts** the current skill.

## 0. Summary

1. **The first autoroute failed mostly for reasons in the DSN, not in Freerouting's algorithm.** Three facts from the source code explain it:
   - KiCad *does* export copper zones, but as `(plane <net> <outline>)`. Freerouting inserts every plane as a conduction area that is **not an obstacle** to other nets (`Structure.java`, `insert_conduction_area(…, false, …)`), so it routes foreign tracks straight through pours. KiCad then refills the pour around them, which narrows or splits it. (RT-81)
   - The board declares all four layers `signal`. With no `autoroute_settings` in the DSN, Freerouting makes all four routable, alternates the preferred direction per layer, and *adds 0.8 to the trace cost of both outer layers*. That makes In2.Cu (the +12 V plane) the cheapest layer to route on. It only turns an inner layer off by itself when no track sits on it, and the locked LIGHT_VIN spine on In2.Cu stops that. (RT-80)
   - pcbgen calls Freerouting without `-mt` or `-oit`, so the optimizer runs single-threaded to a 0.001 % improvement threshold, the slowest setting. (RT-86)
2. **Route signals only on L1 and L4.** Turn In1.Cu and In2.Cu off in the DSN (`layer_rule … (active off)`). (RT-40, RT-80)
3. **L4 signals reference the +12 V plane on L3, not GND.** A fast signal that changes between L1 and L4 needs a 12 V–GND capacitor within about 5 mm of its via. An L4 track must never cross a gap between L3 pours. Keep USB, HSE, SWD, STEP and the switch-node and coil-adjacent nets on L1 over L2. (RT-41…RT-45)
4. **Layer directions: refine the owner's rule.** Give L4 a strong preferred direction along the board's long axis, and give L1 only a weak one, since L1 is a component layer and its routes are mostly short escapes. Write the costs into the DSN rather than leaving them to Freerouting's aspect-ratio defaults. (RT-01…RT-04)
5. **Corners: confirm the owner's rule, as a cosmetic and DFM rule.** At this board's edge rates a 90° corner has no measurable electrical effect, and the "acid trap" argument has no primary source. The real rules are no acute angle (< 90°), 45° chamfers at least 1.5 × the track width long, and a post-route check. (RT-10…RT-14)
6. **Buses: confirm, with limits.** Bundle signals of one bus at minimum pitch. Never bundle an aggressor with a victim. Keep a GND pour between bundles of different classes. Freerouting has no bus mode, so bundles are either scripted or checked after routing. (RT-20…RT-25)
7. **Space by height, not by width.** With h ≈ 0.21 mm on L1, coupling falls as 1/(1+(s/h)²). The 3W rule (MCU-49) happens to land near 3H here. Classes: switch nodes and coil outputs are aggressors; FB, sense, thermistor, NRST and I2C are victims. Aggressor-to-victim spacing is ≥ 1.0 mm (≈ 5h), or a stitched GND pour in between, and coupled length is capped. (RT-30…RT-36)
8. **Route in stages:** fixed copper, scripted critical nets, scripted buses, then a Freerouting run on the remaining nets only (`-inc` for every plane and pour class), then the GND pour, polish and checks. (RT-60…RT-66, §9)

## 1. Owner recommendations: verdicts

| Recommendation | Verdict | Why |
|---|---|---|
| Preferred direction per layer: horizontal on one signal layer, vertical on the other | **Refine** | It is still the default in professional autorouters: Altium recommends H and V on the outer layers, and Freerouting alternates by default. It is a routability device, not an electrical one: with a solid plane under each layer, direction has no SI effect. On this board L1 is crowded with parts and carries short escapes that cannot keep a direction, while L4 is the free long-haul layer. So: a **strong** preference on L4, along the board's dominant ratsnest axis (computed, not assumed); a **weak** one on L1 (cost against about 1.3× the cost along); both written into the DSN. Relax it for escapes inside a block, for the last few mm into a pad, and for any net that would otherwise need two extra vias. (RT-01…RT-04) |
| No 90° track corners (cosmetic but required) | **Confirm**, as a convention with DFM backing | Electrically a 90° corner is a small excess capacitance, about 20 fF in Altium's simulation, which matters only far above this board's frequencies (GP-31). TI still asks for bends above 135° on high-speed pairs (SPRAAR7J §3.11). The "acid trap" story has no primary source and points at narrow pockets, not at the angle itself. The rule is worth keeping because it is free with Freerouting's 45° mode, it keeps pour edges clean (CU-43), and it is what reviewers expect. Add: no acute angles, and a minimum chamfer length. (RT-10…RT-14) |
| Group parallel signals into buses to save space, minding crosstalk and grounding | **Confirm**, with limits | Bundles save area only where three or more nets share a corridor longer than about 10 mm, as from the MCU to each TMC2209 and along the I2C trunk. Inside one bus of slow signals (I2C at 400 kHz, UART, STEP/DIR/EN of one driver), minimum pitch is fine. A bundle must not mix classes, must run over unbroken L2 (or an unbroken L3 pour on L4), and gets GND copper on both flanks where it passes an aggressor. Freerouting cannot route buses; pcbgen should either script the corridors or check cohesion after routing. (RT-20…RT-25) |

## 2. Layer use and preferred direction

| ID | Tier | Tag | Rule | Source | Relation |
|---|---|---|---|---|---|
| RT-01 | T3 | [CONVENTION] | Each signal layer has a preferred direction; the two signal layers are orthogonal. | Altium *Layer Directions*: outer layers "typically" H and V; Freerouting `interactive/AutorouteSettings.java` alternates H/V by default | Agrees with GP-33, which is written for 2-layer boards; extends it to L1/L4 |
| RT-02 | T3 | [INFERENCE] | **L4 strong, L1 weak.** L4: cost against the preferred direction 2.5× the cost along it. L1: 1.3×. L1's routes are mostly pad escapes between dense parts, which cannot keep a direction; L4 is the open layer. | Freerouting cost model (trace cost = length × per-layer, per-direction cost); Altium: the router puts each connection on the layer whose direction matches best | Extends GP-33 |
| RT-03 | T3 | [INFERENCE] | **Choose L4's direction from the ratsnest,** not from the board shape. Sum \|dx\| and \|dy\| of the unrouted connections that leave a block; L4 takes the larger axis. Freerouting's default uses the board's aspect ratio only (99 × 118 mm gives L1 vertical, L4 horizontal) and is overridden by RT-80. | Freerouting `AutorouteSettings` constructor | New |
| RT-04 | T3 | [CONVENTION] | Relax the preference inside a block's rect, within 3 mm of a pad, and where keeping it would add two vias. Freerouting does this by itself through cost; a hand route does it on purpose. | Altium: Situs is not limited to H/V when an obstacle forces a detour | New |
| RT-05 | T0 | [CITED] | **No signal track on L2 or L3.** L2 is solid GND (#80); L3 is the +12 V plane. Only plane-net pours, spines and vias belong there. | #80 decision; TI SPRAAR7J §2.4 (keep a solid reference) | Agrees with CU-20 and the #80 stack; new as a router setting (RT-80) |

## 3. Corners and angles

| ID | Tier | Tag | Rule | Source | Relation |
|---|---|---|---|---|---|
| RT-10 | T3 | [CONVENTION] | **No 90° corner** between two segments of one track. Use a 45° chamfer (two 135° bends). Arcs are allowed on scripted routes. | Owner rule; TI AN-1229 and motor-driver notes (PW-37, GP-32) for power paths | Agrees with GP-30; makes it a failing check (RT-14) |
| RT-11 | T1 | [CITED] | **No acute angle** (< 90° interior) between connected segments, or between a track and a pour edge. | TI SPRAAR7J Fig. 3-10 (bends > 135° on high-speed pairs); KiCad `copper_sliver` finds the pour case (CU-43) | Agrees with GP-30 "no acute angles"; adds the track case to the check |
| RT-12 | T3 | [CITED] | **Chamfer length ≥ 1.5 × the track width** (the 45° segment), and straight runs between two bends ≥ 1.5 × the width. | TI SPRAAR7J Fig. 3-10 (dimensioned figure only) | New |
| RT-13 | T3 | [CITED] / [VERIFY] | Electrically, a 90° corner is not a problem below many GHz (about 20 fF of excess capacitance). The "acid trap" argument has no owning primary source: the risk is a narrow concave pocket (a track meeting a pad or pour at an acute angle), not the 90° corner itself. | Altium routing-angle article (GP-31); acid traps: [SECONDARY] only (Cadence blog teaser, Siemens DFM blog, EEVblog) | Agrees with GP-31 |
| RT-14 | T3 | [INFERENCE] | **Post-route check:** at every node where exactly two segments of one net and layer meet, with no pad or via there, fail when the turn is ≥ 90° (interior angle ≤ 90°). At a T-junction or a node with three or more segments, fail only an interior angle < 90°. Warn on a 45° segment shorter than RT-12. | Algorithm (§9.4) | Extends the GP-30 angle check, which only tests each segment's own angle |

## 4. Buses and bundles

| ID | Tier | Tag | Rule | Source | Relation |
|---|---|---|---|---|---|
| RT-20 | T3 | [INFERENCE] | **What is a bus here:** three or more nets of one class with both ends in the same two blocks: STEP/DIR/EN/UART from the MCU to each TMC2209, the I2C trunk (MCU, IO expander, EEPROM, sensors), and the IO-expander outputs to their loads. | Board netlist; Cadence Allegro: bundles are the basis of bus planning [SECONDARY, EMA] | New |
| RT-21 | T3 | [CITED] | **Pitch** inside a bundle = track width + net-class clearance: 0.15 + 0.15 = 0.30 mm on the Default class. That is the tightest legal pitch; use 0.35 mm where space allows. | Altium *Bus Routing*: "From Rule" spacing = minimum width + track-to-track clearance | New |
| RT-22 | T1 | [INFERENCE] | **One class per bundle.** Never run an aggressor (§5 class A) inside or beside a bundle of victims. Low-speed digital nets of one bus (I2C, UART, STEP/DIR/EN of one driver) may share a bundle at minimum pitch: at 400 kHz I2C, rise times up to 300 ns put every on-board run far below the saturation length (RT-33). | NXP UM10204 (Fast-mode rise time ≤ 300 ns); RT-33 | New |
| RT-23 | T1 | [CITED] | **A bundle runs over unbroken reference copper:** over L2 on L1, and over one L3 pour on L4 (RT-43). It changes layer together, with its vias in a row across the bundle. Fan-out vias 0.45/0.2 need a pitch of at least 0.45 + 0.15 = 0.60 mm; stagger them when the track pitch is smaller. | TI SPRAAR7J §2.4; Olney *Plane Jumpers*; pitch [INFERENCE] | Extends GP-40/41 |
| RT-24 | T2 | [INFERENCE] | **Grounded flanks.** Where a bundle runs parallel to class A copper for more than 10 mm, the outer GND pour must fill the gap between them, with stitching vias at ≤ 5.5 mm along it (CU-27 pitch). A floating or unstitched guard is worse than none. | Bogatin, *Guard traces: love them or leave them* (an open-ended guard increases crosstalk in microstrip); stitching pitch decided in copper-polish S1 | New |
| RT-25 | T3 | [INFERENCE] | **Bundle only where it saves area:** when three or more nets share a corridor longer than about 10 mm. Shorter groups are left to the router. | Area argument: n tracks at pitch p take n·p, against roughly 2–3 × p each when routed apart | New |

## 5. Crosstalk and spacing

**Net classes by noise role** (for RT-30…RT-36):

| Class | Nets on the Base Unit | Why |
|---|---|---|
| **A, aggressor** | Buck SW node, LM3409 SW node, TMC2209 coil outputs `/STEPPER*_O*` (12 V chopper edges), BTS7008 outputs while PWM-switched, fan PWM | Large dV/dt with 12 V swing, or large dI/dt |
| **B, fast digital** | HSE 8 MHz, SWCLK/SWDIO, USB D+/D−, STEP pulses, SPI if any | ns edges; also victims of class A |
| **C, slow digital** | I2C SDA/SCL, UART to the TMC2209s, DIR/EN, LEDs, IO-expander outputs | Slow or edge-tolerant |
| **D, victim** | Buck and LM3409 FB, IADJ, current-sense and INA226 lines, thermistor and dew-probe inputs, NRST, BOOT0, VREF | High impedance or sets a regulator |

| ID | Tier | Tag | Rule | Source | Relation |
|---|---|---|---|---|---|
| RT-30 | T1 | [CITED] | **Spacing scales with height above the plane.** Microstrip coupling goes roughly as 1/(1+(s/h)²). A spacing of 3h gives about −20 dB worst case. The 3W rule is a proxy that holds only when W ≈ h. | LearnEMC *EMC Question of the Week*, 2025-09-29 (Hubing's LearnEMC; it calls 3W "misleading") | Refines MCU-49 (3W, [CONVENTION]) |
| RT-31 | T1 | [INFERENCE] | **Numbers for L1 (h ≈ 0.21 mm, s centre to centre):** 0.30 mm pitch → 0.33; 0.63 mm (3h) → 0.10; 1.0 mm → 0.04; 1.5 mm → 0.02 (relative coupling). From 0.30 mm to 1.0 mm pitch, coupling drops about 8× (≈ 18 dB). The formula's *s* is taken as centre to centre [VERIFY definition]. | From RT-30 | New |
| RT-32 | T1 | [INFERENCE] | **Minimum edge-to-edge spacing by class pair:** A–D ≥ 1.0 mm, or a stitched GND pour between; A–B and A–C ≥ 0.6 mm (3h); B–D ≥ 0.6 mm; anything else at the net-class clearance. On L4 (h ≈ 0.21 mm to L3) the same numbers apply. | RT-31; TI SPRAAR7J §3.1 (30 mil keep-out to other signals, 50 mil to clocks, for high-speed pairs) | Extends PW-32 and MOT-34, which have no numbers |
| RT-33 | T1 | [INFERENCE] / [SECONDARY] | **Cap the coupled length,** not only the gap. Below the saturation length (rise time × v / 2: about 80 cm at 10 ns, about 8 cm at 1 ns, with v ≈ 16 cm/ns in FR-4 microstrip), near-end crosstalk grows with the parallel length. A class D net runs parallel to class A copper for ≤ 5 mm at any spacing below 2 mm; crossings at 90° on the other layer are fine. | Bogatin, near-end noise scales as coupled length / saturation length (PCD&M, [SECONDARY]); TI AN-1229 (FB not parallel to power, perpendicular crossing OK) | Extends PW-32 |
| RT-34 | T1 | [CITED] | **No class D track under or over class A copper on the other outer layer**, even with the planes between: an L4 track under an L1 switch node sees it through holes in L2 and L3 and through the antipads. The planes help, but an inductor or SW pour gets a keep-out on L4 for class D nets. | TI AN-1229, AN-1149 (FB never under the inductor or diode); PW-31 (no mirrored SW island) | Extends PW-31/32 to L4 |
| RT-35 | T2 | [CITED] | **Guard traces are a last resort.** In microstrip, spacing gives the same benefit; an unshorted guard makes crosstalk worse. If one is used, it is GND, shorted at both ends, with vias along it at ≤ λ/10 of the highest frequency, which on this board means the 5.5 mm stitching pitch. | Bogatin, Signal Integrity Journal *Guard traces*; Bogatin and Simonovich, DesignCon 2013 [SECONDARY slides] | Agrees with AN-31 (driven guard for leakage only) |
| RT-36 | T1 | [CONVENTION] | **Express the classes as net-class clearances and keep-outs** so the router and DRC both see them. Freerouting reads class-to-class clearance only as a single clearance per class from KiCad's export, so A–D spacing needs either a wider A clearance or rule-area keep-outs around class A copper on the layers where D nets run. | KiCad `exportNETCLASS` (one width and one clearance per class) | New |

## 6. Return paths and layer changes

| ID | Tier | Tag | Rule | Source | Relation |
|---|---|---|---|---|---|
| RT-40 | T0 | [CITED] | Signals route on **L1 and L4 only** (RT-05). | #80; RT-80 sets it in the DSN | New router setting |
| RT-41 | T1 | [CITED] | **L4 references L3 (+12 V), not GND.** L3–L4 is 0.21 mm of prepreg and L2–L3 a 1.07 mm core, so an L4 track's return current flows in L3. Any plane can carry return current; the issue is where it changes plane. | Olney, *Plane Jumpers* (2012): both ground and power planes serve as reference; TI SPRAAR7J §2.4 (TI does not recommend power-plane references for high-speed signals) | New |
| RT-42 | T1 | [CITED] / [INFERENCE] | **At an L1↔L4 via of a class B net, a 12 V–GND capacitor within 5 mm** (the decoupling caps already on 12 V count). The L2–L3 core gives only about 3.7 pF/cm² (ε_r 4.4, 1.07 mm), too little to carry the return across by itself. | Olney (a "plane jumper" decap close to the signal via); TI SPRAAR7J §2.4 (stitching vias within 200 mil of a signal via, used here as the distance for the cap); capacitance [INFERENCE] | Extends GP-40/41, which assume two GND planes |
| RT-43 | T0 | [CITED] | **An L4 track never crosses a gap between L3 pours** (the +12V_IN plane and the other 12 V spines and pours on In2.Cu), and never runs over an L3 void. If it must, it crosses at 90° with a stitching capacitor 12 V–12 V or 12 V–GND at the crossing. | TI SPRAAR7J §2.4 (no routing over splits; stitching caps ≤ 1 µF as close as possible); anti-patterns ("a signal crossing a plane gap…") | Extends CU-20/GP-03 to L3 |
| RT-44 | T1 | [CONVENTION] | **These stay on L1 over L2 end to end:** USB D+/D−, HSE, SWD (all scripted, #118), STEP, FB and IADJ nodes, sense lines, thermistor inputs, NRST. L4 is for class C nets and for class B nets that meet RT-42. | TI SPRAAR7J §2.4 (same GND reference end to end); USB-28 | Extends USB-28 and MCU-09/44 |
| RT-45 | T1 | [CITED] | **One reference per net where possible:** a class B net changes layer at most once each way (≤ 2 vias). | TI SPRAAR7J §3.9 (equalise and minimise vias); MOT-30 (≤ 2 vias per gate path) | New |

## 7. Vias

| ID | Tier | Tag | Rule | Source | Relation |
|---|---|---|---|---|---|
| RT-50 | T3 | [CITED] | **Vias are the router's most expensive item:** ≤ 2 per signal net unless a check says why. Freerouting's own score weighs one excess via as 2000 against 1000 for excess length. | Freerouting `docs/scoring.md` (VAR-02); TI SPRAAR7J §3.9 | Agrees with variants.md |
| RT-51 | T2 | [CITED] | **No via in a soldered pad** until #174 decides on filled-and-capped vias; fan-out stubs leave the pad first. | DFM-40, GP-42, review item 8 | Agrees |
| RT-52 | T1 | [CITED] | **Current per via and via rows:** use CUR-08 (⌈1.25 · I / 1 A⌉, ≥ 2, rows across the flow at ≥ 1.5 mm pitch on 12 V). | copper-polish V2–V4 | Agrees |
| RT-53 | T2 | [INFERENCE] | **Signal vias in a pour** keep the pour's net-class gap, and no more than three signal vias stand in a row across a carrier pour (they act as a slot). Prefer to drop a foreign track to L4 *before* it reaches the pour. | copper-polish P2; CU-41 | Extends CU-41 |
| RT-54 | T3 | [CONVENTION] | **Fan-out pattern** for fine-pitch ICs (LQFP-64, QFN-28): plane-net pads get their via (pcbgen fan-out); signal pads escape outward on L1 at the pin width, and any via sits outside the pin row's toe. No vias between the pin rows of a QFP. | Follows P7 (copper-polish) and the #114 escapes | Agrees |

## 8. Routing order, neck-downs, and the router

| ID | Tier | Tag | Rule | Source | Relation |
|---|---|---|---|---|---|
| RT-60 | T1 | [CITED] | **Order:** rules and classes → fixed power copper and plane fan-out → hot loops and sense lines → scripted critical nets (USB, HSE, SWD) → scripted buses → autorouted remainder → GND pour, stitching, polish → checks. | protocol.md §4.3; TI SLYT614 (input cap routed first); ADR 0012 | Refines protocol §4.3 with the bus stage |
| RT-61 | T1 | [CITED] | **Never autoroute plane or pour nets.** Every class whose copper is a plane or pour (Power12V, PowerOut, Motor, LightOut, LightIn, ServoOut, and GND) is excluded from the Freerouting run with `-inc`; their pads are connected by pours and fan-out vias. GND sits in the Default class today, so it needs a class of its own (`Ground`) before `-inc` can name it. `+3V3` stays a routed supply net (`[metrics] power`) with its own width. | anti-patterns ("Autorouting power and critical nets"); ADR 0012 spike (Freerouting skipped plane vias); Freerouting `-inc` (`StartupOptions.java`; `BatchAutorouter` skips items with `has_ignored_nets()`) | Agrees; new mechanism |
| RT-62 | T1 | [CITED] | **Scripted and earlier-stage copper is locked before each export.** KiCad writes locked tracks as `fix` and leaves them out of the SES; on import it **deletes every unlocked track** on the board, including unlocked script tracks, and re-creates what the SES holds. | KiCad 10 `specctra_export.cpp` (locked → `T_fix`), `specctra_import.cpp` (removes all unlocked tracks); Specctra DSN reference (`fix`: the router can neither change nor route to it) | New; ADR 0012 "commit hand-moved parts locked" |
| RT-63 | T3 | [CITED] | **Rip-up and reroute is the router's job:** Freerouting raises the rip-up cost each pass (start cost × pass number, default 100). It warns when the last 20 passes changed fewer than 20 traces on average, widens that window by 20 each time, and stops once the window passes 200. Ask for `-mp` 20–30; more passes rarely help. | Freerouting `BatchAutorouter.java` | New |
| RT-64 | T1 | [INFERENCE] / [VERIFY] | **Neck-down at a fine-pitch pin:** a current track leaves the pin at the pad width, straight out, past the toe of the pin row, for at most 1.5 mm, then steps to its class width in one step (or one 45° taper). Example: a 1.1 A coil output on a 0.25 mm neck would rise about 17 K if it were long (IPC-2221, 1 oz external); a 1.5 mm neck between the IC's pad and a 0.5 mm track is held cooler by both. | IPC-2221 fit (parameters.md §3.5); neck length [INFERENCE], open item G10 | Closes part of G10; agrees with the #114 escapes and copper-polish P7 |
| RT-65 | T1 | [INFERENCE] | **A neck carries one pin's share,** not the net's: a multi-pin power net (TMC2209 VS, BTS7008 OUT) joins its pins in copper outside the pin row before the full current flows. | Datasheet pinouts; CUR-01 | Extends CUR-01 |
| RT-66 | T3 | [CITED] | **Track width stays the class width** outside the neck. After import, check that each autorouted track has its class width; Freerouting 2.x has a necked retry that narrows tracks (a bug, #978), 1.9.0 does not. | Freerouting issue #978 | New check (§9.4) |

**Freerouting and DSN rules**

| ID | Tier | Tag | Rule | Source | Relation |
|---|---|---|---|---|---|
| RT-80 | T0 | [CITED] | **Write `autoroute_settings` into the DSN:** `(layer_rule In1.Cu (active off))`, `(layer_rule In2.Cu (active off))`, and for F.Cu and B.Cu `preferred_direction`, `preferred_direction_trace_costs` and `against_preferred_direction_trace_costs` per RT-02/03. The scope must sit **straight after the last `(layer …)` scope**, before KiCad's planes and keep-outs: Freerouting 1.9.0 only reads it while no keep-out or plane has been read yet. With it present, Freerouting skips its own plane heuristics. | `Structure.read_scope` (reads `autoroute_settings` only when `layer_structure == null`), `AutorouteSettings.read_layer_rule`, `DsnFile.read` (`adjust_plane_autoroute_settings` only without settings) | New |
| RT-81 | T0 | [CITED] | **Carrier pours become keep-outs for the routed nets.** KiCad exports each copper zone's *outline* as a `plane`, which Freerouting treats as conductive but not as an obstacle to other nets. For every carrier pour on L1/L4 (PowerOut, VMOT, Light+, Servo V+, the 12 V spines), pcbgen adds a `(wire_keepout (polygon <layer> 0 …))` of the zone's *fill* to the DSN. Their own nets are excluded by RT-61, so the keep-out never blocks a net it should reach. | KiCad `specctra_export.cpp` (zones → `COPPER_PLANE`, rule areas → keepouts); Freerouting `Structure.java`, `ConductionArea.is_obstacle`; Specctra DSN `<keepout_descriptor>` | Explains failure (a) |
| RT-82 | T1 | [CITED] / [VERIFY] | **Check the exported classes:** KiCad writes one `(class …)` per net class in use, with `(width)`, `(clearance)` and `(use_via)`, taking each net's class from `net->GetNetClass()`. pcbgen asserts after export that every net in a `[[netclass]]` pattern appears in the DSN class of that name with the TOML width. The cause of failure (b) was not found in the source; a pattern net whose effective class differs at export time is the likely one. | KiCad `exportNETCLASS` | Explains (b), unconfirmed |
| RT-83 | T2 | [CITED] | **Angle mode is 45°** (Freerouting's default `snap_angle` when the DSN has none). Keep it; it satisfies RT-10 and GP-30 by construction. | Freerouting `ReadScopeParameter` (`FORTYFIVE_DEGREE`) | Agrees with GP-30 |
| RT-84 | T3 | [CITED] | **Via costs:** the default is `via_costs` 50 and `plane_via_costs` 5, `start_ripup_costs` 100. Raise `via_costs` to about 100 to keep class B nets on L1 (RT-45). The value is a starting point to tune against completion rate. | Freerouting `interactive/AutorouteSettings.java` | New |
| RT-85 | T1 | [CITED] | **One thread for the optimizer** (`-mt 1`): 1.9.0 itself warns that its multi-threaded optimizer is broken and produces clearance violations. | Freerouting `BatchAutorouterThread.java` warning text | New |
| RT-86 | T3 | [CITED] | **Bound the runtime:** `-mp 30`, `-oit 1` (a 1 % improvement threshold; the 1.9.0 default is 0.001 %), and pcbgen's own subprocess timeout. For a draft route, `-mt 0` skips the optimizer. 1.9.0 has no time limit flag. | `StartupOptions.java` (`-oit` value / 100, default 0.00001; `-mt 0` disables the optimizer); 2.x docs list no job timeout either | Explains (c) |
| RT-87 | T3 | [CITED] | **Stay on 1.9.0** for now. 2.x adds `--router.layers.routable`, `--router.layers.preferred_direction_horizontal`, `--router.via_costs`, an improvement threshold that defaults to 2.5 %, neckdown (#978) and a pass timeout (#837), but its jars need Java 21 and its native CLI crashed here (ADR 0012). Everything RT-80…86 needs is reachable in 1.9.0 through the DSN and CLI. | Freerouting `docs/command_line_arguments.md` (master); issues #620, #837, #978 | Agrees with ADR 0012 |

## 9. Algorithm recommendations for pcbgen

### 9.1 Stages

```text
--place     (exists)
  rules, net classes, placement, power copper, fan-out vias
--route
  1 lock      lock every script track and via (RT-62)
  2 scripted  USB, HSE, SWD (#118, exists); add buses (9.3) and class D nets short enough to script
  3 lock      lock stage 2
  4 dsn       ExportSpecctraDSN, then pre-process (9.2)
  5 route     java -jar freerouting-1.9.0.jar -de b.dsn -do b.ses -mp 30 -mt 1 -oit 1 -inc <plane classes> -da
  6 import    ImportSpecctraSES; re-add group membership of locked items
  7 pour      outer GND pours, refill
  8 polish    stitching, teardrops (#208)
--check     DRC + parity + project checks + new routing checks (9.4)
```

**Script or autoroute?**

| Script | Autoroute |
|---|---|
| Power copper, spines, pours, plane fan-out (exists) | Class C nets: I2C branches, UART, LEDs, enables, IO-expander outputs |
| USB pair, HSE, SWD (exists, #118) | Class B nets that are short and stay on L1 (STEP inside a driver's block, if not bussed) |
| Bus corridors with ≥ 3 nets over ≥ 10 mm (RT-25) | Everything left after the scripted stages |
| FB, IADJ, sense and thermistor nets whose two ends are in one block: a straight L1 route, often one segment | |
| Coil outputs (the Coil class with its neck, #114) | |

### 9.2 DSN pre-processing (between export and Freerouting)

1. **Insert `autoroute_settings`** after the last `(layer …)` scope (RT-80): `(fanout off) (autoroute on) (postroute on) (vias on) (via_costs 100) (plane_via_costs 5) (start_ripup_costs 100)`, then the per-layer rules: In1.Cu and In2.Cu `(active off)`; F.Cu and B.Cu `(active on)` with direction and costs from RT-02/03, for example F.Cu along 1.0 / against 1.3, B.Cu along 1.2 / against 3.0 (L4 dearer overall, because a trip there costs two vias and a return-path change).
2. **Carrier pours → `wire_keepout`** on their layer, from the *filled* polygon of each carrier zone, so pours on L1/L4 stay whole (RT-81). Leave the whole-board L2/L3 planes as planes: those layers are inactive anyway, and vias through them are cleared by KiCad's refill.
3. **Class D keep-outs**: around class A copper (SW pours, inductor footprints, coil-output tracks), a `wire_keepout` band of RT-32's width on the layers where class D nets would run. Without class-to-class clearance in KiCad's export, this is how the spacing reaches the router (RT-36).
4. **L3 gap keep-outs on L4**: a `wire_keepout` on B.Cu over each gap between L3 pours, about 0.5 mm wide either side, so no L4 track crosses a split (RT-43).
5. **Assert** the classes (RT-82) and that every net to be routed is in a class not listed in `-inc`.

Write the edit as an S-expression transform (parse, insert, re-emit) rather than as text replacement; the DSN is regenerated on every run, so nothing is edited by hand.

### 9.3 Bus detection and corridors

```text
for each pair of blocks (a, b):
  nets = signal nets with pads in both a and b, same class, not yet routed
  if len(nets) >= 3 and distance(a, b) >= 10 mm:
    candidate bus (a, b, nets)
for each candidate:
  order the nets by pin position at a, so the bundle does not cross itself
  draw a corridor on L1, or on L4 for long runs, at pitch RT-21
  one via row at each layer change (RT-23), flanked by GND pour (RT-24)
  lock it
```

When a corridor cannot be drawn, leave the nets to Freerouting and report them; the cohesion check below then measures how far apart they ended up.

### 9.4 Post-route checks to add

| Check | Fails on | Rule |
|---|---|---|
| Corner angle | A two-segment node turning ≥ 90°; any interior angle < 90° at a 3+-segment node | RT-10, RT-11, RT-14 |
| Chamfer length | A 45° segment < 1.5 × width between two bends (warning) | RT-12 |
| Layer use | Any signal track on In1.Cu or In2.Cu | RT-05, RT-40 |
| L1-only nets | A class B or D net (list from `board.toml`) with a via, unless allowed | RT-44, RT-45 |
| Reference continuity | An L4 segment whose centreline leaves L3 copper of one net (sample the L3 fill under it every 0.25 mm) | RT-43 |
| Plane jumper | An L1↔L4 via of a class B net with no 12 V–GND capacitor pad within 5 mm | RT-42 |
| Class spacing | Class A to class D edge distance < RT-32, and parallel length > 5 mm | RT-32, RT-33 |
| Class width | An autorouted track narrower than its class width outside a declared neck | RT-66, RT-82 |
| Neck length | A neck longer than 1.5 mm from the pad edge | RT-64 |
| Via count | A signal net with more than 2 vias (warning) | RT-50 |
| Bus cohesion | For each detected bus, the mean distance between its nets along the corridor exceeds 3 × pitch (warning) | RT-20…RT-25 |
| Pour integrity | A carrier pour whose narrowest section dropped after routing (re-run `measure`) | RT-81, CU-41 |
| Starved thermals | A GND pad in the outer pour with fewer than 2 spokes and no fan-out via | CU-48 |

## 10. Proposed changes to the skill (not made in this PR)

- `references/patterns/general.md`: add the RT rows above, or a new `patterns/routing.md` loaded for every block at routing time; mark GP-33 as superseded by RT-01…RT-04 for this stack.
- `references/patterns/mcu.md` MCU-49: point at RT-30/31 (spacing by height).
- `references/rule-checks.md`: rows for each check in §9.4 as **Missing #119**.
- `references/protocol.md` §4.3: the stage list in §9.1.
- `references/open-items.md`: G10 partly closed by RT-64; new items G38 (cause of the net-class width failure, RT-82), G39 (the *s* definition in the 1/(1+(s/h)²) fit), G40 (acid traps, no primary source).

## 11. Sources

Read in the cited part:

1. Freerouting source, tag `v1.9.0`: `designforms/specctra/Structure.java`, `Plane.java`, `Wiring.java`, `AutorouteSettings.java`, `DsnFile.java`, `ReadScopeParameter.java`; `interactive/AutorouteSettings.java`, `BatchAutorouterThread.java`; `autoroute/BatchAutorouter.java`; `board/BasicBoard.java`, `ConductionArea.java`; `gui/StartupOptions.java`. https://github.com/freerouting/freerouting/tree/v1.9.0/src/main/java/app/freerouting
2. Freerouting docs (master): command-line arguments https://github.com/freerouting/freerouting/blob/master/docs/command_line_arguments.md ; scoring https://github.com/freerouting/freerouting/blob/master/docs/scoring.md
3. Freerouting issues #978 (necked retry), #837 (pass timeout), #620 (keep-out and conduction-area toggles in CLI). https://github.com/freerouting/freerouting/issues
4. KiCad source, `10.0` branch: `pcbnew/specctra_import_export/specctra_export.cpp`, `specctra_import.cpp`, `specctra.h`. https://gitlab.com/kicad/code/kicad/-/tree/10.0/pcbnew/specctra_import_export
5. Cadence, *SPECCTRA Design Language Reference*, product version 10.0, May 2000 (keepout and plane descriptors, wire types). Copy at https://cdn.hackaday.io/files/1666717130852064/specctra.pdf (not Cadence's own host).
6. TI SPRAAR7J, *High-Speed Interface Layout Guidelines*, rev. February 2023: §2.4 reference planes and stitching, §3.1 spacing, §3.9 via count, §3.11 bends. https://www.ti.com/lit/an/spraar7j/spraar7j.pdf
7. B. Olney, *Beyond Design: Plane Jumpers*, In-Circuit Design, 2012. https://www.icd.com.au/articles/Plane_Jumpers_PCBDesign-Nov2012.pdf
8. LearnEMC, *EMC Question of the Week*, 2025-09-29 (3h versus 3W, the 1/(1+(s/h)²) fit). https://learnemc.com/qotw-250929
9. E. Bogatin, *Guard Traces: Love Them or Leave Them*, Signal Integrity Journal. https://www.signalintegrityjournal.com/articles/1341-guard-traces-love-them-or-leave-them
10. Altium, *Layer Directions* (Situs). https://www.altium.com/documentation/altium-designer/pcb-dlg-layerdirectionslayer-directions-ad ; *Bus Routing* dialog https://altium.com/documentation/altium-designer/pcb-dlg-busroutedialogbus-routing-ad
11. NXP UM10204, *I2C-bus specification and user manual* (Fast-mode rise time). https://www.nxp.com/docs/en/user-guide/UM10204.pdf
12. Already cited by the skill and used here: TI AN-1229, AN-1149, SLYT614 (PW-*), Altium routing-angle article (GP-31), Eurocircuits tombstoning (GP-42), JLC capabilities and stackup (parameters.md), `docs/research/copper-polish.md`.

Secondary (context only, never the only support):

- Bogatin, near-end crosstalk and saturation length, PCD&M https://pcdandf.com/pcdesign/index.php/2006-archive-articles/1612-a-sneaky-noise-path
- Bogatin and Simonovich, DesignCon 2013 slides on guard traces with shorting vias https://www.oldfriend.url.tw/article/IEEE_paper/SI/9-WA2_Slides_DramaticNoiseReductionUsingGuard.pdf
- Acid traps: Cadence blog https://resources.pcb.cadence.com/blog/are-acid-traps-still-a-problem-for-pcbs (only the teaser was readable); Siemens DFM blog https://blogs.sw.siemens.com/electronic-systems-design/2020/03/16/4-less-obvious-pcb-dfm-violations/
- EMA, Allegro X flow planning and bundles https://www.ema-eda.com/how-to-page/how-to-plan-routing-on-a-pcb-with-allegro-x/
- TI SLLA682 (TDP142), stitching vias within 200 mil at a reference change https://www.ti.com/document-viewer/lit/html/SLLA682/GUID-85E1A937-A6EA-4B76-9231-31BA44C5379D

**Could not verify:**
- IPC-2221B/2152 text on neck-downs and short conductors (paywalled); RT-64 stays [INFERENCE].
- Henry Ott's own text on plane-reference changes (only cited second-hand through Olney).
- The origin of the 3W rule (usually attributed to Montrose's EMC books, not read).
- A primary fabricator source on acid traps.
- Why some power nets lost their class width in the first run (RT-82); needs the DSN from that run.
- Whether KiCad's layer type `power` on In1/In2 would be a simpler alternative to `(active off)`; Freerouting reads `(type power)` as a non-signal layer (`Structure.read_layer_scope`), but the effect on plane-via costs for GND was not traced.
