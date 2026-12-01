<!-- Split from the PCB placement and routing rules (MartinLaza, 2026-10-28), Section 3. Tags and tiers: ../SKILL.md. -->

## 3. Global parameter tables

### 3.1 JLCPCB fabrication limits (source: JLCPCB capabilities page unless noted; retrieved 2026-10-28)

| Parameter | Value | Tag | Note |
|---|---|---|---|
| Min trace/space, 1 oz, 1-2 layer | 0.10 / 0.10 mm (4/4 mil) | [CITED] | JLCPCB capabilities |
| Min trace/space, 1 oz, multilayer | 0.09 / 0.09 mm (3.5 mil); 3 mil in BGA fanout only | [CITED] | JLCPCB capabilities |
| Min trace/space, 2 oz | 2-layer 0.16 mm; multilayer 0.15 mm | [CITED] | 2.5 oz 0.20; 3.5 oz 0.25; 4.5 oz 0.30 (2-layer) |
| Trace width tolerance | +-20% | [CITED] | |
| Same-net track spacing | 0.25 mm | [CITED] | Avoid narrow pour slivers |
| Pad-to-track | 0.10 mm (1 oz) | [CITED] | |
| SMD pad-to-pad, different nets | 0.15 mm | [CITED] | |
| Min SMD pad | 0.25 x 0.25 mm | [CITED] | |
| Via hole-to-track | 0.20 mm (capabilities table); 0.254 mm in JLC's DFM check | [CITED] | Measured from the hole edge. The hand board sets `min_hole_clearance` 0.25: a 0.2 -> 0.3 mm drill change made 199 hits (2026-11-29) |
| PTH-to-track | 0.28 mm min, 0.35 mm recommended | [CITED] | |
| NPTH-to-track | 0.20 mm | [CITED] | |
| Inner layer: via-to-copper / PTH pad-to-copper | 0.20 mm / 0.30 mm | [CITED] | |
| Via hole-to-hole / PTH pad hole-to-hole | 0.20 mm / 0.45 mm | [CITED] | |
| Min via | 0.15 mm hole / 0.25 mm pad | [CITED] | Absolute floor; extra-cost combos exist |
| Preferred min via hole | >= 0.20 mm | [CITED] | |
| Via cost class | no surcharge at hole >= 0.3 mm and pad >= 0.4 mm; on multilayer boards a 0.2 mm hole is also free at pad >= 0.45 mm | [CITED] | JLC via note, pasted by MartinLaza 2026-11-29 |
| Via pad vs hole | pad >= hole + 0.10 mm (0.15 mm preferred) | [CITED] | |
| Drill range | 0.15-6.3 mm; 0.10 mm only on boards <= 1 mm with ENIG/OSP, extra cost | [CITED] | |
| Hole tolerance / position | +0.13/-0.08 mm; +-0.075 mm | [CITED] | |
| Recommended PTH | >= 0.5 mm; min NPTH 0.50 mm | [CITED] | |
| Annular ring PTH, 2-layer 1 oz | recommended 0.25 mm, absolute min 0.18 mm | [CITED] | |
| Annular ring PTH, multilayer 1 oz | recommended 0.20 mm, absolute min 0.15 mm | [CITED] | |
| Annular ring PTH, 2 oz | >= 0.254 mm | [CITED] | NPTH pad >= 0.45 mm recommended |
| Routed-edge copper clearance | >= 0.2 mm (tol +-0.2 regular, +-0.1 high precision) | [CITED] | |
| V-cut copper clearance | >= 0.4 mm (tol +-0.4); board >= 0.6 mm thick; >= 2 mm between cuts (3 recommended) | [CITED] | |
| Plated slot width | >= 0.5 mm (2-layer), 0.35 mm (multilayer); length >= 2x width | [CITED] | NPTH slot width >= 1.0 mm; rectangular holes need rounded corners |
| Castellated holes | >= 0.5 mm dia; >= 0.5 mm hole-to-hole; board >= 10x10 mm and >= 0.6 mm; >= 3 breaks in edge plating; no HASL | [CITED] | ">= 1 mm from board edge" wording ambiguous [VERIFY] |
| Board thickness | 0.4-4.5 mm in table; FAQ on same page says 0.4-3.2 mm | [VERIFY] | Page discrepancy |
| Copper weight | outer 1 oz standard (multilayer outer 1 or 2 oz); inner 0.5 oz default (1-2 oz option) | [CITED] | JLC blog is internally inconsistent on 3 oz+ multilayer; confirm [VERIFY] |
| Hatched grid width/spacing | 0.25 mm | [CITED] | |
| Solder mask bridge | 1 oz: 0.10 mm colored, 0.13 mm black/white; 2 oz 0.20 mm (JLCPCB). 0.08 mm total (green 0.06, other 0.12) (PCBPower). 4 mil green (PCBWay) | [VERIFY] | Sources differ by fab and color; use JLC values for JLC |
| Mask overlap on SMD pad | >= 0.076 mm (3 mil) per side | [CITED] | JLCPCB SMT tips |
| Mask opening to neighboring trace | >= 0.09 mm; expansion 1:1 | [CITED] | JLCPCB |
| Silkscreen | line >= 0.15 mm; text height >= 1.0 mm; ratio 1:6; pad-to-silk 0.15 mm | [CITED] | PCBWay: 0.15 / 0.8 mm / 1:5. JLC values used for JLC |
| Silk offset from exposed pads | 0.1-0.2 mm | [CITED] | JLCPCB SMT tips |
| Mask-plugged vias | via <= 0.5 mm; >= 0.35 mm from other mask openings | [CITED] | |
| Epoxy/copper filled and capped vias | 0.15-0.55 mm dia; default for 6+ layers; 4-layer availability and price not stated | [VERIFY] | Check at order |
| Surface finish | HASL, ENIG, OSP; no HASL on 6+ layers or <= 0.4 mm; BGA pads 0.20-0.25 mm need ENIG | [CITED] | |
| Impedance control | from 4 layers; calculator ranges SE 20-90 ohm, diff 50-150 ohm; default tolerance +-10% | [CITED] | JLCPCB impedance guide |
| Stackup/copper assumptions in calculator | 1 oz outer 1.6 mil; 0.5 oz inner 0.6 mil; top width = base width - 0.7 mil; mask er 3.8; select FR-4 TG155 for impedance boards (quote default may be TG135-140) | [CITED] | |
| Panelization | mouse bites 0.5-0.8 mm holes at 0.2-0.3 mm spacing; tab >= 4 mm (5 mm with bites); board spacing >= 2 mm; handling rails 5-8 mm; v-cut panel 70-475 mm | [CITED] | |
| Routing precision | high-precision routing needs >= 50x50 mm and 3 tooling holes >= 1.5 mm | [CITED] | |
| PCBWay comparison (standard) | trace/space 0.1 mm, min drill 0.15 mm, annular ring 0.15 mm, copper-to-edge 0.25 mm | [CITED] | Summarized fetch; may be incomplete |

