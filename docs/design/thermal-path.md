# Thermal path of the Base Unit hot parts

Decided in [#80](https://github.com/xlazam01/Upbox/issues/80) (user approval 2026-10-26). The numbers live in `hw/calc/`, and every check runs in CI. This replaces the line "hot parts gap-padded to the aluminium top wall" from the enclosure decision (#41).

## Decisions

1. **4-layer board** (L1 signal and pours, L2 solid GND, L3 power pours, L4 signal; 1.6 mm, 1 oz). The calcs use the datasheets' JEDEC 2s2p figures without layer-count guesses.
2. **Board copper only.** No gap pad or spacer to the housing. The Base Unit sits in the lowest slot of the 1455L1201, about 7.7 mm above the inside bottom, which leaves about 18 mm from the board's top face to the top wall ([Hammond drawing](https://www.hammfg.com/files/parts/pdf/1455L1201.pdf)). A pad there needs a machined spacer, and it shears when the board slides in. The heat reaches the extrusion through the inside air, as REQ-PB PB-08 models it.
3. **Junction rule:** TJ ≤ 0.8 × TJmax at 50 °C inside air (SCH-ELE-01 as the project applies it). For the TMC2209 the limit is the 100 °C overtemperature prewarning instead.
4. **Fallbacks** if the bring-up box measurement fails PB-08: a spacer and gap pad over the switch row and drivers, or active cooling through the fan output ([#83](https://github.com/xlazam01/Upbox/issues/83)).

## Hot parts at the worst sustained case, 50 °C inside air

| Part | Case | Loss | Thermal resistance (source) | TJ | Limit |
|---|---|---|---|---|---|
| BTS7008-1EPP (×5, exposed pad = VS) | 6 A DC (Base Host Output 5.5 A) | 0.58 W | 70 K/W target, rule 2 below (2s2p 33.7 K/W, Rev 1.11 p10 Table 6) | 90 °C | 120 °C |
| IRFS7430 ideal diode (tab = drain) | 15 A | 0.43 W | 40 K/W on 1 in² (p2 RθJA) | 67 °C | 100 °C (RDS(on) read point) |
| IPB017N10N5LF hot-swap (tab = drain) | 15 A | 0.54 W | 40 K/W on 6 cm² (Rev 2.3 p3 Table 3) | 71 °C | 100 °C |
| 2 × HoJLR2512 5 mΩ shunts (hotter one) | 15 A | 0.31 W | 33.3 K/W from the HoCG2512 power curve (A2 p3), assumed for the HoJLR2512 | 60 °C | 136 °C |
| TMC2209 (×2, pad = GND) | 0.8 A run, continuous | 0.92 W | 30 K/W, 2s2p (Rev 1.03 p77 Table 20.1) | 78 °C | 100 °C prewarning |
| TMC2209 | 1.3 A run (short moves, #34) | 2.25 W | same | 117 °C | firmware acts on the prewarning |
| TPS259470L motor eFuse | 2.8 A | 0.35 W | 41.7 K/W, 4-layer with 8 vias (SLVSFC9C p8 6.4) | 65 °C | 100 °C |
| TPS560430X logic buck | 150 mA out | 0.13 W | 173 K/W (SLVSE22B p4 7.4) | 72 °C | 120 °C |
| TPS5430 servo buck (PowerPAD = GND) | 1.5 A continuous, 7.4 V | 0.64 W | 45 K/W on the TPS5430EVM (SLVS632L p4 5.4) | 79 °C | 100 °C |
| TPS5430 | 3 A sustained (firmware ends a stall) | 1.83 W | same | 132 °C | 135 °C shutdown min |
| SS34 catch diodes (servo and light) | 1.5 A, 5 V servo | 0.58 W | 70 K/W on 5 × 5 mm pads (Rev 2024A5 p1) | 91 °C | 100 °C |
| AO3401A light P-FET (Q2, PWM) | 1 A, 20 kHz | 0.39 W | 125 K/W, 1 in² 2 oz (Rev 3.1 p1) | 99 °C | 120 °C |
| TPS259470L servo eFuse | 3 A | 0.40 W | 41.7 K/W, as the motor eFuse | 67 °C | 100 °C |
| LM3409 light controller | bias and gate drive | small | 54.4 K/W (SNVS602L p5 7.4) | 56 °C | 100 °C |

The Flat Panel figures come from `hw/calc/flat_panel.py` (REQ-FP), which already used datasheet thermal resistances and this junction rule. Its eFuses take the 41.7 K/W figure from `stepper.py`.

TMC2209 losses use RDS(on) +50 % hot (datasheet 3.5 p13), which replaces the assumed +40 %.

Box heat (PB-08) is unchanged: 2.8 W in the 11.5 A design case gives 49.5 °C inside air, with 0.5 K margin. That margin rests on the 5 K inside-air and 35 °C outdoor assumptions, which bring-up measures.

## Layout constraints (for the layout gate, #79)

1. Stackup as in decision 1, with L2 GND unbroken under the TMC2209s and the TPS259470L.
2. **BTS7008 ×5: RthJA ≤ 70 K/W per switch** (restated in [#116](https://github.com/xlazam01/Upbox/issues/116), 2026-10-29; it was 300 mm² of top-layer VS copper per switch).
   - **Why a target, not an area:** the 300 mm² came from Fig 10, the 1s0p case on 70 µm copper with no planes. This board has planes, and no switch row has room for 300 mm² of its own top copper.
   - **The limit:** PO-10 allows 121 K/W at 6 A DC (0.58 W from 50 °C to 120 °C). 70 K/W gives 90 °C and leaves 30 K for the board warming under its neighbours and for the estimate below.
   - **How a switch meets it:** at least **8 vias (0.3 mm) in the exposed pad into the L3 +12V plane** (VS is `+12V_IN`), the plane unbroken under the switch, and top VS copper joining the exposed pad around the package. Top-layer area beyond that is margin, not required.
   - **The estimate** [INFERENCE]: the datasheet's 2s2p board gives 33.7 K/W (Rev 1.11 p10 Table 6: two 35 µm inner planes, vias into the first). This board has one 17.5 µm (0.5 oz) +12V plane with the 17.5 µm GND plane coupled to it through the core. A fin model of the spreading puts that at about 1.7 × the JEDEC figure, about 58 K/W. The calc asserts the target is at least 1.7 × 33.7. Bring-up measures it.
3. **IRFS7430 (QRP):** drain tab on at least **645 mm²** (1 in²) of copper.
4. **IPB017N10N5LF (QHS):** drain tab on at least **600 mm²** (6 cm²) of copper.
5. **Shunt:** the datasheet's (S) large-electrode recommended pads (HoCG2512 p2), each pad flowing into the wide input-path pours. Take the Kelvin taps from the pads (REQ-IP).
6. **TMC2209 ×2:** exposed pad soldered, with a thermal via array (at least 9 × 0.3 mm, or the footprint's own 16 × 0.2 mm on a 1 mm grid: more barrel, 10.1 against 8.5 mm of circumference, and #174's low-wicking drill; #114, approved on PR #193) to the L2 GND plane, plus a top-layer GND pour around the driver (datasheet 21.1-21.2). Do not place the two drivers next to each other or next to the switch row. The Base Unit's inner planes are 0.5 oz, so the 30 K/W figure is checked at bring-up (docs/layout/stepper_channel.md R3).
7. **TPS259470L:** at least **8 thermal vias** under the device into the inner planes (the condition of the 41.7 K/W figure).
8. **TPS5430:** PowerPAD soldered, with thermal vias into the GND planes as on the TPS5430EVM (the condition of the 45 K/W figure).
9. **SS34 diodes:** 5 × 5 mm copper on each pad (the condition of the 70 K/W figure).
10. **AO3401A light P-FETs:** drain on copper approaching the datasheet's 1 in² test pad. Q2 is the tightest Flat Panel part at 99 °C against 120 °C.
11. **Servo and light eFuses (TPS259470L):** 8 thermal vias, as in 7.
12. Keep the hot groups (switch row, input path, drivers, servo buck) spread across the board rather than in one corner, so the inside air and the extrusion share the load. This is the basis of PB-08.
