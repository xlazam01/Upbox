<!-- Split from the PCB placement and routing rules (MartinLaza, 2026-10-28), Section 5.2. Tags and tiers: ../../SKILL.md. -->

### 5.2 Buck/boost/LDO/charger and power input protection

**Placement rules**
- PW-01 T1 [CITED] Switcher hot loop: minimize the loop formed by input cap -> switch/diode -> GND -> input cap; only AC (pulsed) sections are critical, DC sections in series with the inductor are not. (TI AN-1229)
- PW-02 T1 [CITED] Rationale: ~20 nH per inch; 1 A switched in 30 ns across 1 inch gives ~0.7 V spike. (TI AN-1229)
- PW-03 T1 [CITED] Buck placement order: (1) input cap as close as manufacturing allows, routed first; (2) inductor + optional RC snubber; (3) output cap and sense, minimizing distance back to power ground; (4) small-signal parts near IC; (5) ground connections and system vias last. (TI SLYT614, TPS62130A)
- PW-04 T1 [CITED] Boost order: output cap, inductor + snubber, input cap/VIN, small-signal, signal ground. Output cap with short wide traces; if bulk does not fit, small cap at IC and bulk farther. Input-cap-to-inductor distance not critical. (TI SLVA773)
- PW-05 T1 [CITED] Boost/flyback: boost input current smooth, output cap current pulsed (critical). Buck-boost and flyback have both pulsed. (TI AN-1229)
- PW-06 T1 [CITED] LMR36015 priority: input caps at adjacent VIN/GND pins (most critical), VCC bypass near pin, CBOOT short wide to BOOT/SW, FB divider near FB pin, wide direct VIN/VOUT/GND. (TI LMR36015)
- PW-07 T1 [CITED] Catch diode as close to IC as possible; HF bypass cap 0.1-0.47 uF X7R at VIN/GND "as close as possible"; bulk Cin may be ~1 inch farther once bypass is in place. (TI AN-1229)
- PW-08 T1 [INFERENCE] For integrated-FET bucks with adjacent VIN/PGND pins, the loop is Cin -> VIN -> FETs -> PGND -> Cin; measure it as the polygon of those 4 points; target Cin pad edge within ~1-2 mm of VIN/GND pins (heuristic, not sourced).
- PW-09 T1 [INFERENCE] Tolerance to loop inductance scales with di/dt; fast GaN or low-ns parts need tighter loops than 150 kHz parts.
- PW-10 T1 [CITED] LDO: all components same side, near pins; ground returns of Cin, Cout and LDO GND pin as close together as possible; vias and long traces to caps "strongly discouraged"; wide component-side copper; ground plane embedded or on bottom. (TI TPS7A85)
- PW-11 T1 [CITED] Charger: IN and OUT decoupling to GND/thermal pad as close as possible; thermal pad is main ground with multiple vias; size IN/OUT traces for max charge current; keep low-current GND separate from the battery charge/discharge path, joined at a single point. (TI BQ24076)
- PW-12 T1 [CITED] TVS directly at the connector (entry point), not in leftover space; route TVS and its ground before the rest. Failing example: 50 mm x 0.5 mm trace to TVS ~52 nH + 80 mm to IC ~91 nH let 3.4 kV peak through; ~1 nH connection clamped first peak to 107 V. Anode to ground plane with short traces/vias, parallel vias to lower inductance, tie to power/chassis ground not a narrow signal ground trace. (Rohm TVS note)
- PW-13 T1 [CONVENTION] Input order: connector -> fuse/PTC -> TVS -> reverse-polarity FET/diode -> bulk cap -> regulator. Gate resistor/zener near the FET; body diode oriented to block.
- PW-14 T1 [CONVENTION] Battery pads: wide pours or 2 oz, parallel vias on layer change, low-ESR bulk cap close to the pads (ESC practice). No numbers sourced.
- PW-15 T1 [CONVENTION] Ferrite bead between a switching supply and a sensitive rail with the cap on the load side; never in a motor power path [INFERENCE for motor path].
- PW-16 T2 [CITED] Inductor type: prefer closed ferrite core; open cores kept away from sensitive traces with poles perpendicular to PCB; avoid stick cores. (TI AN-1149)

**Orientation rules**
- PW-20 T1 [CITED] Arrange parts so the switching current loop circulates the same direction in on and off states. (TI AN-1149)
- PW-21 T1 [CITED] Rotate the inductor to keep the SW copper small; place it as close to the IC as possible. (TI AN-1229, SLYT614, LMR36015)
- PW-22 T1 [CITED] Cin and catch diode on the same layer as the IC. (TI AN-1229)
- PW-23 T1 [CITED] Adjacent unshielded inductors at 90 degrees. (NextPCB)

