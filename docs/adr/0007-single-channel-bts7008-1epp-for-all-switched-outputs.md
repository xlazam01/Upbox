# One single-channel BTS7008-1EPP for every switched output

All eight switched outputs (the four Power Outputs and the four Dew Channels) use the Infineon BTS7008-1EPP (LCSC C534828), a single-channel PROFET+2 smart high-side switch in PG-TSDSO-14, with the BTS7004-1EPP (LCSC C534825) as the footprint- and pin-compatible fallback. This replaces the BTS7008-2EPA dual assumed when the power topology was decided. A single-channel part keeps one channel per schematic sheet with no wasted half chip when a count is odd, and one part number keeps JLCPCB to a single Extended setup fee. Its 11 A nominal rating covers the ~6 A outputs at 55% and the ~3 A channels at 27%, and on overload or over-temperature it latches off with no automatic retry, which is exactly the decided fault policy. Research: `docs/research/high-side-switch.md` on branch `research/high-side-switch`.

_Amended 2026-10-27 by [#125](https://github.com/xlazam01/Upbox/issues/125): the Base Unit's 5 A output (J6), the camera output of the 2026-10-25 note below, is now the **Host Output**, because a 3 A output cannot run a thin client. The camera moves to a 3 A Power Output. No circuit change._

_Amended 2026-10-25 by the v1 connector list (#30): Dew Channels are rated **1.5 A** (was ~3 A), because they keep RCA jacks, which are typically rated about 1 A. The Base Unit's camera output is rated **5 A** (was 6 A), because the camera never draws more and its 2-circuit Micro-Fit carries 5.5 A at the slow trip only just. The Extension Module's Power Output stays at 6 A. The switch stage is unchanged._

## Considered Options

- **BTS7008-2EPA (dual, original candidate)**: fewer MCU pins, but one multiplexed current-sense pin per two channels (no simultaneous sampling of two Dew PWM phases), 1.15 W in one package at 2 × 6 A, automatic retries, and it breaks one-channel-per-sheet.
- **BTS7008-1EPA**: better current-sense accuracy, but up to five automatic hardware retries before latching, against the no-retry policy.
- **BTS7008-1EPP for 6 A plus BTS7040-1EPA for the 3 A channels**: saves about $3.8 per box, but adds a second Extended part and EPA retry behaviour.
- **BTT6030-1ERA, TI TPS1HB35**: too hot or no derating margin at 6 A; the TPS1HB35 is also thinly stocked.
- **ST VN7010AJ**: stocked, but not pin-compatible with the fallback and its sense accuracy is weaker.
- **Discrete FET with shunt amplifier and comparator latch**: rebuilds in parts the protection the smart switch already provides.

## Consequences

- Each channel takes three MCU signals (IN, DEN, IS, with IS on an ADC input): 24 signals for eight channels in the pin map, unless a bench check shows DEN can be shared.
- The switch only trips at 57-95 A or on over-temperature and has no adjustable current limit, so firmware needs its own per-channel overcurrent threshold from the sense current.
- A hard short can draw up to about 95 A for microseconds against the ~18 A hot-swap limit; the power budget must check output capacitance and the input stage against it.
- The IS pin needs a clamp for the fault current, and a Power Output that is on at power-up needs its IN pulled up to a rail that is live before the MCU.
- The exposed pad is the 12 V supply pin, so heat-sinking into the extrusion needs an insulating thermal interface.
- Stock is thin (about 1,300 at JLCPCB on 2026-10-24); the footprint must serve the BTS7004-1EPP too, which changes only the sense resistor and a firmware calibration constant.
