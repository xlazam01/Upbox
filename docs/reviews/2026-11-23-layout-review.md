# Base Unit hand-routed board: layout review (2026-11-23)

Board: `hw/base_unit_hand/base_unit_unlocked.kicad_pcb` as saved 2026-11-23 21:13 (after MartinLaza's second
round). DRC and the floorplan were out of scope. This review covers:

- track width against current;
- hot loops and switch nodes;
- return paths and plane integrity;
- coupling between noisy and sensitive nets;
- ESD placement;
- parts that would sit better somewhere else.

**Method:**
- One whole-board dump, then four block reviews against the datasheet layout sections and the `pcb-layout` rules,
  plus board-wide checks.
- Every number comes from the board geometry. The top finding of each block was re-checked by hand.
- Rule IDs refer to `.claude/skills/pcb-layout/references/`.
- Coordinates are KiCad mm (y down). Pictures are in `img/2026-11-23/`; the highlighted net is magenta.

Severity:
- **must**: a real malfunction, measurement error or broken T0/T1 rule.
- **should**: a worthwhile margin or EMC gain.
- **nice**: small or cosmetic.

## Status

M1–M4 were applied on 2026-11-23 by script (`fix_m1_m4.py`; after-pictures are the `*_after.png` files):
- **M1:** both sense pairs now start at R201's inner pad edges. The three pour-tap vias are gone. U203 pins 10 and 8
  are tied under the chip. The +12V_TAP pour stays off R201.1's inner side, and its two vias there moved to
  (49.3, 101.8) and (49.3, 103.3).
- **M2:** CSP has its own 0.15 mm track: R1004.1 → via (110.85, 86.35) → B.Cu → via (115.75, 90.3) → pin 8. C1006.1
  keeps its LIGHT_VIN link.
- **M3:** PF1 runs on F.Cu only: right along y 96.95, up x 94.9, under the keepout at x 94.1, into Y801.1. C808 is
  turned 90° at (93.95, 95.82) with its own GND via. DIR1's via moved to (93.6, 92.05).
- **M4:** FAN_VP is 0.5 mm, with a 0.3 mm neck through U1801 pin 6.

DRC after the zone refill is the same as before, with 4 unconnected, except one new courtyard overlap: C808 against
Y801, 0.3 mm. The copper-to-copper gap there is 0.45 mm, so it is an assembly note, not a clash.

S1 was applied on 2026-11-26 by script (`hw/tools/tidy/s1_tap_fuse.py`; pictures `s1_*_after.png`):
- R301, F301 and R302 sit at x 45.9–48, y 111–119, beside the tap's B.Cu leg at x 50.16. Only about 8 mm of
  +12V_TAP is now unfused, inside the input block next to D201.
- The old 145 mm run is the fused feed, `Net-(D301-A)`, on the same copper. It and `Net-(F301-Pad1)` are in the
  Power12V class.
- R302 moved too, so the long trip is now QUSB's gate net `Net-(D302-A)`, 10 kΩ-limited, 0.127 mm, about 134 mm with
  8 vias, off In2. It is a 0.6 mm twin of the feed except between x 80 and 131, where it runs at y ≈ 113 on F/B.
- Netlist unchanged. DRC after the refill is the same as before, 104 violations and 3 unconnected.
- The feed's 30 mm In2 segment is still there (M5).

M5 and the other should-fix items are still open.

## Must fix

### M1. The input shunt R201 is not Kelvin-sensed (LM5069 §11.1, INA226 §8.4.1, IP-6/IP-11)

![shunt](img/2026-11-23/01_shunt_sense.png)

- **Measured:** no track leaves R201.2 (56.86, 100.8).
  - U202.1 (SENSE) and U203.9 (IN−) reach Net-(Q202-D) through vias at (60.4, 102.9) and (56.5, 105.8). Those vias
    land in the B.Cu "QHS drain L4" pour, which is fed by the Q202 tab vias.
  - U202.2 (VIN) and U203.10 (IN+) join +12V_TAP through the via at (55.4, 102.75) into the L3/L4 TAP pours. The
    same track also ties into R201.1's current via at (51.76, 102.75).