**Routing rules**
- PW-30 T1 [CITED] Input-side AC traces carry Io x D, output-side AC traces carry Io x (1-D) (buck); size accordingly. (TI AN-1229)
- PW-31 T1 [CITED] SW node: minimize SW copper (antenna, coupling) but keep SW-to-inductor short and wide; no mirrored copper island on the opposite layer. (TI AN-1229, SLYT614)
- PW-32 T1 [CITED] FB: short and direct, away from inductor and noisy power traces; never under inductor or diode; not parallel to any power trace (perpendicular crossing OK); ideally opposite side of the inductor with a ground plane between. (TI AN-1229, AN-1149)
- PW-33 T1 [CITED] FB divider, CFF and compensation next to the FB pin; VOUT connection to divider may be longer but away from SW; minimize FB node copper; route the output-sense line early, short, direct to the output cap (TPS62130A: two vias, dedicated trace); do not route the sense line through the PGND connection. (TI LMR36015, SLYT614)
- PW-34 T1 [CITED] Compensation parts close to the IC, not near the inductor. (TI AN-1149)
- PW-35 T1 [CITED] Continuous unbroken ground plane under the loop; partitions act as slot antennas; plane does not replace correct Cbypass/diode placement. (TI AN-1229)
- PW-36 T1 [CITED] Noisy power ground and quiet signal ground joined at a single point at the exposed pad/PGND pin; no vias into system ground near quiet parts. Boost: join signal ground to power ground at one point near PGND; keep large currents out of signal ground. (TI SLYT614, SLVA773)
- PW-37 T1 [CITED] Two 45-degree bends rather than one 90. Widening has diminishing inductance benefit: shorten instead; parallel forward/return reduces inductance. (TI AN-1229)
- PW-38 T1 [CITED] Snubber (workaround, not a substitute for layout): 10-100 ohm series with 470 pF-2.2 nF across SW-GND next to the IC; larger C = more dissipation; keep snubber loop small. (TI AN-1229, SLVA773)
- PW-39 T1 [CITED] Boost: connect VOUT and GND pins to large copper; heat leaves mainly via these. (TI SLVA773)
- PW-40 T2 [CITED] One solid ground plane in a middle layer; 2 oz top/bottom recommended, minimum 1 oz; thermal vias into inner ground planes. (TI LMR36015)
- PW-41 T1 [INFERENCE] 2-layer: bring the quiet ground back to the IC pad/PGND pin only, not through the Cin return path.

**Via rules**
- PW-50 T1 [CITED] No vias in the critical AC path. Via ~1.2 nH (0.4 mm on 1.6 mm); several parallel beat one. (TI AN-1229)
- PW-51 T1 [CITED] SW-node via acceptable only if SW pin cannot be routed under the input cap; keep Vin/Vout vias outside the loop, not between Cin and IC. (TI SLYT614)
- PW-52 T1 [CITED] No vias between cap and IC pin on LDOs. (TI TPS7A85)
- PW-53 T1 [VERIFY] Via count for power-stage current: 1 via per amp (TI SLYT614, SLVA773) vs 1 per 200 mA (TI AN-1149). See CUR-08.
- PW-54 T2 Thermal vias: Section 3.6. Exposed pad of power IC gets vias; keep close to but not directly under pins (reflow wicking) [CITED TI AN-1229]. Thermal vias directly under pins without tenting is a typical mistake.
- PW-55 T2 [CITED] Thermal area: A = 985 x Rth^-1.43 x P^-0.28 in^2; vias cut thermal R ~50-70%; opposite-side plane another ~10-20%; diminishing returns beyond ~1 in^2 of 1 oz; practical floor ~30 C/W; use 2 oz when area > 1 in^2. (TI AN-1229)

**Typical mistakes**
- Input cap displaced from VIN/GND, or reached through vias.
- FB routed under or parallel to the inductor; SW polygon larger than needed or mirrored on the other layer.
- Slotted ground under the loop; Cin or diode on a different layer than the IC.
- Sense line through PGND.
- TVS in a corner with long stubs.
- Undersized IN/OUT charger traces.
- Thermal vias under pins without tenting.

**Review checklist (automatable checks [INFERENCE])**
- [ ] Distance Cin pad to IC VIN/GND pads; hot-loop polygon area.
- [ ] Vias inside the hot-loop polygon = 0.
- [ ] FB net clearance to SW net and length; FB not under inductor/diode.
- [ ] SW polygon area minimal; no mirrored SW island.
- [ ] Width/current check vs Section 3.5; vias at power transitions >= 2.
- [ ] Ground zone continuous under the loop.
- [ ] TVS within a few mm of the connector, ground via pair at the TVS pad.
- [ ] Exposed-pad via array per datasheet; mask treatment decided.