### 3.2 JLCPCB assembly / DFM limits

| Parameter | Value | Tag | Note |
|---|---|---|---|
| Fiducial | 1.0 mm copper dot, 2.0 mm mask opening (>= 2x), copper keepout = mask clearance | [CITED] | JLCPCB fiducial article |
| Fiducial count | 3-4 per board (min 2 global; 3 in asymmetric L preferred); 2 local diagonal for fine-pitch; both sides if double-sided | [CITED] | JLCPCB; applied-ee |
| Fiducial to board edge | >= 3.35 mm including keep-out | [CITED] | |
| Process edge / rails | 5 mm default on two sides, removed by V-cut; boards < 70x70 mm get rails | [CITED] | JLCPCB PCBA FAQ |
| Tooling holes | 2 mm (process edges); 2-3 per board NPTH 1.152 mm with 0.148 mm mask clearance (assembly orders) | [CITED] | |
| Panel fiducial | 1 mm at 3.85 mm from panel edge | [CITED] | |
| Active parts to board edge | >= 3 mm (PCBPower fab); 1-2 mm (BestPCBs blog); 3.35 mm (JLC fiducial keepout only) | [VERIFY] | Default >= 3 mm for assembled boards; edge connectors and V-score/tab zones are exceptions |
| MLCC / BGA / crystals from V-groove | >= 3-5 mm | [CITED] | JLCPCB SMT tips |
| Passive-to-passive body gap | 0.2-0.5 mm general; 0.5 mm machine passives; passive bodies >= 0.25 mm | [CITED] | BestPCBs, applied-ee, NextPCB |
| IC spacing | 1 mm machine; 1-2 mm hand assembly | [CITED] | applied-ee (secondary); JLCPCB SMT tips |
| Part spacing table (mil, min-max) | chip-chip 10-20; chip-SOT 15-25; chip-SOIC 20-25; SOIC-SOIC 30-50; chip-QFP 50-120; chip-BGA 75-120; QFP-QFP 100-120; BGA-BGA 100-120; PTH-anything 50-150 | [CITED] | Proto Express. JLC's own spacing table not retrieved [VERIFY] |
| Default courtyard margin | 0.25 mm; 0.5 mm for ICs; >= 1.0 mm around rework-prone fine-pitch/BGA/tall parts | [INFERENCE] | IPC-7351 values from memory, not verified [VERIFY] |
| Max component size (PCBPower fab) | 56x56x15 mm | [CITED] | Other fab; JLC limit not retrieved |
| Hand-solder practical min | 0603 (0805 comfortable); 0402 and below not hand-solderable; 0.5 mm QFP manageable; BGA not | [CITED] | applied-ee (secondary) |
| JLC SMT capability | BGA pitch >= 0.35 mm; 01005/0201 supported; panelize > 50 pcs; assembly from 2 boards | [CITED] | JLCPCB SMT capabilities |
| Stencil thickness | 0.12-0.15 mm | [CITED] | applied-ee |
| Thermal relief spokes | 4 x 0.254 mm (10 mil) | [CITED] | JLCPCB SMT tips; adjust for high current |
| Fine-pitch stencil | apertures reduced 5-10% (< 0.5 mm pitch); 0.8 mm BGA 90% circle | [CITED] | JLCPCB SMT tips |
| Polarity marking | pin-1 dot on IC; cathode bar on diode; anode bar on tantalum; BOM, CPL, silkscreen must agree | [CITED] | JLCPCB PCBA FAQ |

