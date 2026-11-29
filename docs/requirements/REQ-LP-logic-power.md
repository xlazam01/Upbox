# REQ-LP: Logic power and USB interface protection block contract

Status: **REVIEW** (schematic frozen at G2 #128, 2026-10-28) · Owner: MartinLaza · Created 2026-10-25 · Issue #37

The contract for the 3.3 V supply and the USB-C interface protection of the Base Unit (`logic_power.kicad_sch`), written before the circuit (SCH-CAL-01). It powers every 3.3 V part on both boards from the 12 V input or, with no 12 V, from the Host's USB port. The USB-C receptacle itself is chosen at the root (SCH-HIE-04); the analog supply filters for VDDA and VREF+ sit on the MCU sheet with the MCU. Terms follow [`GLOSSARY.md`](../../GLOSSARY.md). Checks are listed in [TRACE-LP](TRACE-LP.md); the numbers live in `hw/calc/logic_power.py`.

**SHALL** is mandatory. **Check**: **CALC** is an assertion in the calculations, **CI** a script or ERC, **HR** human review at the design-note approval.

## Decided inputs

- One TPS560430X buck to 3.3 V. It is fed from the 12 V tap after the ideal diode, before the hot-swap, through a 1 A / 63 V fuse and an M7 silicon rectifier. When there is no 12 V, it is fed from USB VBUS through a USBLC6-2SC6, a 500 mA PTC and a reverse-blocking element ([#37](https://github.com/xlazam01/Upbox/issues/37)).
- 12 V has priority. With 12 V present the box draws essentially nothing from the Host and never drives VBUS (#37).
- USB-only: the whole 3.3 V domain runs, the descriptor declares bMaxPower = **200 mA** (raised from #37's 100 mA on PR #56, 2026-10-26), and every 12 V function reports unavailable (#37).
- One MCU pin senses VBUS. Firmware connects the D+ pull-up only while VBUS is present (#37).
- CC1 and CC2 each have 5.1 kΩ to GND. The shield goes to GND through 1 MΩ ‖ 4.7 nF. The extrusion goes to GND through RCS 1 MΩ ‖ CCS 100 nF 50 V (both 0402; a level 4 strike leaves 13 V on it, LP-13; package audit 2026-11-29, D3) from the solder pad TP `CASE`, wired to a plated screw hole of the back end plate (review 2026-11-29, 1.5; docs/research/case-bond-contact.md). `VBUS_SENSE` has CVB 100 nF at the MCU pin. There is no isolation in v1 (#37).
- The tap sees the input up to the SMCJ16A clamp, 26.0 V (SMCJ15A at 24.4 V until #150) ([REQ-IP](REQ-IP-input-protection.md)).
- Maximum ambient inside the box is **50 °C**, as in REQ-PO.

## Interface

| Label | Direction | Meaning |
|---|---|---|
| `+12V_TAP` | input | Protected input from REQ-IP, after the ideal diode and before the shunt |
| `VBUS_CONN` | input | VBUS pin of the USB-C receptacle |
| `CC1`, `CC2` | bidirectional | CC pins of the receptacle (5.1 kΩ pull-downs on this sheet) |
| `SHIELD` | input | Receptacle shell |
| `DP_CONN`, `DM_CONN` | bidirectional | D+ / D− at the receptacle |
| `USB_DP`, `USB_DM` | bidirectional | D+ / D− to the MCU, behind the USBLC6 |
| `VBUS_SENSE` | output | Divided VBUS to an MCU GPIO; high while a Host supplies VBUS |
| `+3V3` | output | 3.3 V logic rail for both boards. On the sheet it is the `+3V3` power symbol (a system net, SCH-HIE-07), not a hierarchical pin |
| `GND` | system rail | Ground |

## Requirements

| ID | Summary | Requirement | Check |
|---|---|---|---|
| LP-01 | +3V3 within 3.22–3.42 V over tolerance and temperature, inside the MCU's VDD range. | `+3V3` SHALL stay within 3.22–3.42 V over tolerance and temperature, and within the MCU's VDD range. REQ-PO and every other block derate against these limits. | CALC |
| LP-02 | Buck runs from the 12 V tap across the input window and survives the TVS clamp. | The buck SHALL run from the 12 V tap across the whole input window and survive the TVS clamp voltage. | CALC |
| LP-03 | USB only: the buck starts and regulates at the lowest VBUS (4.40 V) at the worst 3.3 V load. | With only USB present, the buck SHALL start and regulate at the lowest VBUS (4.40 V) at the worst 3.3 V load. | CALC |
| LP-04 | USB-only VBUS current computed for the power budget (PB-07). | The USB-only VBUS current SHALL be computed for the power budget (REQ-PB PB-07). | CALC (in REQ-PB) |
| LP-05 | With 12 V present the VBUS switch stays off and the box draws < 0.1 mA from the Host. | With 12 V present, the VBUS switch SHALL stay off, the box SHALL draw less than 0.1 mA from the Host, and every part SHALL withstand the tap voltage. The VBUS switch's gate–source voltage SHALL stay within its rating on any edge of the tap, including a 12 V hot-plug with USB attached and a surge to the TVS clamp. | CALC |
| LP-06 | With no Host attached the box holds VBUS below 0.8 V (USB Type-C vSafe0V). | With no Host attached, the box SHALL hold VBUS below 0.8 V (USB Type-C vSafe0V). | CALC |
| LP-07 | VBUS_SENSE reads high at VBUS ≥ 4.40 V, low with no Host, never above +3V3. | `VBUS_SENSE` SHALL read high at VBUS ≥ 4.40 V, SHALL not exceed the `+3V3` rail at the highest VBUS, and SHALL read low with no Host attached. | CALC |
| LP-08 | Tap fuse carries the buck's full input current, survives plug-in and clears a short on the tap. | The tap fuse SHALL carry the buck's full-rating input current continuously at the maximum ambient, SHALL not open on plug-in, and SHALL interrupt a short on the tap within its rating. | CALC |
| LP-09 | USB-C sink shows Rd ±20 % on both CC pins; the ESD clamp stays off at the highest VBUS. | The USB-C sink SHALL present Rd within ±20 % on both CC pins, and the ESD clamp SHALL not conduct at the highest VBUS. | CALC |
| LP-10 | VBUS PTC holds the worst USB-only current at 50 °C and is rated for VBUS. | The VBUS PTC SHALL hold the worst USB-only current at the maximum ambient and be rated for VBUS. | CALC |
| LP-11 | Inductor ripple 20–60 % at the highest tap voltage, no saturation at the buck's current limit. | The inductor SHALL give a ripple ratio inside the datasheet's 20–60 % band at the highest tap voltage, and SHALL not saturate at the buck's peak current limit. | CALC |
| LP-12 | +3V3 ripple below 1 % at full load. | `+3V3` ripple SHALL stay below 1 % at full load. | CALC |
| LP-13 | Input, output and bootstrap capacitors meet the datasheet minimums, rated ≥ 2 × working voltage. | Input, output and bootstrap capacitors SHALL meet the datasheet minimums and be rated for at least 2× their working voltage. | CALC |
| LP-14 | Every part meets the SCH-ELE-01 derating at 50 °C ambient. | Every part SHALL meet the SCH-ELE-01 derating at the maximum ambient. | CALC |
| LP-15 | External parts follow the TPS560430 application circuit; deviations listed with reasons. | The external components SHALL follow the datasheet application circuit (TPS560430 SLVSE22B Figure 18 and Table 1, p15); every deviation SHALL be listed with its reason in the design note. | HR (SCH-CAL-04) |
| LP-16 | Every part in hw/parts.toml with a stocked LCSC number; each Extended part names a stocked alternative. | Every part SHALL be in `hw/parts.toml` with an LCSC number in stock; Basic parts are preferred, and every Extended part SHALL name a stocked alternative (ADR 0005). | CI |

## Application circuit and deviations

Topology: `+12V_TAP → RTAP → FTAP → DTAP (M7) → BUCK_IN`; `VBUS_CONN → UESD (VBUS pin) → FUSB → QUSB (drain to VBUS, source to BUCK_IN, gate to +12V_TAP through RQG, DQG from gate (anode) to BUCK_IN (cathode)) → BUCK_IN`. `BUCK_IN → UBUCK` with CIN1 ‖ CIN2, EN tied to VIN, CBOOT, LBUCK and COUT, feedback through RFBT/RFBB. `VBUS_CONN → RVB1/RVB2 → VBUS_SENSE`. RCC1 and RCC2 go from CC1/CC2 to GND, and RSH ‖ CSH from SHIELD to GND.

The deviations below were approved by MartinLaza on 2026-10-26 (PR #56), together with the 200 mA bMaxPower.

| Item | Datasheet / #37 | This design | Reason |
|---|---|---|---|
| USB-side reverse blocking | SS14 diode-OR (#37) | **AO3401A P-FET**, gate on `+12V_TAP` through 10 kΩ | An SS14 leaks about 1 mA backwards at 50 °C (0.3 mA at 25 °C, 10 mA at 100 °C). With no Host this lifts VBUS far above vSafe0V and makes `VBUS_SENSE` read high. A bleeder would need about 800 Ω and draw 6 mA from the Host. The P-FET leaks 5 µA at 55 °C. It is already on the Base Unit (#35, #38) and Basic, so it adds no fee. It also drops less than a diode, which helps LP-03 |
| Tap series resistor | not shown (#37) | **RTAP 1 Ω 1206** before the fuse | A tap short at the TVS clamp would push about 130 A through the fuse, beyond its 50 A interrupting rating. 1 Ω limits it to about 22 A, and costs 60 mW at the full buck rating |
| VBUS sense divider | ~100 k / 200 k (#37) | 33 k / 51 k | Keeps the pin at or below `+3V3` at 5.25 V without relying on a 5 V tolerant pin; Basic values; 63 µA from the Host |
| Feedback divider | 51 k / 22.1 k (Table 1) | 51 k / 22 k | Basic values; 3.32 V nominal |
| Inductor (#152, DIY-17, approved 2026-10-28) | 12 µH (Table 1) | **15 µH** Chilisin MHCC10040-150M (C285792), 11.6 × 10 mm, 6 A; was 12 µH 6 × 6 mm (C96951) | The part already on the Servo Rail and Light Output, so one unique Extended part fewer ($0.61/box fee). Ripple ratio 0.34 at the highest tap voltage, inside 0.2–0.6 (LP-11); saturation far above the 1.4 A peak current limit. Larger footprint (#113 floorplan); C285792 stock is 500, three per box |
| Output capacitor | 22 µF 10 V | 22 µF 25 V X5R 0805 | Basic part |
| Tap diode (proposed 2026-10-27, schematic review STRICT-04; awaiting approval) | SS14 diode-OR (#37) | **M7** 1 A 1000 V silicon rectifier, SMA, Basic | On USB alone `+12V_TAP` is undriven and holds QUSB's gate; an SS14 leaking ~1 mA at 50 °C into the tap's 11.4 kΩ divider load lifts the gate to ~3.4 V and the P-FET drops to its body diode. The M7 leaks ≤ 50 µA even at 125 °C (gate ≤ 0.57 V). Costs 0.55 V more drop on the 12 V path (duty 0.35 of 0.95) |
| Input capacitor | 2.2 µF, 2× max input | 2.2 µF 50 V X5R 0805 + 100 nF 50 V | Rated for the tap at the LM74800 OV cut-off (16.71 V max; the LM5069 OVLO sits after the tap, #151 STRICT2-12) with 2× margin |
| QUSB gate clamp (decided by MartinLaza 2026-10-28, schematic review STRICT-12) | none (#37) | **DQG MMSZ5237B 8.2 V zener** (hongjiacheng, C22395557, Preferred, no setup fee, $0.02), anode on the gate, cathode on `BUCK_IN`; alternative onsemi MMSZ5237BT1G | The gate follows the tap through RQG into Ciss (τ ≈ 6.5 µs). The source follows it through RTAP into CIN (τ ≈ 1–2.5 µs, depending on CIN1's DC bias). On a fast tap edge the two drift apart. A 12 V hot-plug is not fast: HGATE turns QOV on at ≤ 75 µA into ≥ 1.44 nF Crss, so the tap rises at ≤ 0.052 V/µs and \|VGS\| stays ≤ 5.6 V. A surge to the TVS clamp (24.4 V then, 26.0 V since #150) from a low input has no such limit: an ideal edge gives 11–13 V, beyond the ±12 V rating. The zener holds VGS between +0.9 V and −8.8 V (VZ max at 50 °C) on any edge. A 9.1 V MMSZ5239B was 0.81 of the rating at 50 °C. A G–S resistor would cut the USB-on drive below LP-05's 2 V margin. Changing RQG only moves the overshoot to the positive side. Its leakage adds about 0.36 V to the gate on USB alone (margin 2.05 V) |

## Open points

1. **USB budget (decided 2026-10-26):** bMaxPower is 200 mA. The worst 3.3 V load (150 mA on `+3V3`) draws about 150 mA from VBUS, inside it; no load shedding is needed in USB-only mode.
2. **MCU-side numbers** (VDD max, VIH, VIL) are assumptions until the MCU block (#36) brings its datasheet.
3. **Buck efficiency** at 3.3 V has no curve in SLVSE22B. 80 % is assumed, as in REQ-PB.
4. **RTAP pulse energy** comes from a typical 1206 thick-film figure (0.5 J at ~1 ms), with no resistor datasheet. The fuse melts with 0.13 J in it.
5. **Alternatives:** TPS560430XF (forced PWM) draws more at light load, which matters in USB-only mode. The PTC and fuse alternatives have only listing ratings.
6. Passive ratings come from the JLCPCB/LCSC listings, not manufacturer datasheets.
7. **DQG datasheet:** the fitted hongjiacheng MMSZ5237B's own datasheet is not stored (LCSC blocks scripted downloads). LP-05 uses the onsemi MMSZ5237BT1G figures (the alternative, same JEDEC 1N5237B limits, which the LCSC listing repeats). Its leakage at 50 °C is assumed to be 5.7× the 25 °C maximum.