- **Effect:** both sense chips measure the 2.5 mΩ shunt plus about 0.15 mΩ of pour copper (estimate), so they read
  about 5–7 % high. That copper also drifts at +0.39 %/K.
  - The 10.5 A typical rig then reads about 11.1 A, above the 11 A firmware warning (PB-02).
  - The LM5069 trip moves down to about 18 A. That is still above 15 A, so it is safe.
- **Fix:**
  1. Delete the three sense vias.
  2. Route a 0.15–0.2 mm pair on F.Cu from the inner corners of R201.1 and R201.2 to U203.10/9, then on to
     U202.2/1.
  3. Pull "12V spine TAP L1" and "QHS drain L1" back so each pad joins its pour on its outer half only.
  - If the pair does not fit through the 0.6 mm channel under R201, move U203 down 0.5 mm to (53.9, 106.45).

### M2. The LM3409 CSP pin is not Kelvin-sensed to R1004 (SNVS602L §11.1 p37, deviation D3)

![light vin](img/2026-11-23/02_light_vin.png)

- **Measured:** LIGHT_VIN on F.Cu is two separate pieces of copper.
  - Piece 1 (16.2 mm²): C1004, C1005, R1004.1, R1009.
  - Piece 2 (32 mm²): U1002.8 (CSP), U1002.10, U1001.6 (eFuse OUT), C1009, C1006, R1013, Q1002.2.
  - They join only through the B.Cu poly at x 105, y 82–98.6: about 1.2 mm wide and 16.7 mm long.
- **Effect:** CSP–CSN includes that feed's DC drop and the ripple C1009 exchanges with C1004/C1005. That error adds
  to a 150 mΩ peak-current sense, so the LED current comes out wrong. How much is not measured.
- **Fix:**
  - Run a 0.127 mm track from R1004.1 (109.99, 85.40) straight to U1002.8.
  - Take pin 8 and pin 10 off piece 2.
  - Better still, land the eFuse feed on piece 1 so all LIGHT_VIN copper is one piece at the sense resistor.

### M3. The HSE crystal net PF1 changes layer twice (MCU-10, MCU-50, RT-44, RT-42)

![hse](img/2026-11-23/03_hse_pf1.png)

- **Measured:** pin 11 (92.37, 96.95) → via → B.Cu 6.1 mm along x 93.70 → via (93.70, 90.85) → Y801.1.
- **Why it matters:**
  - On L4 the return path is the +12 V plane. The nearest 12 V–GND cap is 18 mm away, and the upper via has no GND
    via within 6 mm.
  - The vias sit 0.28 mm from USB_DP and 0.21 mm from NRST.
  - On B.Cu, SERVO_EFUSE_FLT runs 0.51 mm beside it for 6.8 mm.
- **Fix:** route PF1 on F.Cu straight up x 93.70. Two tracks are in that lane:
  - the NRST stub pin 12 → C808.1: feed C808 from the existing NRST via (91.24, 96.05) on B.Cu plus a new via at
    C808.1;
  - the DIR1 diagonal (91.8, 93.74)→(94.22, 91.31): move DIR1's via west of x 93.3.

### M4. The fan supply FAN_VP is 0.127 mm wide (TPS25947 §8.4.1)

![fan vp](img/2026-11-23/04_fan_vp.png)

- **Measured:** U1801.6 → C1804 → D1801 → J16.2, 11.5 mm long, every segment 0.127 mm.
  - The datasheet sizes this path for 2 × the 0.62 A limit = 1.24 A.
  - 0.127 mm on 1 oz carries about 0.54 A for a 10 K rise.
- **Fix:** widen it to ≥ 0.5 mm, or pour it. The strip y 111.2–112.2, x 80–91 is free.

### M5. Signal tracks on In2 cut the +12 V plane (RT-05 T0, RT-43)

![in2 slots](img/2026-11-23/05_in2_slots.png)

**On In2:**

| Net | Length | Where |
|---|---|---|
| +3V3 | 119.6 mm (0.3 mm wide) | six runs |
| /+12V_TAP | 31.7 mm (0.5 mm wide) | — |
| /SERVO_EFUSE_FLT | 29.5 mm | — |
| /SERVO_EFUSE_EN | 26.7 mm | — |
| /ENN_BASE | 23.3 mm | — |
| /HOME2 | 21.9 mm | — |
| /SERVO_VSENSE | 10.8 mm | — |

