# REQ-ST: Stepper Channels and motor supply block contract

Status: **REVIEW** (schematic frozen at G2 #128, 2026-10-28) · Owner: MartinLaza · Created 2026-10-26 · Issue #34

The contract for two sheets (SCH-CAL-01):

- `stepper_channel.kicad_sch`: one TMC2209 Stepper Channel with its sense resistors, decoupling and home input. It is instantiated per channel: Focusers 1–2 on the Base Unit, the Rotator on the Extension Module.
- `stepper_supply.kicad_sch`: one TPS259470A eFuse per board that switches and protects the motor rail of that board's channels.

Terms follow [`GLOSSARY.md`](../../GLOSSARY.md). Checks are listed in [TRACE-ST](TRACE-ST.md); the numbers live in `hw/calc/stepper.py`.

**SHALL** is mandatory. **Check**: **CALC** is an assertion in the calculations, **CI** a script or ERC, **HR** human review at the design-note approval.

## Decided inputs

- The driver is a **TMC2209-LA-T** (QFN-28), soldered on the board by JLCPCB, with external sense resistors. The TMC2226-SA-T is the second source: same registers, different footprint (decided on PR #58, 2026-10-26; #34 had the TMC2226 primary). The user's shelf stock of TMC2209 chips serves hand-built boards and spares.
- One single-wire UART bus serves all three drivers, at addresses 0/1/2 strapped by MS1/MS2. The Extension Module's driver joins it over the link. Each board has one shared ENN, and DIAG goes to an MCU EXTI pin (#34, pin map).
- Run current defaults to 0.3 A RMS (MartinLaza, 2026-12-22, [#310](https://github.com/xlazam01/Upbox/issues/310) Q15; it was 0.8 A, and the hardware is still judged at 0.8 A). The maximum follows the TMC2209's 1.4 A RMS guideline (#13 lowered from 1.5 A, decided on PR #58: astronomy steppers run at about 1 A); firmware caps the setting at 1.1 A RMS (ST-13; 1.3 A on PR #58, lowered by #127, review decision A7 / STRICT-05, 2026-10-27) so the driver runs continuously at 0.8 × TJ max. The hold current defaults to 0.24 A RMS, and firmware caps the hold current at 0.33 A RMS, 30 % of the run cap (ST-13, #149, review B3 / STRICT2-02). The hardware is sized for all three channels holding plus short moves, and firmware reduces current on the overtemperature prewarning (#34).
- The motor supply is one TPS259470A per board: 4 A on the Base Unit, 2 A on the Extension Module, off at power-up, latched off on a fault by firmware (EN low on FLT; the part itself only current-limits, and retries 110 ms after a thermal shutdown, SLVSFC9C §7.3.9) and cleared by the Host. EN and FLT go to the I/O expander on the Base Unit, and to an MCU pin (EN) and the TLA2528 (FLT) on the Extension Module (#34, #39).
- The worst-case branch draw is 2.8 A on the Base Unit and 1.4 A on the Extension Module (#34).
- The motor rail is `+12V_IN` up to the OVLO backstop (16.49 V), with transients up to the TVS clamp (26.0 V, SMCJ16A since #150) ([REQ-IP](REQ-IP-input-protection.md)). Logic runs on `+3V3` ([REQ-LP](REQ-LP-logic-power.md)).
- Maximum ambient inside the box is 50 °C, as in REQ-PO.
- Motor moves (decided by MartinLaza on #127, 2026-10-28; [REQ-PB](REQ-PB-power-budget.md) open point 9): the motors never move continuously. Firmware moves one Base Unit motor at a time, for at most 3 minutes per move at the cap, during imaging. Both motors moving continuously at the cap would heat the box to about 61 °C.

## Interface

`stepper_channel` (per channel):

| Label | Direction | Meaning |
|---|---|---|
| `STEP`, `DIR` | input | From MCU timer / GPIO pins |
| `ENN` | input | Shared enable per board, low enables (10 kΩ pull-up on each sheet) |
| `TMC_UART` | bidirectional | Single-wire UART bus (series resistor and pull-up on the MCU sheet) |
| `MS1`, `MS2` | input | UART address straps, tied at the root to `GND` or `+3V3` per instance |
| `DIAG` | output | Stall or driver error to an MCU EXTI pin |
| `HOME` | output | Conditioned home input to an MCU EXTI pin |
| `HOME_CONN` | input | Home switch at the motor connector, switch to GND |
| `OA1`, `OA2`, `OB1`, `OB2` | output | Motor coils to the connector |
| `VMOT` | input | Motor rail from `stepper_supply`. A sheet pin, not a power symbol: it is one board's rail, and SCH-HIE-07 keeps power symbols for system nets |
| `+3V3`, `GND` | system rails | Logic; ground |

`stepper_supply` (per board):

| Label | Direction | Meaning |
|---|---|---|
| `+12V_IN` | system rail | Protected rail (the `+12V_IN` power symbol, SCH-HIE-07) |
| `EN` | input | Turn the motor rail on (high); 100 kΩ pull-down keeps it off at power-up |
| `FLT` | output | Fault, open drain, 10 kΩ pull-up to `+3V3` |
| `VMOT` | output | Motor rail to the board's Stepper Channels |

## Requirements

| ID | Summary | Requirement | Check |
|---|---|---|---|
| ST-01 | Driver and eFuse run across the motor rail range and survive the TVS clamp; driver I/O on +3V3. | Driver and eFuse SHALL run across the motor rail range and survive the TVS clamp, and the driver's I/O supply SHALL be `+3V3`. | CALC |
| ST-02 | Coil current reaches the 1.1 A RMS cap at the low corner and stays within the driver ratings at the high one. | The full-scale coil current SHALL reach the 1.1 A RMS firmware maximum at the low tolerance corner. At the high corner, the 1.1 A setting SHALL stay within the 1.4 A RMS guideline and 80 % of the peak output rating. | CALC |
| ST-03 | Driver junction ≤ 0.8 × TJ max at the 1.1 A cap, below the prewarning at 0.8 A. | The driver junction SHALL stay at or below 0.8 × TJ max running continuously at the 1.1 A cap, and below the overtemperature prewarning at 0.8 A and holding at 30 % of 1.1 A. Firmware still acts on the prewarning (#34). | CALC + HR |
| ST-04 | Sense resistors within 50 % of rating running at 1.1 A and holding at the 0.33 A cap. | The sense resistors SHALL stay within 50 % of their rating at 1.1 A RMS running and at standstill with the hold current capped at 0.33 A RMS (#149). | CALC |
| ST-05 | Driver capacitors per TMC2209 Figure 3.1, two 100 µF per driver, ripple within their rating. | The driver capacitors SHALL follow TMC2209 Figure 3.1 (≥ 100 µF bulk near the driver at the low tolerance corner after endurance drift, two 100 µF electrolytics per driver (#127), 100 nF on VS, 5VOUT, VCC_IO, the charge pump), rated ≥ 2× working voltage (electrolytics ≤ 80 %). The electrolytics SHALL carry the chopper ripple within their rating when holding at 30 % of the cap and running slowly at 0.8 A with a 4 Ω coil; running at the 1.1 A cap is measured at bring-up (open point 3). | CALC + HR |
| ST-06 | STEP, DIR, ENN and DIAG are 3.3 V logic with no level shifting. | STEP, DIR, ENN and DIAG SHALL be 3.3 V logic with no level shifting, and the MCU SHALL sink the ENN pull-ups. | CALC |
| ST-07 | Home input reads open and closed correctly and survives the motor rail on its pin. | The home input SHALL read open and closed correctly at the MCU and SHALL survive the motor rail on its connector pin indefinitely. | CALC |
| ST-08 | eFuse trips above 1.1 × the worst draw, rides through a motor start, cuts a jam within 10 ms. | Each eFuse SHALL trip above 1.1× its branch's worst draw. It SHALL stay cool at that draw, charge the motor bulk capacitance without current-limiting or overheating, and have the rail up within 200 ms. Its current-limit blanking SHALL ride through a motor start yet cut a jam within 10 ms. | CALC |
| ST-09 | eFuse off at power-up and in reset, on from a 3.3 V output, fault on an open-drain line. | Each eFuse SHALL be off at power-up and while its driver (expander or MCU pin) is in reset, SHALL turn on from a 3.3 V output, and SHALL report a fault on an open-drain line. | CALC |
| ST-10 | External parts follow the TMC2209 and TPS25947 application circuits; deviations listed. | The external components SHALL follow TMC2209 Figure 3.1 / chapter 8 and TPS25947 8.2.2; every deviation SHALL be listed with its reason in the design note. | HR (SCH-CAL-04) |
| ST-11 | Every part in hw/parts.toml with a stocked LCSC number; each Extended part names a stocked alternative. | Every part SHALL be in `hw/parts.toml` with an LCSC number in stock; Basic parts are preferred, and every Extended part SHALL name a stocked alternative (ADR 0005). | CI |
| ST-12 | Motor connector protected for IEC 61000-4-2 level 4: output capacitors and a home-pin ESD clamp. | The motor connector SHALL be protected for IEC 61000-4-2 level 4 (#81): each motor output SHALL have a capacitor to GND within TMC2209 3.7 (100 pF–1 nF), costing at most 5 % of the driver loss, and the home input an ESD clamp at the connector that stays off with the motor rail on the pin. | CALC |
| ST-13 | Firmware caps the run current at 1.1 A RMS and the hold current at 0.33 A RMS. | Firmware SHALL cap the run current (IRUN with the current scale) at 1.1 A RMS (#127), and the hold current at 0.33 A RMS, 30 % of the run cap (#149: was 1.0 A, which heated the box to 57.7 °C; REQ-PB PB-08 counts holding at this cap). With the 100 mΩ sense resistors and `vsense` = 1 that is run ≤ 1.06 A, CS ≤ 31, and hold ≤ 0.30 A, IHOLD ≤ 8 (MartinLaza, 2026-12-28, [#346](https://github.com/xlazam01/Upbox/issues/346): "Accept all six"). FW-31 has the short times in which the coils at rest may carry more than the hold current (MartinLaza, 2026-12-28, [#346](https://github.com/xlazam01/Upbox/issues/346): "Accept all eleven"). | CALC + HR |
| ST-14 | Firmware moves one Base Unit motor at a time, at most 3 minutes at 1.1 A, and spaces moves by their heat. | Firmware SHALL move at most one Base Unit motor at a time at a current above holding. A move at the 1.1 A run current cap SHALL end after at most 3 minutes (`T_MOVE`, #127). Until the model of FW-33 exists, firmware SHALL add up `run_ma`² × time of both motors while a motor has its run current, let the sum fall by 1/680 per second, and refuse a move that would end above 198 A²s. `power_budget.py` SHALL show that repeated moves then stay within PB-08 (MartinLaza, 2026-12-31, [#351](https://github.com/xlazam01/Upbox/issues/351#issuecomment-8262812833): "Accept all"). A move at 539 mA or less SHALL be refused only by the limit for a single move (MartinLaza, 2027-01-01, [#351](https://github.com/xlazam01/Upbox/issues/351#issuecomment-8282314920): "Yes, never wait"). The 680 and the 198 rest on an assumed box heat capacity (open point 8). | CALC + HR |

## Application circuit and deviations

`stepper_channel`: U1 TMC2209 with RSA/RSB on BRA/BRB to GND (Kelvin to the IC's GND), CVS1/CVS4 (2 × 100 µF) and CVS2/CVS3 (100 nF) on VS, C5V1/C5V2 on 5VOUT, CIO on VCC_IO, CCP between CPO and CPI, CVCP between VCP and VS. VCC_IO goes to `+3V3`, VREF to GND, SPREAD to GND, STDBY to GND and CLK to GND. INDEX is not connected. RENN pulls ENN up. Home: `HOME_CONN` is pulled up to `+3V3` by RHPU (connector side), then goes through RHS to the `HOME` node, which has DH (6.2 V zener) and CH (10 nF) to GND. ESD (#81): CMA1/CMA2/CMB1/CMB2 (470 pF) go from OA1/OA2/OB1/OB2 to GND next to the connector, and DHE (PESD24VS1UL, cathode on HOME_CONN) clamps the home pin to GND.

`stepper_supply`: U1 TPS259470A with CIN, RILMA ‖ RILMB on ILM, CDVDT on dVdt, CTMR on ITIMER, REN from EN to GND and RFLT from FLT to `+3V3`. OVLO goes to GND (unused, input OV is REQ-IP's).

The deviations below were approved by MartinLaza on 2026-10-26 (PR #58), including the TMC2209 as primary driver.

| Item | Datasheet / #34 | This design | Reason |
|---|---|---|---|
| Driver | TMC2226 (#34) | **TMC2209-LA-T**, TMC2226 as second source | Your stock of TMC2209 chips; 1.4 A is enough for astronomy steppers. Cheaper per part. QFN-28 is harder to hand-solder than the HTSSOP |
| Sense resistors | chapter 8: 110 mΩ → 1.77 A | 100 mΩ ±1 % 0.5 W 0805 | Full scale 1.80–2.03 A over tolerance; the 1.1 A cap is CS = 17 (≤ 1.14 A at the high corner). 0.5 W keeps them under 50 % at 1.1 A running and at the hold cap (0.33 A since #149); DIY-16 (a cheaper 0603 part) rejected on #127; no 0.5 W 110 mΩ 0805 is stocked |
| Hold current cap (#149, review B3, 2026-10-28) | IHOLD up to IRUN | Firmware caps hold at 0.33 A RMS (was 1.0 A) | Box heat: at 1.0 A holding the box reached 57.7 °C. At 0.33 A the box heat is accepted up to 50.5 °C (REQ-PB open point 10), and the sense resistors sit at 4 % of their rating at standstill |
| VREF | analog scaling or open | VREF to GND, firmware sets `GCONF.i_scale_analog = 0` | The current comes only from the sense resistors and IRUN/IHOLD. With VREF tied low, a driver that was never configured draws almost no current. ENN is high anyway until firmware enables it |
| Home input | not specified | 10 kΩ pull-up at the connector, 10 kΩ series, 6.2 V zener (BZT52C6V2S in SOD-323, C19077442) and 10 nF at the pin | Survives the motor rail on the home pin (insulation fault or wrong cable); the pin never exceeds the zener, 6.6 V against the FT pin's VDD + 4 V; a 3.3 V zener leaks enough at the pull-up current to pull the high level under VIH; the 6.2 V part is specified at 3 µA at 4 V (review and package audit 2026-11-29) |
| Motor output ESD (#81, approved 2026-10-26) | Figure 3.4: 470 pF 100 V optional | 470 pF 50 V X7R 0402 (C1537) on each output | 50 V is 2× the TVS clamp, and the body diodes hold the pin within VS + 1 V. The four capacitors cost about 33 mW at the highest PWM_FREQ (4 % of the driver loss at 0.8 A). The ferrite and varistor scheme was rejected: four more unique parts |
| Home input ESD (#81, approved 2026-10-26) | not specified | PESD24VS1UL at the connector | Standoff 24 V, breakdown ≥ 26.5 V: off at the 26.0 V TVS clamp on the pin (SMCJ16A since #150; 1.02 margin, ST-12). It clamps a level 4 strike to ≤ 70 V, and RHS lets only 7 mA reach the zener. A 1 nF capacitor (only divides the strike to about 1 kV) was rejected |
| Current limit | 4.0 A / 2.0 A, one Basic resistor each | RILM = 2 × 1.5 kΩ ‖ (750 Ω, Base) and 2 × 3.3 kΩ ‖ (1.65 kΩ, Extension) | No single Basic value gives 4 A; the pairs land exactly on the datasheet's 750 Ω and 1.65 kΩ rows (3.96–4.84 A, 1.80–2.20 A). The schematic generator writes the two board variants of the sheet |
| dV/dt and blanking | not set | 4.7 nF on both | Rail up in 20–116 ms with ≤ 0.21 A inrush; current-limit blanking 2.2–7.5 ms |
| Run current cap (#127, review A7, approved 2026-10-28 on PR #131) | IRMS up to 1.4 A | Firmware caps run at 1.1 A RMS (ST-13) | At 1.3 A the driver reached TJ 117 °C; at 1.1 A it loses 1.64 W, TJ 99 °C, within 0.8 × TJ max |
| VS bulk (#127, review A7, approved 2026-10-28 on PR #131) | ≥ 100 µF | 2 × 100 µF (CVS1, CVS4, same C176683, no new fee) | One part sat exactly on the minimum; two keep 112 µF after -20 % tolerance and the -30 % endurance drift |
| UART bus | 1 kΩ TX/RX (#34) | 1 kΩ in series and a 4.7 kΩ pull-up on the MCU sheet (REQ-MCU MC-15) | PD5 runs half-duplex open drain; TMC2226 Figure 4.1 |

## Open points

1. **Driver heat at the 1.1 A cap:** 1.64 W at nominal current (RDS(on) max +50 % hot, datasheet 3.5) puts TJ at 99 °C on the 4-layer board (30 K/W, datasheet Table 20.1; thermal path #80). At the high tolerance corner CS = 17 gives 1.14 A, about 1.76 W and TJ 103 °C. Firmware still reduces current on the prewarning (#34, #80).
2. **Second source:** the TMC2226-SA-T is a different footprint (HTSSOP-28), not a drop-in; using it needs a board change. Your bare TMC2209 chips can be hand-fitted or sent to JLCPCB as consigned parts.
3. **Bulk capacitor ripple current (#127, option chosen by MartinLaza and approved on PR #131, 2026-10-28):** the Lelon VZH table (Cat. 2025E3 p116) has no 35 V 100 µF part in 6.3 × 7.7. The check uses the 280 mA of the same case at 25 V; 50 V parts in that case are rated 185 mA. The estimate per capacitor (two per driver, no back-EMF, 4 Ω coil, 10.7 V rail) is 125 mA holding at 30 % of 1.1 A and 268 mA running slowly at 0.8 A, both within 280 mA. At the 1.1 A cap it is 381–550 mA running slowly, and about 0.5 A moving at speed (D → 0.5). **Duty argument:** the ripple rating is a thermal, time-averaged limit, and astronomy steppers move in short bursts between long holds, so the average ripple heating stays far below the running figure. **Bring-up:** measure the capacitor case temperature during a long move at 1.1 A at the highest ambient; the rise must stay within the rating's self-heating, otherwise firmware limits move time at high current or the part changes to a polymer.
4. **JLCPCB assembly** of the 2 × 2 mm VQFN-HR eFuse is to be confirmed in the assembly BOM tool (#34).
5. **MCU sheet addition (approved 2026-10-26):** the UART series resistor and pull-up add MC-15 to REQ-MCU.
6. The ENN pull-up value (10 kΩ per sheet, 5 kΩ on the Base Unit with two sheets) settles pin map open point 3 for ENN.
7. Passive ratings come from the JLCPCB/LCSC listings, not manufacturer datasheets.
8. **Move limits rest on an assumed box heat capacity (#127, ST-14):** one motor moving at the cap adds 1.63 W to the box. REQ-PB PB-08 checks a 3-minute move from the typical rig: it ends at 50.46 °C, 0.04 K under the accepted 50.5 °C, with the box heat capacity `C_BOX` assumed at 200 J/K (time constant about 11 min). With repeated moves under the rule of ST-14, the highest inside air of the loads that were run is 50.498 °C (not a proven maximum; losses of 12 V again and again are not covered, REQ-PB open point 9), and the same 3-minute move at 1.1 A may start again after about 37 min (#351). The longest move is about 187 s at 200 J/K and 140 s at 150 J/K, because the limit is proportional to the heat capacity. The bring-up measurement of the box time constant (#352) replaces the assumption; if it comes out lower, `T_MOVE`, the 680 s and the 198 A²s change with it, and so does ST-14. A move at the cap with the input at its 11.5 A latch may last only about 12 s and is not covered (REQ-PB open point 9). The ripple bring-up check (open point 3) may limit move time at the cap further.
