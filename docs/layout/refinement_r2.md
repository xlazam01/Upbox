# Board-level refinement, round 2: scores and proposed block moves

Part of #108. The #165 metrics on the board after #200 and #201 (`pcbgen --check`, `[metrics]`), and four candidate block moves, each run as a `--variant` through `--place --check`. Nothing here is applied to `board.toml` yet. The moves wait for MartinLaza's review.

## Baseline (main, f78a52d + #200)

| Metric | Value |
|---|---|
| Signal nets (no planes, pours or +3V3) | 193, of which 96 are inter-block |
| HPWL (critical nets ×3) | 5307 mm |
| Ratsnest | 3952 mm; 3321 mm of it inter-block |
| Ratsnest crossings | 802; 792 involve inter-block nets |
| Congestion, F.Cu + B.Cu | max 1.92, 95th percentile 0.43, **75 cells over 0.7** |

Where the over-capacity cells are:

| Block | Max | Cells over 0.7 | Cause |
|---|---|---|---|
| MCU_1 | 1.78 | 31 | the LQFP's east side fanning out to J14 through a 3 mm gap (x 81.7 to 84.9) |
| Input_Protection_1 | 1.92 | 12 | the LM5069 (U202) pin field, plus every signal from the lower-left corner squeezing past the Q202 pour's end (y ≈ 65) |
| Stepper_Supply_1, Light_Output_1, IO_Expander_1 | 0.74–0.94 | 5–9 each | local pin fields |

The ratsnest between block pairs, longest first: MCU ↔ J14 312 mm (18 nets), MCU ↔ Stepper Channel 2 228 mm, **IO expander ↔ Servo Rail 207 mm**, Input Protection ↔ MCU 178 mm, MCU ↔ PO5 159 mm. Most of it is fixed by the edge connectors (J9, J10, J12, J14). The one movable hub with a poor position is the IO expander: it sits at the far-left end of its row, away from the eFuse enables it drives (Servo, Light, Fan, Stepper Supply).

![congestion, main vs P1+P2](img/refinement_r2_congestion.png)

## Candidates

| | Move | HPWL | Ratsnest | Crossings | Cells > 0.7 | DRC / checks |
|---|---|---|---|---|---|---|
| **P1** | IO expander and EEPROM swap places in their row, both turned 180° so the MCU side still faces the other chip: IO expander `at = [49.5, 47.5]`, EEPROM `at = [38.0, 47.5]` (1 mm right of the old IO spot, so C2001 clears Q202's courtyard) | −138 | **−101** | +3 | **61** | clean |
| **P2** | MCU 3 mm left, `at = [72.0, 49.5]`: room for the J14 fan-out | +14 | −22 | +15 | 64 | clean |
| **P1 + P2** | both | −123 | **−123** | +19 | **51** | clean |
| P3 | Light Output 2 mm right, to widen the 0.7 mm gap at x 32 | −6 | −4 | −9 | — | **fails**: the fixed Light+ run no longer reaches J13.3, 2 courtyard overlaps |

Scores that weren't worth a variant (in-memory moves, no congestion): MCU turned 90/180/270° (+4 to +67 mm ratsnest, +21 to +118 crossings), MCU ±5 mm vertically (worse), IO + EEPROM row moved up into the free area around H3 (+49 to +128 mm).

![centre, main vs P1+P2](img/refinement_r2_centre.png)

## Recommendation

1. **Take P1.** It's the biggest win: the I2C, eFuse-enable and EXP_INT nets now leave the expander towards the MCU and the eFuses, not across the EEPROM. The red vertical band at x ≈ 30 (Light eFuse enables up to the expander) is gone, and the IO/EEPROM row drops from 5 cells over 0.7 to none.
2. **Take P2 with P1.** The MCU's east side drops from 31 cells over 0.7 (max 1.78) to 22 (max 0.99). The 15 extra crossings are mostly short MCU-to-J14 ratsnest lines that the router untangles inside the fan-out.
3. **Leave the Input Protection hotspot for routing.** It's the LM5069's own pin field, plus the lower-left signals (INA226 I2C and ALERT, HSWAP, PO4 dew sense, Light eFuse) that have to pass under the Q202 pour. No block move fixes it without changing the floorplan's left column. If #119's autoroute struggles there, the fix is a fixed escape for U202/U203 along y ≈ 70 to x 32, not a move.
4. **The free area around H3** (x 30–55, y 29–44, about 300 mm²) stays free. Moving the IO row there scores worse. It's the natural home for the #175 test pads and for any #173 layout-driven additions.
