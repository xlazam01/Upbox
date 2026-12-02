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

Fixed: HSE crystal on PF0/PF1, USB on PA11/PA12, SWD on PA13/PA14 (PA14 is also BOOT0), NRST on pin 12.

| Function | Pins |
|---|---|
| Internal I2C (I2C1, 400 kHz): INA226 ×1 (input), AT24C256C, TCA6416A, Extension TLA2528 | PB6 SCL, PB7 SDA |
| Ambient Sensor I2C (I2C2, 100 kHz) | PB3 SCL, PB4 SDA |
| TMC2226 single-wire UART (USART2 half-duplex) | PD5 |
| IS sense, Base Unit (ADC) | PA0 PO6, PA1 PO3-1, PB0 PO3-2, PB1 Dew 1, PB2 Dew 2 |
| Dew Probes, Base Unit (ADC) | PC4, PC5 |
| IN / DEN, Base Unit | PA10 PO6 (pull-up, on at power-up), PA7 PO3-1, PA15 PO3-2, PB5 Dew 1, PC3 Dew 2, PC7 DEN |
| Input protection | PC12 PGD (EXTI), PC8 UVLO latch, PD9 INA226 ALERT (EXTI) |
| Steppers, Base Unit | PC6 STEP1 (TIM3_CH1), PC9 DIR1, PC0 DIAG1, PC15 HOME1; PB9 STEP2 (TIM4_CH4), PC10 DIR2, PC2 DIAG2, PC13 HOME2; PC11 ENN |
| Flat Panel Port | PB8 servo (USART3 half-duplex, TIM16_CH1 for RC PWM), PC1 Light PWM (TIM15_CH1), PA4 light setpoint, PA2 Servo V+ sense (ADC1_IN2, replaces the Servo Rail INA226) |
| Fan Output (#83) | PA3 PWM (TIM15_CH2, 25 kHz with the Light PWM), PB10 tach (EXTI10); eFuse EN and FLT on expander P14, P15 |
| Expander INT, VBUS sense | PD8, PC14 |
| Extension Module, over the link | PB13 IN PO6, PB12 IN Dew 3, PB15 IN Dew 4, PD0 DEN, PA8 STEP3 (TIM1_CH1), PD1 DIR3, PD4 DIAG3, PD3 HOME3, PD2 ENN, PD6 stepper eFuse EN |
| Spare, to the link | PA5, PA6, PA9, PB11, PB14 (PA5, PA6 and PB11 ADC-capable; PA9 and PB14 digital only since #154) |
| Spare, not routed | none. Decided on #21, 2026-10-25: the #40 link keeps its 12 GND pins, so it has room for only 5 spare signals, and the pins left over stay unconnected on the Base Unit. PA3 and PB10 went to the Fan Output (#83, 2026-10-26); PA2 went to the Servo V+ sense (#126 follow-up, 2026-10-28). |

How the choices were made:

- **Steppers** each get their own timer (TIM3, TIM4, TIM1), so step rates are independent. The Light Output PWM is on TIM15_CH1 and the fan PWM on TIM15_CH2, so both run at one frequency (25 kHz); the servo RC PWM is on TIM16. TIM14 stays free for the G0B0 light setpoint.
- **Analog inputs** use the seven ADC pins that are not ROM-bootloader probe pins (PA0, PA1, PB0, PB1, PB2, PC4, PC5). The Servo V+ sense came later and takes PA2, the last free ADC pin, which is a probe pin; a divider output tolerates a bootloader drive.
- **Interrupt inputs** (PGD, ALERT, expander INT, DIAG ×3, HOME ×3, VBUS, fan tach) are on eleven different pin numbers, so each has its own EXTI line.
- **Bootloader probe pins** (AN2606 via #36: PA2/PA3, PA9/PA10, PC10/PC11, PB6/PB7, PB10/PB11, PA4–PA7, PB12–PB15, PD0/PD1) carry only MCU outputs with a defined bias, the internal I2C bus (no device at 0x5D), analog inputs or spare pins. The USART RX probe pins carry outputs pulled **high**, the UART idle level: PA10 (IN of the 6 A Base output), PC11 (ENN) and PA3 (fan PWM; the fan eFuse is off at reset). PB10 (USART3_TX probe pin) carries the fan tach input behind its 10 kΩ series resistor, so a bootloader driving it meets only that resistor.
- **Pins the bootloader drives high** (#154, AN2606 Rev 70 Table 111, `hw/datasheets/st-an2606-system-memory-boot.pdf`): the bootloader configures the USART TX pins (PA9, PA2, PC10) and the FDCAN TX pin (PD1) as push-pull outputs idling high, and drives the SPI MISO pins (PA6, PB14) to 3.3 V. A 10 kΩ bias cannot hold such a pin, so none of them may carry an output IN line. `IN_PO3_1` moved from PA9 to PA7 and `IN_DEW3` from PB14 to PB12 (SPI MOSI/NSS inputs with pull-down, so the bootloader holds them off). LINK_SPARE3 and LINK_SPARE5 took PA9 and PB14 and lost their ADC input. The full pin list is in REQ-MCU open point 7.
- **Extension signals** sit together on pins 33–56 (PB13–PB15, PA8, PD0–PD6), the side the link socket should face.

## Open before approval

1. **CubeMX re-save: done** (2026-10-25, CubeMX 6.15.0, DB.6.0.150). CubeMX kept every pin and label and renamed the DAC signal to `COMP_DAC11_group`, which the check maps back to DAC1_OUT1. It shows PA4, PC4 and PC5 in yellow because their peripheral modes are unticked (DAC1 OUT1; ADC1 IN17, IN18). That is cosmetic, since CubeMX generates no code here (ADR 0009). Ticking them in CubeMX would make the pinout view all green. Re-saved again after the PA2 Servo V+ sense (2026-10-28, CubeMX 6.18.1, kept 6.15 compatible): CubeMX added ADC_CHANNEL_2 to the ADC1 channel list and changed nothing else. Re-saved again after the #154 pin swap (PA7 `IN_PO3_1`, PB12 `IN_DEW3`, 2026-10-28): the file came back byte-identical.
2. **Datasheet checks** (#21 criteria): G0B1 datasheet (DS13560) for drive strength and 5 V tolerance. All signals are 3.3 V, and VBUS arrives through a divider. AN2606 for the DFU entry and the bootloader probes listed above. The pin data shows signal availability only, not electrical limits.
3. **Bias choices** marked in `board_pins.toml` that no ticket decided: ENN pull-up (drivers disabled at reset) and the DEN pull-downs.
