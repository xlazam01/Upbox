# MCU: layout constraints

`[placement.mcu]` in `hw/base_unit/board.toml` (#117). U801 sits at (75.0, 49.5) in the Rev2 MCU rect `[56, 44, 84.5, 64]`, its right side (pins 33–48) facing the J14 pins. The table starts from the #114 block test (`hw/blocktest/mcu`, [fanout_spike_114.md](fanout_spike_114.md)), which routed all 56 signal pins on F.Cu. Status values as in [input_protection.md](input_protection.md).

## Documents

| Part | Role | Document | Layout guidance |
|---|---|---|---|
| STM32G0B1RCT6 (LQFP64) | U801 | ST DS13560 Rev 2: §5.1.6 Fig. 15 (p65), §5.3.7 HSE + Fig. 20 (p83–84), §5.3.15 Fig. 27 (p100) | Yes: supply pairs decoupled by ceramics "as close as possible to, or below" the pins; HSE resonator and load caps "as close as possible to the oscillator pins"; the NRST capacitor "as close as possible to the device". AN2867 named for crystal selection |
| YSX321SL X32258MOB4SI 8 MHz 12 pF (3225-4P) | Y801 | YXC YSX321SL specification Rev A0.0 p3 (pads 1/3 crystal, 2/4 GND, suggested land) | None. MCU-10, MCU-44 and MCU-50 apply; R802 (REXT, 0 Ω) sits in the PF1 run for the drive-level trim (MC-04) |
| JST PH 3-pin, SWD (DNP) | J15 | — | None. MCU-18 (GND beside SWDIO/SWCLK, traces < 50 mm, away from the crystal) |
| 0402/0603 passives, ferrites | C801–C808, L801, L802, R801, R803–R807 | — | None; MCU-07, MCU-30 and the § Placement review apply |

## Constraints

| ID | Tier | Constraint (source) | Status |
|---|---|---|---|
| MC-L1 | T1 | 100 nF on VBAT, VREF+ and VDD/VDDA as close as possible to their pins (DS13560 §5.1.6; MCU-07 ≤ 3 mm, MCU-30 power pad to the pin) | check: C803.1 → .6 ≤ 3.0 (2.37), C805.1 → .7 ≤ 3.0 (2.20), C802.1 → .8 ≤ 3.0 (2.15), all facing. A 0402 can't sit in the 0.5 mm pin row, so they stand in a column at 1 mm pitch |
| MC-L2 | T1 | Bulk and filter behind the 100 nF, so current reaches the pin through the small cap first (MCU-02, MCU-07) | check: C801 (4.7 µF) → .8 ≤ 6.0 (5.77), C804 (1 µF) → .7 ≤ 6.0 (5.45), L801 → .8 ≤ 6.5 (5.90), L802 → .7 ≤ 6.5 (6.27) |
| MC-L3 | T1 | Caps reach the GND plane through ≥ 2 vias a pad, none shared (PW-12, MCU-07) | ok: no fan-out shortage on C801–C808. CVDD1 sits 0.3 mm lower than on the block test so C804 gets its second via |
| MC-L4 | T1 | HSE crystal and load caps as close as possible to PF0/PF1; traces < ~10 mm (DS13560 §5.3.7; MCU-44) | check: C807.1 → .10 ≤ 7.5 (7.16), C806.1 → .11 ≤ 9.0 (8.95); Y801 pad 2 (PF0) nearest pin 10, 2 mm from the pin tips (MCU-09) |
| MC-L5 | T1 | No signals under the crystal, L2 GND whole beneath it (MCU-10) | check: `keepout` copper "MCU_1 Y1 no signals" between Y801's pads across its courtyard, tracks and vias forbidden on every layer, fills allowed. The router sees it as a DSN keep-out |
| MC-L6 | T1 | No vias on the crystal nets (MCU-50) | review (#118/#119): the load caps sit on Y801's pads, so PF0/PF1 need none |
| MC-L7 | T1 | NRST capacitor as close as possible to the device (DS13560 §5.3.15) | check: C808.1 → .12 ≤ 3.0 (2.15), in the cap column straight out from pin 12. The block test had it under the crystal at 8 mm; Y801 and its caps moved 0.6 mm down to make room |
| MC-L8 | T2 | Pull resistors at the pin they serve, on its side (§ Placement review 1–3) | check: R801 (BOOT0) → .46 ≤ 3.0 (2.42), R805 (DEN_BASE) → .39 ≤ 3.0 (2.42), R806 (UART series) → .55 ≤ 3.0 (2.12), R807 → .55 ≤ 5.0 (4.01, on R806's bus side, `face = false`), R803 → .60 ≤ 4.0 (2.81), R804 → .61 ≤ 4.5 (2.86) |
| MC-L9 | T2 | SWD: GND beside SWDIO/SWCLK, short, away from the crystal (MCU-18) | ok: J15 pins GND, SWCLK, SWDIO in a column at (81, 39.5–35.5), above pins 45–46 on the far side of U801 from Y801, about 11 mm. J15 pads stay above y 41, out of the J14 spine's In2 window |
| MC-L10 | T1 | Keep the J14 spine above its floor (#121, PB-10) | ok: narrowest 8.5 oz·mm (floor 8.2), link 295.2 mm against 294.8 on main; PB-10 0.1325 W of 0.14 |
| MC-L11 | T2 | No vias in soldered pads (§ Placement review 8, #174) | ok: dogbones only |

## Position

- **x 75.0** (the seed had 77.5): the BOOT0 and DEN_BASE pull-downs sit 8.6 mm right of the axis and must clear J14's courtyard (x 84.94).
- **y 49.5** (the seed had 54.0): the Light+ hop (#195) crosses the bottom-left of the MCU rect on F.Cu at y 60–62, with 4 vias at x 65.6. At y 54 the crystal and its caps landed on those vias (5 clearance and 2 hole-clearance errors). At 49.5 the crystal cluster ends at y 58.1.

## Routing notes

- **R1: the HSE.** PF0 and PF1 go straight to Y801's pads on F.Cu, with the load caps on the far side of each pad (MCU-10: caps at the trace end).
- **R2: pins 12–16** leave left under the cap column or down past the crystal. The block test routed them on F.Cu with the crystal in the same place.
- **R3: J14 signals** leave right from pins 33–48. The pull-downs at pins 39 and 46 sit in that lane, as they did on the block test.

## Deviations

None.

## Schematic findings

None.
