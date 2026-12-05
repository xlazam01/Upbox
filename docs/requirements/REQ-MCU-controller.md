# REQ-MCU: Controller MCU block contract

Status: **REVIEW** (schematic frozen at G2 #128, 2026-10-28) · Owner: MartinLaza · Created 2026-10-26 · Issue #36

The contract for the MCU sheet of the Base Unit (`mcu.kicad_sch`), written before the circuit (SCH-CAL-01). It holds the STM32G0B1RCT6 and what sits directly around it: supply decoupling and the analog supply filters, the HSE crystal, reset, DFU entry, the internal I²C pull-ups and the DEN pull-down. The pin assignment itself is `fw/pinmap/UpBox.ioc` and its generated `hw/pins/mcu_pins.json` (ADR 0009). Every other pin's bias resistor sits on the sheet of the part it drives. Terms follow [`GLOSSARY.md`](../../GLOSSARY.md). Checks are listed in [TRACE-MCU](TRACE-MCU.md); the numbers live in `hw/calc/mcu.py`.

**SHALL** is mandatory. **Check**: **CALC** is an assertion in the calculations, **CI** a script or ERC, **HR** human review at the design-note approval.

## Decided inputs

- STM32G0B1RCT6 in LQFP64. The G0B1RET6 fits unchanged, and the STM32G0B0RET6 is the second source on the same footprint. Firmware uses only peripherals both parts have, and stays ≤ 256 KB ([#36](https://github.com/xlazam01/Upbox/issues/36), ADR 0010).
- An 8 MHz HSE crystal on PF0/PF1 is always fitted. The PLL gives 64 MHz SYSCLK and 48 MHz USB (#36).
- VDD/VDDA (pin 8) and VREF+ (pin 7) are fed through GZ1608D601TF ferrites with ceramic decoupling. VREFBUF is unused, so the Dew Probe dividers stay ratiometric ([#37](https://github.com/xlazam01/Upbox/issues/37)).
- The internal I²C runs at 400 kHz and carries one INA226 (input; the Light Output and Servo Rail ones went with #126 and its follow-up), the AT24C256C, the TCA6416A, and the TLA2528 over the link. The TCA6416A RESET is tied to NRST ([#39](https://github.com/xlazam01/Upbox/issues/39)).
- There is no DFU button ([Decide whether the DFU plunger can be removed](https://github.com/xlazam01/Upbox/issues/102), replacing #78): the first firmware goes on over SWD, and later updates start from the host's update command over USB, on which the firmware jumps to the ROM bootloader. The status LEDs are on the I/O expander (#39).
- +3V3 is 3.22–3.42 V ([REQ-LP](REQ-LP-logic-power.md)). Maximum ambient inside the box is 50 °C, as in REQ-PO.

## Interface

Every net in `hw/pins/mcu_pins.json` that leaves this sheet becomes a sheet pin, named after its net (inputs left, outputs right). In addition:

| Label | Direction | Meaning |
|---|---|---|
| `SWDIO`, `SWCLK`, `NRST` | bidirectional | Programming connector (type at the root) |
| `VREF_PROBE` | output | The VREF+ node, for the Base Unit Dew Probe pull-ups ([REQ-SN](REQ-SN-sensors.md)) |
| `+3V3`, `GND` | system rails | Supply from REQ-LP; ground |

## Requirements

| ID | Summary | Requirement | Check |
|---|---|---|---|
| MC-01 | VDD within 1.7–3.6 V behind its ferrite; the ferrite carries the MCU current at ≤ 80 % of rating. | VDD SHALL stay within the MCU's 1.7–3.6 V range behind the VDD ferrite, and the ferrite SHALL carry the MCU's current at ≤ 80 % of its rating. | CALC |
| MC-02 | VDD/VDDA, VREF+ and VBAT decoupled as DS13560 Figure 15 shows; capacitors rated ≥ 2 × +3V3. | VDD/VDDA and VREF+ SHALL be decoupled at least as DS13560 Figure 15 shows (100 nF + 4.7 µF and 100 nF + 1 µF), VBAT tied to `+3V3` with 100 nF, every capacitor rated ≥ 2× `+3V3` max. | CALC |
| MC-03 | VREF+ stays at or above 2.0 V and never exceeds VDDA. | VREF+ SHALL stay at or above 2.0 V and never exceed VDDA. | CALC |
| MC-04 | HSE crystal starts with margin, stays within ±500 ppm, is driven no harder than the reference design, works down to −20 °C. | The HSE crystal SHALL start with margin (gm_crit ≤ 50 % of the MCU's maximum), stay within ±500 ppm in total (load pull over the stray range, tolerance, temperature, 10 years of ageing), be driven no harder than the reference design (8 MHz 3225 on 2 × 10 pF without REXT, the WeAct STM32G0B1 CoreBoard) and work down to −20 °C. **Accepted deviation (MartinLaza 2026-12-01, review S2):** the full-rail drive bound is over the crystal's 100 µW rating; the reference design runs higher still. REXT on OSC_OUT stays fitted at 0 Ω. | CALC + TEST |
| MC-05 | NRST has the datasheet 100 nF and reads high with the expander's reset input on it. | NRST SHALL carry the datasheet's 100 nF and read high with the expander's reset input on it. | CALC |
| MC-06 | Boots from flash without a probe; ROM bootloader on the host's command; SWD keeps working. | Without a probe, PA14-BOOT0 SHALL stay below VIL so the MCU boots from flash; the firmware SHALL enter the ROM bootloader on the host's update command and SHALL keep PA13/PA14 as SWD; SWD SHALL still work on PA14. | CALC + HR |
| MC-07 | Every analog source within the ADC's maximum source impedance at the firmware sampling time. | Every analog source SHALL be within the ADC's maximum source impedance at the 39.5-cycle sampling time firmware uses. | CALC |
| MC-08 | In a Power Output fault, current injected into the IS pins stays within the datasheet limits. | In a Power Output fault, the current injected into each IS pin and into all of them together SHALL stay within the datasheet limits. | CALC |
| MC-09 | Internal I²C pull-ups meet the Fast-mode 300 ns rise time and the 3 mA sink limit. | The internal I²C pull-ups SHALL meet the Fast-mode rise time (300 ns) at the bus capacitance and the 3 mA sink limit. | CALC |
| MC-10 | GPIO current totals within the datasheet limits; PC13–PC15 carry slow inputs only. | The GPIO current totals SHALL stay within the datasheet limits; PC13–PC15 carry slow inputs only (pin-map check). | CALC + CI |
| MC-11 | DEN is low while the MCU is in reset and reaches the switches' high level when driven. | The Base Unit's DEN line SHALL be low while the MCU is in reset (diagnosis off) and still reach the switches' input high level when driven. | CALC |
| MC-15 | TMC2209 UART pull-up rises within 10 % of a bit at 115200 Bd; series resistor limits a collision. | The TMC2209 single-wire UART (PD5, USART2 half-duplex, open drain) SHALL have a pull-up that meets a 10 %-of-bit rise time at 115200 Bd, and a series resistor that keeps a collision with a driver within the pin's current (added on PR for #34). | CALC |
| MC-12 | Takes the STM32G0B0RET6 unchanged: same footprint, NRST pin, no remap, crystal fitted. | The board SHALL take the STM32G0B0RET6 unchanged: same footprint, pin 12 only NRST, no PA9/PA10 remap, crystal always fitted. | CI (pin map) + HR |
| MC-13 | External parts follow DS13560; deviations listed with reasons. | The external components SHALL follow DS13560 (Figure 15 p65, Figure 20 p84, Figure 27 p100); every deviation SHALL be listed with its reason in the design note. | HR (SCH-CAL-04) |
| MC-14 | Every part in hw/parts.toml with a stocked LCSC number; each Extended part names a stocked alternative. | Every part SHALL be in `hw/parts.toml` with an LCSC number in stock; Basic parts are preferred, and every Extended part SHALL name a stocked alternative (ADR 0005). | CI |
| MC-16 | Firmware strobes UCPD1/2_STROBE first thing at start-up; the reset-time pull-downs are safe. | Firmware SHALL set UCPD1_STROBE and UCPD2_STROBE in SYSCFG_CFGR1 as its first start-up action, so the UCPD dead-battery pull-downs on PB15, PA8, PD0 and PD2 are released (DS13560 Rev 2 p55, Table 12 note 3; #149, review STRICT-06 / STRICT2-07, triage A4). Between reset and the strobe each of those pins SHALL be safe with a pull-down: PB15 `STEP_EFUSE_EN_EXT` Extension motor rail off, PA8 `IN_PO3_1` 3 A Output 1 off, PD0 `HSWAP_UVLO_LATCH` latch released (the input stage runs, as with the MCU unpowered), PD2 `IN_DEW2` Dew Channel 2 off (pin map re-checked in the 2026-12-01 review, S5). | HR (firmware start-up code) |

## Application circuit and deviations

`+3V3 → FBVDD → VDD/VDDA` (CVDD1 4.7 µF, CVDD2 100 nF) `→ FBREF → VREF+` (CREF1 1 µF, CREF2 100 nF). VBAT goes to `+3V3` with CVBAT. Y1 sits on PF0/PF1 with CX1/CX2 to GND, and NRST has CNRST to GND. On PA14-BOOT0, RBOOT goes to GND and RBTN to `DFU_BTN`. RSCL/RSDA pull PB6/PB7 up to `+3V3`, RDENPD pulls DEN_BASE down to GND, and PD5 reaches the `TMC_UART` bus through RUART with RUARTPU to `+3V3`.

The deviations below were approved by MartinLaza on 2026-10-26 (PR #57).

| Item | Datasheet / ticket | This design | Reason |
|---|---|---|---|
| VREF+ feed | #37: VDD/VDDA and VREF+ each on a ferrite from `+3V3` | **FBREF fed from the VDD/VDDA node**, behind FBVDD | With two ferrites in parallel from `+3V3`, the MCU current through FBVDD leaves VREF+ up to about 13 mV above VDDA. DS13560 Table 61 requires VREF+ ≤ VDDA. Chained, VREF+ is always the lower one |
| VDD bulk capacitor | #37: 1 µF ‖ 100 nF | 4.7 µF ‖ 100 nF | DS13560 Figure 15 asks for 4.7 µF on VDD/VDDA |
| Crystal | #36: C12674 HC-49S, or C115962 5032 | **C2682775** YXC X32258MOB4SI 3225-4P, 8 MHz 12 pF, −40 to 85 °C (Extended; alternative C2842191) | MartinLaza 2026-11-30: 3225 instead of 5032 for board space. No Basic 8 MHz 3225 exists; the 20 pF 3225 (180 Ω) fails the gm_crit margin, the 12 pF one passes. C12674 is rated −20 to 70 °C only |
| Load capacitors | #36 open: ~30–33 pF | 4.7 pF C0G (C1569, Preferred) | Kept low on purpose: with 6.5–10 pF stray per pin (CIO 5 pF, DS13560 p94, plus the track; p84 gives 10 pF as a rough estimate) the crystal sees 5.6–7.4 pF instead of 12 pF and runs 75–125 ppm fast, far inside USB's ±2500 ppm, while the drive stays low (review 2026-12-01 S2) |
| REXT (added 2026-11-30) | AN2867: series resistor on OSC_OUT to limit drive level | 0 Ω 0402 (C17168) | Kept at 0 Ω. It cannot trim the drive usefully: gm_crit reaches the 50 % margin at about 180 Ω and the MCU's maximum at about 510 Ω (review 2026-12-01 S2). The drive is accepted against the reference design (MC-04) |
| DFU entry | #36 open: option bytes | Option bytes nBOOT_SEL = 0, nBOOT1 = 1: the BOOT0 pin selects the boot. 10 kΩ pull-down on PA14-BOOT0, no button ([#102](https://github.com/xlazam01/Upbox/issues/102)) | The firmware jumps to system memory on the host's update command. Recovery of a broken firmware is over SWD with the end plate off |
| I²C pull-ups | not decided | 2.2 kΩ on PB6/PB7 | Inside the Fast-mode window at an estimated 150 pF |
| DEN pull-down | pin map open point 3 | 100 kΩ on DEN_BASE | Keeps diagnosis off in reset and in the ROM bootloader. The Extension Module's DEN gets its own on that board |
| TMC UART (added with REQ-ST, approved 2026-10-26) | #34: 1 kΩ TX/RX, single wire | 1 kΩ in series from PD5, 4.7 kΩ pull-up to `+3V3` on the bus | TMC2226 Figure 4.1; the MCU pin runs half-duplex open drain, so the bus needs a pull-up |

## Open points

1. **I²C bus capacitance** (150 pF) is an estimate. The 2.2 kΩ pull-up sits at 94 % of the rise-time limit. If the link adds more than about 10 pF, drop to 1.5 kΩ, which still passes the 3 mA sink limit.
2. **Programming connector:** SWD (SWDIO, SWCLK, NRST) is a sheet interface. At the root, SWDIO and SWCLK go to J15: a JST PH 1×3 2.0 mm footprint (B3B-PH-K-S, C131339), DNP and hand-fitted when needed, so no setup fee. Pinout 1 GND, 2 SWCLK, 3 SWDIO ([#103](https://github.com/xlazam01/Upbox/issues/103)). Without NRST there is no connect-under-reset, so the firmware must not reconfigure PA13/PA14 or stop the debug clock (MC-06); without VTref, a probe that senses the target voltage (genuine ST-LINK) needs it from `+3V3` by a flying lead.
3. **G0B0 DFU:** the G0B0's ROM DFU runs from the HSE. Its accepted HSE frequencies in AN2606 are still unchecked, and DFU on a G0B0 board must be bench-tested before relying on the second source (#36).
4. **Current assumptions:** peripheral current (10 mA), GPIO load current (10 mA) and bus capacitance are listed in the report until bring-up.
5. **The other ENN and IN bias resistors** belong to the stepper (#34) and Power Output sheets. The ENN pull-up value is still undecided (pin map open point 3).
6. Passive ratings come from the JLCPCB/LCSC listings, not manufacturer datasheets.
7. **Pins the ROM bootloader drives (#154, review STRICT2-08).** AN2606 Rev 70 §50.1, Table 111 (p265–267): on the G0B1 the bootloader brings up USART1/2/3, I2C1/2, SPI1/2, USB DFU and FDCAN1 before it waits for a host. The firmware enters it by a jump on the host's update command (MC-06). Effect on the pin map (`fw/pinmap/UpBox.ioc`):

   | Pin | Bootloader use | Our net | Effect while the bootloader runs |
   |---|---|---|---|
   | PA9 | USART1_TX, AF push-pull, pull-up (idles high) | `IN_PO3_1` | **3 A Output 1 turns on** (camera port, A3) |
   | PB14 | SPI2_MISO; driven to 3.3 V once its TX DMA is enabled (note 1, p267) | `IN_DEW3` | **Extension Dew Channel 3 turns on** (Extension only) |
   | PA2 | USART2_TX, idles high | `LIGHT_VSENSE` | 3.3 V into the pin 3 divider node (15 kΩ to GND); harmless |
   | PC10, PD1 | USART3_TX, FDCAN1_TX, high | `DIR2`, `DIR3` | Direction lines only; drivers stay disabled (PC11 below) |
   | PA6 | SPI1_MISO, 3.3 V | `LINK_SPARE2` | Unused link spare |
   | PA10, PA3, PC11, PD0 | RX inputs with pull-up | `IN_PO6_BASE`, `FAN_PWM`, `ENN_BASE`, `DEN_EXT` | Host Output stays on (as at power-up); fan PWM pin pulled low (inverted, eFuse state unchanged); Base drivers disabled; Extension diagnosis on |
   | PA4, PA5, PA7, PB12, PB13, PB15 | SPI inputs with pull-down | `LIGHT_SET`, spares, `IN_PO6_EXT`, `IN_DEW4` | Light setpoint 0, Extension outputs off |
   | PB6/PB7, PB10/PB11 | I2C1/I2C2 target at 0x5D, open drain, pull-up | `I2C_INT_*`, `FAN_TACH`, `LINK_SPARE4` | 0x5D is free on the internal bus |
   | PA11/PA12 | USB DFU | USB | as intended |

   PA9 and PB14 were the two outputs the bootloader switched **on**. **Decided 2026-10-28 on #154 (MartinLaza):** `IN_PO3_1` moves from PA9 to **PA7** and `IN_DEW3` from PB14 to **PB12**. Both are SPI inputs with pull-down in the bootloader, so it holds both outputs off. LINK_SPARE3 and LINK_SPARE5 move to PA9 and PB14 and lose their ADC input (DS13560 pin table: PA7 ADC_IN7 and PB12 ADC_IN16; PA9 and PB14 have none). PA9 is no longer biased low by the IN pull-down, so its UCPD dead-battery role in reset is left to the STROBE start-up rule (#149, STRICT2-07). The table above shows the pin map before the swap.

   **The same pins on the current map (floorplan R3 and later, re-checked in the 2026-12-01 review, S5):**

   | Pin | Bootloader use | Our net | Effect while the bootloader runs |
   |---|---|---|---|
   | PA9 | USART1_TX, push-pull, idles high | `ENN_EXT` | Extension drivers disabled |
   | PA2 | USART2_TX, idles high | `LIGHT_VSENSE` | 3.3 V into the Servo V+ divider node; harmless |
   | PC10, PD1 | USART3_TX, FDCAN1_TX, high | `DIR2`, `LINK_SPARE1` | Direction line only (drivers disabled, `ENN_BASE` pulled up); unused spare |
   | PA6, PB14 | SPI1/SPI2 MISO, 3.3 V | `STEP1`, `LINK_SPARE2` | A step edge with the drivers disabled; unused spare |
   | PA10, PA3, PC11 | USART RX inputs with pull-up | `IN_PO6_BASE`, `FAN_PWM`, `FAN_TACH` | Host Output stays on (as at power-up); fan eFuse off at reset; tach input |
   | PD0 | FDCAN1_RX input with pull-up | `HSWAP_UVLO_LATCH` | 0.55 V at most against R204 4.7 kΩ (review 2026-11-29, 2.1): latch stays released |
   | PA4, PA5, PA7, PB12, PB13, PB15 | SPI inputs with pull-down | `LIGHT_SET`, `IN_PO6_EXT`, `IN_DEW4`, `IN_DEW3`, `I2C_INT_SCL`, `STEP_EFUSE_EN_EXT` | Light setpoint 0, Extension outputs and motor rail off; SCL stays high on its 2.2 kΩ |
   | PB6/PB7 | I2C1 target at 0x5D, open drain, pull-up | `LINK_SPARE4`, `STEP2` | A step edge with the drivers disabled |
   | PB10/PB11 | I2C2 target at 0x5D, open drain, pull-up | `IN_PO3_2`, `I2C_INT_SDA` | 0.55 V at most against R1303 4.7 kΩ (review 2026-11-29, 2.3): Output 2 off; 0x5D is free on the internal bus |
   | PA11/PA12 | USB DFU | USB | as intended |
