# Base Unit: final review before polishing and order (2026-11-29)

Snapshot: branch `feat/split-shunt`, commit 1144d34 (PR #243, stacked on #240–#242). Schematic from `hw/blocks` +
`hw/parts.toml`; board `hw/base_unit_hand/base_unit_unlocked.kicad_pcb`. Nothing in the snapshot was changed.

**Method.** Mechanical checks first (ERC, DRC, schematic-to-board netlist comparison, calc tests), then five
independent reviews: schematic worst case, pinout/footprint against datasheets, 12 V copper and thermal (with a DC
solve), logic buck / Flat Panel port / steppers / fan layout, and noise / ESD / immunity. The top findings were
re-checked by hand against the netlist, the copper and the datasheets; where a number is an estimate or a claim
could not be confirmed, it says so.

**Severity.**
- **blocker**: the assembled board does not work as ordered.
- **must**: real malfunction or wrong measurement; change before ordering.
- **should**: margin, immunity or EMC gain worth doing now.
- **value**: a component value or BOM change only; can also be done on assembled boards.

## Status

Applied on 2026-11-29 (uncommitted), in blocks, calcs, parts list, generated schematics and the hand board:
- **2.1:** R204 100 k → 4.7 k. New check in IP-08: gate 0.55 V against 0.8 V with the bootloader's pull-up.
- **2.2:** D903, D1601, D1701, D1802 → **6.2 V** MMSZ5234B (C22395555, Preferred), not the 5.1 V first proposed.
  The datasheet gives the 5.1 V part's leakage only at 2 V; the 6.2 V part is specified at 5 µA at 4 V, so the
  high level is guaranteed (3.12 V on home and tach, 3.17 V on the servo bus). The fault clamp is 6.51 V against
  the pins' 7.22 V limit. ST-07, FN-06 and FP-12 now use the leakage instead of the zener voltage.
- **2.3:** R1103–R1503 (five channels) 10 k → 4.7 k. New check in PO-07: 0.55 V against 0.8 V.
- **2.4:** R1020 (RSET2) 4.7 k → 5.6 k (C25908, Preferred), decided by MartinLaza 2026-11-29. No single value
  meets ADR 0013's 140–160 mA window with the DAC buffer off, so the hardware reaches 147–171 mA and firmware
  runs the DAC with its buffer off, calibrates the gain per board and clamps at 150 mA (now in FP-07 and FP-14).
  FP-07 models the DAC's 9.6–13.8 kΩ output resistance. If 1.2 moves R1020, the new value moves with it.

Applied later on 2026-11-29 (uncommitted), after MartinLaza's own copper fixes:
- **1.1:** J1 nets swapped (pad 1 GND, pad 2 VIN_RAW) in the schematic and on the hand board. The three VIN_RAW
  pours have a straight top edge, so the refill alone moved the copper: pad 2 is solid in VIN_RAW on F.Cu, In2 and
  B.Cu, pad 1 joins GND on In1 and along its top edge on F.Cu and B.Cu. No short, nothing unconnected there.
- **1.3:** H2 and H3 moved 0.5 mm right to x 117.5; keep-outs are circles of 4.0 mm radius on all four layers.
  H3's courtyard now overlaps L301's.
- **1.4:** R405, R406 (100 Ω) between U401 and the MCU. Put down near (118, 51) and (112, 49); to be placed and
  wired by hand.
- **1.5:** R310 1 MΩ 1206, C308 10 nF 1 kV 1206 and the solder pad TP303 `CASE`. The contact is a wire to a plated
  screw hole of the back end plate (docs/research/case-bond-contact.md).
- **1.6:** servo bus driver: U903 SN74LVC1G126 enabled by `SERVO_DE` (new, PC1, R918 pull-down), R914 47 Ω,
  Q901 BSS138 with its gate on +3V3, R916 1.2 kΩ now the bus pull-up, R919 47 Ω to the pin, R917 2.2 kΩ receive
  path, R915 4.7 kΩ; D903 removed. The bus low is 0.29 V with no servo pull-up and stays under 0.45 V up to
  1.23 mA from the servo (a 4.1 kΩ pull-up to 5 V); the rising edge reaches the servo's 2.0 V in 197 ns. With
  pin 2 on pin 4 the FET turns off, so the MCU side never sees more than +3V3; while a low is sent into that fault
  the buffer sinks about 56 mA, over its 50 mA continuous limit, so FP-14 has firmware stop after three unanswered
  packets. Not bench-tested.
- **1.7:** C209–C211 (100 nF, +12V_IN to GND) near (101, 85), (106, 89) and (113, 52); C307 (100 nF on VBUS_SENSE)
  near (101, 99). All to be placed by hand.
- **Stepper 2 coils (old S2, S13):** Stepper Channel 2 took Channel 1's hand routing, turned 180° (script
  `hw/tools/tidy/review_1129_stepper2.py`): the four coil nets and BRA/BRB run on F.Cu only, 0.5 mm wide, no vias;
  C1711–C1713 sit on the coil tracks. One difference from Channel 1: OB2 is 0.3 mm wide for 4.5 mm at x 113.2,
  between the VMOT vias and the H2 keep-out. Eight coil vias and three old GND vias are gone.