- **Biggest slot:** the bundle at y 118.8–120.8, x 97–128 is about 51 mm². It sits under the VMOT bar neck and next to
  C1701/C1714.
- **What the slots cut:** L4 signals use L3 as their reference (RT-41). Signals crossing a slot:
  - USB_DP/DM and VBUS_SENSE at (125.4–126.5, 53.0), crossing the +3V3 track at y 52.96;
  - DEN_BASE, IN_DEW1/2 and IS_DEW1 at (83.6–84.4, 111–112);
  - TMC_UART and LINK_SPARE4 at (81–83, 112–116);
  - LIGHT_SET, LIGHT_EFUSE_EN and SERVO_VSEL1 at (103.8–114.2, 96.4–99.8);
  - D1901-K and D1902-K at (115.9, 44.1–44.5).
- **Worst case:** SERVO_VSENSE, a 100 kΩ ADC divider node, runs 7.1 mm directly under the TPS5430 PH copper and
  3.9 mm under L901 (y 111.05, x 114.4–125.15).
- A +3V3 segment also crosses under U701, where the eFuse wants plane copper.
- **Fix:** move all of these to B.Cu, or F.Cu where short.
  - SERVO_VSENSE should run outside the L901/PH footprint: x < 118 or x > 133.
  - +3V3 does not need tracks at all here: it can run as B.Cu tracks, or as a short pour where needed.

## Should fix

### Power and current

**S1. The +12V_TAP logic feed runs about 150 mm with its fuse at the far end.**
- **Route:** the tap leaves the input block at about (50, 100), crosses to (99, 118.8), runs on In2 to (130.3, 120.3),
  then goes up B.Cu along x ≈ 130 to R301/F301/Q301 at (131, 74–88).
- **Risk:** it is upstream of the hot-swap FET, so nothing limits current on it except F301 at (131, 83). A fault
  anywhere on those 150 mm is unfused.
- **Fix:** move F301 (and R301) to the tap origin next to C204/U202, about (58, 98). The run is then fused from its
  start. The long trace also comes off In2 (M5).

**S2. Coil track widths and sense-line resistance on the steppers (TMC2209 §21.2).**
- **Narrow coil segments:** OA1 is 0.35 mm over 19.2 / 18.4 mm and OB2 is 0.35 mm over 9.8 / 11.7 mm (ST1 / ST2),
  against the Coil class 0.5 mm. That is at the IPC limit for the 1.1 A cap.
- **Sense lines:** BRA/BRB pin → R16x1/R16x2 (and R17xx) are 0.25 mm × 5.1 mm plus one 0.45 mm via. That adds about
  12 mΩ to a 100 mΩ sense, so the motor current comes out about 9 % below the set value.
- **Fix:**
  - Widen the coil segments to 0.5 mm.
  - Widen the BRx lines to ≥ 0.5 mm after the pin row, and add a second via at each sense resistor's GND pad.
  - If you leave the lines as they are, add about 12 mΩ to R_BRXY in `hw/calc/stepper.py`.

**S3. The stepper sense-resistor GND shares the VS-cap ground copper (TMC2209 §21.2, MOT-10).**
- R1601.2, R1602.2, C1602.2, C1603.2 and C1610–13.2 sit on one F.Cu GND pour, 3.5 mm apart. ST2 is the same.
- **Fix:** set each sense resistor pad 2 to zone connection "none" and give it two vias of its own to In1.

**S4. Logic buck U302 input loop and widths (TPS560430 §11.1 items 1, 4, 5).**
- **C302 (main CIN):** its F.Cu GND path is 14.7 mm, so the return goes via → In1 → a single via at U302. That puts
  two vias in the hot loop.
- **Widths:** VIN to pins 4/5, the SW track, D301-K (49.5 mm long) and Q301-D are all 0.127 mm.
- **Fix:**
  - Turn C302 90° to about (123.7, 52.1), parallel to C303.
  - Join both GND pads to U302 GND with an F.Cu pour, and add 1–2 GND vias at U302.
  - Widen VIN and SW to 0.4–0.6 mm.

**S5. TPS5430 input and output returns (SLVS632L §7.4.1).**
- **C901:** C901.1 → pin 7 is 0.3 mm (input RMS 1.2–2.4 A). C901.2 reaches pin 6 GND only by a 7.55 mm detour,
  because its GND pad faces away from the IC.
