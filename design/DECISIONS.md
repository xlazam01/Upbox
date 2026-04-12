# Decisions

Status: Approved
Updated: 2026-04-12

## Decision log
- 2026-04-11: Dew-heater control cadence treated as time-proportioning in 2 s windows (not high-frequency PWM control loop).
- 2026-04-11: Protection-path architecture for UpBox selected as smart high-side/eFuse family for robustness-first v1.
- 2026-04-11: Discrete high-side retained as v2 optimization path when deeper thermal and transient tuning effort is available.
- 2026-04-11: Low-side outputs allowed only as cost-down alternative for non-critical channels due to system-level tradeoffs.
- 2026-04-12: TPS1HB08-Q1 variant preference for HP channel set to Version A (Version B fallback; Version F not preferred), pending final comparison with BTS7008-1EPA/2EPA candidates.
- 2026-04-12: Protection policy adjusted to hardware-first for v1: no firmware-controlled retry/latch behavior required for acceptance.
- 2026-04-12: Input MOSFET preference adjusted from CSD19536KTT-only toward lower-cost CSD19535KTT primary with CSD19536KTT fallback. (Superseded later on 2026-04-12 by IPB042N10N3G/IPB035N10NF2SATMA1 lock.)
- 2026-04-12: Input MOSFET lock updated to IPB042N10N3G primary with IPB035N10NF2SATMA1 as the single fallback for LM5069 input path.