- The pin map file `fw/pinmap/UpBox.ioc` was edited as text for PC1 and needs a CubeMX re-save.

After this the hand board has 12 shorts and 30 open connections, all at the points still to be wired (U401 / R403 /
R404, R914 / R916 and the new parts). Schematic and hand board are netlist-identical; 675 tests pass. The generated
board `hw/base_unit/base_unit.kicad_pcb` and three block-test boards (Power Output, Stepper, MCU) are behind.

Later on 2026-11-29: MartinLaza wired the new parts and did part of section 3 by hand (C305 vias, U1801 IN twin,
LED sink ground, shunt-exit vias, second vias at R1601/R1701, C207, D202, D904, D1003, J1.2 and J6.2 solid,
+12V_TAP doubled vias, LIGHT_VSENSE off In2). Then GND stitching by `hw/tools/tidy/stitch_hand.py`: 335 vias
(0.45/0.3, group `GND stitching`): an edge fence at ≤ 5.5 mm on all four sides inside the slot bands (68), a
return via beside 73 signal vias (GP-40), 26 vias in the pour beside USB, VBUS_SENSE, I2C, IS and probe tracks,
and 167 that bring every point of the outer GND pours within 3.9 mm of a via (S1, S3). DRC is unchanged
(155 items, 3 unconnected, nothing new), `copper.json` re-solved: design-case spine 192.0 mW (+0.2), GND return
63.1 mW (−2.6); PB-08 passes, PB-10 still open. `hw/tools/copper/run.py` had J1's old polarity and is fixed.

Still open after the stitching:
- **Fixed (d7a9968, MartinLaza): U203 (INA226) pin 7 GND was not connected.** It touches only a 0.9 mm² F.Cu sliver under the package,
  boxed in by the IN− sense track (y 102.85), the +12V_TAP track from pin 8, the +3V3 track from pin 6 and the
  +3V3 via at (55.02, 105.12). This is the "GND pour F.Cu ↔ GND plane" unconnected item that DRC has listed
  since the board was unlocked. Pins 1–2 are only A0/A1. Fix by hand: move the +3V3 via about 0.4 mm right or
  down, then a GND via at about (54.45, 104.85) with a short track from pin 7.
- Fence gaps where no GND copper reaches the edge: left side y 49–105 and 124–139 (the 12 V input spines).
- 61 signal vias with no room for a return via within 1.5 mm; 18 outer GND pieces of 1–8 mm² with fewer than two
  vias, mostly between J14's pins and at the Power Output connectors.
- Section 3 items not touched: BRA/BRB 0.127 mm necks, the remaining In2 tracks (+3V3, SERVO_EFUSE_*, ENN_BASE,
  SERVO_OUT, HOME2), U401.2 second via, FAN_PWM beside the ADC bundle, OA1/OB1 crossing, the 7 hole-to-hole pairs,
  the dangling U1701-BRB stub, courtyard overlaps, fiducials.

State after the value changes only: schematic and hand board netlist-identical; DRC unchanged (98 items,
3 unconnected); 579 tests pass.
The block-test boards for Power Output and Stepper still carry the old values (they were already stale).

## Result of the mechanical checks

| Check | Result |
|---|---|
| Schematic vs board | identical: 312 parts, every pad on the same net (board adds only H2/H3) |
| ERC | clean; 103 excluded dangling root labels (the known exclusions) |
| Calc tests | 556 pass, 1 expected fail (PB-10) |
| DRC | 0 clearance errors, 3 unconnected, clean-up list in section 3 |

## 1. Needs a netlist or footprint change before ordering

### 1.1 blocker: J1 (XT60) polarity looks reversed

