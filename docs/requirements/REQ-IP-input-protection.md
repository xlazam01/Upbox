# REQ-IP: Input protection and monitoring block contract

Status: **DRAFT** · Owner: MartinLaza · Created 2026-10-25 · Issue #32

The contract for the input stage of the Base Unit (`input_protection.kicad_sch`), written before the circuit (SCH-CAL-01). It takes the 12 V input from the XT60 and hands the protected rail to every other block. Terms follow [`GLOSSARY.md`](../../GLOSSARY.md). Checks are listed in [TRACE-IP](TRACE-IP.md); the numbers live in `hw/calc/input_protection.py`.

**SHALL** is mandatory. **Check**: **CALC** is an assertion in the calculations, **CI** a script or ERC, **HR** human review at the design-note approval.

## Decided inputs

- Chain from the #32 resolution, with the OV cut-off from #123: SMCJ20CA at the input → LM74800-Q1 ideal diode and OV cut-off (back-to-back FETs, common drain) → SMCJ15A → shared 2.5 mΩ shunt → LM5069-2 hot-swap → `+12V_IN`, with the INA226 on the same shunt ([#32](https://github.com/xlazam01/Upbox/issues/32), [#123](https://github.com/xlazam01/Upbox/issues/123)).
- **Sustained overvoltage (decided 2026-10-27 on #123, review STRICT-01):** the box survives a sustained input up to **20 V** (19.5 V laptop bricks) indefinitely, with the outputs off. Above 20 V the input TVS fails short and the fuse in the supply cable clears it; the user documentation says so.
- **No backstop fuse** in the box (decided 2026-10-25 on PR #55, for box heat): the LM5069 current limit and circuit breaker, the MCU-held latch and the firmware trip protect the box. The supply cable must be fused at the battery or power supply; the user documentation says so.
- Input rating 15 A, window 11–15 V. Firmware warns at 11 A and latches off above 11.5 A for 2 s (decided on #29, 2026-10-25).
- The overcurrent latch is made by the MCU: it holds UVLO low through a small transistor until the Host clears it. With the MCU down, the LM5069-2 falls back to auto-retry (#32).
- The Host Output (J6, 5 A) is on at power-up (#33, #125), so the hot-swap starts into that load. The start-up check keeps #33's 6.6 A, the 1.1× slow trip of a 6 A output, as margin over the Host Output's 5.5 A.
- **Host input capacitance (decided 2026-10-28 on #124, review STRICT-02):** the hot-swap starts a Host with up to **2.2 mF** of input capacitance on the Host Output. The output stays on at power-up with its `IN_BIAS` on `+3V3`, so the Host charges with the rail. Triage decision A2 (gate the output from `HSWAP_PGD`) was **dropped**: the BTS7008 would then turn on at up to 0.39 V/µs into the Host. Above about 75 µF the rail sag would drop PGD and switch the output off again, and above about 100 µF its overload detection (57 A min) would latch it off. The user documentation states the 2.2 mF.
- **Power-up load start voltage `V_ON_LOAD` = 4 V: accepted assumption (decided 2026-10-28 on #148, review STRICT2-01, triage B1/B2).** IP-06 assumes the Host Output conducts from a 4 V rail and the Host capacitance then rides up with the rail. The BTS7008 is characterised only from VS = 6 V, so the start below that is not proven by the datasheet. The risk is accepted: a failed start latches the Host Output off and damages nothing. It is checked at bring-up (REQ-PO open point 6). The current-limiting alternatives are in [capacitive-load-output-switch.md](../research/capacitive-load-output-switch.md) and are not adopted.
- The rail bulk capacitance must cover PB-09 (about 330 µF, REQ-PB).
- Maximum ambient inside the box is **50 °C**, as in REQ-PO.

## Interface

| Label | Direction | Meaning |
|---|---|---|
| `VIN_RAW` | input | 12 V from the input connector (XT60) |
| `+12V_IN` | output | Protected rail after the hot-swap FET, to every 12 V block. On the sheet it is the `+12V_IN` power symbol (a system net, SCH-HIE-07), not a hierarchical pin |
| `+12V_TAP` | output | Protected input after the ideal diode and the OV cut-off, before the shunt: feeds the logic power block (#37), which has its own fuse |
| `HSWAP_PGD` | output | Hot-swap power good, open drain pulled up to `+3V3`; high once the rail is up |
| `HSWAP_UVLO_LATCH` | input | MCU output, high holds the hot-swap off (overcurrent latch, firmware thresholds); low or floating lets it run |
| `INA_ALERT` | output | INA226 ALERT, open drain; pulled up to `+3V3` on this sheet |
| `I2C_INT_SDA`, `I2C_INT_SCL` | bidirectional | Internal I²C to the INA226 at address 0x40 (A0 = A1 = GND); pull-ups on the MCU sheet |
| `+3V3`, `GND` | system rails | Logic supply for the INA226 and the PGD pull-up; ground |

## Requirements

| ID | Summary | Requirement | Check |
|---|---|---|---|
| IP-01 | Reversed input up to the highest input voltage: no current into the box, no damage. | A reversed input up to the highest input voltage SHALL draw no current into the box and SHALL not damage it. | CALC |
| IP-02 | Input below the rail (input short, reversal while running): reverse current blocked within 1 µs. | When the input drops below the rail (input short, reversal while running), reverse current SHALL be blocked within 1 µs. | CALC |
| IP-03 | Connects at or below 11.0 V; disconnects by UVLO with positive hysteresis at every tolerance corner. | The hardware SHALL connect at or below 11.0 V and SHALL disconnect by UVLO, never by the controller's own power-on reset, with positive hysteresis at every tolerance corner. | CALC |
| IP-04 | Both OV cut-offs: never trip at or below 14.7 V, trip before the SMCJ15A breaks down, reconnect at or above 13.8 V. | Both hardware over-voltage cutoffs (the LM74800 OV cut-off ahead of `+12V_TAP` and the LM5069 OVLO ahead of `+12V_IN`) SHALL never trip at or below 14.7 V (a full LiFePO4 at 14.6 V plus margin), SHALL trip before the SMCJ15A reaches its minimum breakdown, and SHALL reconnect once the input is back at or above the 13.8 V float level. | CALC |
| IP-05 | Hardware current limit above the 15 A rating and the firmware latch; INA226 reads the whole limited range. | The hardware current limit SHALL sit above the input rating and well above the firmware latch, and the INA226 SHALL read the whole limited current range. | CALC |
| IP-06 | Starts the rail into the Host Output (6.6 A, up to 2.2 mF) at the worst corner, with 50 % fault-time margin. | From plug-in, the hot-swap SHALL bring the rail up with the Host Output, on at power-up, drawing 6.6 A (above its 5.5 A slow trip) and charging up to 2.2 mF of Host input capacitance (#124), at the worst tolerance corner, within the shortest fault time with the datasheet's 50 % margin. | CALC |
| IP-07 | Hot-swap FET inside its derated SOA on a restart into a short and in endless retry with the MCU down. | The hot-swap FET SHALL stay within its safe operating area, derated to its case temperature, when it restarts into a short at the highest input voltage for the longest fault time, and when it retries forever into a short with the MCU down. | CALC |
| IP-08 | MCU holds the stage off from a 3.3 V output through UVLO; with the MCU unpowered the stage runs (auto-retry). | The MCU SHALL be able to hold the hot-swap off from a 3.3 V output through UVLO; with the MCU unpowered, the stage SHALL run (auto-retry). | CALC + HR |
| IP-09 | HSWAP_PGD is a valid 3.3 V logic level for an MCU input. | `HSWAP_PGD` SHALL be a valid 3.3 V logic level for an MCU input. | CALC |
| IP-10 | Input current ±1 % from 3 to 15 A, ±30 mA below 3 A, uncalibrated; bus voltage read before the hot-swap. | The input current SHALL be measured within ±1 % of reading from 3 A to the 15 A rating and within ±30 mA below 3 A, from 25 °C to the maximum ambient, without calibration; the bus voltage SHALL be measured before the hot-swap, so the input is read while the stage is off. | CALC + HR |
| IP-11 | Parts withstand the clamp of their TVS at ≤ 80 % (QRP and QOV ≤ 85 %, #123); SMCJ15A absorbs the cable energy. | Every part SHALL withstand the clamp of the TVS that guards it at ≤ 80 % of its rating: the SMCJ20CA ahead of the OV cut-off, the SMCJ15A behind it. The approved exception is QRP / QOV at the SMCJ20CA clamp (≤ 85 %, #123). The SMCJ15A SHALL absorb the cable energy when the circuit breaker opens. | CALC |
| IP-12 | Input stage draws less than 20 mA at 12 V with every output off. | The input stage SHALL draw less than 20 mA at 12 V with every output off. | CALC |
| IP-13 | Every part meets the SCH-ELE-01 derating at 50 °C ambient and 15 A. | Every part SHALL meet the SCH-ELE-01 derating at the maximum ambient and the 15 A rating: semiconductors ≤ 80 % of rated voltage, current and junction temperature, resistors ≤ 50 % of rated power, ceramic capacitors rated ≥ 2× working voltage, electrolytics ≤ 80 % of rated voltage. | CALC |
| IP-14 | Input path heat at sustained current computed here and used by the power budget (PB-08). | The input path heat at a sustained input current SHALL be computed from the datasheets of this block and used by the power budget (REQ-PB PB-08). | CALC (in REQ-PB) |
| IP-15 | External parts follow the LM74800-Q1 and LM5069 application circuits; deviations listed with reasons. | The external components SHALL follow the datasheet application circuits (LM74800-Q1 SNOSD95C Figure 10-1 p19, common drain; LM5069 SNVS452G Figure 27 p17 and Option B p23); every deviation SHALL be listed with its reason in the design note. | HR (SCH-CAL-04) |
| IP-16 | Every part in hw/parts.toml with a stocked LCSC number; each Extended part names a stocked alternative. | Every part SHALL be in `hw/parts.toml` with an LCSC number in stock; Basic parts are preferred, and every Extended part SHALL name a stocked alternative (ADR 0005). | CI |
| IP-17 | CCAP at least 10 × the FETs' input capacitance and charged before the LM5069 insertion delay ends. | The LM74800 charge-pump capacitor SHALL be at least 10× the input capacitance of both FETs at its tolerance and DC-bias corner, and SHALL be charged before the LM5069 insertion delay ends, so the load never runs through the body diodes. | CALC |
| IP-18 | Negative IEC 61000-4-2 level 4 strike on the input stays within 80 % of the LM74800 A pin rating. | A negative IEC 61000-4-2 level 4 strike on the input connector (#81) SHALL stay within 80 % of the ideal-diode controller's A rating, counting CIN alone. | CALC |
| IP-19 | Sustained input up to 20 V leaves the box undamaged with the outputs off. | A sustained input up to 20 V SHALL leave the box undamaged with the outputs off: the input TVS SHALL not conduct, the OV cut-off FET, the controller and the input capacitors SHALL meet SCH-ELE-01 at 20 V, and the SMCJ15A SHALL survive clamping until the cut-off opens (#123). | CALC |

## Application circuit and deviations

Topology: `VIN_RAW (DTVSIN, CIN to GND) → QRP (source to VIN_RAW, drain to the common drain) → QOV (drain to the common drain, source to the rail side) → DTVS, CCATH to GND → +12V_TAP → RSHUNT (Kelvin to UHS VIN/SENSE and to UMON IN+/IN−) → QHS (UHS GATE/OUT, CHS on VIN) → +12V_IN with CBULK`. URP (LM74800-Q1): A and VSNS on `VIN_RAW`, DGATE on QRP, C and VS on the common drain with CVS to GND, CCAP from CAP to VS, HGATE on QOV, OUT on `+12V_TAP`, EN/UVLO on VS (always on), and the OV ladder RSVT1 + RSVT2 over RSVB1 + RSVB2 from SW to GND. Its exposed pad (RTN) stays floating. UHS sets UVLO with RUV1/RUV2, OVLO with ROV1 over ROV2 + ROV3, the power limit with RPWR and the fault timer with CTIMER. QLATCH (gate pulled down by RLATCH) pulls UVLO to GND for `HSWAP_UVLO_LATCH`. RPGD pulls PGD up to `+3V3`, and RALERT pulls the INA226 ALERT up to `+3V3`. UMON VBUS sits on `+12V_TAP`.

The deviations below were approved by MartinLaza on 2026-10-25 (PR #55): the hot-swap FET, the power limit, the hardware OV/UV window with firmware thresholds, the 0.5 % shunt, and dropping the backstop fuse.

| Item | Datasheet / #32 | This design | Reason |
|---|---|---|---|
| Hot-swap FET | IRFS7430 in both positions (#32) | **IPB017N10N5LF** (OptiMOS Linear FET, same D2PAK-7) in the hot-swap position; IRFS7430 stays in the ideal diode | The IRFS7430 SOA at 16 V / 10 ms is about 2.4 A at 25 °C. Even the lowest power limit the LM5069 allows (5 mV sense) puts more than that on it in a restart into a short. The Linear FET carries about 41 A there. #32 asked the spec to check this |
| Power limit | Equation 10: smallest accurate setting | RPWR 47 kΩ (116–189 W at 16.5 V) | Large enough to start into the 6.6 A power-up load without stalling (IP-06); the Linear FET's SOA allows it (IP-07) |
| Fault timer (#124, approved by MartinLaza 2026-10-28 on PR #137) | Equation 13: fault time 50 % above the start time | CTIMER **330 nF 25 V X7R 0603** (C1615, JLCPCB Preferred; alternative C107070) instead of 100 nF 16 V 0402; fault time 9.3–29.6 ms | The start into the 2.2 mF Host takes 4.73 ms at the worst corner: margin 1.97, and 1.5 holds up to about 3.1 mF. The IPB017 SOA at the 29.6 ms longest fault time is 0.61 (IP-07). No Basic 330 nF part is stocked; C1615 is the stocked Preferred one, and it is 0603, a package exception in the sheet note (SCH-PRT-03). Rated 25 V, 6× the 4.16 V timer threshold |
| UV / OV thresholds | #32: OV off ~15.5 / on ~15.0 V, UV off ~10.0 / on ~10.8 V, by the dividers | Hardware window OV off 14.72–16.49 V (nominal 15.6), UV off 9.51–10.20 V, on 9.69–10.66 V. Firmware applies the exact #32 levels through `HSWAP_UVLO_LATCH` | The LM5069 thresholds are ±2 % (UVLO) and ±4 % (OVLO), with a 12–30 µA hysteresis current. No divider meets "never below 14.6 V" and "15.5 ± 0.2 V" together. The INA226 bus reading is good to ±23 mV, so firmware can hold the precise levels. The hardware is the backstop |
| OVLO divider | Option B, R3/R4 | Bottom leg ROV2 + ROV3 (2.0 k + 2.2 k) | Only Basic values. No single E24 value gives a window that passes IP-04 |
| Shunt | 2.5 mΩ 4-terminal 2512, ±1 % (#32) | 2.5 mΩ 2512 **±0.5 %**, 25 ppm/K, 3 W, Kelvin sense by pad layout | No 4-terminal 2.5 mΩ part is stocked at LCSC. ±1 % leaves no room for the INA226 errors in IP-10 |
| Backstop fuse | 20 A MINI blade in a holder (#32) | **none** | Decided 2026-10-25: the fuse and holder made about 0.5 W at the 11.5 A latch and put the box 0.9 K over 50 °C. A shorted hot-swap FET is then covered only by the fuse in the user's supply cable |
| CCAP (#123) | ≥ 10 × (Ciss Q1 + Ciss Q2), Figure 10-1 shows 0.1 µF | 470 nF 50 V X7R 0805 (Basic) | Covers both IRFS7430s (28 nF) at −10 % and DC bias; charges in ≤ 3.2 ms, before the insertion delay ends |
| Input TVS (#123) | SMBJ33CA, bidirectional | **SMCJ20CA**, bidirectional | 20 V standoff for the 20 V survival level; bidirectional so a reversed input does not conduct through it. Its 32.4 V clamp is 0.81 of the IRFS7430's 40 V: approved transient exception (≤ 0.85) on #123 |
| OV threshold (#123) | three-resistor ladder with a battery monitor tap | RSVT1 + RSVT2 (51 k + 1.5 k) over RSVB1 + RSVB2 (2.2 k + 2.2 k), no monitor tap | Only Basic values, no single pair passes IP-04; the INA226 reads the bus voltage. Off 15.17–16.69 V, reconnect from 13.85 V: about 0.01 V of worst-case margin at each end |
| HGATE slew (#123) | R4 100 Ω + CdVdT 10 nF | none | The HGATE source current (39–75 µA) already ramps QOV over milliseconds; the LM5069 does the inrush control for `+12V_IN` |
| EN/UVLO (#123) | ON/OFF input | tied to VS, always on | The LM5069 UVLO and the MCU latch do the on/off control |
| Bulk capacitor | not shown | 470 µF 35 V electrolytic, D10 × 10.2 mm | PB-09 needs about 330 µF; 376 µF at −20 % |
| Latch | Figure 26 shutdown control | 2N7002 on UVLO, 100 kΩ gate pull-down | The MCU-held latch from #32; off when the MCU has no supply |

## Open points

1. **Hot-swap FET swap (approved 2026-10-25):** IPB017N10N5LF replaces the IRFS7430 in the hot-swap position. It adds one Extended part ($3 per order) and about 0.2 W at the latch compared with the IRFS7430.
2. **Hot-swap FET alternative:** the listed alternative (IPB017N10N5, same footprint) has a much smaller linear-mode SOA. No stocked part with a Linear-FET SOA on the D2PAK-7 footprint was found. Falling back to it needs the SOA rechecked at the 19.7 ms longest fault time.
3. **Power-up output gated by PGD: dropped 2026-10-28 (#124, triage A2).** The calc showed that gating moves the Host's input capacitance from the hot-swap start onto the BTS7008 turn-on. At its 0.39 V/µs slew the rail sag drops PGD above about 75 µF. The ungated start with a 330 nF CTIMER covers 2.2 mF.
4. **Shunt alternative:** the ±1 % alternative fails IP-10 by about 0.5 %. With it fitted, the ±1 % needs a one-point calibration in firmware.
5. **Height:** the bulk capacitor is 10.2 mm. Under the Extension Module only 9 mm is free (#40), so it goes outside that area.
6. **Shunt thermal resistance (#80):** 33.3 K/W from the HoCG2512 power curve (3 W to 70 °C, zero at 170 °C), on the recommended large-electrode pads; IP-10 and IP-13 use it.
7. **No fuse in the box:** a shorted QHS together with a short downstream is limited only by the fuse in the user's supply cable. The user documentation names the fuse to fit (20 A at the battery).
8. **Assumptions** (listed in the report): rail ceramics besides the bulk capacitor, input cable inductance, the X7R DC-bias factor, and the voltage at which the power-up load starts to draw (`V_ON_LOAD`, accepted on #148, see the decided inputs). Several FET numbers were read from graphs.
9. Passive ratings come from the JLCPCB/LCSC listings, not manufacturer datasheets.
10. **OV cut-off (#123, decided 2026-10-27):** the LM74800-Q1 replaces the LM74700-Q1 (one Extended part for another, no new fee) and drives a second IRFS7430 as the OV cut-off FET. The SMCJ20CA adds one Extended part (about $0.61 per box at a batch of 5). The input path at the 11.5 A latch drops from 0.98 W to 0.93 W, because the LM74800 regulates at 13.4 mV max instead of 29 mV.
11. **LM74800 footprint (#79):** KiCad's `WSON-12-1EP_3x3mm_P0.5mm_EP1.5x2.5mm` puts the pad rows 2.875 mm apart with 0.875 mm pads; TI's DRR0012E land pattern has 2.78 mm and 0.62 mm. The exposed pad (RTN) must stay unconnected, with no thermal vias to GND.
12. **IP-02 uses the typical DGATE sink current** (2.67 A, no minimum given) for the part of Ciss above the 10 nF test load. That part is 19 ns of the 0.89 µs.
13. **DIY-02 (IRFS7430 as the hot-swap FET, saves $4.04): rejected by MartinLaza 2026-10-28 (#124, #128).** The calc tests it at its best case, with the start gated (no load). For each RPWR from 10 k to 100 k it uses the smallest CTIMER that keeps the start margin. The best pairing, RPWR 68 k with CTIMER 33 nF, puts 16.3 A for 3.0 ms on it in a restart into a short, against 8.2 A of SOA: a **ratio of 1.99 against 0.8** (report line "DIY-02", test `test_diy02_irfs7430_fails_its_soa`). With the start ungated, as now, the fault time is longer still. The IPB017N10N5LF stays in the hot-swap position.
