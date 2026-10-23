# V3 draft baseline (research for map #1, ticket #2)

Question: what did the V3 design decide, and why, for each open decision on the architecture map (#1)? Which V3 choices were driven by OnStepX?

## Sources and their trust level

Three kinds of claim are mixed here. Keep them apart when reading.

- **[repo]** What is committed at `8bfd9ff` (last commit before the reset), cited as `git show 8bfd9ff:<path>`. These are the only primary sources in the repo.
- **[notes]** The owner's V3 summary supplied with the ticket (STM32G0B1RET6, 4x BTS7008-2EPA, INA226, SHT31, 3x TMC2209, about 45/48 GPIO, connectors, flash about 93% under OnStepX). **No file at `8bfd9ff` contains any of this.** A grep of `design/`, `Research.md`, `README.md`, `tools/` for `stm32|ina226|tmc2209|sht31|ascom|indi|licen|usb|focuser|rotator|flat` finds only OnStepX mentions in `Research.md`. The MCU, pin, connector and firmware side of V3 therefore lives only in the notes (probably KiCad or firmware work outside this repo). Treat [notes] items as unverified, with unknown rationale.
- **[inferred]** My reading, not stated by V3.

What the repo at `8bfd9ff` actually is: a Stage 3 (specification) hardware design of the **12 V input protection and output switching stage only**, plus vendored `.bob-core/` framework tooling and `tools/bob_sync.py` (process scaffolding, no design content). `design/PROJECT.md` has BOM cap, power mode and regulatory baseline all `TBD`.

Files read: `design/{README,requirements,spec,DECISIONS,RISKS,TODO,JOURNAL,block-diagram,PROJECT}.md`, `design/knowledge-base/INDEX.md` (all entries "pending"), `Research.md`, `README.md` (bob-core sync only).

## Summary table

| Open decision | V3 candidate answer | Source | OnStepX-driven? |
|---|---|---|---|
| Device scope and port counts | 4 dew + 4 HP switched outputs, 2 focuser + 1 rotator drivers, SHT31, 4 thermistors, 12 V monitor. Committed docs say only 1 HP + 3 dew | [notes] vs [repo] (conflict) | Partly [inferred] |
| Firmware framework | OnStepX | [notes], [repo] `Research.md` | Yes, entirely |
| MCU and pin budget | STM32G0B1RET6, about 45/48 GPIO, VDDIO2 needed, flash about 93% | [notes] | Yes (flash, probably pins) |
| Driver/app architecture | Nothing | gap | n/a |
| Host protocol | Nothing in repo | gap | Probably inherited [inferred] |
| Power topology | 12 V in, LM5069 hot-swap + external FET, smart high-side per channel, hardware-first protection | [repo] | Not the topology; the dew cadence yes |
| Licences | Nothing | gap | Possibly [inferred] |

## 1. Device scope and port counts

**V3 answer [repo], requirements.** Functional requirements cover only the power stage: per-channel switched 12 V outputs for dew-heater and accessory loads (FR-01), overcurrent/thermal protection (FR-02), auto-retry (FR-03), light inductive loads (FR-04), telemetry hooks (FR-05). Loads: one high-power (HP) channel at 5 A continuous / 8 A peak (NFR-01), dew channels 3 A each (NFR-02). (`git show 8bfd9ff:design/requirements.md`)

Channel count in the committed block diagram: 1 HP + 3 dew (`design/block-diagram.md`, both Mermaid views). The spec sizes the worst case as "HP 5A continuous + 3 dew channels x 3A = 14A aggregate" (`design/spec.md`, "Input Current Headroom Check").

**V3 answer [notes].** 4x BTS7008-2EPA (dual-channel parts, so 8 outputs: DEW1-4 and HP1-4), 3x TMC2209 (two focusers + one rotator), SHT31 ambient sensor, 4x 3.5 mm TRS thermistor inputs, INA226 on the 12 V input. Connectors: XT60 in, 4x RCA dew, 2x XT30 HP, Micro-Fit ports.

**Conflicts and gaps.**
- The repo's 1 HP + 3 dew (14 A envelope) disagrees with the notes' 4 + 4 (8 channels). The 14 A aggregate and the LM5069 sizing (18.3 A limit at 3 mOhm, section 6) were computed for the smaller set and not re-checked for 8 channels. [inferred]
- The notes list 4 HP outputs but only 2x XT30 HP connectors; the connector for HP3/HP4 is unspecified (Micro-Fit may cover them).
- No requirement exists for a flat panel or cover, Camera Power Ports as a named function, or USB. Three TMC2209 leave no driver for a cover motor, and no panel light output is accounted for.

**OnStepX influence [inferred].** The dew/focuser/rotator/thermistor set matches OnStepX's auxiliary-feature model, which `Research.md` studies for dew heaters. Port counts should be re-derived from UpBox's own scope on map #1, not from what OnStepX can drive.

## 2. Firmware framework

**V3 answer.** OnStepX on STM32 [notes]. The only repo trace is `Research.md`, which studied OnStepX dew-heater behaviour to size the output stage:
- `DEW_HEATER_PULSE_WIDTH_MS` default 2000 ms; heater ON time is mapped inside that window; the feature task runs every 20 ms, so about 1 s ON means about 50% command, not a 1 Hz control loop. V3 cites `https://raw.githubusercontent.com/hjd1964/OnStepX/main/src/telescope/auxiliary/dewHeater/DewHeater.h`, `.../DewHeater.cpp` and `.../local/Features.cpp` (`git show 8bfd9ff:Research.md`, Findings 1). I did not re-fetch these.
- `design/DECISIONS.md` (2026-04-11): "Dew-heater control cadence treated as time-proportioning in 2 s windows (not high-frequency PWM control loop)."

**Rationale.** Not stated. The notes record the outcome (flash about 93%), which is the clearest sign OnStepX was a poor fit for this hardware.

**Re-decide.** The 2 s window is an OnStepX property that leaked into the hardware decision (slow switching, no high-frequency PWM assumption). With custom firmware it is a free parameter. `Research.md`'s open question about measurement fidelity at low duty depends on it.

## 3. MCU and pin budget

**V3 answer [notes].** STM32G0B1RET6, about 45 of 48 GPIO used, VDDIO2 supply needed, flash about 93% under OnStepX. Nothing in the repo records why this part was chosen, the pin map, or where "48" comes from.

**Gaps.** No pin allocation table, no power tree, no USB design, no memory breakdown behind the 93%.

**OnStepX influence.** High. The flash pressure is explicitly OnStepX. Pin demand plausibly includes OnStepX-style per-channel enable, fault and sense pins plus motor lines; the map already expects the budget to ease. Re-derive the budget from the new scope (section 1) before keeping the MCU or the VDDIO2 requirement.

## 4. Driver/app architecture

**V3 answer.** None. The repo has no ASCOM, INDI or app content, and the notes give none either.

**Gap.** Entirely open: per-device vs composite driver, host service vs direct-USB drivers, plugin model, Windows (ASCOM) vs Linux/ARM (INDI) split, stable device identity, control-app technology.

## 5. Host protocol

**V3 answer.** Not in the repo. Under OnStepX the host interface would have been OnStepX's own serial command channel [inferred, not verified in V3 sources]. No evidence V3 decided transport (USB CDC vs vendor class), framing, discovery, versioning or telemetry streaming.

**Re-decide.** Fully open; treat anything inherited from OnStepX as unchosen.

## 6. Power topology (the one area V3 documented in depth)

All from `design/spec.md`, `DECISIONS.md`, `Research.md`, `RISKS.md`, `TODO.md`, `JOURNAL.md` at `8bfd9ff`.

**Architecture family.** Smart high-side / eFuse for every output ("robustness-first v1"). The weighted matrix in `Research.md` scores smart high-side 4.25, discrete high-side + controller 3.95, low-side 3.65 (weights: robustness 35, thermal 20, complexity 15, cost 10, measurement 20). Discrete high-side is kept as a v2 optimisation, low-side only as a cost-down for non-critical channels (`DECISIONS.md`, 2026-04-11).

**Input stage.** LM5069-class hot-swap controller, external N-MOSFET, 3 mOhm / 2 W / 1% Kelvin shunt.
- Why not a single TPS2663-class eFuse: it is a 6 A class path, below the 14 A aggregate (`spec.md` headroom check; `JOURNAL.md` 2026-04-12T01:45Z). TPS2663 stays only as a reduced-load fallback.
- Sizing from LM5069 datasheet section 8.3 (as cited by V3): current limit 55 mV / RS = 18.3 A, circuit breaker about 105 mV / RS = 35 A at RS = 3 mOhm; shunt dissipation at 16 A is 0.768 W (`spec.md`, "Input Stage Concrete Selection"; datasheet `https://www.ti.com/lit/ds/symlink/lm5069.pdf`). I did not re-read the datasheet.
- MOSFET: IPB042N10N3G primary, IPB035N10NF2SATMA1 fallback (`DECISIONS.md`, last entry; earlier CSD19535/6KTT picks superseded). Shunt: Vishay WSL25123L000FEA18, fallback YAGEO PA2512FKE7W0R003E; PCB-trace shunt only as a calibrated cost-down option.

**Output switches.**
- Committed block mapping: HP = TPS1HB08AQPWPRQ1 (Version A, adjustable ILIM; B fallback; F rejected), dew = TPS2HC16PQVAHRQ1 (fallback TPS2HC08PQVAHRQ1).
- Latest repo state (2026-04-12): BTS7008-1EPA / -2EPA added as HP candidates, final choice "by bench" still unchecked in `TODO.md`. The notes say BTS7008-2EPA won for all eight channels, with the IS pin to ADC for current sense. The repo does not record that decision or its rationale (only "attractive cost/availability", `spec.md`).

**Protection policy.** Hardware-first for v1: no firmware retry/latch required for acceptance; firmware may log diagnostics (`DECISIONS.md` 2026-04-12). Earlier the same day retry authorisation was given to firmware via a LATCH pin (`JOURNAL.md` 03:40Z), then reversed at 04:00Z. FR-03 still says "auto-retry fault handling" and `Research.md` still recommends firmware backoff, so the documents disagree after the pivot.

**Measurement.** Per-channel current via smart-switch IS pins (`Research.md` section 2A). INA226 @0x40 on the input and SHT31 @0x44 are [notes] only; no repo text explains why a shunt monitor was added alongside the LM5069 shunt.

**Risks carried (`RISKS.md`).** R-01 HP thermal at repeated 8 A peaks; R-02 hardware auto-retry rail oscillation (needs re-evaluation with 8 channels); R-03 inductive turn-off stress; R-04 stock volatility. Nothing was bench-validated.

**OnStepX influence.** Low for the topology. Indirect: the slow 2 s dew cadence removed switching-speed and PWM-EMI concerns, and the 14 A envelope assumes simultaneous full load. New scope may change both.

## 7. Licences

**V3 answer.** None. `git ls-tree -r 8bfd9ff` shows no LICENSE or COPYING file; `PROJECT.md` regulatory baseline is TBD.

**Gap [inferred].** Building on OnStepX would have tied the firmware to its licence; dropping it removes that constraint, so firmware, hardware and driver/app licences are all unchosen. I did not check OnStepX's actual licence.

## Never addressed by V3

Enclosure and mounting; flat panel and cover; Camera Power Port as a named function; host OS and driver stack; USB design and stable device identity; firmware update path; BOM cap and quantities; JLCPCB-assembly constraints (only "JLCPCB/LCSC primary, Mouser/DigiKey fallback" in `PROJECT.md`; the TI automotive Q1 parts chosen in the repo should be checked for JLCPCB stock); regulatory baseline; fault/diagnostic UX.

## Carry forward

1. Keep as strong candidates: smart high-side per output with IS current sense, LM5069 hot-swap input with the sizing method above, hardware-first fault policy. Re-run the input sizing for the final channel count.
2. Re-decide: firmware framework, protocol, dew control cadence, MCU and pin budget, connector set and HP port count, licences.
3. Ask the owner whether the notes' MCU, connector and BTS7008 facts have a source document (KiCad project, firmware repo) that should be linked, since nothing in this repo supports them.