- **C902:** it joins the loop only through In2 vias.
- **C904/C905:** their GND is a separate F.Cu strip on the right edge, joined to the D901-anode ground only through
  L2.
- **Fix:**
  - Make C901.1 → pin 7 a ≥ 1 mm pour.
  - Extend the DAP top-side GND to C901.2, or turn C901 under pins 6/7.
  - Bridge C905.2 to the D901-anode pour along y ≈ 118, with 0.6 mm vias.

**S6. R201 vias.** R201.1 has 7 × 0.3 mm vias within 3 mm. CUR-08 is short of that if L3 and L4 carry more than
about 5.6 A. Add 2 vias at about (49.3, 101.8) and (49.3, 103.3).

### Switch nodes and EMC

**S7. The servo PH node is 50 mm² (SLVS632L §7.4.1, PW-31).**

![servo ph](img/2026-11-23/07_servo_ph.png)

- **Measured:** "poly Net-(D901-K)" reaches 2 mm above and 5 mm below L901.1's pad. 30 mm² of it is pour beyond the
  pads. For comparison, the Light SW node is 32.5 mm² and the Logic SW node 15.4 mm².
- **Coupling:** the VSENSE ladder sits within 0.42 mm (R904.1) of C903's PH pad. The Q902-D track runs 1.9 mm at a
  0.3 mm gap to PH.
- **Fix:**
  - Trim the poly to the L901.1 pad plus necks to U901.8 and the D901 cathode.
  - Turn C903 to r180 at about (120.0, 104.0): the BOOT pad lands next to U901.1, the PH pad on the poly edge, and the
    diagonal PH track goes. Fit not checked.
  - Route R904.2 → Q902.3 on B.Cu.
  - Optional: move L901 down 2.5 mm to (127.1, 109.5).

**S8. The LM3409 hot loop is 41 mm² (54 mm² with C1005).**
- The sense chain detours: R1004 → R1005/R1006 at x 113.5–115.3 → back up to Q1001.
- **Fix:** put R1004, R1005 and R1006 in a row at y ≈ 84.4 between C1004.1 and Q1001.2, with R1005/R1006 turned 90°.
  The loop drops to about 32 mm².

**S9. The Logic SW node sits over USB on B.Cu (RT-34, MCU-14).**
- USB_DM, USB_DP and VBUS_SENSE pass under the L301 body and the SW pad for 3–6 mm.
- The USB pair also passes 1.2 mm from Y801.1.
- **Fix:** shift the three tracks to x ≤ 124.5 before y 55.

**S10. FAN_PWM (aggressor) runs inside a bundle of ADC lines (RT-22, RT-32, RT-33).**

![fan pwm](img/2026-11-23/06_fan_pwm_bundle.png)

- **Measured:** B.Cu x 88.75–90.06, y 94–115, 22 mm long.

  | Victim | Gap | Parallel length |
  |---|---|---|
  | IS_DEW2 | 0.13–0.38 mm | ≈ 20 mm |
  | DEW_PROBE1 | 0.38–0.67 mm | ≈ 18 mm |
  | DEW_PROBE2 | 0.13 mm | 7 mm |
  | SERVO_VSENSE | 0.13–0.38 mm | 7 mm |

  The cap is 5 mm of parallel run.
- **Also:** IS_PO6_BASE runs 50 mm beside IN_PO6_BASE, and IS_DEW1 27.5 mm beside IN_DEW1 (0.6 mm gap).
- **Fix:** take FAN_PWM out of the bundle (≥ 1 mm gap, or route it on F.Cu). Space the IS lines 0.5 mm from their IN
  lines.

**S11. Layer changes with no return path next to them (GP-40, RT-42, RT-45).**
- **STEP1/DIR1/DIAG1:** ~16 mm hop to B.Cu. Keep them on F.Cu like STEP2/DIR2.
- **STEP2 (1.5 mm) and STEP3 (3.5 mm):** pointless B.Cu hops. Remove them; that saves 4 vias.
- **TMC_UART:** vias with no GND via nearby.
- **SWDIO/SWCLK:** 23 mm on B.Cu. Lower priority, because J15 is DNP.
- **Note:** the board has only 11 caps between +12V_IN and GND. Every L1↔L4 hop has to return through one of them,
  8–22 mm away.
