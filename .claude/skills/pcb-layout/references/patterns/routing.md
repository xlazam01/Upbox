<!-- Routing rules for the 4-layer Base Unit stack (#119), from docs/research/routing-rules.md (PR #234), which holds the
full source notes. Tags and tiers: ../../SKILL.md. Load for every block when routing or reviewing a route. -->

### 5.12 Routing (L1 parts and signals, L2 GND, L3 +12 V, L4 signals)

**Net classes by noise role** (used by RT-22, RT-30…RT-36, RT-44):

| Class | Base Unit nets |
|---|---|
| A, aggressor | Buck SW, LM3409 SW, TMC2209 coil outputs `/STEPPER*_O*`, BTS7008 outputs when PWM-switched, fan PWM |
| B, fast digital | HSE, SWCLK/SWDIO, USB D+/D−, STEP |
| C, slow digital | I2C, UART to the TMC2209s, DIR/EN, LEDs, IO-expander outputs |
| D, victim | FB, IADJ, current-sense and INA226 lines, thermistor and dew-probe inputs, NRST, BOOT0, VREF |

**Layers and direction**
- RT-01 T3 [CONVENTION] Each signal layer has a preferred direction; L1 and L4 orthogonal. (Altium *Layer Directions*; Freerouting `AutorouteSettings`) Supersedes GP-33 for this stack.
- RT-02 T3 [INFERENCE] L4 strong (against 2.5-3 × along), L1 weak (about 1.3 ×): L1 carries pad escapes between dense parts; L4 is the open long-haul layer. Set in `[autoroute] layers`.
- RT-03 T3 [INFERENCE] L4's direction comes from the ratsnest (sum of each signal net's pad spread in x and y), not from the board's shape. `layout.ratsnest_axis()`.
- RT-04 T3 [CONVENTION] Relax the preference inside a block, within 3 mm of a pad, and where keeping it costs two vias; the router does this through cost. (Altium)
- RT-05 T0 [CITED] No signal track on L2 or L3. Only plane-net pours, spines and vias go there. (#80; TI SPRAAR7J §2.4)

**Corners**
- RT-10 T3 [CONVENTION] No 90-degree corner between two segments of a track: a 45-degree chamfer, or an arc on a script route. (MartinLaza; TI AN-1229 for power paths, GP-32) pcbgen chamfers script paths (`layout.chamfer()`).
- RT-11 T1 [CITED] No acute angle between connected segments, or between a track and a pour edge. (TI SPRAAR7J Fig. 3-10; CU-43)
- RT-12 T3 [CITED] A 45-degree chamfer, and a straight run between two bends, ≥ 1.5 × the track width. (TI SPRAAR7J Fig. 3-10)
- RT-13 T3 [CITED] A 90-degree corner is no SI problem at these frequencies (about 20 fF, GP-31); the acid-trap argument has no primary source (G40). The rule is cosmetic and DFM, and free with Freerouting's 45-degree mode (RT-83).

**Buses**
- RT-20 T3 [INFERENCE] A bus is three or more nets of one class with both ends in the same two blocks: STEP/DIR/EN/UART from the MCU to each TMC2209, the I2C trunk, the IO-expander outputs.
- RT-21 T3 [CITED] Pitch in a bundle = track width + class clearance (0.30 mm on Default); 0.35 mm where there is room. (Altium *Bus Routing*)
- RT-22 T1 [INFERENCE] One noise class per bundle; never a class A net in or beside a bundle of victims. Slow digital nets of one bus may run at minimum pitch. (NXP UM10204; RT-33)
- RT-23 T1 [CITED] A bundle runs over unbroken reference copper and changes layer together, its vias in a row across it; 0.45/0.2 vias need ≥ 0.60 mm pitch, else stagger. (TI SPRAAR7J §2.4; Olney *Plane Jumpers*)
- RT-24 T2 [INFERENCE] Where a bundle runs beside class A copper for more than 10 mm, a stitched GND pour fills the gap (vias ≤ 5.5 mm, CU-27). A floating guard is worse than none. (Bogatin, *Guard traces*)
- RT-25 T3 [INFERENCE] Bundle only where it saves area: three or more nets sharing a corridor longer than about 10 mm.

**Crosstalk and spacing**
- RT-30 T1 [CITED] Spacing scales with height above the plane: coupling goes as about 1/(1 + (s/h)²); 3h gives about −20 dB. 3W is a proxy that holds only when W ≈ h. (LearnEMC, Hubing) Refines MCU-49.
- RT-31 T1 [INFERENCE] On L1 (h ≈ 0.21 mm): 0.30 mm pitch → 0.33; 0.63 mm (3h) → 0.10; 1.0 mm → 0.04 relative coupling. (From RT-30; *s* definition G43)
- RT-32 T1 [INFERENCE] Edge to edge: A–D ≥ 1.0 mm or a stitched GND pour between; A–B, A–C and B–D ≥ 0.6 mm (3h); otherwise the class clearance. Same on L4. (RT-31; TI SPRAAR7J §3.1)
- RT-33 T1 [INFERENCE] Cap the parallel length too: a class D net runs beside class A copper for ≤ 5 mm at any spacing below 2 mm; crossing at 90 degrees on the other layer is fine. (Bogatin [SECONDARY]; TI AN-1229)
- RT-34 T1 [CITED] No class D track under or over class A copper on the other outer layer: an inductor or SW pour gets an L4 keep-out for class D nets. (TI AN-1229, AN-1149; PW-31)
- RT-35 T2 [CITED] Guard traces are a last resort; one that is used is GND, shorted at both ends, stitched at ≤ 5.5 mm. (Bogatin)
- RT-36 T1 [CONVENTION] Spacing reaches the router only as one clearance per class (KiCad's export), so A–D spacing needs a wider class A clearance or keep-outs around class A copper.

**Return paths and layer changes**
- RT-40 T0 [CITED] Signals route on L1 and L4 only (RT-05). Set in the DSN (RT-80).
- RT-41 T1 [CITED] L4 references L3 (+12 V), not GND: its return current flows in L3. (Olney *Plane Jumpers*; TI SPRAAR7J §2.4)
- RT-42 T1 [CITED] / [INFERENCE] A class B net's L1↔L4 via has a 12 V–GND capacitor within 5 mm (existing 12 V decoupling counts): the L2–L3 core gives only about 3.7 pF/cm². (Olney; TI SPRAAR7J §2.4)
- RT-43 T0 [CITED] An L4 track never crosses a gap between L3 pours or runs over an L3 void; if it must, at 90 degrees with a stitching cap at the crossing. (TI SPRAAR7J §2.4)
- RT-44 T1 [CONVENTION] On L1 over L2 end to end: USB, HSE, SWD (#118 scripts), STEP, FB/IADJ nodes, sense lines, thermistor inputs, NRST. `[autoroute] l1_only` lists the router's nets. (TI SPRAAR7J §2.4; USB-28)
- RT-45 T1 [CITED] A class B net changes layer at most once each way (≤ 2 vias). (TI SPRAAR7J §3.9; MOT-30)

**Vias**
- RT-50 T3 [CITED] ≤ 2 vias per signal net unless a check says why; Freerouting itself weighs a via as two units of length. (Freerouting `docs/scoring.md`; TI SPRAAR7J §3.9)
- RT-51 T2 [CITED] No via in a soldered pad until #174 decides on filled and capped vias. (DFM-40, GP-42)
- RT-52 T1 [CITED] Current per via and via rows: CUR-08.
- RT-53 T2 [INFERENCE] Signal vias in a pour keep the pour's class gap; no more than three in a row across a carrier pour. (copper-polish P2; CU-41)
- RT-54 T3 [CONVENTION] Fine-pitch fan-out: plane pads get the pcbgen fan-out via; signal pads escape outward on L1 at pin width; no vias between a QFP's pin rows. (copper-polish P7; #114)

**Order, necks and the router**
- RT-60 T1 [CITED] Order: rules and classes → power copper and plane fan-out → hot loops and sense lines → script critical nets → script buses → autorouted power-class pins → autorouted signals → GND pour, stitching, polish → checks. (protocol §4.3; TI SLYT614; ADR 0012)
- RT-61 T1 [CITED] Plane and pour nets are never autorouted as signals: each `[autoroute]` stage skips them by class (`-inc`); GND has its own `Ground` class for that. The power stage routes only the power classes' remaining pins, at class width, before the signals. (anti-patterns; Freerouting `StartupOptions`)
- RT-62 T1 [CITED] Script and earlier-stage copper is locked before each export: an SES import deletes every unlocked track. pcbgen locks each stage's tracks in the group `pcbgen routed`. (KiCad `specctra_import.cpp`)
- RT-63 T3 [CITED] Rip-up and reroute is the router's job; `-mp` 20–30 is enough. (Freerouting `BatchAutorouter`)
- RT-64 T1 [INFERENCE] / [VERIFY] A current track leaves a fine-pitch pin at the pad width, straight out past the toe, for ≤ 1.5 mm, then steps to its class width. (IPC-2221 fit; G10)
- RT-65 T1 [INFERENCE] A neck carries one pin's share: a multi-pin power net joins its pins outside the pin row first. (CUR-01)
- RT-66 T3 [CITED] Outside a neck, a routed track has its class width. (Freerouting #978)
- RT-67 T1 [INFERENCE] A 0.5 mm-pitch controller whose pins carry pour nets (12 V sense, gates) is routed as a cluster before the board: Freerouting on its nets alone at 0.25 mm and the courtyard clearance, pours crossable, the result reviewed and frozen as `[placement]` copper. Gates of D2PAK-7 FETs sit at the end of a pin row inside the source pour and need such a track. (#119 Input Protection)
- RT-68 T2 [CONVENTION] Route each block's own nets (pads on one sheet) in their own stage before the nets between blocks (`local = true`). (MartinLaza, #119)

**Freerouting and the DSN** (`layout.prepare_dsn()`)
- RT-80 T0 [CITED] `autoroute_settings` straight after the last `(layer …)` scope (1.9.0 ignores it after a plane or keep-out): In1/In2 `(active off)`, a preferred direction and costs per outer layer, via costs. (Freerouting `Structure.read_scope`)
- RT-81 T0 [CITED] KiCad exports zones as planes, which other nets may cross: every script pour on L1/L4 of a class the stage skips becomes a `keepout` of its fill. (KiCad `specctra_export.cpp`; Freerouting `ConductionArea`)
- RT-82 T1 [CITED] / [VERIFY] Every `[[netclass]]` net appears in the DSN class of that name with its TOML width (KiCad `exportNETCLASS`). Cause of the first run's narrow power tracks: G42.
- RT-83 T2 [CITED] Angle mode 45 degrees, Freerouting's default; keep it.
- RT-84 T3 [CITED] `via_costs` about 100 (default 50) keeps class B nets on L1; tune against completion.
- RT-85 T1 [CITED] `-mt 1`: 1.9.0's multi-threaded optimizer leaves clearance violations.
- RT-86 T3 [CITED] `-mp 30 -oit 1` and a stage timeout (the 1.9.0 default threshold 0.001 % ran 35 minutes); `-mt 0` skips the optimizer for a draft.
- RT-87 T3 [CITED] Stay on 1.9.0 (2.x needs Java 21; its native CLI crashed, ADR 0012).
- RT-88 T0 [VERIFIED] 1.9.0 ignores `(active off)` for a signal layer: L2/L3 must be `(type power)` in the DSN, or signals cut the planes (78 wires in the first #119 run). It then counts a via as joined to any plane of its net on a power layer: check that each router via lands in a fill.
- RT-89 T0 [VERIFIED] KiCad exports every rule area as a router keep-out, even one that forbids nothing; `prepare_dsn` drops the `[[area]]` ones.
- RT-90 T1 [VERIFIED] On Windows `java` is a launcher; a stage timeout kills the process tree, or the JVM routes on and writes its session late.
