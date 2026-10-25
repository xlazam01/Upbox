# STM32G0B1 primary, STM32G0B0RET6 second source on one LQFP64 footprint

The controller is the STM32G0B1RCT6 (LCSC C3034735, 256 KB). The RET6 (C2829307, 512 KB) can be fitted unchanged whenever JLCPCB stocks it. On 2026-10-25 the RET6 and every LQFP64 G0B1 variant had zero or near-zero JLCPCB stock: RCT6 131 pcs, RBT6 190 pcs. The named second source is the value-line **STM32G0B0RET6** (C3230954, 2983 pcs, 512 KB) on the same footprint, which amends ADR 0005's "the MCU stays within the STM32G0B1 family". The G0B0 is pin-compatible but has fewer peripherals: no DAC, TIM2, LPUART, LPTIM, COMP, FDCAN, UCPD or HSI48/CRS, and its ROM USB DFU needs an HSE crystal. The board and firmware are therefore designed so that either part works.

## Considered Options

- **G0B1 only (crystal-less, DAC used directly)**: simplest, but the box can't be built while the G0B1 LQFP64 parts stay out of stock.
- **G0B0RET6 as the primary**: cheapest (~$4.7 per box with crystal and fee) and deep stock, but it gives up the DAC and crystal-less DFU, and every build would be on the value line.
- **STM32G0B1VCT6 (LQFP100, 985 pcs)**: 89 GPIO and could drop the I/O expander, but it is a larger package on a ≤100 mm board, a different footprint with no in-stock sibling, and ADC1 still has only 16 external inputs.
- **STM32G0B1RBT6 as the fallback**: same footprint and full G0B1 feature set, but its 128 KB flash breaks the 256 KB firmware floor.

## Consequences

- An 8 MHz HSE crystal (Basic, e.g. C12674) on PF0/PF1 is **always fitted** and clocks both parts: PLL VCO 192 MHz, /3 for 64 MHz SYSCLK, /4 for 48 MHz USB. This costs two GPIO, and a G0B1 that has HSI48 still uses it.
- Firmware uses only peripherals that both parts have: no TIM2, LPUART, LPTIM, COMP, FDCAN, UCPD or CRS. It builds per target, and its image must fit in 256 KB.
- The Light Output setpoint leaves PA4 through an RC low-pass filter. On a G0B1 it comes from DAC1_OUT1; on a G0B0 it comes from TIM14_CH1 PWM.
- The board must stay G0B0-safe. Pin 12 is only NRST, never PF2. The PA9/PA10 → PA11/PA12 pin remap is never used: on a G0B0, pins 37 and 42 would become NC, and USB needs pins 43 and 44 anyway.
- The ADR 0009 CI check should also verify each `.ioc` signal against `STM32G0B0RETx.xml`, except the PA4 DAC function.
