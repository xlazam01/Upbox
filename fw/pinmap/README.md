# Pin map

The STM32G0B1 pinout and every other UpBox pin (ADR 0009, issue #21).

| File | What it holds | Edited by |
|---|---|---|
| `UpBox.ioc` | MCU pin → signal and net label (the GPIO label) | STM32CubeMX only |
| `board_pins.toml` | I/O expander lines, the board-to-board link pinout, and per-net facts the `.ioc` cannot hold (run-time alternate signal, G0B0 replacement, reset bias) | hand |
| `st/` | ST's pin data, `STMicroelectronics/STM32_open_pin_data` at commit `7d1f1514ed5583ec5007ad91236b4e1d377295b1` (BSD-3-Clause, `st/LICENSE`) | never; replace whole when ST updates |
| `pinmap.py` | Checks the two files against ST's pin data and generates the outputs below | hand |

Generated, never edited by hand:

- `fw/include/upbox_pins.h`: firmware pins, alternate-function numbers, ADC channels and expander bits.
- `hw/pins/mcu_pins.json`: every LQFP64 position with its net and reset bias, plus the link pinout, for the MCU sheet (ADR 0008).

```bash
python fw/pinmap/pinmap.py           # check, then regenerate
python fw/pinmap/pinmap.py --check   # what CI runs
python fw/pinmap/pinmap.py --netlist NET.xml   # each label against U801's net in a schematic netlist
python -m pytest -q fw/pinmap/tests
```

## What the check enforces

- Every `.ioc` signal, and every run-time `alt` signal, exists on its pin in the STM32G0B1 **and** the STM32G0B0RET6 pin data. A G0B1-only signal is allowed only with a named `g0b0` replacement (PA4: DAC1_OUT1 on the G0B1, TIM14_CH1 on the G0B0).
- No peripheral the G0B0 lacks: TIM2, LPUART, LPTIM, COMP, FDCAN, UCPD, CRS (ADR 0010).
- Pin 12 is never PF2. The PA9/PA10 → PA11/PA12 remap is never used (ADR 0010).
- PC13–PC15 (weak pins) carry slow inputs only (#36).
- EXTI lines match their pin numbers. Labels are unique.
- The link carries 8 × 12 V, 12 × GND and 2 × 3.3 V, and no 12 V pin sits next to a signal or 3.3 V pin (#40). Every link signal is an MCU net.
- The generated files match the committed ones.

## The assignment

As in `UpBox.ioc` and `hw/pins/mcu_pins.json` (checked against the hand board's schematic in the 2026-12-01 review). The tables below are a reading aid; the `.ioc` is the source.

Fixed: HSE crystal on PF0/PF1, USB on PA11/PA12, SWD on PA13/PA14 (PA14 is also BOOT0), NRST on pin 12.

| Function | Pins |
|---|---|
| Internal I2C (I2C2, 400 kHz): INA226 ×1 (input), AT24C256C, TCA6416A, Extension TLA2528 | PB13 SCL, PB11 SDA |
| Ambient Sensor I2C (I2C3, 100 kHz), through 100 Ω series resistors (review 2026-11-29, 1.4) | PB3 SCL, PB4 SDA |
| TMC2209 single-wire UART (USART2 half-duplex, through RUART 1 kΩ) | PD5 |
| IS sense, Base Unit (ADC) | PB2 PO6, PB1 PO3-1, PC5 PO3-2, PB0 Dew 1, PC4 Dew 2 |
| Dew Probes, Base Unit (ADC) | PA1 Probe 1, PA0 Probe 2 |
| IN / DEN, Base Unit | PA10 PO6 (pull-up, on at power-up), PA8 PO3-1, PB10 PO3-2, PC9 Dew 1, PD2 Dew 2, PC6 DEN |
| Input protection | PD4 PGD (EXTI), PD0 UVLO latch, PD3 INA226 ALERT (EXTI) |
| Steppers, Base Unit | PA6 STEP1 (TIM3_CH1), PC3 DIR1, PC0 DIAG1, PC14 HOME1; PB7 STEP2 (TIM4_CH2), PC10 DIR2, PB9 DIAG2, PC13 HOME2; PC12 ENN |
| Flat Panel Port | PB8 servo bus (USART3 half-duplex), PC1 `SERVO_DE` (bus driver enable, pull-down), PA4 light setpoint (DAC1_OUT1; TIM14_CH1 on the G0B0), PA2 Servo V+ sense (ADC1_IN2) |
| Fan Output (#83) | PA3 PWM (TIM15_CH2, 25 kHz), PC11 tach (EXTI11); eFuse EN and FLT on the expander |
| Expander INT, VBUS sense | PC2, PC15 |
| Extension Module, over the link | PA5 IN PO6, PB12 IN Dew 3, PA7 IN Dew 4, PD9 DEN, PC8 STEP3 (TIM1_CH1), PA15 DIR3, PD8 DIAG3, PC7 HOME3, PA9 ENN, PB15 stepper eFuse EN |
| Spare, to the link | PD1, PB14, PB5, PB6, PD6 (`LINK_SPARE1`–`5`) |
| Spare, not routed | none: every pin is used (decided on #21, 2026-10-25; the #40 link has room for 5 spare signals). |

How the choices were made:

- **Steppers** each get their own timer (TIM3, TIM4, TIM1), so step rates are independent. The fan PWM is on TIM15_CH2. TIM14 stays free for the G0B0 light setpoint.
- **Analog inputs** use the seven ADC pins that are not ROM-bootloader probe pins (PA0, PA1, PB0, PB1, PB2, PC4, PC5). The Servo V+ sense came later and takes PA2, a probe pin; a divider output tolerates a bootloader drive.
- **Interrupt inputs** (PGD, ALERT, expander INT, DIAG ×3, HOME ×3, VBUS, fan tach) are on eleven different pin numbers, so each has its own EXTI line.
- **Bootloader probe pins** (AN2606 via #36: PA2/PA3, PA9/PA10, PC10/PC11, PB6/PB7, PB10/PB11, PA4–PA7, PB12–PB15, PD0/PD1) carry only MCU outputs with a defined bias, the internal I2C bus (no device at 0x5D), analog inputs or spare pins. What each one does while the bootloader runs is in REQ-MCU open point 7 (re-checked against this map in the 2026-12-01 review): every state is safe.
- **Pins the bootloader drives high** (#154, AN2606 Rev 70 Table 111, `hw/datasheets/st-an2606-system-memory-boot.pdf`): the bootloader configures the USART TX pins (PA9, PA2, PC10) and the FDCAN TX pin (PD1) as push-pull outputs idling high, and drives the SPI MISO pins (PA6, PB14) to 3.3 V. A 10 kΩ bias cannot hold such a pin, so none of them may carry an output IN line. Today PA9 carries `ENN_EXT` (high = Extension drivers disabled), PA2 the Servo V+ sense, PC10 `DIR2`, PD1 and PB14 link spares, and PA6 `STEP1` (its driver is disabled by `ENN_BASE`, pulled up). The full pin list is in REQ-MCU open point 7.
- **Extension signals** are listed in the table above; the link pinout is `[link]` in `board_pins.toml`.

## Open before approval

1. **CubeMX re-save: done** (2026-10-25, CubeMX 6.15.0, DB.6.0.150). CubeMX kept every pin and label and renamed the DAC signal to `COMP_DAC11_group`, which the check maps back to DAC1_OUT1. It shows PA4, PC4 and PC5 in yellow because their peripheral modes are unticked (DAC1 OUT1; ADC1 IN17, IN18). That is cosmetic, since CubeMX generates no code here (ADR 0009). Ticking them in CubeMX would make the pinout view all green. Re-saved again after the PA2 Servo V+ sense (2026-10-28, CubeMX 6.18.1, kept 6.15 compatible): CubeMX added ADC_CHANNEL_2 to the ADC1 channel list and changed nothing else. Re-saved again after the #154 pin swap (PA7 `IN_PO3_1`, PB12 `IN_DEW3`, 2026-10-28): the file came back byte-identical. Re-saved again on 2026-12-21 after PC1 `SERVO_DE` was added as text (review 2026-11-29 1.6, review 2026-12-01 S5): CubeMX kept PC1 as written, replaced I2C1 with I2C3 in `functionlistsort`, renumbered the `Mcu.PinN` list (same 60 pins) and dropped the `PC4.Mode`/`PC5.Mode` lines (the unticked IN17/IN18 modes above). It also wrote `I2C2.Timing` and `I2C3.Timing` = `0x10B17DB5`, its 100 kHz default at 64 MHz. That is not the bus speed: the internal bus I2C2 runs at 400 kHz, and the firmware sets its own timing (ADR 0009).
2. **Datasheet checks** (#21 criteria): G0B1 datasheet (DS13560) for drive strength and 5 V tolerance. All signals are 3.3 V, and VBUS arrives through a divider. AN2606 for the DFU entry and the bootloader probes listed above. The pin data shows signal availability only, not electrical limits.
3. **Bias choices** marked in `board_pins.toml` that no ticket decided: ENN pull-up (drivers disabled at reset) and the DEN pull-downs.
