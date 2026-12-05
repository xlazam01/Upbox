# First prototype: BOM split and order (Base Unit v1)

Board of record: `hw/base_unit_hand/base_unit_unlocked.kicad_pcb` (4 layers, 99 × 118 mm, 316 parts with 3 DNP).
Data read on 2026-12-01: JLC class and stock live through `hw/tools/parts/jlc_stock.py`, Mouser stock and prices
on cz.mouser.com (CZK, excl. VAT) in the browser. No cart and no order were touched.

| File | What it is |
|---|---|
| [`bom-split.csv`](bom-split.csv) | One row per reference: block, test stage, route (`jlc` / `hand` / `dnp`), LCSC, JLC class and stock, where to buy, Mouser PN and stock |
| [`jlc/UpBox_BaseUnit_proto_BOM.csv`](jlc/UpBox_BaseUnit_proto_BOM.csv), [`jlc/UpBox_BaseUnit_proto_CPL.csv`](jlc/UpBox_BaseUnit_proto_CPL.csv) | JLC upload files for the assembled subset, made by `python hw/tools/parts/proto_bom.py` from the split |
| [`assembly-plan.md`](assembly-plan.md) | Hand-solder order per block, tools, polarity, isolation points |
| [`test-plan.md`](test-plan.md) | One test stage per block, expected values, pass/fail, results tables |

**Status 2026-12-01: all orders placed by MartinLaza**:
- JLC: PCB ×5 with 2 assembled, $117.44 + shipping.
- LCSC: 16 lines, $63.35.
- Mouser: SHT40-AD1B-R2 ×3.

The JLC order holds a manual placement fix of Q201/Q204 that is not in `jlc/`, and JLC's "Confirm Parts Placement" is on. Watch for JLC's placement email.

## Strategy

- **JLC places the Basic and Preferred parts only**: 250 placements, 53 lines, about 528 joints per board. That
  is every resistor and ceramic capacitor, the Basic diodes, LEDs and SOT-23 FETs (D301, D302, D902, D1801,
  Q203, Q301, Q401, Q1801), the zeners, and the EEPROM U2001 (Preferred).
- **Extended parts JLC also places (user, 2026-12-01: input protection, electrolytics and hard parts, budget about
  $120 with economic shipping), each +$3.09:** R201/R217 shunts, D201 and D202 TVS, F301, F302, U201 LM74800 (WSON
  with exposed pad), the input FETs Q201, Q204 (IRFS7430) and Q202 (IPB017N10N5LF), and the stepper electrolytics C1601/C1614/C1701/C1714. C207 (470 µF, 10 × 10 mm) stays hand
  soldered: JLC places it only with Standard PCBA.
- **J2 (USB-C, C165948) is also placed by JLC (+$3.07).** Its 16 signal pins sit at
  0.5 mm pitch partly under the shell. That is the riskiest joint on the board to do by iron, JLC places it
  reliably, and USB power is what stage S2 starts from.
- **The other 49 parts are soldered by hand, block by block (route `hand`)**: every IC, the D²PAK-7 FETs, the
  shunts, the electrolytics, the inductor, the fuses, the TVS diodes and the crystal. Because none of them is
  fitted at delivery, each block is isolated until its stage.
