# REQ-PO: Power Output channel block contract

Status: **REVIEW** (schematic frozen at G2 #128, 2026-10-28) · Owner: MartinLaza · Created 2026-10-25 · Issue #28

The contract for one Power Output channel sheet (`power_output.kicad_sch`), written before the circuit (SCH-CAL-01). The same sheet is instantiated once per channel; the four Dew Channels reuse the switch stage but get their own contract. Terms follow [`GLOSSARY.md`](../../GLOSSARY.md). Checks are listed in [TRACE-PO](TRACE-PO.md); the numbers live in `hw/calc/power_output.py`.

**SHALL** is mandatory. **Check**: **CALC** is an assertion in the calculations, **CI** a script or ERC, **HR** human review at the design-note approval.

## Decided inputs

- Switch: Infineon BTS7008-1EPP, with the BTS7004-1EPP as the footprint- and pin-compatible fallback ([ADR 0007](../adr/0007-single-channel-bts7008-1epp-for-all-switched-outputs.md)).
- Current sense is indicative; firmware does the overcurrent trip: fast 1.5× rating for 10 ms, slow 1.1× for 2 s ([#33](https://github.com/xlazam01/Upbox/issues/33)).
- One DEN line per board; every IN has a bias resistor, pull-down by default, pull-up to +3V3 on the Base Unit's 5 A Host Output (J6), so the Host boots with the box (#33, #125).
- The supply comes from the input protection: 11–15 V window, over-voltage cutoff about 15.5 V, SMCJ16A clamp (26.0 V; SMCJ15A at 24.4 V until #150) ([#32](https://github.com/xlazam01/Upbox/issues/32)).
- Derating counts the 28 V absolute maximum of VS as the switch's rated voltage; transients up to the TVS clamp must stay below it (decision 2 on #28).
- Maximum ambient inside the box is taken as **50 °C** until the system requirements fix it (decision 3 on #28, REQ-SCH open point 2).
- **Port contract (decided 2026-10-28 on #148, review STRICT2-01 / STRICT2-03, triage B1/B2):** every Power Output is a generic 12 V port for an unknown third-party device (Host mini PC, USB hub, cooled camera, rotator, filter wheel, focuser). The port promises its rated current and per-port short and overcurrent protection, and nothing else about the load is modelled. The BTS7008-1EPP stays on every output, and its capacitive turn-on is an accepted risk. Its output rises at a fixed 0.16–0.39 V/µs and latches off at IL(OVL0) ≥ 57 A (Rev 1.11 p27, p33–35). A device with large input capacitance and no inrush limiting of its own can trip the port at turn-on. The port then latches off, damages nothing and reports a fault on `SENSE`. The current-limiting alternatives are in [capacitive-load-output-switch.md](../research/capacitive-load-output-switch.md) and are not adopted.

## Interface

| Label | Direction | Meaning |
|---|---|---|
| `IN` | input | Switch on (high, 3.3 V logic from the MCU) |
| `DEN` | input | Diagnosis enable; shared by all channels of a board |
| `IN_BIAS` | input | Far end of the IN bias resistor: the root ties it to `GND` (off at power-up) or `+3V3` (on at power-up) per instance |
| `SENSE` | output | Current-sense voltage to an MCU ADC input |
| `OUT` | output | Switched 12 V to the Power Output connector |
| `+12V_IN`, `GND` | system rails | Supply and ground |

## Requirements

| ID | Summary | Requirement | Check |
|---|---|---|---|
| PO-01 | Carries 6 A continuous at 50 °C ambient, so one sheet serves the 6 A and the 3 A outputs. | The channel SHALL carry 6 A continuous at the maximum ambient, so one sheet serves both the 6 A and the 3 A Power Outputs. | CALC |
| PO-02 | Works from +12V_IN at 11–15.5 V and survives transients up to the input TVS clamp. | The channel SHALL operate from `+12V_IN` between 11 V and 15.5 V and SHALL survive transients up to the input TVS clamp voltage. | CALC |
| PO-03 | Overload or short on OUT switches the channel off and keeps it off until firmware resets it; no retry. | An overload or short on `OUT` SHALL switch the channel off and keep it off until firmware resets it, with no automatic retry (SCH-ELE-03, ADR 0007). | HR (part choice) |
| PO-04 | SENSE is proportional to load current from 0 to 9 A, inside the ADC range, for both switch variants. | `SENSE` SHALL be proportional to the load current from 0 A to at least 9 A (1.5× of 6 A, the fast firmware trip), within the ADC range and below the clamp at all of the BTS7008-1EPP and BTS7004-1EPP sense ratios. | CALC |
| PO-05 | A latched fault drives SENSE above anything a 9 A load can give, so firmware tells a fault from a load. | A latched fault SHALL drive `SENSE` above any value a load of up to 9 A can produce, so firmware can tell a fault from a load. | CALC |
| PO-06 | SENSE stays below the ADC pin's absolute maximum in every state, fault current included. | `SENSE` SHALL stay below the ADC pin's absolute maximum (FT_a / FT_ea: VDD + 4.0 V, DS13560) in every state, including the fault current, so the ADC input needs no further protection; the injected current is checked in REQ-MCU (MC-08). | CALC |
| PO-07 | IN_BIAS at +3V3 turns the channel on with the MCU pin floating; IN_BIAS at GND keeps it off. | With `IN_BIAS` at `+3V3` and the MCU pin high-impedance, `IN` SHALL be above the switch's maximum input threshold with margin; with `IN_BIAS` at `GND` the channel SHALL stay off. | CALC |
| PO-08 | DEN has its own series resistor on each sheet, so one MCU pin drives the DEN of every channel. | `DEN` SHALL go through its own series resistor on each sheet, so one MCU pin can drive the DEN of every channel on a board. | HR |
| PO-09 | The BTS7004-1EPP fits unchanged; only the firmware sense-ratio constant differs. | The footprint and every passive SHALL serve the BTS7004-1EPP unchanged; only the firmware sense-ratio constant differs. | CALC (sense range for both) + HR (footprint) |
| PO-10 | Switch junction below 120 °C at 50 °C ambient at the RthJA target, at 6 A DC and 3 A PWM. | The switch junction SHALL stay below 0.8 × TJ max (120 °C) at the maximum ambient at the per-switch RthJA target of the thermal path (#80 rule 2 as restated in #116: 70 K/W), for 6 A DC and for 3 A PWM at 100 Hz. | CALC |
| PO-11 | Every part meets the SCH-ELE-01 derating at 50 °C ambient. | Every part SHALL meet the SCH-ELE-01 derating at the maximum ambient: ceramic capacitors rated ≥ 2× working voltage, resistors ≤ 50 % of rated power, semiconductors ≤ 80 % of rated voltage and current. | CALC |
| PO-12 | External parts follow the BTS7008-1EPP application circuit; deviations listed with reasons. | The external components SHALL follow the datasheet application circuit (BTS7008-1EPP Rev 1.11, Figure 37 p50, Table 22 p51); every deviation from the suggested values SHALL be listed with its reason in the design note. | HR (SCH-CAL-04) |
| PO-13 | Every part in hw/parts.toml with a stocked LCSC number; each Extended part names a stocked alternative. | Every part SHALL be in `hw/parts.toml` with an LCSC number in stock; Basic parts are preferred, and every Extended part SHALL name a stocked alternative (ADR 0005). | CI |
| PO-14 | OUT withstands an IEC 61000-4-2 level 4 strike with the datasheet output capacitor and no added part. | OUT SHALL withstand an IEC 61000-4-2 level 4 strike at the connector (#81) with the Table 22 output capacitor and no added part. | CALC |
| PO-15 | The user documentation states each output's port contract and what a device needs to start reliably. | The user documentation SHALL state, for every Power Output, its rated current, its short and overcurrent behaviour (latch-off, fault reported), and the device expectation for a reliable turn-on: inrush limiting of its own, or about 150 µF or less of input capacitance on a low-resistance cable (#148). | HR (CONN output port guidance) |

## Application circuit and deviations

Topology from Figure 37 (p50): `IS → RSENSE to GND → RIS_PROT → DZ1 to GND → RADC → ADC`, with CSENSE at the ADC end; CVS from VS to GND; CVSGND from VS to the device GND pin, which reaches GND through RGND; COUT and RPD on OUT. ROL and T1 (open load in OFF with pull-up) and DZ2 (board TVS, part of the input protection) are not used.

| Part | Table 22 | This design | Reason |
|---|---|---|---|
| RSENSE | 1.2 kΩ | 1.5 kΩ | Basic part (1.2 kΩ 0402 is Extended); 1.5 kΩ gives more ADC resolution at 3.3 V and still meets PO-04 to PO-06 |
| RIS_PROT | 4.7 kΩ, tuned to the MCU | 470 Ω | Keeps RSENSE within 50 % power in 0402 at the 10 mA fault current; the zener takes the rest |
| DZ1 | 7 V | 3.3 V, BZT52C3V3S in SOD-323 (C19077437, Preferred; package audit 2026-11-29, D8; MMSZ5226B in SOD-123 before) | Clamps to the 3.3 V ADC range (PO-06) instead of a 5 V MCU. Its 5 µA leakage at 1 V takes under 1 % from SENSE at the fast trip, inside the BTS7008's own ±4.3 % kILIS (PO-04) |
| CSENSE | 220 pF | 220 pF X7R | Basic part; (RADC + RIS_PROT) × CSENSE stays above 1 µs at the tolerance limits |
| IN bias | not shown | 4.7 kΩ to `IN_BIAS` | Power-up default from #33 (PO-07). 4.7 kΩ (was 10 kΩ) keeps IN under 0.55 V against the pull-up the ROM bootloader puts on some pins (PB10), so no output switches on during a firmware update (review 2026-11-29) |

## Open points

1. Maximum ambient (50 °C) is an assumption; when the system requirements fix it, the thermal and derating checks re-run with the new value.
2. The exposed pad is VS (12 V). Coupling it to the extrusion needs an insulating interface; that belongs to the thermal-path work, not this sheet.
3. The 3.3 V rail tolerance now comes from REQ-LP (3.22–3.42 V, asserted by LP-01). VDDA, the ADC resolution and the pin limit come from REQ-MCU and DS13560.
4. ~~The SMCJ15A clamp voltage comes from the input-protection decision (#32).~~ Closed by REQ-IP: the Brightking SMCJ15A datasheet gives VC = 24.4 V, the value used here (check IP-11). Since #150 the part is the SMCJ16A, VC = 26.0 V.
5. Passive ratings come from the JLCPCB/LCSC listings, not manufacturer datasheets.
6. **Capacitive turn-on: bring-up test (#148, triage B1/B2).** The turn-on peak is about C × dV/dt, limited by the loop resistance. The loop is the cable, the contacts, the device's capacitor ESR and the box's own bulk on `+12V_IN` (CBULK 470 µF plus about 20 µF of ceramics). A rough model at 0.39 V/µs, without inductance, gave these peaks:
   - Device side alone at 13.5 V: 220 µF trips below about 0.1 Ω of loop resistance, and above about 0.24 Ω no load can reach 57 A.
   - With the box bulk as the source (LM5069 at 20 A, CBULK ESR assumed 0.05–0.3 Ω): 50–160 A for 220 µF–2.2 mF, and `+12V_IN` dips to about 2–10 V for well under 1 ms.

   On the user's own mini PC, camera and USB hub, each on a BTS7008 port, at power-up (Host Output) and at a firmware turn-on with the Host running on J6:
   - Scope `+12V_IN`, `+3V3` and NRST.
   - Record the port peak current (trip or not) and the depth and length of the rail dip.
   - Record whether the Host, the other ports or the logic power drop out.

   If the dip resets anything, add bulk capacitance on `+12V_IN` before the layout freezes.
