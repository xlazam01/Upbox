# Own firmware on STM32Cube HAL, not OnStepX

UpBox V3 ran as plugins on OnStepX, which pushed flash to about 93%, imposed an LX200-style command set and a 2 s dew time-proportioning window, and tied the ASCOM side to the OnStep driver. UpBox now runs its own firmware: STM32Cube HAL/LL built with PlatformIO, a cooperative superloop with no RTOS (only stepper pulse generation runs in timer ISRs), restricted C++17 (no exceptions, RTTI or heap after init), and updates through the STM32 ROM USB DFU bootloader with no custom bootloader.

## Considered Options

- **Zephyr**: portable and has a good USB stack, but heavy and devicetree overhead is poor value for a single board.
- **Arduino-STM32**: fast start, but opaque USB CDC and timer control and the same flash bloat that hurt V3.
- **FreeRTOS on HAL**: unnecessary for a workload of USB CDC, a few I2C sensors, DMA ADC, PWM and three steppers; adds stack sizing and debugging cost.

## Consequences

- The MCU must have USB DFU in ROM and enough timers for three STEP/DIR channels plus Dew Channel PWM.
- Dew PWM cadence is no longer fixed by firmware and becomes a power-topology choice.