- **No connectors on the first prototype except USB (J2).** J1, J3–J13, J15 and J16 are left empty (route `dnp`).
  The bench supply, loads, probes and the SWD probe connect through leads soldered to the connector pads (see
  [assembly-plan.md](assembly-plan.md#bench-leads-instead-of-connectors)). J14, J17 and J18 stay empty too.
- **Hand-solder quantities are for 2 boards**, plus spares. JLC assembles all 5, and boards 3–5 stay as passives
  only until the first two have passed.

## Findings from the stock check (act before ordering)

1. **eFuses U701, U902, U1801 are now TPS259470A.** The TPS259470L had 0 at Mouser (26 weeks) and 1 at JLC/LCSC.
   The decision (2026-12-01 review, B1, PR #254, which this branch includes) is **TPS259470ARPWR**: auto-retry,
   same VQFN-HR-10, LCSC C3662799, 9 091 in stock. Firmware must latch through EN: on FLT, drive EN low and keep
   it low. The test plan checks this at S6, S7 and S8.

   Not chosen: TPS259474LRPWR, which has a latch but works as a circuit breaker (Mouser 12 318 in stock, JLC
   C2864845).
2. **Mouser has 0 in stock for eight ICs**: STM32G0B1RCT6 (52 weeks), INA226, LM74800-Q1, LM5069-2, TPS560430X,
   BTS7008-1EPP, BCP56-16 (52 weeks), and the TPS259470L/A above. Buy them from LCSC with the exact MPN; the stock
   below is JLC's figure, and LCSC.com was not checked separately.
   **The STM32 has only 195 at JLC: buy it first.**
3. **Mouser does not carry the Chinese brands** (YXC crystal, Chilisin inductor, Milliohm shunt, FOJAN sense
   resistor, Lelon and DMBJ electrolytics, Amass XT60). Buy these from LCSC with the exact MPN, not a substitute:
   R201 is a sensed shunt, and the calcs use these exact parts. Mouser's bot check blocked the search after about
   30 lookups, so I did not look for Mouser equivalents.
4. **Two Mouser substitutes:** the TVS diodes D201 and D202 are Brightking parts that Mouser does not stock.
   Bourns SMCJ16A and SMCJ20CA have the same SMC package, 1.5 kW rating and standoff. Buy 10 of each: the surge
   tests in S1 can kill one.
5. **Connector stock for the next build** (not ordered now). Mouser on 2026-12-01:
   - 43045-0200: 14 898, 538-43045-0200
   - 43045-0400: 54 324, 538-43045-0400
   - 43045-0600: 24 310, 538-43045-0600
   - JST B3B/B4B-PH: 38 992 / 130 576
   - MJ1-3510-SMT-TR: 5 420, 490-MJ1-3510-SMT-TR
   - SJ1-42534-SMT-TR: only 127, 490-SJ1-42534-SMT-TR
   - RCJ-041: 1 450, 490-RCJ-041

   JLC has 0 of the MJ1-3510, 23 of the SJ1-42534 and 67 of the RCJ-041. The XT60PW-M is LCSC only (C98732).

## Hand-solder order

Quantity = per board × 2 + spares. ICs get 1–2 spares, fine-pitch and EP parts 2, parts that the overload tests
may destroy 1–8 extra.

### Mouser (in stock on 2026-12-01)

| Stage | Refs | Manufacturer PN | Mouser PN | Per board | Order | Unit | Ext. | Mouser stock |
|---|---|---|---|---|---|---|---|---|
| S2, S9 | U301, U401, U501, U601 | ST USBLC6-2SC6 | 511-USBLC6-2SC6 | 4 | 10 | 5.24 Kč | 52.40 Kč | 66 481 |
| S4 | U1901 | TI TCA6416ARTWR | 595-TCA6416ARTWR | 1 | 4 | 51.95 Kč | 207.80 Kč | 119 |
| S4 | U2101 | Sensirion SHT40-AD1F-R2 | 403-SHT40-AD1F-R2 | 1 | 3 | 55.91 Kč | 167.73 Kč | 35 570 |
| S6 | U1601, U1701 | ADI TMC2209-LA-T | 700-TMC2209-LA-T | 2 | **0** | 69.02 Kč | 0 | 8 031 |
| S6, S8 | D904, D1003, D1602, D1702 | Nexperia PESD24VS1UL,315 | 771-PESD24VS1UL315 | 4 | 10 | 4.40 Kč | 44.00 Kč | 20 876 |
| S8 | Q901 | onsemi BSS138LT1G | 863-BSS138LT1G | 1 | 4 | 9.45 Kč | 37.80 Kč | 3 022 |
| S8 | U903 | TI SN74LVC1G126DBVR | 595-SN74LVC1G126DBVR | 1 | 4 | 3.07 Kč | 12.28 Kč | 42 533 |
| S8 | U1003 | TI TLV333IDBVR | 595-TLV333IDBVR | 1 | 3 | 22.64 Kč | 67.92 Kč | 32 073 |
| | | | | | | | **590 Kč** | |

TMC2209 order 0: the user has the chips on hand. Buying them would add 4 × 69.02 Kč.

### LCSC (Mouser 0 in stock, or brand not carried)

| Stage | Refs | Manufacturer PN | LCSC | Per board | Order | Unit | Ext. | JLC stock | Mouser |
|---|---|---|---|---|---|---|---|---|---|
| S1 | U202 | TI LM5069MMX-2/NOPB | C2653582 | 1 | 3 | $3.458 | $10.37 | 1 690 | 0, 26 wk |
| S1 | C207 | DMBJ RVT1V471M1010 | C976030 | 1 | 3 | $0.091 | $0.27 | 31 157 | not carried |
| S2 | U302 | TI TPS560430XDBVR | C524782 | 1 | 3 | $0.530 | $1.59 | 21 841 | 0, 26 wk |
| S2 | L301 | Chilisin MHCC10040-150M-R7 | C285792 | 1 | 3 | $0.468 | $1.40 | **269** | not carried |
| S3 | U801 | ST STM32G0B1RCT6 | C3034735 | 1 | 3 | $7.193 | $21.58 | **195** | 0, 52 wk |
| S3 | Y801 | YXC X32258MOB4SI | C2682775 | 1 | 4 | $0.197 | $0.79 | 335 338 | not carried |
| S4 | U203 | TI INA226AIDGSR | C49851 | 1 | 3 | $0.670 | $2.01 | 54 894 | 0, 26 wk |
| S5 | U1101–U1501 | Infineon BTS7008-1EPP | C534828 | 5 | 11 | $1.715 | $18.87 | 1 105 | 0, 20 wk |
| S6–S8 | U701, U902, U1801 | **TI TPS259470ARPWR** (review B1) | **C3662799** | 3 | 8 | $1.436 | $11.49 | 9 091 | 0, 26 wk |
| S6 | R1601, R1602, R1701, R1702 | FOJAN FBF05FTPR100 | C2929805 | 4 | 12 | $0.020 | $0.24 | 65 823 | not carried |
| S8 | Q1004 | onsemi BCP56-16T1G | C16602 | 1 | 3 | $0.364 | $1.09 | 35 349 | 0, 52 wk |
| | | | | | | | **$69.71** | | |

Prices are the 1-piece JLC price. LCSC.com may set a minimum order of 5–100 pieces on the cheap lines; that adds
cents, not dollars. Shipping is not included.

## Cost estimate

| Item | Cost | Source |
|---|---|---|
| PCB: 4 layers, 99 × 118 mm, 1.6 mm, green, leaded HASL, plugged vias, 1 oz / 0.5 oz, 5 pcs | $32.30 (engineering fee $25.00 + board $7.30) | JLC quote 2026-12-01 |
| Economic PCBA, 62 lines, **5 boards**: setup $8.24, stencil $1.55, components $66.62, Extended fees 10 × $3.09 = $30.90 (Preferred free), SMT $5.23, nitrogen $0.91 | $113.45 | JLC quote 2026-12-01 |
| Economic PCBA, 63 lines incl. the eFuses, **2 of the 5 boards** (the other 3 come bare): setup $8.24, stencil $1.55, components $37.60, Extended fees 11 × $3.09 = $33.99, SMT $2.44, Confirm Parts Placement $0.45, nitrogen $0.86 | $85.14 | JLC quote 2026-12-01 (**the order as set up**) |
| **JLC total, without shipping** | **$117.44** with 2 assembled (the order as set up); $145.75 for 5 assembled without the eFuses | JLC quote 2026-12-01 |
| Shipping options shown for the PCB alone (0.33 kg): Global Standard Direct Line $7.90 (10–12 days, goods ≤ $150), EuroPacket $12.27 (5–9 days), DHL Express $23.21 (2–4 days). The PCBA weight raises these | | JLC quote page |
| Mouser: only U2101 as **SHT40-AD1B-R2** (403-SHT40-AD1B-R2, 3 pcs, same I²C address 0x44, no filter cap; replaces the AD1F for the prototype, user 2026-12-01). LCSC.com sells no genuine Sensirion SHT4x, only clones (Tokmas, Nyfea) without independent test data. Mouser charges 600 Kč FedEx below its free-shipping threshold | 127.65 Kč + shipping | Mouser cart 2026-12-01 |
| LCSC hand-solder parts, 16 lines in the cart 2026-12-01, incl. the former Mouser lines (USBLC6, TCA6416A, BSS138, SN74LVC1G126, TLV333, PESD24VS1UL), at LCSC minimum quantities | $64.49 + $10.81 shipping − $11.95 discount = $63.35 | LCSC cart |

Assembling everything at JLC would also have cost about $114 more in Extended fees: 38 unique Extended lines on
the production BOM come to $116.66, against $3.07 now. The prices of those Extended parts would come on top.

## Regenerating the JLC files

```bash
python hw/tools/parts/proto_bom.py --prices
```

The script exports placement and values from the hand board and its schematic with kicad-cli. It keeps the
`route = jlc` references from `bom-split.csv` and writes `jlc/`. It fails if the split and the board disagree on
a reference or an LCSC code. To move a part between JLC and hand, change its `route` in the CSV and rerun.

**Order settings used on 2026-12-01:** Economic PCBA (on this board JLC offers it only with a green mask; black
forces Standard PCBA), top side, 2 or 5 boards assembled (2 chosen 2026-12-01), tooling holes added by JLC. Vias are plugged, the only
free option on 4 layers (tented is not offered). "Remove Mark" is selected, and it is free. "Confirm Parts Placement" is on ($0.45): JLC engineers check placement and polarity before soldering. Build time: PCB 3 days and assembly 3–4 days at no charge; the 2–3 day option costs $66.20.

**Placement corrections** in [`hw/jlc_cpl_fixes.toml`](../../hw/jlc_cpl_fixes.toml) (read by `proto_bom.py` and `hw/tools/fab/fab.py`, #261), all checked in JLC's 2D preview on 2026-12-01:
- **Rotation, by footprint:** SOT-23 +180°, SOIC-8 +270°, CP_Elec +180°.
- **Rotation, by part:** IRFS7430 (C500543) +180°. IPB017 on the same footprint needs none.
- **Centre:** TO-263-7_TabPin4 moves by −1.875 mm along the lead axis, because KiCad's origin is not the package centre.
- **Hand fix in the 2026-12-01 order:** Q201 and Q204 (IRFS7430) were also moved by hand in JLC's placement viewer
  (MartinLaza), roughly 1–2 mm further toward their leads, so the body sits inside the silkscreen outline. JLC keeps
  that edit in the order; JLC's "Confirm Parts Placement" is on for it, so JLC's engineers also check placement and
  polarity. **Measured on 2026-12-05** with the viewer's coordinate readout: JLC's IRFS7430 model sat 2.0 mm toward
  the tab (its lead tips 2.61 mm inside the pad ends, KiCad's outline 0.625 mm). That is now a `[[centre]]` entry for
  C500543 (−2.0 mm toward the leads), and `jlc/UpBox_BaseUnit_proto_CPL.csv` carries it, so a re-upload needs no hand
  fix. Q202 (IPB017) sits 1.0 mm toward the tab with its whole foot on the pad and stays as exported.

**Before upload, check JLC's placement preview** (final review §5.4) for:
- the polarity of D301, D302, D902, D1801, the zeners D1101–D1501, D1601, D1701, D1802, and the LEDs D1901–D1903;
- the orientation of the SOT-23 parts and of J2.

The CPL uses KiCad's rotation unchanged.
