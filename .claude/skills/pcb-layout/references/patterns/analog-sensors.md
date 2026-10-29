<!-- Split from the PCB placement and routing rules (MartinLaza, 2026-10-28), Section 5.6. Tags and tiers: ../../SKILL.md. -->

### 5.6 Analog, sensors, temperature-sensitive sensors

**Placement rules**
- AN-01 T1 [CITED] Large low-impedance ground plane, at least one full layer; keep >= 75% of the plane intact; avoid islands and skinny connections; solder IC ground pins directly to the plane. (ADI MT-031)
- AN-02 T1 [CITED] Single plane works for mixed-signal when digital ground currents are small and spread. Split planes are for systems with substantial digital circuitry: planes must not overlap, meet at a star point (typically at the supply), voltage between them < 300 mV; ferrite between planes creates DC loops. ADI advice when unsure: split and provide jumper pads. (ADI MT-031) Conflicts with TI SLYT512 and Hartley (no split above ~20 kHz, second-hand): treat as context-dependent [VERIFY]. Default for MCU + digital sensor board: single unbroken plane [INFERENCE].
- AN-03 T1 [CITED] Mixed-signal IC with low internal digital current: treat as analog, tie AGND and DGND together externally with short leads. (ADI MT-031)
- AN-04 T1 [CITED] Series resistor on digital outputs near a converter; connector ground pins between signal pins. (ADI MT-031)
- AN-05 T1 [CITED] Bulk cap where each supply enters the board; at each IC power pin a ceramic ~0.01-0.1 uF with short connection to the plane; optional ferrite for HF isolation. (ADI MT-031)
- AN-06 T1 [CITED] Sensirion STC (SCD/SGP): 100 nF VDD-GND "as close as possible"; TVS diodes from SDA, SCL, VDD to ground for ESD; meshed grounded grid in front of the sensor. (Sensirion STC guide)
- AN-07 T2 [CITED] Place environmental sensor as far from heat sources (MCU, battery, Wi-Fi module, display) as possible and below them (convection rises); externally induced over-temperature < 5 K; do not thermally insulate the sensor body; do not cover the whole sensor with an all-around casing. (Sensirion SEN6x/SEN5x guides)
- AN-08 T2 [CITED] SEN6x: fixed 4000 RPM fan, 0.8-0.9 l/min; min opening inlet >= 56 mm2, outlet >= 148 mm2; short channels; seal inlet/outlet from each other and the interior; isolate from external airflow > 1 m/s; I2C cable max 0.5 m; avoid fan resonances ~66.67, 200, 333.34, 1000 Hz; mount with flexible foam. (Sensirion SEN6x)
- AN-09 T2 [VERIFY] SEN6x orientation: vertical with inlets/outlet facing up or down not recommended; SEN5x says vertical with inlets down limits dust. Check the guide for the exact part.
- AN-10 T2 [CITED] STC: couple the SHT/gas sensor to ambient through a ~2 mm opening near the outer shell; measurement interval >= 1 s to limit self-heating; away from converters, motors, comms modules (no distance); shield from sunlight.
- AN-11 T2 [CONVENTION] Slots/cutouts ~1-2 mm width around a humidity/temperature sensor (thin bridges for traces), narrow sensor traces, pours away from the sensor pad. Unverified; confirm against the SHT4x/SHT3x design guide [VERIFY]. Place temperature sensors upwind of regulators/MCU.

**Orientation rules**
- AN-20 T3 [CONVENTION] Sensor package orientation follows airflow/enclosure openings; ADC reference and input filter parts on the analog side of the IC.

**Routing rules**
- AN-30 T1 [CITED] Partition by placement; digital return currents kept out of the analog return path. (ADI MT-031; TI SLYT512)
- AN-31 T1 [CITED] Guard rings for < 1000 pA leakage nodes: surround op-amp inputs and connected C, D, R and relay terminals with a foil guard ring on top and bottom; connect guard to a voltage at the same potential as the inputs (driven guard, buffered). A ground-tied guard is right only if the node sits near ground. 10^12 ohm next to a 5 V bus leaks 5 pA; guard within 5 mV of input, 10^11 ohm gives 0.05 pA. Humidity, dust worsen leakage; alternative "air wiring". (TI LMC606x datasheet)
- AN-32 T1 [INFERENCE] Mixed-signal board with one ADC: single plane, analog parts away from buck/boost and radio.
- AN-33 T1 [CONVENTION] Kelvin connections, reference and input-filter placement, thermistor layout: no primary source fetched [VERIFY].

**Via rules**
- AN-40 T1 [CITED] ADC star point: avoid vias near the AGND/DGND tie (TI SLYT512).

**Typical mistakes**
- Sensor placed downwind or next to the ESP32/regulator.
- Switch node or inductor under analog traces.
- Digital returns flowing through the analog area.
- Guard ring tied to ground when the input node is not at ground.

**Review checklist**
- [ ] Sensor > as far as practical from heat and < 5 K induced rise (verify by test).
- [ ] No switching node, motor, or clock near the analog zone.
- [ ] Ground plane intact, tie point at the ADC.
- [ ] Decoupling 100 nF at each power pin; I2C pull-up value matches the sensor guide.
- [ ] Airflow openings/enclosure per sensor guide.