- **Fact:** the netlist puts `/VIN_RAW` on J1 pad 1 and GND on pad 2 (`hw/base_unit/build.py:180`,
  CONN-connector-list "1 = +, 2 = −"). The stock KiCad footprint `AMASS_XT60PW-M_1x02_P7.20mm_Horizontal` prints
  "−" beside pad 1 and "+" beside pad 2, and that silkscreen is on the board: today the board prints "+" next to
  its GND pin.
- **Effect:** with a standard XT60 cable the input is reversed. The LM74800 blocks it, so nothing is damaged, but
  the box does not power up.
- **Not confirmed:** the Amass drawing does not label polarity, and the "square end is +" convention comes from
  secondary sources. Hold a real XT60PW-M (the "+" is moulded in) against a 1:1 print before changing copper.
- **Fix if confirmed:** swap the nets on J1 (pad 1 GND, pad 2 VIN_RAW) and redo the input copper, D202 and the GND
  return there; correct CONN-connector-list and `build.py`.

### 1.2 must: LED sink shunt and setpoint do not share a ground point

- **Where:** R1016.2 (125.30, 110.16), R1020.2 (108.29, 109.45), C1011.2 (112.95, 108.25). The block is new since
  ADR 0013 and had no layout review.
- **Fact:** the 1 Ω shunt's ground pad has no via; its nearest GND via is 5.55 mm away. The setpoint divider's
  ground is 17 mm west with its own via. Any plane voltage between them adds 1:1 to the shunt voltage.
- **Effect (estimate, not solved):** about 40–200 µA of error that moves with stepper and servo return current, so
  firmware cannot calibrate it out. FP-07 allows 50 µA at the 1 mA point.
- **Fix:** move R1020 to about (127.3, 110.2) with pad 2 facing R1016.2 and C1011 to about (129.0, 111.5); that
  box (x 126.4–131.5, y 108.6–113.2) holds only GND pour. Add two GND vias at R1016.2, about (124.6, 111.6) and
  (125.9, 111.6).

### 1.3 should: standoff holes H2/H3 have plane copper 0.25 mm from the hole wall

- **Where:** H2 (117.0, 134.8), H3 (117.0, 57.8), unplated 3.2 mm, metal M3 screw and standoff (ADR 0011).
- **Fact:** the keep-outs exist on F.Cu and B.Cu only (radius 3.49 mm). On In1 (GND) and In2 (**+12V_IN**) copper
  comes to 1.85 mm from the centre. On the outer layers the VMOT bar (B.Cu) sits exactly at 3.49 mm from H2, and
  the STEPPER2_OB2 coil track at 3.53 mm.
- **Effect:** a 7 mm washer lands on VMOT or the coil track with only solder mask between; a screw thread cutting
  into the hole wall is 0.25 mm from the 12 V plane.
- **Fix:** copy both keep-outs to In1 and In2 and grow them to radius ≥ 4.0 mm on all four layers (moves OB2 and
  the VMOT edge about 0.5 mm at H2).

### 1.4 should: Ambient jack J3 reaches MCU pins with a clamp but no series resistor

- **Fact:** J3 → U401 (USBLC6) → 111–118 mm of track → U801.57/.58, with only the 2.2 k pull-ups on the way. It
  is the only user-plugged signal cable whose residual clamp voltage lands directly on MCU pins. U401's GND pin
  has one via, 1.14 mm away. On B.Cu, I2C_AMB_SDA runs 22.5 mm at 0.13 mm beside IS_PO3_1.
- **Fix:** two 0402 resistors, 47–100 Ω, after U401 at about (120.5, 42–44); a second GND via at U401.2; at least
  0.4 mm between the I2C lines and the IS lines.

### 1.5 should: decide how the aluminium case is referenced to GND

- **Fact:** H2/H3 are unplated and carry the Extension, not the case. The USB shell goes to GND through
  1 MΩ ‖ 4.7 nF. The end plates are FR4. So the extrusion floats, and gives no shielding.
- **Fix:** one bond at the XT60/USB end: a plated GND pad for a lug or spring contact to an end-plate screw, direct
  or through 1 MΩ ‖ 10 nF. It needs a footprint, so decide before ordering.

### 1.6 should: bench-test the servo bus before ordering

