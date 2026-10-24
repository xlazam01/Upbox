# The CubeMX `.ioc` is the single source of truth for the MCU pinout

The STM32G0B1 pin assignment lives in one committed STM32CubeMX project file, edited only in CubeMX. That file records which pin carries which peripheral signal and alternate function. CubeMX only offers signals a pin actually has, so feature availability is checked at the moment a pin is assigned. Everything else that needs the pinout is generated from that file by a project script and never written by hand: the firmware pin header and the MCU pin list the schematic generator (ADR 0008) uses for the MCU sheet. CubeMX does **not** generate firmware code: clock and peripheral init stay hand-written on STM32Cube HAL/LL (ADR 0001), so builds and CI never need CubeMX. This replaces ADR 0001's "CubeMX is used only for pin and clock planning".

CI cannot run CubeMX, so it checks the `.ioc` against ST's published pin data instead: `STMicroelectronics/STM32_open_pin_data`, the MCU database CubeMX itself uses (BSD-3-Clause), pinned to a commit, file `STM32G0B1R(B-C-E)Tx.xml` for the LQFP64. Every assigned signal must exist on its pin there, including the remappable pins such as `PA11 [PA9]`. CI also checks that the MCU pins in the schematic netlist match the `.ioc`, which replaces the planned "firmware pin map vs netlist" rule check.

## Considered Options

- **Hand-written pin map table in `docs/`** (the original plan for #21): readable, but nothing stops a signal being put on a pin that cannot carry it, and the firmware, schematic and table can drift apart.
- **CubeMX also generates clock and peripheral init code**: less hand-written init, but it puts generated C with user-code sections in `fw/`, and regenerating needs CubeMX, which CI cannot run.
- **CubeMX generates pins and the clock tree only**: smaller, but still generated code that CI cannot reproduce.

## Consequences

- A pin change means editing the `.ioc` in CubeMX, rerunning the generator, and passing CI. Generated pin files carry a "do not edit" header and are regenerated whole.
- The `.ioc` records the CubeMX version it was saved with; contributors use that version or newer.
- Pins on the I2C GPIO expander (ADR 0005) and the Extension Module header are not MCU pins, so CubeMX cannot hold them. They live in one small project file beside the `.ioc`, read by the same generator.
- Clock configuration is still planned in CubeMX but written by hand in firmware; the `.ioc` clock tree is the reference for review.
- Issue #21 delivers the `.ioc` and the generated pin list instead of a hand-written table.
