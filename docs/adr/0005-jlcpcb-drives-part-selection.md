# JLCPCB drives part selection

"Buildable by others" means ordering assembled boards from JLCPCB, so JLCPCB is the reference manufacturer and its parts library constrains the design. Every component is checked for LCSC stock, price and Basic/Extended status before it enters the design; Basic parts are preferred because each unique Extended part adds a setup fee; every critical part (MCU, smart high-side switches, hot-swap controller, TMC2209, connectors) has a named alternative. Every KiCad symbol carries an LCSC part number field, and the BOM is re-checked against live stock in every design review round and before every order (the `kicad-bom` skill). V3 chose TI automotive parts without ever checking JLCPCB stock; this rule exists so that cannot happen again.

## Consequences

- A part that is technically better but unstocked at LCSC loses to a stocked one unless the gap is decisive and recorded.
- The MCU stays within the STM32G0B1 family (LQFP64 plus an I2C GPIO expander), which is stocked at LCSC; the STM32F401/F411 fallback was considered and dropped.
