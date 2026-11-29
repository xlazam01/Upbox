# Package-size audit of the Base Unit BOM, 2026-11-29

Question (MartinLaza): why are R16, C911, C209, C210 (0805) and R310 (1206) and many others so large; validate the
1206 and 0805 parts and prefer smaller ones.

**Result:** 82 passives and diodes were larger than 0402. 39 are now smaller, in the schematic and on the hand
board: 22 with no change of value or rating (section 2) and 17 after MartinLaza's decisions (section 6), which also
remove two Extended fee lines (6.14 USD per order). 43 stay as they are. Sections 1 to 4 are the audit as written
before the decisions; section 6 is what was decided and done.

How to read it:
- Source of the list: netlist of `hw/base_unit/base_unit.kicad_sch` exported 2026-11-29. The four PESD24VS1UL
  (SOD-882, 1.0 × 0.6 mm) are 0402-size and left out.
- Rules: SCH-PRT-03 (0402 by default), SCH-ELE-01 (ceramics rated ≥ 2 × working voltage, resistors ≤ 50 % of rated
  power). Check numbers come from the `hw/calc` reports run today; "ratio 3.2 (≥ 2)" means the check's value and limit.
- JLCPCB class, stock and price: parts-library search read 2026-11-29. Price is the lowest-quantity price per piece.
- Area: KiCad courtyard, 0402 1.8 mm², 0603 4.3 mm², 0805 6.5 mm², 1206 10.3 mm², SOD-323 7 mm², SOD-123 10.8 mm²,
  SMA 23 mm².
- Class: **REQUIRED** = a check needs this size; **CONVENIENCE** = an existing BOM line was reused, a smaller part
  passes the same check; **CHOICE** = a smaller part passes the written check, but with less margin or a new
  assumption.

## 1. Every group

### Capacitors

