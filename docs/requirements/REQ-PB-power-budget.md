# REQ-PB: v1 power budget

Status: **DRAFT** · Owner: MartinLaza · Created 2026-10-25 · Issue #29

The v1 power budget: what every load draws, what the input and the board-to-board link carry, and the heat the Base Unit puts into its Hammond 1455L1201 (#41, ADR 0006 as amended in #51). Its numbers size the input protection (#32), the link (#40) and the thermal path. Terms follow [`GLOSSARY.md`](../../GLOSSARY.md). Checks are listed in [TRACE-PB](TRACE-PB.md); the numbers live in `hw/calc/power_budget.py`, whose report holds the full tables.

**SHALL** is mandatory. **Check**: **CALC** is an assertion in the calculations, **HR** human review at approval.

## Decided inputs

- Input: 15 A rating, 11–15 V, firmware warning at **11 A** and latch at **> 11.5 A** for 2 s (decided on #29, 2026-10-25, for box heat; #32 had 14 A / 16 A), LM5069 hardware trip at 19.3–24.7 A on a 2.5 mΩ ±0.5 % shunt, IRFS7430 ideal-diode FET and IPB017N10N5LF hot-swap FET, **20 A mini blade** backstop fuse (Littelfuse 0297020) inside the LM5069 trip band (#32; a 25 A fuse was considered on #29 while the latch was 16 A and dropped). The input-stage numbers come from [REQ-IP](REQ-IP-input-protection.md) and its datasheets.
- Outputs: the camera output on the Base Unit (rated **5 A**, decided on #30, 2026-10-25), a 6 A Power Output on the Extension Module, two 3 A Power Outputs and two Dew Channels on the Base Unit, two more Dew Channels on the Extension Module, all BTS7008-1EPP (ADR 0006, ADR 0007). Dew Channels are rated **1.5 A** so they can keep RCA jacks (decided on #30, 2026-10-25; ADR 0007 amended). The highest sustained current per channel is its 1.1× slow firmware trip (#33).
- Motor branches: 2.8 A worst draw behind a 4.0 A eFuse on the Base Unit, 1.4 A behind 2.0 A on the Extension Module (#34).
- Flat Panel Port: Servo Rail up to 7.4 V / 3 A peaks lasting seconds, Light Output 1 A (#35).
- Logic: TPS560430X 600 mA buck, 100 mA from VBUS in USB-only operation (#37).
- Link: 2×20 socket with 8 contacts of 12 V at a 3 A contact rating (#40; replaces the XT30UPB named in #29 and ADR 0006).
- Maximum ambient inside the box: 50 °C, as in REQ-PO.

## Requirements

| ID | Requirement | Check |
|---|---|---|
| PB-01 | The budget SHALL list every load with its rating, its worst sustained input current and its typical current in a full imaging rig. | HR (report table) |
| PB-02 | A typical imaging rig SHALL draw less than the firmware input warning level (11 A) at the lowest input voltage. | CALC |
| PB-03 | The firmware input latch SHALL act before the LM5069 hardware trip, and the backstop fuse SHALL carry the latch current continuously at the maximum ambient without ageing. | CALC |
| PB-04 | The shunt and the FETs of the input path SHALL meet the SCH-ELE-01 derating at the sustained input limit (the 11.5 A latch) and at the TVS clamp. | CALC |
| PB-05 | Each 12 V contact of the board-to-board link SHALL carry at most 80 % of its rating at the Extension Module's worst sustained current, with uneven sharing between contacts. | CALC |
| PB-06 | Each branch eFuse's minimum trip SHALL be at least 1.1× the worst draw of its branch, so a normal load never trips it. | CALC |
| PB-07 | The 3.3 V load SHALL stay below 80 % of the buck's capacity, and the typical 3.3 V load SHALL fit the 100 mA USB budget when the box runs from USB alone. | CALC |
| PB-08 | The air inside the Base Unit SHALL stay at or below the 50 °C maximum ambient, both for a typical rig and for the thermal design case at the input latch, at the highest outdoor ambient. | CALC |
| PB-09 | A hard short on any output SHALL NOT pull the 12 V rail below the level that keeps the other loads running before the BTS7008 overload trip opens; the budget states the bulk capacitance that needs. | CALC |

## Results

At the time of writing (full tables in the report):

- **Currents:** the channel ratings add up to 32 A and the worst sustained currents to 32.9 A, so the outputs are oversubscribed about 2.2:1 against the 15 A input. The firmware input latch decides when it is exceeded. A typical rig draws about **10.4 A**.
- **Link:** the Extension Module can draw 11.3 A sustained (its 6 A output at 1.1× trip, both Dew Channels at 1.65 A, the Rotator). That is 57 % of the contact rating per pin with ±20 % sharing, and inside the 12 A link limit #40 quotes.
- **Fuse:** the 20 A fuse rerated for continuous load at 50 °C (0297 rerating curve) carries about 14.4 A, above the 11.5 A latch. It sits inside the LM5069 trip band (19.3–24.7 A), as #32 intended, so it also backs up a hot-swap that fails to trip.
- **Heat (Base Unit):** about **2.7 W** for a typical rig, so the inside air in the 1455L1201 sits near 49.1 °C at a 35 °C outdoor ambient. The thermal design case at the 11.5 A latch gives **3.2 W** and about **50.9 °C**, 0.9 K over the 50 °C limit (open point 6). The input path is the largest share (1.47 W at the latch: fuse 0.49 W, ideal diode at its 29 mV regulation 0.33 W, shunt 0.33 W, hot-swap FET 0.32 W).
- **Hard short:** the bulk capacitance needed on the 12 V rail is about **330 µF**. The input block fits 470 µF (376 µF at −20 %). Behind the eFuses, the motor drivers' bulk capacitors cannot help, because the eFuses block reverse current.

## Thermal design case

The input sits at its sustained limit (the 11.5 A latch), all on the Base Unit. The Light Output is off: flats are not taken while the input is at its limit (decided on #29, 2026-10-25). With the Light Output on in constant current at 1 A, the case would add about 1.8 W and exceed 50 °C. Both motors hold, the Servo Rail idles, and the 3.3 V load is at its maximum. The switched channels then take what is left of the 11.5 A in rating order, each up to its 1.1× trip current, with the Dew Channels at 100 Hz PWM. Short peaks (servo moves, motor runs) are left out because they last seconds (#34, #35).

## Open points

1. **Backstop fuse (decided 2026-10-25):** 20 A, as in #32. A 25 A fuse was considered for the earlier 16 A latch and then dropped. Its lower resistance would have allowed a 12 A latch; the 20 A fuse brings the latch to 11.5 A. REQ-IP now takes the cold resistance (3.21 mΩ), the voltage drop at rated current and the 50 °C rerating from the 0297 datasheet. The holder named in #32 (FHAC0001ZXJ) is an inline holder for ATO fuses; REQ-IP uses the Littelfuse 01530007Z PCB holder for MINI fuses (UR 15 A). Both are in `hw/parts.toml`. The 75 % continuous rule is still an assumption.
2. **Box heat in the worst case (decided 2026-10-25):** the firmware input latch drops to 11.5 A sustained (warning 11 A), and the Light Output is off while the input is at its limit. In the 1455L1201 (#41, about 3.4 K/W) the design case gives 2.9 W and about 49.7 °C inside air, at 35 °C outside plus 5 K of air above the wall. The margin is 0.3 K and rests on those assumptions; the box measurement at bring-up confirms or moves it. Consequences:
   - The box is an **11.5 A sustained** box, although the input stage is still built for 15 A (#10, #32). Short loads above 11.5 A (slewing, inrush) are fine for less than 2 s.
   - A typical rig (10.4 A) runs 0.6 A below the 11 A warning and 1.1 A below the latch, so many rigs will see the warning. The user documentation should say so.
   - Still open: whether firmware enforces the Light Output rule (for example, refusing the Light Output while the input is near 11.5 A) or only the user documentation states it.
3. **Link limit (resolved 2026-10-25):** with 1.5 A Dew Channels the Extension Module's worst sustained current is 11.3 A, inside #40's 12 A link limit.
4. **Assumptions:** TMC2226 and buck losses and efficiencies, the 3.3 V load, the typical-rig currents, cable inductance, outdoor ambient and the box's convection figure. The report lists every one of them. Each one is replaced when its block brings its datasheet, or at bring-up for the box measurements.
5. **Not covered here:** thermal coupling of the hot parts to the extrusion (the thermal-path work).
6. **Box heat with the input-stage datasheets (open, 2026-10-25):** REQ-IP's datasheet numbers put the input path at 1.47 W at the 11.5 A latch, against about 1.0 W before. The LM74700 holds up to 29 mV across the ideal-diode FET instead of the FET's I·R drop, and the warm fuse is about 3.7 mΩ. The thermal design case is now 50.9 °C, 0.9 K over the limit. Options: drop the backstop fuse (49.3 °C); keep it and accept about 51 °C inside air, re-running REQ-PO at that ambient; lower the latch to about 10.5 A (below a typical rig plus margin, not recommended); or wait for the box measurement at bring-up. The check is marked open until this is decided.