- **Fix:** keep fast nets on F.Cu. Where a via stays, put a GND via within 1 mm.

**S12. USB pair.**
- **Layer:** 51 of its 80 mm run on B.Cu over the +12 V plane. RT-44 and USB-21 ask for L1 over GND.
- **Skew:** 2.8 mm. Most of it comes from the DM via on the connector side of U301 at (125.41, 45.20).
- **VBUS_SENSE:** runs 0.13 mm beside DP for 28 mm (USB-24 asks ≥ 0.84 mm).
- **Impedance (estimate):** about 98 Ω at the 0.33 mm pitch and about 118 Ω at 0.5 mm. At 12 Mb/s this is low risk.
- **Fix:**
  - Best: run the pair on F.Cu from U301 to U801.
  - At minimum: fix M5 (the In2 +3V3 slot under it) and S9, and move VBUS_SENSE away from DP.
  - Put the VBUS divider R306/R307 next to MCU pin 5 instead of 85 mm away at J2.

**S13. Interleaved coil pairs at J11 (and mirrored at J12).**
- OA1 and OB1 swap sides on B.Cu, giving loop areas of 68 mm² (coil A) and 56 mm² (coil B).
- The connector pinout needs no crossing.
- **Fix:** swap the two B.Cu paths (OB1 down x ≈ 96.6, OA1 down x ≈ 98.4) for about 34 / 43 mm². This needs the
  470 pF caps' GND vias moved about 1 mm; fit not checked.

### Ground copper and stitching

**S14. Floating or barely tied GND copper.**

![b islands](img/2026-11-23/08_b_gnd_islands.png)

- **No via at all:**
  - B.Cu: 38.8 mm² around the J14 pin column (69.5–75, 81–104), 23.5 mm long; also 5.5, 3.4, 2.8 and 1.8 mm² there.
  - F.Cu: 9.7 mm² at (113.5, 119.6), 3.1 mm² at (116.2, 105.6), 1.6 mm² at (72.6, 107.6), 1.4 mm² at (69.9, 102.8).
- **Only one via despite being long:**
  - F.Cu: 56.7 mm² at (108.7, 106) and 33.9 mm² at (77.1, 101.9), next to the MCU.
  - B.Cu: 39.1 mm² at (95, 83.2) and 9.9 mm² at (89.2, 74.3).
- **Fix:** add GND vias (at both ends of anything over 10 mm), or delete the islands. Setting the pours' island removal
  to "below area" catches the no-via ones automatically.

**S15. No GND stitching along the board edges.**
- There are no GND vias within 3 mm of the top or bottom edge. The left edge has 3 and the right edge 10, with gaps up
  to 64 mm.
- 53 of the 10 × 10 mm tiles have fewer than 2 GND vias.
- **Fix:** add a via fence (L1/L2/L4 GND) every ~5 mm along the edges, plus fill-in vias in the empty tiles. This is
  cheap and helps radiated emissions from the cable side.

### Sensors

**S16. The dew-probe filters sit at the connectors, so VREF+ crosses the whole board (RT-44).**
- **Measured:**

  | Net | Length | Of which on L4 | Vias |
  |---|---|---|---|
  | /VREF_PROBE (MCU pin 7) | 96.6 mm | 64.6 mm | 6 |
  | DEW_PROBE1 | 68 mm | — | 6 |
  | DEW_PROBE2 | 52 mm | — | 4 |

  Noise on VREF+ shifts every ADC channel.
- **Fix:** keep U501/U601 at J4/J5 for ESD, and move the R/R/C sets next to U801's top row:
  - C501 at (89.45, 89.6) and C601 at (90.45, 89.6), rot 90;
  - R502/R602 at y ≈ 88.3;
  - R501/R601 at y ≈ 87.2.

  That area has no parts; the routing there must be redone. Then only PROBE1/2 run long, and VREF stays local.

## Nice

- **Stepper ESD:** D1602 and D1702 sit 6.3 mm from their connector pins. Move them toward J11.4/J12.4.
- **5VOUT:** 0.127 mm. Use 0.25 mm and tie C1605.2/C1705.2 to the die-pad GND on F.Cu. C1705 needs a second via.
- **ST2 PGATE:** the LM3409 PGATE runs 0.39 mm beside CSN for 3.45 mm on B.Cu.
- **NRST:** runs 11.3 mm on B.Cu under U801.
- **Q204 gate:** 27.2 mm against 19.3 mm in deviation D4. Straighten it on F.Cu along y 92.75.
- **Q204 drain stub:** the via and B.Cu stub notch "12V spine TAP L4" at y 93–98. The tab already connects; delete
  them.