- **Path:** PB8 → R914 470 Ω → D903 / R915 10 k → R916 1.2 k → J13.4.
- **Fact:** FP-12's edge time leaves out D903's capacitance; with it, the 1 Mbit/s edge reaches 50 % at about
  310 ns, over the quarter-bit limit. With PB8 as open-drain the rising edge comes from 10 kΩ and cannot carry
  1 Mbit/s at all. The STS3215 wants a low level ≤ 0.45 V; any pull-up inside the servo eats that margin.
- **Fix:** firmware drives PB8 push-pull in half-duplex mode; apply 2.2 below; test 1 Mbit/s against a real
  STS3215 on a 1 m cable with this network. If it fails, the fallback is a buffer (74LVC1G125/126) and that is a
  PCB change, which is why the test belongs before the order.

### 1.7 should: return-path capacitors and a filter footprint at the MCU

- **Fact:** only nine 100 nF caps sit between +12V_IN and GND, none within 20 mm of the MCU's vias or 24 mm of
  the USB corner, while B.Cu signals reference the +12 V plane (USB 51 mm, I2C_AMB 68–79 mm, VREF_PROBE 69 mm,
  TMC_UART 59 mm). 153 of 223 signal vias have no GND via within 2 mm.
- **Fact:** `/VBUS_SENSE` (33 k / 51 k, no capacitor) runs 47.6 mm at 0.13 mm beside USB_DP.
- **Fix:** add 100 nF 12 V-to-GND at about (95, 88), (104, 88) and (122, 56); add a 100 nF footprint at U801.5 or
  move R306/R307 there.

## 2. Value and BOM changes (possible after assembly, cheaper now)

### 2.1 must: R204 100 k → 4.7 k, or the ROM bootloader switches +12V_IN off

- **Fact (checked in AN2606 p267 and the netlist):** `HSWAP_UVLO_LATCH` is on PD0. The G0B1 bootloader sets PD0
  as FDCAN1_Rx with the internal pull-up (25–55 kΩ). Against R204 = 100 k, Q203's gate sits at 2.08–2.74 V; the
  2N7002 threshold is 1.0–2.5 V. Q203 pulls the LM5069 UVLO low.
- **Effect:** a USB firmware update cuts power to a Host fed from the box in the middle of the update. A blank
  board also shows no +12V_IN until it is programmed (note for bring-up).
- **Fix:** R204 → 4.7 kΩ (C25900, already on the BOM): the gate stays ≤ 0.54 V. Re-run IP-08.

### 2.2 must: 3.3 V zeners on 3.3 V logic inputs → 5.1 V

- **Where:** D903 (servo bus), D1601 / D1701 (HOME1/2), D1802 (FAN_TACH). Each sits behind 10–20 kΩ of pull-up.
- **Fact:** a 3.3 V zener reaches its voltage only at 20 mA; the datasheet guarantees no better than 25 µA at
  1 V. At the 65–150 µA these pull-ups supply, the node settles near 1.6–2.1 V (from the typical curve, not
  measured). The MCU needs 2.25–2.39 V for a high.
- **Effect:** home switches read closed or flicker, the tach reads stuck low, the servo bus idles in the undefined
  band. ST-07, FN-06 and FP-12 pass only because they use the zener voltage at 20 mA.
