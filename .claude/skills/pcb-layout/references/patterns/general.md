<!-- Split from the PCB placement and routing rules (MartinLaza, 2026-10-28), Section 5.1. Tags and tiers: ../../SKILL.md. -->

### 5.1 General placement and partitioning

**Placement rules**
- GP-01 T0 [CITED] Place connectors with room for cable plug/unplug; no tall parts in the plug-access arc. Envelope from datasheet. (PCBPower) Extra 2-3 mm margin [INFERENCE].
- GP-02 T1 [CITED] Place connectors and ESD/protection first, then main ICs, then decoupling, then remaining passives. (Proto Express)
- GP-03 T1 [CITED] Prefer one continuous ground plane; partition by placement; route analog only in its zone and digital only in its zone on all layers. (TI SLYT512)
- GP-04 T1 [CITED] Bring power into the digital partition first, then filter/regulate for analog. (TI SLYT512)
- GP-05 T1 [CITED] Keep sensitive analog away from noisy digital; keep high-level and low-level analog apart. (ADI MT-031)
- GP-06 T1 [INFERENCE] No numeric noisy-to-sensitive distance exists in the notes. Use "maximize distance, ground between, no sensitive trace under inductor/switch node."
- GP-07 T1 [INFERENCE] Single ADC board: place ADC on the analog/digital zone boundary; AGND/DGND tie sits at the ADC.
- GP-08 T1 [CITED] Single converter: tie AGND/DGND under the converter, short traces, no vias. Multiple converters: join planes solidly under each. (TI SLYT512)
- GP-09 T2 [CITED] Place hot parts at airflow outlet or good convection; do not let tall parts block airflow. (NextPCB process spec)
- GP-10 T2 [CITED] Keep electrolytics/temperature-sensitive parts >= 2.5 mm (air-cooled) or >= 4.0 mm (natural convection) from sources hotter than 30 C, or verify by temperature test. (NextPCB process spec)
- GP-11 T2 [CITED] High-power parts toward board center, not edge (15 W processor at edge ran ~20 C hotter). (ALLPCB, secondary)
- GP-12 T2 [CITED] Keep SMT on one side where possible; test points on one side, preferably bottom. (PCBPower; JLCPCB DFT blog)
- GP-13 T2 [INFERENCE] On two-sided assembly put heavy/tall/high-thermal-mass parts on the side reflowed last (top); bottom: test points, passives. Avoid tall connectors, electrolytics, modules on bottom.
- GP-14 T2 [INFERENCE] Do not place a large electrolytic next to a rework-prone QFP: a 10 mm electrolytic next to a QFP makes rework nearly impossible (applied-ee, secondary).
- GP-15 T2 [CITED] Crystals/oscillators away from hot parts (drift) and large inductors. (Espressif)
- GP-16 T3 [CONVENTION] Placement on a grid; group by function; keep similar parts in one orientation (Proto Express, [CITED]).

**Orientation rules**
- GP-20 T2 [CITED] Place similar components in one orientation. (Proto Express)
- GP-21 T2 [CITED] Both pads of small passives: equal thermal mass, same track width, one track per pad. (Eurocircuits)
- GP-22 T2 [CITED] Align passives parallel to reflow travel direction (applied-ee, secondary); wave-solder rule (perpendicular) is irrelevant for standard JLC reflow (NextPCB).
- GP-23 T3 [CONVENTION] Rotate 0/90/180/270 only; IC pin-1s in one or two directions; polarized parts share a polarity direction where routing allows; silkscreen pin-1/polarity outside courtyard and visible after assembly [INFERENCE].
- GP-24 T1 [CITED] Adjacent unshielded inductors at 90 degrees to each other to reduce coupling. (NextPCB)
- GP-25 T3 [INFERENCE] Rotate each support part so the pad connected to the IC net faces the IC pin; for 2-pad parts a 180-degree rotation swaps sides.

**Routing rules**
- GP-30 T3 [CONVENTION] Default 45-degree routing; arcs for USB/RF/clock; no acute angles (< 90 degrees; etch traps).
- GP-31 T3 [CITED] Altium simulation: 90-degree bends are not an SI problem at typical digital frequencies (~20 fF; differences only above ~80 GHz). Vendors still say avoid: TI "two 45s or an arc"; Espressif RF "135 degrees or arcs"; JLC "bend radius > 3x width". Treat 90 degrees as a warning for GPIO, a fix-it for USB/RF/clock. [CONVENTION]
- GP-32 T1 [CITED] TI AN-1229 / TI motor docs: no right angles in switcher/motor power paths; use obtuse.
- GP-33 T3 [CONVENTION] Default top layer horizontal, bottom vertical on 2-layer when the bottom is not a ground reference; if the bottom is the ground reference keep bottom routing to short perpendicular jumpers. Superseded by RT-01…RT-04 (`routing.md`) on the 4-layer Base Unit.

**Via rules**
- GP-40 T1 [CITED] Where a signal changes layers add a stitching ground via adjacent. (JLCPCB stackup article)
- GP-41 T1 [CITED] Planes on both sides of a layer-changing signal should be the same net, otherwise add stitching vias at the return path. (JLCPCB stackup article)
- GP-42 T2 [CITED] Via/hole edge >= 0.25 mm from pad edge on small passives; via-in-pad moved >= 0.25 mm off the pad rather than relying on fill. (Eurocircuits)

**Typical mistakes**
- Connectors placed after ICs, forcing long stubs; cable direction conflicts with component height.
- Switcher, motor or radio placed next to the sensor or ADC.
- Ground plane split or slotted under fast nets.
- Components too close to board edge for assembly rails.
- Placement done once, never re-checked against ratsnest and congestion.

**Review checklist**
- [ ] Outline, holes, connectors, antenna locked and unchanged.
- [ ] Zones: power, digital, analog, RF, motor separated; ground plane intact (>= 75% intact per ADI MT-031 [CITED]).
- [ ] Heat sources spread; electrolytics >= 2.5-4 mm from heat.
- [ ] Orientation consistent; polarity marks visible.
- [ ] Assembly side plan and edge clearance (>= 3 mm default) satisfied.
- [ ] Test points, fiducials per Section 3.
