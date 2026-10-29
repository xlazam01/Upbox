<!-- Split from the PCB placement and routing rules (MartinLaza, 2026-10-28), Section 5.7. Tags and tiers: ../../SKILL.md. -->

### 5.7 RF/antenna (ESP32 module/chip)

**Placement rules**
- RF-01 T0 [CITED] PCB-antenna module outside the base board with feed point near the edge; if the antenna can extend past the edge, do so; otherwise keep feed near the edge and cut away the base board on both sides and below the antenna. Never center the module with clearance hollowed on all four sides. (Espressif)
- RF-02 T0 [CITED] >= 15 mm clearance in all directions from a PCB antenna inside an enclosure; the same 15 mm for metal housing elements (NextPCB, restating Espressif unverified). (Espressif C3 PCB layout)
- RF-03 T0 [CITED] Antenna keepout: no copper on any layer, no components, no vias (NextPCB secondary). Sufficient ground copper and dense ground vias on the base board near the antenna; test throughput and range on the final product. (Espressif)
- RF-04 T0 [INFERENCE] For modules (ESP32-C3-MINI-1, WROOM, S3-WROOM-1) follow the module datasheet figure for keepout/cutout. 15 mm is the enclosure-clearance floor, not the cutout size. Figure dimensions were not readable [VERIFY].
- RF-05 T1 [CITED] Chip-side RF matching network close to the chip; Espressif prefers CLC (not pi); 0201 parts; stub on the first capacitor at chip end (15 mil, ~100 ohm +-10% stub impedance, not needed for 0402+); antenna-side matching near the antenna, omit only if simulation shows 50 ohm. (Espressif C3 schematic checklist)
- RF-06 T1 [CITED] RF matching: zigzag placement, two caps not in the same orientation. (Espressif)
- RF-07 T1 [CITED] Secondary: chip-to-matching trace < 10 mm; decoupling within 1 mm of power pins. (NextPCB, unverified vs Espressif)
- RF-08 T1 [CITED] Filters near the RF power pins; 10 uF at RF supply pins. (Espressif)
- RF-09 T1 [INFERENCE] Regulator, boost converter, USB connector, and display near the antenna feed are the usual offenders; place them at the opposite end of the board.
- RF-10 T1 [CITED] USB port, USB-UART chip and UART lines (vias, test points, headers) as far from the antenna as possible. (Espressif)

**Orientation rules**
- RF-20 T1 [CITED] RF matching in zigzag; caps not same direction (Espressif).
- RF-21 T1 [CITED] Module keeps antenna side toward the board edge.

**Routing rules**
- RF-30 T1 [CITED] RF trace 50 ohm, short, constant width, no branching, on an outer layer, 135-degree bends or arcs, dense ground vias on both sides; adjacent layer complete GND; all layers clear under an IPEX connector. (Espressif ESP32, C3)
- RF-31 T1 [CITED] Power for RF chips: main 3.3 V >= 25 mil, VDD3P3 >= 20 mil.
- RF-32 T1 [INFERENCE] 50 ohm width must come from the real stackup (STK-03, STK-04); on a 2-layer 1.6 mm board a 50 ohm microstrip to the bottom plane is ~2.8 mm wide (calculated); consider CPWG or keep trace very short. [VERIFY] with calculator.
- RF-33 T1 [INFERENCE] Via stitching pitch: lambda/20 at 2.45 GHz gives 6 mm free space, on FR-4 effective wavelength ~60-70 mm so <= 3 mm is conservative. Calculated, not sourced. Other conventions: 2-3 mm for RF, 5-10 mm for few-hundred MHz [CONVENTION].
- RF-34 T1 [CITED] ESP32 4-layer / 2-layer stack: see STK-06; GND under RF and crystal complete.

**Via rules**
- RF-40 T1 [CITED] No vias on the RF trace; ground vias dense on both sides; EPAD >= 9 vias (MCU-42).

**Typical mistakes**
- Pour or copper under the antenna.
- Module in the middle of the board with cutouts all around.
- Switcher or USB near the feed.
- Vias or branches on the RF trace.
- RF trace over a plane gap.

**Review checklist**
- [ ] Antenna at edge, keepout per module figure, >= 15 mm to enclosure metal.
- [ ] RF trace width matches the stackup (calculator); no vias, no branches.
- [ ] Matching parts close to chip/antenna, CLC, 0201.
- [ ] GND complete under RF, crystal, chip.
- [ ] USB/UART/regulators far from antenna.
