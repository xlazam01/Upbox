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

Fixed: HSE crystal on PF0/PF1, USB on PA11/PA12, SWD on PA13/PA14 (PA14 is also BOOT0), NRST on pin 12.

| Function | Pins |
|---|---|
| Internal I2C (I2C1, 400 kHz): INA226 ×3, AT24C256C, TCA6416A, Extension TLA2528 | PB6 SCL, PB7 SDA |
| Ambient Sensor I2C (I2C2, 100 kHz) | PB3 SCL, PB4 SDA |
| TMC2226 single-wire UART (USART2 half-duplex) | PD5 |
| IS sense, Base Unit (ADC) | PA0 PO6, PA1 PO3-1, PB0 PO3-2, PB1 Dew 1, PB2 Dew 2 |
| Dew Probes, Base Unit (ADC) | PC4, PC5 |
| IN / DEN, Base Unit | PA10 PO6 (pull-up, on at power-up), PA9 PO3-1, PA15 PO3-2, PB5 Dew 1, PC3 Dew 2, PC7 DEN |
| Input protection | PC12 PGD (EXTI), PC8 UVLO latch, PD9 INA226 ALERT (EXTI) |
| Steppers, Base Unit | PC6 STEP1 (TIM3_CH1), PC9 DIR1, PC0 DIAG1, PC15 HOME1; PB9 STEP2 (TIM4_CH4), PC10 DIR2, PC2 DIAG2, PC13 HOME2; PC11 ENN |
| Flat Panel Port | PB8 servo (USART3 half-duplex, TIM16_CH1 for RC PWM), PC1 Light PWM (TIM15_CH1), PA4 light setpoint |
| Expander INT, VBUS sense | PD8, PC14 |
| Extension Module, over the link | PB13 IN PO6, PB14 IN Dew 3, PB15 IN Dew 4, PD0 DEN, PA8 STEP3 (TIM1_CH1), PD1 DIR3, PD4 DIAG3, PD3 HOME3, PD2 ENN, PD6 stepper eFuse EN |
| Spare, to the link | PA5, PA6, PA7, PB11, PB12 (all ADC-capable) |
| Spare, not routed | PA2, PA3, PB10 (ADC-capable) |

How the choices were made:

- **Steppers** each get their own timer (TIM3, TIM4, TIM1), so step rates are independent. The Light Output PWM is on TIM15 and the servo RC PWM on TIM16. TIM14 stays free for the G0B0 light setpoint.
- **Analog inputs** use the seven ADC pins that are not ROM-bootloader probe pins (PA0, PA1, PB0, PB1, PB2, PC4, PC5).
- **Interrupt inputs** (PGD, ALERT, expander INT, DIAG ×3, HOME ×3, VBUS) are on ten different pin numbers, so each has its own EXTI line.
- **Bootloader probe pins** (AN2606 via #36: PA2/PA3, PA9/PA10, PC10/PC11, PB6/PB7, PB10/PB11, PA4–PA7, PB12–PB15, PD0/PD1) carry only MCU outputs with a defined bias, the internal I2C bus (no device at 0x5D), analog inputs or spare pins. The two USART RX probe pins carry outputs pulled **high**, the UART idle level: PA10 (IN of the 6 A Base output) and PC11 (ENN).
- **Extension signals** sit together on pins 33–56 (PB13–PB15, PA8, PD0–PD6), the side the link socket should face.

## Open before approval

1. **CubeMX re-save.** No CubeMX was available here, so `UpBox.ioc` is written by hand in the CubeMX 6.12 format, the same format as ST's Nucleo-G0B1RE reference. Open it in CubeMX ≥ 6.12, check the pinout view, save, run `pinmap.py`, and commit. CubeMX may rename modes or the DAC signal (`COMP_DAC11_group` is already accepted). The check then confirms that nothing moved.
2. **Spare pins.** The 2×20 link (#40) has room for 5 spare signals, but 8 MCU pins are spare. PA2, PA3 and PB10 stay on the Base Unit unrouted (they could go to test pads). Routing all 8 needs 3 fewer GND pins on the link.
3. **Datasheet checks** (#21 criteria): G0B1 datasheet (DS13560) for drive strength and 5 V tolerance. All signals are 3.3 V, and VBUS arrives through a divider. AN2606 for the DFU entry and the bootloader probes listed above. The pin data shows signal availability only, not electrical limits.
4. **Bias choices** marked in `board_pins.toml` that no ticket decided: ENN pull-up (drivers disabled at reset) and the DEN pull-downs.
