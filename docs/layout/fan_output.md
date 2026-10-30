# Fan Output: layout constraints

`[placement.fan_output]` in `hw/base_unit/board.toml`, block rect [32, 51, 56, 62], with J16 (JST PH 4-pin vertical: 1 GND, 2 FAN_VP, 3 tach, 4 PWM) in the same rect. Status values as in [input_protection.md](input_protection.md).

## Documents

| Part | Role | Document | Layout guidance |
|---|---|---|---|
| TPS259470L | U1 | TI SLVSFC9C (TPS25947), May 2026, §8.4 (as in [stepper_supply.md](stepper_supply.md)) | Yes: §8.4.1, §8.4.2 example |
| SS14 | DOUT | Datasheet of the listed part | None; SLVSFC9C §8.4.1 places the OUT Schottky |
| 2N7002 | Q1 | Datasheet of the listed part | None |
| 3.3 V zener (SOD-123) | DT | Datasheet of the listed part | None |
| B4B-PH-K-S | J16 | JST PH catalogue | Footprint only; GP-01 plug access from above (vertical header) |

## Constraints

| ID | Tier | Constraint (source) | Status |
|---|---|---|---|
| FN-L1 | T1 | ≥ 0.1 µF ceramic closest to IN and GND, small loop (§8.4.1) | check: CIN.1 → U1.5 ≤ 3.0 (2.57), at the IN strip's free end, turned so its GND pad and vias sit below y 56 (outside the J14 spine window, see below). The IN strip itself gets no fan-out via (no room between pin 1 and the OUT strip, as U701.5); it reaches In2 through CIN.1's two vias |
| FN-L2 | T1 | Power path short, sized for twice the full-load current (§8.4.1): 2 × 0.62 A | review: OUT runs straight along y 55.35 from the strip's right end through COUT.1 and DOUT.1, then to J16.2 (about 12 mm). 1.24 A needs 0.3 mm of 1 oz outer copper (IPC-2221, 10 K); FAN_VP has no net class, so routing (#119) sets the width |
| FN-L3 | T0 | GND pins to the plane at the pin, shortest trace (§8.4.1) | review: no pours round this eFuse, so pins 2 and 8 get their fan-out vias (unlike SS-3); pin 2's lands in the gap between REN and RFLT |
| FN-L4 | T1 | Separate quiet ground island (§8.4.1) | deviation D1 |
| FN-L5 | T1 | RILM, CdVdT, CITIMER and the EN resistor close to their pins, other end to GND by the shortest path; ILM node small (§8.4.1) | check: the approved Stepper Supply column turned 90° into a row above the package: CTMR.1 → U1.10, RILMA.1 → U1.9, RILMB.1 → U1.9, CDVDT.1 → U1.7, all ≤ 2.5. REN.1 → U1.1 and RFLT.2 → U1.4 ≤ 2.0 below it (1.22) (the SS D1 deviation doesn't arise here) |
| FN-L6 | T1 | ≥ 1 µF ceramic at OUT; Schottky OUT to GND for an inductive load; small loop (§8.4.1) | check: COUT.1 → U1.6 ≤ 3.0 (2.70), DOUT.1 → U1.6 ≤ 6.0 (5.70). **#172:** COUT is 4.7 µF 50 V X7R 1206 (C29823, ≥ 2.96 µF after tolerance and DC bias, FN-02); its GND pad has 2 vias. To fit the 1206 between U1 and DOUT, the eFuse group moved 0.25 mm left (block `at` x 37.25) and DOUT 0.25 mm right of it; the PWM and tach parts stay where they were |
| FN-L7 | T1 | PW-12, PW-50: COUT, CIN, DOUT and the tach C/D to the plane through two vias a pad | fan-out (`[fanout] multi`) |
| FN-L8 | T1 | PWM sink: gate pull-up at the gate, source resistor at the source, drain short to J16.4 | check: RPU.2 → Q1.1, RS.1 → Q1.2 ≤ 2.0. Q1 drain is 3.4 mm above J16.4 |
| FN-L9 | T1 | Tach input: series resistor at the connector side, clamp and filter at the MCU side of it | check: RTPU.2 → RTS.1, CT.1 → RTS.2 ≤ 1.5 (1.04, 1.08), DT.1 → CT.1 ≤ 2.5 (2.01) |
| FN-L10 | T2 | GP-25: passives face their pins | ok: every row is facing |

## Deviations

- **D1: no separate ground island (FN-L4).** Same as Stepper Supply D2 and Input Protection D3: one solid L2 GND plane (#80, GP-03, CU-20). Each GND pin and support part takes its own via.

## Schematic findings (the schematic is frozen, G2)

- **S1 (closed by #172):** COUT was 100 nF 50 V X7R; SLVSFC9C §8.4.1 asks for ≥ 1 µF ceramic at OUT. Now 4.7 µF 50 V X7R 1206 (C29823, not the 2.2 µF X5R 0805 C377773 first filed: that one keeps only about 0.99 µF at the rail's DC bias), checked under FN-L6.

## Routing notes (#119)

- The IN and OUT strips are 0.2 mm apart and the IN strip is a Power12V pad (0.3 mm clearance). A track leaving the OUT strip's end violates 0.3 mm to the IN strip for its first 0.3 mm. U701 (Stepper Supply) has a custom rule for this ("pours at the TPS259470L strips"); U1801 needs the same before it is routed. Not changed here, because it is a board-wide rule.
- FAN_VP runs right above J16 and drops into pad 2 between pads 1 and 3.
- U1.5 (IN) has no fan-out via; the router joins it to CIN.1.

## J16 and the J14 spine

The J14 spine (`[[spine]]` "12V spine J14") samples the In2 +12V plane ±10 mm round y 46, which is y 36–56 and covers the top half of this rect. Every GND via and THT pad there cuts the plane. J16's four THT pads at y 53.3 (the first try) put the link length at 296.0 mm. With J16 at y 58.6 they sit outside the window. What's left of this block's cut is +0.1 mm on the J14 section (column x 38, where U1 pin 8's GND via and RILMB's GND via fall in the same 1 mm sample).

## J16 and the front plate

REQ-FN puts the fan header "inside, near the front plate". This rect is in the middle of the board: J16 is about 57 mm from the front edge (y 118). Inside the box the fan cable can run that far, but if the header should sit at the front, J16 needs a spot of its own near the front edge, outside this rect. All of the front edge is taken by J9, J4, J10, J5, J12 and J13, so the nearest free space is in the Light Output / Servo Rail rects. That needs a floorplan decision on #113 and isn't made here.