### 3.3 Test points

| Parameter | Min | Recommended | Tag | Source |
|---|---|---|---|---|
| Signal pad dia | 0.8 mm | 1.0-1.27 mm | [CITED] | JLCPCB DFT blog |
| Power/GND pad dia | 1.0 mm | 1.5-2.0 mm | [CITED] | JLCPCB DFT blog |
| Pitch | 1.27 mm | 2.54 mm | [CITED] | pitch < 100 mil needs guided fixtures |
| Distance to board edge | 3.2 mm | 3.8 mm | [CITED] | |
| Clearance to components | 0.5 mm | 1.0 mm | [CITED] | |
| Clearance to parts > 6.4 mm tall | 2.0 mm | 5.0 mm | [CITED] | |
| Side | one side, preferably bottom | | [CITED] | |
| Hobby bring-up pads | 2.54 mm pitch pads or headers on power rails, UART, SWD, key nets | | [INFERENCE] | |
| Hobby alternate | 1.0-1.5 mm round pads on grid, one side, >= 2.5 mm from tall parts | | [CONVENTION] | |

### 3.4 Default design values for KiCad net classes (starting points)

| Item | Default | Floor | Tag | Note |
|---|---|---|---|---|
| Signal track / clearance, 2-layer 1 oz | 0.20 / 0.20 mm | 0.15 / 0.15 mm | [CONVENTION] | JLC floor 0.10 |
| Signal track, 4-layer | 0.15-0.20 mm | 0.15 mm | [CONVENTION] | |
| Power track / clearance | 0.4-0.5 mm / 0.25 mm | | [CONVENTION] | Use pours > 2 A |
| High current | size from Section 3.5, or pour | | [CONVENTION] | |
| HV class | clearance from Section 5.8 | | [CONVENTION] | KiCad example uses 2.0 mm; example only |
| 2 oz copper | raise floors to >= 0.20 mm width/space, annular ring >= 0.254 mm | | [INFERENCE] | From JLC 2 oz rows |
| Via, standard | 0.3 mm drill / 0.6 mm pad | | [CONVENTION] | |
| Via, compact | 0.3 mm drill / 0.45 mm pad | 0.2 / 0.45 (free on multilayer) | [CONVENTION] | Decided by MartinLaza 2026-11-28: hand board vias >= 0.3/0.45 to keep JLC cost down. Re-check hole-to-track (0.25) after any drill change |
| Copper to edge | >= 0.3-0.5 mm routed; >= 0.5 mm V-cut; pour 0.5 mm from edge | JLC 0.2 / 0.4 mm | [CONVENTION] | |
| Pour clearance | >= signal clearance (0.25-0.3 mm) | 0.127 mm low-voltage | [CONVENTION] | Decided for the hand board: Default, Ground, Logic3V3 pours at 0.127 mm by a `.kicad_dru` rule; 12 V classes keep their net-class clearance (#201). MartinLaza 2026-11-28 |
| Min zone width | 0.2-0.25 mm | | [CONVENTION] | |
| Thermal relief gap / spoke | 0.25-0.3 mm / 0.25-0.3 mm, >= 4 spokes | | [CONVENTION] | Solid for THT high-current and thermal-pad vias |
| Pad-to-pour connection | THT pads (connectors) thermal, SMD pads solid | | [CONVENTION] | Decided 2026-11-28 (MartinLaza). Zones use `ZONE_CONNECTION_THT_THERMAL`; no SMD pad-level thermal overrides. MartinLaza 2026-11-28 |
| Mounting hole (M3) | NPTH 3.2-3.4 mm, keepout 6-7 mm; keepout >= screw head + 0.5 mm radius | | [CONVENTION] | Plated only if chassis ground intended |
| Power trace (ESP32 family) | main 3.3 V >= 25 mil; VDD3P3 >= 20 mil; other power 10 mil (C3) or 12-15 mil (ESP32) | | [CITED] | Espressif; 10 vs 12-15 mil differs by chip |
| Touch traces (ESP32-S3) | <= 0.18 mm wide, <= 300 mm long | | [CITED] | Espressif S3 |

### 3.5 Current capacity: trace width, vias, copper

Do not mix IPC-2221 (older, conservative, internal = 2x external, untested) with IPC-2152 (newer data; internal traces run cooler in still air).

| Current | IPC-2152 width, 1 oz, 10 C rise, FR4 (mil) | Tag | Source |
|---|---|---|---|
| 1 A | 10 | [VERIFY] | Altium table; does not state external vs internal |
| 2 A | 30 | [VERIFY] | |
| 3 A | 50 | [VERIFY] | JLCPCB gives 1.27 mm (50 mil) for 3 A, 10 C, external, 1 oz: consistent |
| 4 A | 80 | [VERIFY] | |
| 5 A | 110 | [VERIFY] | |
| 6 A | 150 | [VERIFY] | |
| 7 A | 180 | [VERIFY] | |
| 8 A | 220 | [VERIFY] | |
| 9 A | 260 | [VERIFY] | |
| 10 A | 300 | [VERIFY] | |

Other current/width rules:
- CUR-01 T1 [CITED] JLCPCB (IPC-2152, 3 A, 10 C rise, external): 1 oz = 1.27 mm (50 mil), 2 oz = 0.64 mm (25 mil). Inner layers need to be wider. (JLCPCB blog)
- CUR-02 T1 [CITED] Thumb rule (rise < 30 C, < 5 A): 1 oz >= 12 mil/A; 2 oz >= 7 mil/A. Example 4 A, 20 C rise, 1 oz ~54 mil. (TI AN-1229)
- CUR-03 T1 [CITED] Older TI floor: 15 mil/A absolute minimum. (TI AN-1149)
- CUR-04 T1 [INFERENCE] Conservative default for 1 oz outer: >= 0.5 mm per amp at 10 C rise; halve for 2 oz; internal 0.5 oz layers do not carry power without a large pour; prefer pour > 2 A.
- CUR-05 T1 [CITED] IPC-2221 constants: k = 0.048 external, 0.024 internal, b = 0.44, c = 0.725; I = k * dT^0.44 * A^0.725 (A in mil^2). (LCSC calculator; Cadence; Olson)
- CUR-06 T1 [CITED] IPC-2152: old external chart safe only for boards > 3x3 in with planes; adjacent 1 oz plane >= 3x3 in at 20 mil gives multiplier ~0.47; vacuum/high altitude runs 35-55% hotter. (Jack Olson article)
- CUR-07 T1 [CITED] TI via-current list (1 oz, 10 C): 6 mil 0.2 A; 8 mil 0.55 A; 10 mil 0.81 A; 12 mil 0.84 A; 16 mil 1.1 A. "Via diameter" meaning (hole vs pad) unspecified and list is non-monotonic. (TI motor-driver layout doc)
- CUR-08 T1 [INFERENCE] Vias per layer change: ceil(1.25 x I / 1.0 A) of 0.6/0.3 (0.7 A each for 0.45/0.2), never fewer than 2. From the barrel cross-section pi(d+t)t at JLC's 18 um plating and the IPC-2221 internal fit at 20 K (0.3 mm: 0.018 mm2, ~1.0 A, ~1.5 mOhm); matches the TI list (CUR-07). Decided 2026-10-30; replaces "1 via per 0.5 A". The TI app-note spread (1 per 200 mA vs 1 per A) stays in C2. (docs/research/copper-polish.md V2)
- CUR-09 T1 [CITED] 1 cm x 1 cm plane: 71.4 C/W at 1 oz, 35.7 C/W at 2 oz. (TI motor-driver layout doc)
- CUR-10 T2 [CITED] 1 oz = 1.37 mil (34.8 um); 2 oz = 2.74 mil (69.6 um); min trace/space by weight 1 oz 3.5 mil, 2 oz 8 mil, 3 oz 10 mil, 4 oz 14 mil (fab dependent). (NextPCB)
- CUR-11 T1 [CITED] 1 oz double-sided may plate to ~1.4 oz effective; FR4 below 120 C. (TI AN-1229)
- CUR-12 T1 [VERIFY] No 2 oz or external-specific table and no temperature rise beyond 10 C retrieved. Neck-down and thermal-relief spoke derating: no source.

### 3.6 Thermal via and exposed-pad parameters (conflicting sources, see Section 5.9)

| Source | Drill / pad | Pitch / count | Tag |
|---|---|---|---|
| TI AN-1229 | 0.3-0.33 mm barrel; 1-1.2 mm grid under tab; close to but not directly under pins | thermal R down 50-70% | [CITED] |
| TI motor-driver doc | 20 mil pad / 8 mil hole; full connection; no mask | pitch/count not given | [CITED] |
| NextPCB | 0.2-0.25 mm preferred (> 0.4 mm discouraged); pad 1.7 mm 2x2 at 0.6; 3.4 mm 3x3 at 0.8; 5.4 mm 4x4 at 1.0 | via edge to pad edge >= 0.15 mm (0.2 recommended); single via ~70-90 C/W, 3x3 ~8-10, 4x4 ~4.5-5.5 C/W | [CITED] secondary, single source [VERIFY] |
| LCSC QFN guide | 0.30-0.33 mm, >= 1 oz barrel | 9-25 vias typical; min 8 for 36-pin; >= 16 for 6x6 mm EPAD; flat beyond 25 | [CITED] |
| Espressif | ESP32 QFN EPAD | >= 9 ground vias | [CITED] |
| ALLPCB | 0.3 mm dia, 1 mm pitch | ~30% lower thermal R | [CITED] secondary |
| TMC2209 5x5 QFN | 0.3 mm / 0.6 mm pad, ~1.0 mm pitch, ~9 vias | | [INFERENCE] |
| HV860 | thermal vias filled or tented | | [CITED] |

Datasheet RthJA figures come from their own test board: 1s0p is a copper area on one 70 µm layer with no planes, and JEDEC 2s2p has two 35 µm inner planes. This board has 1 oz outer and 0.5 oz inner copper. Don't copy a datasheet copper area as a rule. Set an RthJA target from the junction limit (calc), and state the path that meets it here, tagged [INFERENCE] until bring-up measures it. The BTS7008 (#116) takes the 2s2p 33.7 K/W × about 1.7 for one 0.5 oz plane, against a 70 K/W target.

Rule: defer to the IC datasheet exposed-pad figure. Otherwise start at 0.3 mm drill, 1.0 mm pitch, windowpane paste [CONVENTION]; on the Base Unit the vias stay open (decided 2026-10-30, CU-30). All via arrays and pitch for small pads need [VERIFY] against the datasheet.

### 3.7 Decoupling and loop distances (conflicting, see Section 5.2)

| Rule | Value | Tag | Source |
|---|---|---|---|
| Small cap to supply pin | "as close as possible" (no number: ST AN4488, Espressif) | [CITED] | |
| NextPCB tiers | 1-100 nF < 0.5 mm of pin (table says < 1 mm); 100 nF-10 uF within ~3 mm; bulk 10-100 uF 10-50 mm from regulator/load center | [CITED] secondary, source internally inconsistent | NextPCB |
| TI motor-driver | bypass < 0.5 cm (0.2 in) from device; trace length-to-width <= 3:1 to cap | [CITED] | |
| Own default | 100 nF within ~2-3 mm of its pin, GND via < ~1 mm from cap pad | [CONVENTION] | |
| Secondary, ESP32 | decoupling within 1 mm of power pins; chip-to-matching trace < 10 mm | [CITED] secondary, unverified vs Espressif | NextPCB |
| Via/trace L | trace ~0.7-1.0 nH/mm (0.1 mm trace); 0.3 mm via ~0.3-0.5 nH; TI example 0.4 mm via on 1.6 mm board ~1.2 nH | [CITED] | NextPCB; TI AN-1229 |
| Package ESL | 0805 ~800 pH; 0603 ~600 pH; 0402 ~400 pH; 0201 ~200 pH | [CITED] | NextPCB |

Gate default for scorers: decoupling cap pad to IC supply pin <= 3 mm (T1) with target <= 1-2 mm [INFERENCE].