- **eFuse GND pins:** U902.8 has one via; add a second.
- **USB DM:** the DM_CONN B.Cu jumper (2 vias) is on one line only. There is a duplicate DM segment at
  (122.0, 61.4)–(120.6, 62.8).
- **Coil spacing:** HOME_CONN1 runs 5.4 mm beside OB2 at a 0.56 mm gap.
- **Docs:** update thermal-path rule 4 and IP-9 for your In2 change (see below).

## Your In2 change under Q202: fine

You changed "QHS drain L3" from Net-(Q202-D) to +12V_IN.

- **Current:** the drain current never used that island, because R201.2 has no vias. Load current crosses F.Cu from
  the R201.2 pad to the tab, at about 20 mW at 11.5 A.
- **Thermal:**
  - Drain copper is now 438 mm² (F.Cu + B.Cu), below the 600 mm² of thermal-path rule 4 as written.
  - The B.Cu drain pour now overlaps 260 mm² of the +12V_IN plane (Q202's own source net) across about 0.2 mm of
    prepreg. That spreads heat better than the old isolated island did.
  - Pessimistic TJ is 93 °C at 15 A and 76 °C at the 11.5 A latch, both under 100 °C.
- **Gain:** the In2 feed to the south half of the board is now 19–23 mm wide at x < 80 (was 5.6–9.4 mm).
- **Clearance:** the drain vias' gap to the +12V_IN fill is 0.200 mm, exactly the JLC inner minimum. That is OK at
  ≤ 26 V.

## Checked and fine

**Input protection and outputs:**
- Input order J1 → D202 → Q201/Q204 → R201 → Q202 → C207.
- D202 sits 6 mm from J1 with 3 GND vias. D201 has 3 GND vias. C204 is 0.8 mm from R201.1.
- Via counts at every 12 V layer change meet CUR-08: VIN_RAW 17, tabs 16 + 16, Q202 source 12 + 33 around C207, the
  VS strip 24.
- BTS7008 ×5 each have 8 exposed-pad vias into In2, with no In2 tracks within 6 mm.
- OUT pours are at least 4.4 mm wide where 3.3 mm is needed at 5.5 A. IS lines are ≥ 5 mm from the OUT pours.

**Steppers:**
- The VMOT bar is at least 1.95 mm wide (about 3.8 A capacity) and about 10 mΩ over 50 mm. Its vias meet CUR-08, and
  F.Cu crosses it only at right angles.
- VS 100 nF caps sit 1.75 mm from the pins with 2 GND vias each. The charge pump caps sit within 2 mm.
- Each exposed pad has 16 vias, and In1 is 92–94 % intact under both drivers.
- Coil vias are 2 × 0.6 mm. Filter caps sit at the connector. No coil track runs under or beside a victim net.

**Switchers:**
- TPS5430 hot loop with C901 is 16 mm² with no via. The TPS560430 boot cap and FB divider are fine.
- LM3409: COFF, IADJ, UVLO and VCC parts are at their pins. The SW node has no copper on other layers.
- 9 vias leave the Light+ node.
- U301 ESD is flow-through, 5 mm from J2.

**MCU:**
- Decoupling caps are 2.1 mm from their pins, each with its own GND via. The VSS via is 1.25 mm from its pin.
- Crystal load caps are fine, In1 is solid under Y801, and its keepout is clear.
- PF0 is all on F.Cu. The BOOT0 and NRST parts are at their pins.

**Board-wide:**
- In1 GND is one piece with no slots under F.Cu signals. Its only voids are THT, via and hole antipads.
- U401, U501 and U601 ESD are 3–5 mm from their pins.
- There is no class C/D net within 2 mm of a coil, SW node or OUT net for more than 5.3 mm (S10 is the exception).

## Suggested order

1. Copper fixes, about an hour: M1, M2, M3, M4.
2. Plane clean-up: M5 together with S1, then S14 and S15 (vias only).
3. Loop and width work: S2–S8.
4. Re-routing where there is time: S9–S13, S16.