- **Fix:** a 5.1 V zener in the same SOD-123 footprint on these four positions (clamp about 5.4 V, inside the
  pins' 7.2 V limit). Keep 3.3 V on the ADC current-sense lines. Confirm the idle level on one board.

### 2.3 should: R1x03 (BTS7008 input bias) 10 k → 4.7 k on all six channels

- **Fact:** the bootloader sets PB10 (`IN_PO3_2`) as I2C2_SCL with pull-up. Worst case that puts 0.95 V on the
  BTS7008 input, whose threshold is 0.8–2.0 V, so 3 A Output 2 can switch on during a firmware update.
- **Fix:** 4.7 kΩ gives 0.54 V worst case; the Host channel still gets 2.98 V.

### 2.4 value: LED sink range, R1020 → 5.6 k with the DAC buffer off

- **Fact:** with the DAC buffer on, the output is limited to 0.2 V … VREF − 0.2 V: full scale 131.7 mA against
  FP-07's 140 mA, and a floor of about 8.8 mA, so 1 mA flats are impossible. With the buffer off, the DAC's
  9.6–13.8 kΩ output resistance gives 124 mA.
- **Fix:** buffer off, RSET2 5.6 kΩ (about 147–171 mA), firmware clamps to 150 mA and calibrates per board. If
  1.2 moves R1020, fit the new value at the same time.

## 3. Copper-only items for the polishing pass

**Power and thermal**
- **J1.2 (XT60 −):** joins GND through thermal spokes only (2 on F, 2 on B, 4 on In1): 8.6 A/mm at 15 A, the
  densest copper on the board. Set the pad to solid. Optionally J6.2 too.
- **C305 (3V3 output cap):** nearest GND via 11.0 mm from C305.2; add two at about (118.3, 66.9) and (119.6, 66.1).
- **Shunt exit:** R201.2 and R217.2 have no vias, so the B.Cu drain pour carries 2.7 of 11.4 A. Add 6–8 vias at
  x 57.8–58.2, y 95–102 (gain about 10 mW, not solved).
- **Sense track gap:** 0.15 mm between the SENSE track (y 102.75) and the drain pour on the same net; if it
  bridges, the LM5069 reads 3–4 % low. Open to 0.25 mm.
- **Unfused 12 V beside +3V3:** `/+12V_TAP` B.Cu pour 0.20 mm from the +3V3 via at (55.2, 103.6–104.2); open to
  0.4 mm.
- **Few vias:** U1801 IN (79.9, 112.2) has one; C207.2 GND three; D202.2 GND three; GND via (59.14, 50.3) carries
  0.90 A at 15 A. Add a twin to each.

**Steppers**
- **BRA/BRB sense lines:** 5.5 mm of 0.25 mm plus a 0.127 mm neck = about 13 mΩ on a 100 mΩ sense, so motor
  current is about 10 % low. Widen to 0.5 mm and remove the neck, or add 13 mΩ to `R_BRXY` and scale in firmware.
- **Sense resistor ground:** R1601.2 and R1701.2 have one via each; add a second.
- **Coil pairs at J11/J12:** OA1 and OB1 still cross (old S13).
- **Dangling stubs:** STEPPER1_OA2 at (101.74, 47.73), STEPPER2_OA2 at (104.03, 142.66).

**Noise and immunity**
- **FAN_PWM in the ADC bundle** (B.Cu x 88.5–90.1, y 94–115): 17.5 mm beside IS_DEW2 at 0.13 mm, also LIGHT_SET,
  LIGHT_VSENSE, DEW_PROBE2. Move it out by ≥ 1 mm or to F.Cu (old S10).
- **Tracks on the 12 V plane layer:** 187 mm remain (+3V3 43, SERVO_EFUSE_FLT 29, SERVO_EFUSE_EN 27, ENN_BASE 21,
  SERVO_OUT 20, HOME2 19, LIGHT_VSENSE 14 mm). SERVO_OUT (1 Mbit/s) runs 11 mm at 0.17 mm beside LIGHT_VSENSE
  (ADC). Move LIGHT_VSENSE to B.Cu and the +3V3 pieces off In2 (old M5).
- **USB:** pair 0.6 mm from the crystal's PF1 track for 7.7 mm at (93–94, 90.5–93.5); GND vias wanted at
  (103.2, 88.0), (103.4, 88.7), (125.9, 48.7), (125.2, 46.2). Full-speed USB works as routed.
- **Clamp grounds:** D904.2, D1003.2 one via each at 1.55 mm; D903.2 nearest via 4.1 mm. Two vias at each pad.
- **HOME2 clamp:** D1702 is 21.5 mm from J12.4; move to about (113.5, 141).
- **Edge stitching:** no GND vias within 5 mm of the back edge, 4 at the front, gaps of 64 and 94 mm on the
  sides. A row every 5 mm along y ≈ 37.5, y ≈ 153, x ≈ 40.5, x ≈ 133.5 (old S15).
- **Single-via GND pieces:** F.Cu at (77.3, 102.2) and (75.6, 100.1), B.Cu at (89.2, 74.3).

**DRC clean-up**
- 8 doubled vias on `/+12V_TAP` around (44–52, 94–104).
- 4 via pairs with 0.20–0.22 mm between holes: (96.2, 100.5), (89.7, 51.3), (95.2, 135.0), (90.3, 85.9).
- J2 right shell pads not routed and a 0.5 mm stub at (131.65, 38): harmless (one-piece shell, left pads reach the
  RC network); add a link or delete the stub.
- J14.1 starved thermal: harmless (solid on the other 12 V zones).
- 11 courtyard overlaps (R304 with J2 and U301, C1013 with U1003 and R1024, C1104 with R1204 and D1101, R202
  with TP202, Q204 with R217, R705 with TP301, R308 with R309, C808 with Y801): check each for assembly.
- No fiducials; 242 track segments shorter than 0.05 mm.

## 4. Firmware and documents

- **Shunt share:** R201 carries 48.87 % at −20 °C falling to 48.27 % at 100 °C (about −100 ppm/K); add the term
  to the temperature correction, IP-10 has 0.93 % of its 1 % budget used.
- **Flat Panel (FP-14):** SERVO_EN on only while moving or lighting (115 kΩ divider passes 40–100 µA through the
  panel otherwise; estimate); subtract that current from the setpoint; after SERVO_EN read PA2 within 10 ms and
  switch off if pin 3 is shorted to GND (the sink is bypassed and the eFuse never trips).
- **TMC2209:** VREF is tied to GND on purpose; firmware must clear `i_scale_analog`.
- **Stale documents:** REQ-MCU MC-16 and open point 7 (pre-R3 pin map; PD0 still listed as `DEN_EXT`);
  ST-07 / FN-06 / FP-12 (zener level); FP-07 (DAC limits, divider current); parts.toml J15 text (board is
  1 GND, 2 SWCLK, 3 SWDIO); coordinates in `docs/layout/servo_rail.md` and `light_output.md`.
- **PB-10:** still fails, 0.188 W against 0.14 W, with no single neck to fix; PB-08 passes. Accept 0.19 W or keep
  it open.

## 5. Hand checks before the order

1. XT60PW-M sample against the footprint (1.1).
2. Same Sky jacks J3, J4/J5, J9/J10: pad-to-contact mapping against the datasheets or samples (datasheets are not
   in the repo and the site refused downloads), and JLC stock (0 and 22 pieces were recorded on 2026-10-30).
3. LCSC number against MPN for every BOM line: not looked up in this review.
4. Part rotation of every polarised part in JLC's placement preview (LEDs, 5 electrolytics, diodes, the three
   D2PAK-7, the custom RPW and DRR footprints).