| Refs | Role, nets | Value, package now | Class | Governing number | Proposal | JLC | mm² saved |
|---|---|---|---|---|---|---|---|
| C1101 C1201 C1301 C1401 C1501 | CVS, +12V_IN at each BTS7008 | 100 nF 50 V X7R 0805, C49678 | CONVENIENCE | PO-11 rating / working 3.2 (≥ 2): only the 50 V counts | **0402 C307331** (CL05B104KB54PNC, 100 nF 50 V X7R, already in the BOM) | Basic, 20.5 M, $0.0076 (0805: $0.0138) | 5 × 4.7 |
| C1602 C1603 C1702 C1703 | CVS2, CVS3, VMOT at each TMC2209 | same | CONVENIENCE | ST-05 3.0 (≥ 2) | **0402 C307331** | Basic | 4 × 4.7 |
| C203 C204 C208 | CCATH, CHS on +12V_TAP; CVS at the LM5069 | same | CONVENIENCE | IP-13 3.2 (≥ 2); IP-11 TVS clamp / rating 0.52–0.65 (≤ 0.8) | **0402 C307331** | Basic | 3 × 4.7 |
| C209 C210 C211 | CRET, +12V_IN to GND at layer changes | same | CONVENIENCE | IP-13 3.2 (≥ 2) | **0402 C307331** (also lower inductance, which is the point of these three) | Basic | 3 × 4.7 |
| C303 | CIN2, buck input | same | CONVENIENCE | LP-13 3.0 (≥ 2) | **0402 C307331** | Basic | 4.7 |
| C701 C1801 C906 | CIN / CEF at the three TPS259470 eFuses | same | CONVENIENCE | ST-08, FN-07 3.0 (≥ 2) | **0402 C307331** | Basic | 3 × 4.7 |
| C911 | CBUF, +3V3 at U903 | same | CONVENIENCE | 3.47 V rail; no check needs 50 V | **0402 C1525** (100 nF 16 V, the board's 3.3 V decoupler) | Basic | 4.7 |
| C201 | CIN on VIN_RAW at the XT60 | same | REQUIRED (for now) | IP-18: a −8 kV strike leaves 16.6 V on it with 80 % of 100 nF left at 14 V (0805 assumption), rating / strike 3.0 (≥ 2). A 0402 keeps less under bias: at 50 % it is 23.9 V and 1.9, a fail | stay 0805 | Basic | 0 |
| C1103 C1203 C1303 C1403 C1503 | COUT, each output pin to GND | 10 nF 50 V X7R 0805, C1710 | CHOICE | PO-14: ≥ 10 nF (BTS7008 Table 22); PO-11 3.2 (≥ 2). Same rating in 0402, but these sit on connector pins and take the ESD strike first | 0402 C15195 (CL05B103KB5NNNC, in the BOM) | Basic, 3.6 M, $0.0032 (0805: $0.0065) | 5 × 4.7 |
| C1102 C1202 C1302 C1402 C1502 | CVSGND, VS to the BTS7008 GND pin | 47 nF 50 V X7R 0805, C53134 | REQUIRED by cost | PO-11 3.2 (≥ 2). The only 47 nF 50 V 0402 found is C82219, Extended: a new fee line | stay | Basic | 0 |
| C202 | CCAP, LM74800 charge pump | 470 nF 50 V X7R 0805, C13967 | REQUIRED | IP-13 3.5 (≥ 2) needs 50 V (14.1 V across it); IP-17 1.21 (≥ 1) with DC bias. No 470 nF 50 V below 0805 in Basic | stay | Basic | 0 |
| C205 | CTIMER, LM5069 fault timer | 470 nF 50 V 0805, C13967 | CHOICE | IP-13 12 (≥ 2), 4.2 V on it; the fault time feeds the FET SOA check with "90 % left at 4 V" assumed for the 0805 | 0603 C1623 (470 nF 25 V X7R) | Basic, 1.6 M, $0.0085 | 2.2 |
| C1011 | CSET, LED setpoint filter | 470 nF 50 V 0805, C13967 | CONVENIENCE | 0.15 V on it, no bias loss; block note: "the Basic part is 0805" | **0603 C1623** (470 nF 25 V X7R) | Basic, 1.6 M, $0.0085 (0805: $0.0171) | 2.2 |
| C302 | CIN1, buck input | 2.2 µF 50 V X5R 0805, C377773 | REQUIRED | LP-13 rating / tap 3.0 (≥ 2) needs 50 V; value / datasheet minimum 1.0 | stay | Basic | 0 |
| C1604 C1704 | C5V1, TMC2209 5VOUT | 2.2 µF 50 V 0805, C377773 | CHOICE | ST-05 9.5 (≥ 2): 5 V on a 50 V part. A 2.2 µF 16 V 0603 (C23630) loses capacitance at 5 V and the TMC2209 asks 2.2–4.7 µF | 0603 **4.7 µF** 16 V C19666 (already in the BOM, CVDD1): value change | Basic | 2 × 2.2 |
| C305 | COUT, buck output | 22 µF 25 V X5R 0805, C45783 | REQUIRED | LP-12 ripple with 50 % left under bias; the only smaller Basic 22 µF (0603, C59461) is 6.3 V: 1.8 (≥ 2) fails | stay | Basic | 0 |
| C704 C910 C1804 | CEO / COUT at the eFuse outputs | 4.7 µF 50 V X7R 1206, C29823 | REQUIRED | ≥ 1 µF after bias (TPS259470 8.3.1): 2.96 µF with 70 % assumed; ST-08 3.0 (≥ 2) needs 50 V. Basic 0805 4.7 µF is 25 V (C1779): 1.6, a fail | stay | Basic | 0 |
| C308 | CCS, case bond | 10 nF 1 kV X7R 1206, C107192 | REQUIRED as chosen; see decision D3 | LP-13: an 8 kV strike leaves 131 V on 10 nF, rating / that 7.6 (≥ 2) | 0805 500 V C106840 (3.8), or 100 nF 50 V 0402 (13 V, 3.8) which drops the fee | Extended, 369 k | 3.8 or 8.5 |
| C801 | CVDD1 at the MCU | 4.7 µF 16 V X5R 0603, C19666 | REQUIRED | MC-02: 4.7 µF per DS13560 Fig. 15. A 0402 4.7 µF 10 V (C23733, Basic) keeps roughly half at 3.3 V | stay | Basic | 0 |
| C207; C1601 C1614 C1701 C1714 | CBULK; CVS1, CVS4 | 470 µF and 100 µF 35 V electrolytics | REQUIRED | PB-09 bulk; stepper ripple (#127) | stay | Extended | 0 |

### Resistors

| Refs | Role | Value, package now | Class | Governing number | Proposal | JLC | mm² saved |
|---|---|---|---|---|---|---|---|
| R1024 | RSUP, feeds the TLV333 from LIGHT_EN | 100 Ω 1206, C17901 | CONVENIENCE | Carries ≤ 1.6 mA: 0.3 mW. The note "the Basic part is 1206" is wrong: C25076 is 100 Ω 0402 Basic and on the board | **0402 C25076** | Basic, 8.9 M, $0.0011 | 8.5 |
| R402 | RLIM, ambient jack supply | 100 Ω 1206, C17901 | REQUIRED | SN-03: 0.118 W with the jack shorted, 0.47 of 0.25 W (≤ 0.5). 0805 (0.125 W) is 0.94 | stay; a larger value drops too much under the SHT40 heater | Basic | 0 |
| R301 | RTAP, tap series resistor | 1 Ω 1206, C17928 | REQUIRED | LP-08: 0.067 W at the full buck load, 0.27 of 0.25 W; pulse energy while the fuse melts 0.25 (≤ 0.8) of the 1206's assumed 0.5 J | stay | Basic | 0 |
| R1016 ("R16" of Light Output) | RS, LED sink shunt | 1 Ω 1 % 1206, C17928 | CHOICE | FP-07: 0.029 W, 0.12 of 0.25 W (≤ 0.5). 0805 would be 0.23, 0603 0.29. Both listings give ±200 ppm/K for 1206 and 0805, ±400 for 0603 | 0805 C25271 (1 Ω 1 % 0.125 W) | Basic, 300 k, $0.0051 | 3.8 |
| R916 ("R16" of Servo Rail) | RPB, servo bus pull-up | 1.2 kΩ 1206, C17891 | REQUIRED | FP-12: 0.116 W with pin 2 (14.95 V) on pin 4, 0.46 of 0.25 W (≤ 0.5). 0805 is 0.93. A higher value fails the edge: 2.4 kΩ gives 302 ns (limit 250 ns), 1.5 kΩ 223 ns but still needs a 1206 (0.37) | stay; decision D4 removes its Extended fee | Extended, 67 k | 0 |
| R310 | RCS, case bond bleed | 1 MΩ 1206, C17927 | CHOICE | LP-13: voltage rating 200 V / 131 V = 1.5 (≥ 1). 0805 (150 V, C17514) gives 1.14; 0603 (75 V) fails | 0805 C17514, or 0402 together with D3 | Basic | 3.8 |
| R1601 R1602 R1701 R1702 | RSA, RSB stepper sense | 100 mΩ 0.5 W 0805, C2929805 | REQUIRED | ST-04: 0.121 W at 1.1 A, 0.24 of 0.5 W; already the small high-power type | stay | Extended | 0 |
| R201 R217 | input shunts | 5 mΩ 3 W 2512 | REQUIRED | IP-13 shunt power and temperature | stay | Extended | 0 |

### Diodes, LEDs, fuses, inductors

| Refs | Role | Part, package now | Class | Governing number | Proposal | JLC | mm² saved |
|---|---|---|---|---|---|---|---|
| D1101 D1201 D1301 D1401 D1501 | DZ1, SENSE clamp | 3.3 V 500 mW SOD-123, C19077421 | CHOICE | PO-11: 20 mW in the fault, 0.04 of 0.5 W (≤ 0.8). A 200 mW SOD-323 would be 0.10. Leakage (25 µA at 1 V) is in PO-04 | SOD-323 BZT52C3V3S C19077437 (3.1–3.5 V, 5 µA at 1 V) | Preferred, 362 k, $0.0194 | 5 × 3.8 |
| D1601 D1701 D1802 | DH, DT, logic-input clamps | 6.2 V 500 mW SOD-123, C22395555 | CHOICE | ST-07 / FN-05: 9 mW, 0.019 of 0.5 W. Leakage 5 µA at 4 V sets the high level | SOD-323 BZT52C6V2S C19077442 (5.8–6.6 V, 3 µA; test voltage not in the listing) | Preferred, 34 k, $0.0126 | 3 × 3.8 |
| D302 | DQG, QUSB gate clamp | 8.2 V 500 mW SOD-123, C22395557 | CHOICE | LP-05: 2.6 mA at the TVS clamp | SOD-323 BZT52C8V2S C22375294 (7.7–8.7 V) | Preferred, 384 k, $0.0127 | 3.8 |
| D301 | DTAP, tap OR diode | M7 SMA, C95872 | CHOICE | LP-14: 0.26 A, 0.26 of 1 A; its leakage sets the QUSB gate (LP-05, 2.05 V against 2 V) | SOD-123FL 1N4007W C18199088 (1 A, 1 kV, 2 µA, 30 A surge) | Preferred, 2.8 M, $0.0091 | about 12 |
| D1801 | DOUT, fan output clamp | SS14 SMA, C2480 | CHOICE | FN-05: 0.62 A, 0.62 of 1 A (≤ 0.8); clamp / VRRM 0.65 | SOD-123 B5819W C8598 (1 A, 40 V) | Basic, 1.6 M, $0.0237 | about 12 |
| D902 | DOUT, Flat Panel pin 2 clamp | SS34 SMA, C8678 | REQUIRED | FP-17: 24 A strike peak / 80 A IFSM 0.30 (≤ 0.8) needs ≥ 30 A surge; B5819W has 9 A | stay | Basic | 0 |
| D201 D202 | input TVS | SMCJ16A, SMCJ20CA, SMC | REQUIRED | 1.5 kW pulse rating (IP-11, IP-19) | stay | Extended | 0 |
| D1901 D1903 | status and power LED, green | KT-0805G 0805, C2297 | REQUIRED by cost | The 0603 green KT-0603G (C12624) is Extended: a new fee line | stay | Basic | 0 |
| D1902 | status LED, red | KT-0603R 0603, C2286 | REQUIRED | No Basic 0402 LED | stay | Basic | 0 |
| L801 L802 | FBVDD, FBREF ferrites | 600 Ω 0603, C1002 | REQUIRED by cost | MC-01: 30 mA of 200 mA. The 0402 type (C14182) is Extended, 100 mA, 0.9 Ω, 1.4 k in stock | stay | Basic | 0 |
| F301, F302 | tap fuse, USB PTC | 1206 | REQUIRED | LP-08 fuse I²t and the PTC hold current are built on these parts' datasheets | stay | Extended | 0 |
| L301 | buck inductor | 15 µH 6 A, 11.6 × 10 mm | REQUIRED | LP-11 saturation and RMS; shared part (#152) | stay | Extended | 0 |

## 2. Safe to change now (done in the schematic source)

Same value, same voltage rating or a rating far above the need, same calc checks, no new Extended line.

1. **19 × 100 nF 50 V 0805 → 0402 C307331**: C203, C204, C208, C209, C210, C211, C303, C701, C906, C1101, C1201,
   C1301, C1401, C1501, C1602, C1603, C1702, C1703, C1801. Same 50 V X7R rating. A 0402 keeps less capacitance at
   12–16 V than an 0805 (no datasheet figure in the repo); no check uses the capacitance of these parts, only the
   rating. The part is already used at 12 V on the board (CVCP at the TMC2209, CVS on Light Output).
2. **C911 → 0402 C1525** (100 nF 16 V): a 3.3 V decoupler, 16 V / 3.47 V = 4.6.
3. **R1024 → 0402 C25076** (100 Ω): 0.3 mW in a 62.5 mW part.
4. **C1011 → 0603 C1623** (470 nF 25 V X7R): new Basic BOM line; 0.15 V across it.

Effect: about 105 mm² of courtyard freed, about 0.13 USD per board, one Basic line added (C1623). C49678 stays in the
BOM for C201 only.

## 3. Possible, needs MartinLaza's decision

- **D1. Output capacitors C1103–C1503 (10 nF) → 0402 C15195.** Passes every written check (same 50 V, same 10 nF);
  saves 23 mm². Left open because they are the first part an ESD strike on an output pin meets, and an 0805 of the
  same rating normally has the thicker dielectric. The BTS7008 body diode and clamp conduct beside them. My
  recommendation: change them; the same 0402 part already sits on the home and tach inputs.
- **D2. R310 (1 MΩ) 1206 → 0805 C17514.** 150 V rating against 131 V, ratio 1.14 (limit 1). Saves 3.8 mm². Little
  gain; better decided together with D3.
- **D3. Case-bond capacitor C308.** Two ways down from the 1206:
  (a) 10 nF 500 V 0805 C106840 (Yageo, Extended, 92 k in stock): 500 V / 131 V = 3.8, same fee as today;
  (b) 100 nF 50 V 0402 C307331: the strike leaves 13 V (25 V for a 15 kV air discharge), 50 V / 13 V = 3.8, R310
  becomes the 0402 1 MΩ C26083 already in the BOM, and **the Extended fee of C107192 (3.07 USD per order) goes**.
  The price of (b): the bond then withstands only 50 V DC between case and GND instead of 1 kV, and couples ten
  times more low-frequency current. For a 12 V box that is usually fine; it is a design decision, not a package swap.
- **D4. R916 (1.2 kΩ 1206, Extended).** It cannot shrink. Two 2.4 kΩ 0805 in parallel (C17526, Basic, 219 k) give
  the same 1.2 kΩ at 0.058 W each (0.46 of 0.125 W) and remove the 3.07 USD fee, at the cost of one more part and
  about 2.7 mm². No Basic 1.2 kΩ or 1.5 kΩ 1206 exists (C17891, C88612, C26030 are all Extended).
- **D5. R1016 (1 Ω shunt) 1206 → 0805 C25271.** 0.23 of rated power (limit 0.5), same ±200 ppm/K. Saves 3.8 mm².
  The 1206 runs cooler, so the LED current drifts less after switch-on; firmware calibrates per board. Your call.
- **D6. C1604, C1704 (TMC2209 5VOUT) 2.2 µF 0805 → 4.7 µF 16 V 0603 C19666.** A value change inside the datasheet's
  2.2–4.7 µF; the part is in the BOM. Saves 4.4 mm².
- **D7. C205 (CTIMER) 0805 → 0603 C1623.** Saves 2.2 mm². The fault time feeds the hot-swap SOA margin and the
  "90 % left at 4 V" assumption was written for the 0805. I would leave it.
- **D8. Zeners SOD-123 → SOD-323** (D1101–D1501, D1601, D1701, D1802, D302; 9 parts, 34 mm²). Power is no issue
  (≤ 0.1 of 200 mW). Needs the SOD-323 datasheets in `hw/datasheets` for the leakage and tolerance numbers the
  calcs use (the 6.2 V and 8.2 V types are ±6 %, today's parts ±5 %), and each needs a second source. C19077442
  has only 34 k in stock.
- **D9. D1801 SS14 SMA → B5819W SOD-123 (C8598, Basic)** and **D301 M7 SMA → 1N4007W SOD-123FL (C18199088,
  Preferred)**. About 12 mm² each. Both need the datasheet read into the calc first (forward voltage for LP-02,
  leakage for LP-05, surge for the fuse-melt case).

## 4. Must stay

C201 (ESD on the input, until a 0402 bias curve is on file), C202, C302, C305, C704, C910, C1804, C801, C1102–C1502
(a 0402 would be Extended), all electrolytics, R402, R301, R916 (size), the stepper sense resistors, the 2512 shunts,
D902, D201, D202, the LEDs and ferrites (smaller ones are Extended), F301, F302, L301.

## 5. Footprint swaps on the hand board

**Done 2026-11-29 on MartinLaza's go-ahead** with `hw/tools/tidy/package_audit_sync.py`: the 22 footprints were
swapped in place (same position and rotation, texts kept), and each track or via that ended on an old pad got a short
stub to the new pad centre (56 stubs, same net and width). Zones refilled. Board and schematic agree on all 326
parts and 1021 pads. DRC before → after: unconnected 3 → 3 (the same three), no new clearance error, courtyard
overlaps 25 → 22; the reference texts of C209 and C210 now sit on their own pads (cosmetic).

The swapped references:

- 0805 → `Capacitor_SMD:C_0402_1005Metric` (20): C203, C204, C208, C209, C210, C211, C303, C701, C906, C911, C1101,
  C1201, C1301, C1401, C1501, C1602, C1603, C1702, C1703, C1801
- 0805 → `Capacitor_SMD:C_0603_1608Metric` (1): C1011
- 1206 → `Resistor_SMD:R_0402_1005Metric` (1): R1024

C209, C210, C211, C911 and C1011 are among the parts still to be placed or moved, so they can go down in the new size
directly.

## 6. Decisions of 2026-11-29 and what was done

| Item | Decision (MartinLaza) | Done |
|---|---|---|
| D1 | output capacitors to 0402 | C1103, C1203, C1303, C1403, C1503 → C15195 (10 nF 50 V 0402) |
| D2 + D3 | case bond as 100 nF 50 V 0402 | C308 → C307331, R310 → C26083 (1 MΩ 0402). LP-13: 13 V left by a strike, rating ratio 3.8 (≥ 2). The Extended C107192 is no longer used |
| D4 | two 2.4 kΩ 0805 instead of the 1.2 kΩ 1206 | R916 → 2.4 kΩ 0805 (C17526, Basic), new R920 the same in parallel (roles RPBA, RPBB). FP-12: each at 0.46 of 0.125 W, edge 197 ns unchanged. The Extended C17891 is no longer used |
| D5, D6, D7 | keep | R1016 1206, C1604 / C1704 2.2 µF 0805, C205 0805 unchanged |
| D8 | zeners to SOD-323 where the checks pass | D1101–D1501 → BZT52C3V3S (C19077437): 3.1–3.5 V, 5 µA at 1 V, 0.10 of 200 mW in the fault, SENSE error from leakage 0.8 % (was 3.9 %). D1601, D1701, D1802 → BZT52C6V2S (C19077442): 5.8–6.6 V, 3 µA at 4 V, pin at 6.6 V against 7.22 V, high level 3.16 V. **D302 stays SOD-123:** the 8.2 V SOD-323 part gives its leakage at 5 V, and VBUS reaches 5.25 V (LP-05) |
| D9 | both diodes to SOD-123 if the checks pass | D1801 → B5819W SOD-123 (C8598, Basic): 40 V, 1 A, same FN-05 numbers. **D301 stays M7 in SMA:** the 1N4007W leaks 200 µA at 125 °C against the M7's 50 µA, which lifts the QUSB gate to 2.6 V and leaves 0.34 V of the 2 V the check asks (LP-05) |

Datasheets added: `hw/datasheets/hongjiacheng-bzt52c-s-series-datasheet.pdf` (Rev 2.2) and
`hw/datasheets/cj-b5817w-5819w-datasheet.pdf` (D, Mar 2015), both from the JLCPCB parts library on 2026-11-29.
Second sources listed: C188195 (3.3 V) and C2932767 (6.2 V), both Extended and only needed if the Preferred part runs
out. C19077442 had 34 k in stock.

Checks after the second batch: 637 tests pass, schcheck 0 violations, ERC 105 violations all excluded.

Hand board (same tool, second run): 17 footprints swapped in place and R920 added. Board and schematic agree on 327
parts and 1023 pads; DRC unconnected 3 → 3 (the same three), no new clearance or short, courtyard overlaps 22 → 19.
What moved besides the footprints themselves:
- D1201 0.45 mm up, D1301 0.10 mm down, D1701 0.20 mm up: a track or via runs between the old SOD-123 pads
  (`/DEN_BASE` under D1201, `/HOME1` beside D1301, a GND track and via under D1701).
- C308's pad 1 reaches the 0.8 mm `CASE` track with a 0.5 mm stub.
- R920 sits at (128.55, 114.80), in line with R916, turned 180°. Its `Net-(Q901-D)` pad joins R916.2 with a 0.2 mm
  track; `+3V3` runs from R920.1 over the top of both resistors (y = 113.75) to R916.1, 0.2 mm wide. Move it if
  you prefer another place.

Still in `hw/parts.toml` but no longer on the board (left in so nothing else changes; `jlc_stock.py` keeps checking
them until they are removed): C1710, C17927, C107192, C344191, C17891, C88612, C2480, C19077421, C353528,
C22395555, C151818.

Not updated: the generated board `hw/base_unit/base_unit.kicad_pcb` places only RPBA (R916); R920 is off board there.
