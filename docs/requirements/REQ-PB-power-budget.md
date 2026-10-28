# REQ-PB: v1 power budget

Status: **DRAFT** · Owner: MartinLaza · Created 2026-10-25 · Issue #29

The v1 power budget: what every load draws, what the input and the board-to-board link carry, and the heat the Base Unit puts into its Hammond 1455L1201 (#41, ADR 0006 as amended in #51). Its numbers size the input protection (#32), the link (#40) and the thermal path. Terms follow [`GLOSSARY.md`](../../GLOSSARY.md). Checks are listed in [TRACE-PB](TRACE-PB.md); the numbers live in `hw/calc/power_budget.py`, whose report holds the full tables.

**SHALL** is mandatory. **Check**: **CALC** is an assertion in the calculations, **HR** human review at approval.

## Decided inputs

- Input: 15 A rating, 11–15 V, firmware warning at **11 A** and latch at **> 11.5 A** for 2 s (decided on #29, 2026-10-25, for box heat; #32 had 14 A / 16 A), LM5069 hardware trip at 19.3–24.7 A on a 2.5 mΩ ±0.5 % shunt, IRFS7430 ideal-diode FET and IPB017N10N5LF hot-swap FET, **no backstop fuse** in the box (dropped on PR #55, 2026-10-25, for box heat; #32 had a 20 A mini blade). The input-stage numbers come from [REQ-IP](REQ-IP-input-protection.md) and its datasheets.
- Outputs: the Host Output on the Base Unit (rated **5 A**, decided on #30, 2026-10-25; the camera output until #125), a 6 A Power Output on the Extension Module, two 3 A Power Outputs and two Dew Channels on the Base Unit, two more Dew Channels on the Extension Module, all BTS7008-1EPP (ADR 0006, ADR 0007). Dew Channels are rated **1.5 A** so they can keep RCA jacks (decided on #30, 2026-10-25; ADR 0007 amended). The highest sustained current per channel is its 1.1× slow firmware trip (#33).
- Motor branches: 2.8 A worst draw behind a 4.0 A eFuse on the Base Unit, 1.4 A behind 2.0 A on the Extension Module (#34). The eFuse limits (3.96 A / 1.80 A minimum) and the driver loss while holding come from [REQ-ST](REQ-ST-stepper.md).
- Flat Panel Port: Servo Rail up to 7.4 V / 3 A peaks lasting seconds, Light Output 1 A (#35).
- Logic: TPS560430X 600 mA buck, 200 mA from VBUS in USB-only operation (bMaxPower raised from #37's 100 mA on PR #56, 2026-10-26). The 3.3 V loads, the buck efficiency and the USB path (PTC, P-FET) come from [REQ-LP](REQ-LP-logic-power.md).
- Fan Output (decided on #83, 2026-10-26): 0.3 A rating and worst, 0.1 A typical, behind a TPS259470L at 0.45–0.62 A ([REQ-FN](REQ-FN-fan-output.md)). The fan sits outside on the top wall, so its heat leaves the box; only its eFuse loss counts inside. PB-08 takes no cooling credit for it, because the fan is optional.
- Link: 2×20 socket with 8 contacts of 12 V at a 3 A contact rating (#40; replaces the XT30UPB named in #29 and ADR 0006).
- Maximum ambient inside the box: 50 °C, as in REQ-PO.
- Motor moves (decided by MartinLaza on #127, 2026-10-28): the motors never move continuously. Firmware moves one Base Unit motor at a time, for at most **3 minutes** per move. Moves happen while imaging, so the moving case starts from the typical rig, not from the input latch.

## Requirements

| ID | Requirement | Check |
|---|---|---|
| PB-01 | The budget SHALL list every load with its rating, its worst sustained input current and its typical current in a full imaging rig. | HR (report table) |
| PB-02 | A typical imaging rig SHALL draw less than the firmware input warning level (11 A) at the lowest input voltage. | CALC |
| PB-03 | The firmware input latch SHALL act before the LM5069 hardware trip. | CALC |
| PB-04 | The shunt and the FETs of the input path SHALL meet the SCH-ELE-01 derating at the sustained input limit (the 11.5 A latch) and at the TVS clamp. | CALC |
| PB-05 | Each 12 V contact of the board-to-board link SHALL carry at most 80 % of its rating at the Extension Module's worst sustained current, with uneven sharing between contacts. | CALC |
| PB-06 | Each branch eFuse's minimum trip SHALL be at least 1.1× the worst draw of its branch, so a normal load never trips it. | CALC |
| PB-07 | The 3.3 V load SHALL stay below 80 % of the buck's capacity, and the worst 3.3 V load SHALL fit the 200 mA USB budget when the box runs from USB alone. | CALC |
| PB-08 | The air inside the Base Unit SHALL stay at or below the 50 °C maximum ambient, both for a typical rig and for the thermal design case at the input latch, at the highest outdoor ambient, counting the copper loss of the 12 V spine. In the Extension heat case (the input at the latch, the Extension Module taking all it can through the link) it SHALL stay at least 0.2 K below that limit (#111). It SHALL also stay at or below 50 °C at the end of a 3-minute move of one Base Unit motor at the 1.1 A run current cap, starting from the typical rig (#127; open point 9). | CALC |
| PB-09 | A hard short on any output SHALL NOT pull the 12 V rail below the level that keeps the other loads running before the BTS7008 overload trip opens; the budget states the bulk capacitance that needs. | CALC |
| PB-10 | The copper of the 12 V spine (J1 → input protection → bulk → output switches, at its 60 oz·mm cross-section, copper at 60 °C) SHALL dissipate at most 0.10 W in the thermal design case (#111). | CALC |

## Results

At the time of writing (full tables in the report):

- **Currents:** the channel ratings add up to 32 A and the worst sustained currents to 32.9 A, so the outputs are oversubscribed about 2.2:1 against the 15 A input. The firmware input latch decides when it is exceeded. A typical rig draws about **10.5 A**, with the fan: the Host (a mini PC) on the Host Output at 3 A, the cooled camera and the mount on the two 3 A Power Outputs at 2 A and 1.5 A, and the Extension Module's 6 A output at 1 A (#125).
- **Link:** the Extension Module can draw 11.3 A sustained (its 6 A output at 1.1× trip, both Dew Channels at 1.65 A, the Rotator). That is 57 % of the contact rating per pin with ±20 % sharing, and inside the 12 A link limit #40 quotes.
- **Heat (Base Unit):** about **2.5 W** for a typical rig, so the inside air in the 1455L1201 sits near 48.6 °C at a 35 °C outdoor ambient. The thermal design case at the 11.5 A latch gives **2.8 W** and about **49.6 °C**, spine copper included (with the fan at 0.3 A taking some of the latch current from the switched channels), inside the 50 °C limit (the TMC2209 holding loss from REQ-ST, 0.18 W each, includes its 7.5 mA supply current). The hot parts sink into board copper only (thermal path, #80), so all of it crosses the inside air to the extrusion. The input path is the largest share (0.93 W at the latch: LM74800 ideal-diode FET at its 13.4 mV regulation 0.15 W, OV cut-off FET 0.13 W, shunt 0.33 W, hot-swap FET 0.32 W; #123 replaced the LM74700, which made 0.98 W).
- **Spine copper (#111, #121):** at 60 oz·mm and copper at 60 °C, the spine dissipates **0.09 W** in the thermal design case (PB-10 allows 0.10 W). The design case is **2.82 W** and **49.6 °C** with it, a 0.4 K margin. The Extension heat case (10.8 A through the link, the Base Unit's switches off) gives 2.17 W and 47.4 °C. For heat alone, the J14 branch needs only about **8 oz·mm**; the IPC-2221 floor in the board check (#109) still applies to it. The segment lengths are placeholders until the floorplan (#113).
- **Motors moving (#127, open point 9):** one motor moving at the 1.1 A cap adds 1.69 W (driver 1.64 W per REQ-ST ST-03, sense resistors 0.24 W, less 0.19 W holding). Starting from the typical rig, a 3-minute move ends at **49.9 °C**, a 0.1 K margin, with the box heat capacity assumed at 200 J/K (time constant about 11 min). The longest move is about 197 s (148 s if the box holds only 150 J/K). Back-to-back 3-minute moves need at least **26 min** of rest after each.
- **Hard short:** the bulk capacitance needed on the 12 V rail is about **330 µF**. The input block fits 470 µF (376 µF at −20 %). Behind the eFuses, the motor drivers' bulk capacitors cannot help, because the eFuses block reverse current.

## Thermal design case

The input sits at its sustained limit (the 11.5 A latch), all on the Base Unit. The Light Output is off: flats are not taken while the input is at its limit (decided on #29, 2026-10-25). With the Light Output on in constant current at 1 A, the case would add about 1.8 W and exceed 50 °C. Both motors hold, the Servo Rail idles, the fan runs at its 0.3 A rating, and the 3.3 V load is at its maximum. The switched channels then take what is left of the 11.5 A in rating order, each up to its 1.1× trip current, with the Dew Channels at 100 Hz PWM. Short peaks (servo moves, motor runs) are left out because they last seconds (#34, #35). Motor moves are checked separately from the typical rig (#127, open point 9): one motor at the 1.1 A cap for 3 minutes, the box treated as one lumped RC (3.4 K/W, heat capacity assumed). The switched channels keep their current. A moving motor draws more, which only takes current (and heat) away from the switched channels.

## Open points

1. **Backstop fuse (decided 2026-10-25, then dropped):** #32 had a 20 A MINI blade fuse, kept on #29. With REQ-IP's datasheet numbers the fuse alone made about 0.5 W at the latch, so it was dropped on PR #55 (open point 6). The supply cable is fused at the battery instead.
2. **Box heat in the worst case (decided 2026-10-25):** the firmware input latch drops to 11.5 A sustained (warning 11 A), and the Light Output is off while the input is at its limit. In the 1455L1201 (#41, about 3.4 K/W) the design case gives 2.9 W and about 49.7 °C inside air, at 35 °C outside plus 5 K of air above the wall. The margin is 0.3 K and rests on those assumptions; the box measurement at bring-up confirms or moves it. If it fails, the fallbacks are a spacer and gap pad to the top wall or the fan output (#80, #83). Consequences:
   - The box is an **11.5 A sustained** box, although the input stage is still built for 15 A (#10, #32). Short loads above 11.5 A (slewing, inrush) are fine for less than 2 s.
   - A typical rig (10.4 A) runs 0.6 A below the 11 A warning and 1.1 A below the latch, so many rigs will see the warning. The user documentation should say so.
   - Light Output rule (decided 2026-10-25): the user documentation states it; firmware does not enforce it.
3. **Link limit (resolved 2026-10-25):** with 1.5 A Dew Channels the Extension Module's worst sustained current is 11.3 A, inside #40's 12 A link limit.
4. **Assumptions:** buck losses and efficiencies, the 3.3 V load, the typical-rig currents, cable inductance, outdoor ambient and the box's convection figure. The report lists every one of them. Each one is replaced when its block brings its datasheet, or at bring-up for the box measurements.
5. **Not covered here:** thermal coupling of the hot parts to the extrusion (the thermal-path work).
6. **Box heat with the input-stage datasheets (decided 2026-10-25):** REQ-IP's datasheet numbers put the input path at 1.47 W at the 11.5 A latch with the fuse (the LM74700 holds up to 29 mV across the ideal-diode FET; the warm fuse is about 3.7 mΩ), 0.9 K over the limit. The backstop fuse was dropped: 0.98 W and 49.3 °C, 0.7 K of margin.
7. **Fan (#83, 2026-10-26):** the report adds an estimate with the fan running, at an assumed 2 K/W for the box: about 45.5 °C in the thermal design case. No check rests on it; the bring-up measurement replaces it.
8. **PCB copper (#111, decided 2026-10-27; #121):** the budget had no copper loss. The 12 V input path is sized by its heat, not by IPC-2221 track temperature: at the IPC-2221 width (10 mm on L1 alone) it would have added about 0.56 W, 1.9 K over the limit. It is a spine on L1+L3+L4 with a cross-section of at least 60 oz·mm, checked on the board by `pcbgen` (#109). The J14 branch is sized by the Extension heat case. The segment lengths (35, 40 and 100 mm) are assumptions until the floorplan (#113) fixes them.
9. **Motors moving at the 1.1 A cap (#127, decided 2026-10-28):** with both motors moving continuously at the cap in the thermal design case, the box would make 6.21 W and reach 61.1 °C. MartinLaza decided that the motors never move continuously: one Base Unit motor at a time, a few minutes per move, during imaging. PB-08 therefore checks one motor moving for 3 minutes, starting from the typical rig. It passes at 49.9 °C. Consequences:
   - **Firmware requirement:** firmware moves one Base Unit motor at a time at currents above holding. It ends a move at the cap after 3 minutes, then rests at least 26 minutes before the next one. A firmware thermal-budget model may replace the fixed rest, as long as it keeps the same margin. REQ-ST and the firmware requirements pick this up.
   - **Box heat capacity (assumption):** the check rests on an assumed 200 J/K, for the extrusion (about 150 g of aluminium), the board and its parts. At 150 J/K the 3-minute move ends at 50.3 °C, and the move limit is 148 s. The bring-up measurement of the box time constant replaces the assumption. If it comes out lower, the run-time limit shrinks with it (the limit is proportional to the heat capacity).
   - **Latch case:** starting from the 11.5 A thermal design case, a move at the cap may last only about 49 s. A long move with the input at its latch is not covered. The fan (#83) gives 49.0 °C even with one motor moving for good, at its assumed 2 K/W.