5. Via tenting: the board tents all 924 vias; `open-items.md` C18 says open vias. Decide at order.
6. I2C rise time with 2.2 kΩ and six loads: bus capacitance is still an estimate.
7. Flat Panel ESD margin (FP-17 uses the clamp voltage at 3 A; an 8 kV contact discharge peaks near 30 A).

## 6. Checked and fine

- **Pinouts:** 36 of 40 part/footprint combinations match their datasheets, including all 64 MCU pins, LM74800,
  LM5069, INA226, TPS259470 ×3, BTS7008 ×5, TMC2209 ×2, TCA6416A, TPS560430, TLV333, every FET, diode, LED and
  electrolytic, USB-C, Micro-Fit and fan connectors. Every panel connector faces outward. Six of the 36 rest on
  the stock KiCad footprint rather than an opened drawing (USB-C, electrolytics, LEDs, USBLC6, SHT40, IRFS7430).
- **12 V path:** no via above 1.0 A at 15 A; FET tabs, shunt pads and BTS7008 pads solid; output pours ≤ 2.0 A/mm
  at 5.5 A; link pins share evenly (3.19–3.62 mV); no copper within 2.39 mm of the rail edges; unprotected input
  copper keeps ≥ 0.2 mm to everything else. `copper.json` matches the board (same hash; re-solve agrees).
- **Shunt sensing:** real Kelvin taps on R201 after the split; S6 and S1 of the last review still fixed.
- **Thermal:** input FET cluster estimated at 70–75 °C board temperature at 11.5 A and 80–90 °C at 15 A in 50 °C
  air (estimate, to be measured), junctions under 100 °C. C207 and the SHT40 will sit at board temperature.
- **Reset and unprogrammed states:** every IN, DEN, ENN and eFuse enable is safe, apart from 2.1 and 2.3 in the
  bootloader.
- **Input protection, logic power, eFuses:** all calc checks re-run and pass; ceramics on 12 V are 50 V.
- **Logic buck:** hot loop, boot cap, feedback and switch node fine; In1 solid under it.
- **Steppers:** VS caps, charge pump, thermal vias (16 per driver), bulk caps, VMOT bar fine.
- **Planes and clamps:** In1 is one solid piece; the clamp is the first part after the pin on every protected
  connector; MCU decoupling, crystal, NRST and BOOT0 fine; FAN_VP (old M4) fixed.
- **Moot since ADR 0013:** old items M2, S5, S7, S8 (TPS5430 and LM3409 are gone).
