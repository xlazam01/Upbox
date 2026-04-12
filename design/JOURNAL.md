# Project Journal

Status: Draft
Updated: 2026-04-12

## 2026-04-12T04:10:00Z - Stage 3 - consistency sync after hardware-only pivot
- Change type: design-change
- Affected files: design/README.md, design/TODO.md, design/DECISIONS.md, design/RISKS.md
- Summary: Synced planning/risk/decision documents with hardware-only protection scope and reopened final HP silicon lock for BTS vs TPS comparison.
- Rationale: Keep all Stage 3 trackers consistent with the revised design intent and avoid stale firmware-control assumptions.
- Impact: Remaining closeout is now clearly bench-comparison and sourcing-evidence driven.

## 2026-04-12T19:45:00Z - Stage 3 - input MOSFET lock to Infineon path
- Change type: design-change
- Affected files: design/spec.md, design/TODO.md, design/DECISIONS.md, design/README.md
- Summary: Locked LM5069 input MOSFET to IPB042N10N3G primary with IPB035N10NF2SATMA1 as single fallback and removed the previous TI CSD19535/CSD19536 pending item.
- Rationale: User selected Infineon MOSFET path for final primary and requested one fallback.
- Impact: Stage 3 input-path MOSFET decision is now frozen; remaining closeout focuses on HP silicon finalization and sourcing evidence completion.

## 2026-04-12T04:00:00Z - Stage 3 - hardware-first protection pivot and candidate refresh
- Change type: design-change
- Affected files: design/spec.md, design/TODO.md, design/DECISIONS.md
- Summary: Switched v1 policy to hardware-first overcurrent/short protection (no firmware retry/latch control required), added BTS7008-1EPA/2EPA as HP candidates, and reprioritized LM5069 input MOSFET to CSD19535KTT primary with CSD19536KTT fallback.
- Rationale: User requested simplified protection scope and lower input-path silicon cost while preserving robust short/overcurrent behavior.
- Impact: Stage 3 now requires bench-based final choice between TPS1HB08A/B and BTS7008 candidates plus thermal confirmation of CSD19535KTT margin.

## 2026-04-12T03:40:00Z - Stage 3 - HP variant and retry ownership lock
- Change type: design-change
- Affected files: design/spec.md, design/TODO.md, design/DECISIONS.md
- Summary: Locked TPS1HB08-Q1 Version A as primary HP channel variant (Version B fallback, Version F not selected) and fixed hardware/firmware fault-retry ownership split.
- Rationale: Keep adjustable ILIM control for HP profile while preventing uncontrolled rail oscillation by moving retry authorization policy to firmware via LATCH control.
- Impact: Two prior Stage 3 blockers are closed; remaining closeout is sourcing evidence and optional PCB-trace variant decision.

## 2026-04-12T03:20:00Z - Stage 3 - Rsense MPN lock and PCB-trace alternative
- Change type: design-change
- Affected files: design/spec.md, design/TODO.md, design/README.md
- Summary: Added discrete shunt MPN candidates for 3 mOhm path and documented PCB-trace shunt as optional calibrated alternative.
- Rationale: Close shunt selection and keep an explicit cost-down implementation option without weakening default robustness path.
- Impact: Primary v1 path remains discrete metal-element shunt; PCB-trace path now requires explicit calibration/test plan before Stage 4 finalization.

## 2026-04-12T03:00:00Z - Stage 3 - LM5069 threshold-based Rsense lock
- Change type: design-change
- Affected files: design/spec.md, design/TODO.md, design/README.md
- Summary: Locked LM5069 current-limit sizing basis from datasheet thresholds and fixed Rsense basis at 3 mOhm.
- Rationale: Datasheet section 8.3 states 55mV across RS for current-limit and about 105mV/RS circuit-breaker threshold; this resolves the previous open equation item.
- Impact: Input-path sizing now computes to about 18.3A current-limit and 35A circuit-breaker with 3 mOhm; remaining closeout is exact shunt MPN plus sourcing evidence.

## 2026-04-12T02:10:00Z - Stage 3 - input MOSFET and Rsense provisional lock
- Change type: design-change
- Affected files: design/spec.md, design/README.md, design/TODO.md
- Summary: Added concrete LM5069-class input path candidates: CSD19536KTT external MOSFET and 3 mOhm >=2W shunt Rsense target, including preliminary thermal check at 16A limit target.
- Rationale: Close remaining Stage 3 ambiguity on input protection implementation details before schematic handoff.
- Impact: Stage 3 now depends on one focused closeout item: confirm LM5069 datasheet-threshold-based Rsense equation and lock exact shunt MPN with sourcing evidence.

## 2026-04-12T01:45:00Z - Stage 3 - input headroom correction
- Change type: architecture-decision
- Affected files: design/spec.md, design/block-diagram.md, design/README.md, design/TODO.md
- Summary: Replaced single 6A-class input eFuse primary path with higher-current controller plus external FET primary path after worst-case aggregate load check (14A envelope).
- Rationale: Single 6A-class board-input path is insufficient for simultaneous HP and dew channel full-load scenario.
- Impact: Stage 3 now focuses on exact external FET and sourcing evidence lock before schematic handoff.

## 2026-04-12T01:10:00Z - Stage 3 - provisional exact MPN lock
- Change type: design-change
- Affected files: design/spec.md, design/block-diagram.md
- Summary: Added provisional exact MPN/package selections for input protection, HP output, and dew channels, with explicit fallback options.
- Rationale: Advance Stage 3 closeout and prepare clean handoff to schematic phase.
- Impact: Stage 3 now mainly depends on sourcing evidence capture and final variant-behavior confirmation.

## 2026-04-12T00:55:00Z - Stage 3 - comparison-driven spec and two-level architecture
- Change type: architecture-decision
- Affected files: design/spec.md, design/block-diagram.md, design/README.md
- Summary: Applied new framework rule: spec now includes block-wise alternatives assessment (pros/cons) and architecture now has functional plus static decomposition views.
- Rationale: Improve decision quality, traceability, and handoff readiness for schematic phase.
- Impact: Remaining Stage 3 work is narrowed to exact variant lock and sourcing evidence.

## 2026-04-12T00:30:00Z - Stage 3 - backfill prior protection work
- Change type: design-change
- Affected files: design/README.md, design/TODO.md, design/DECISIONS.md, design/RISKS.md, design/requirements.md, design/block-diagram.md, design/spec.md
- Summary: Imported existing UpBox protection research into formal stage artifacts and advanced active state from setup-only to Stage 3 specification.
- Rationale: User confirmed prior progress on input/protection path; restarting from Stage 1 would duplicate completed work.
- Impact: Pipeline can proceed from Stage 3 closeout to Stage 4 schematic build after part-number lock.

## 2026-04-12T00:00:00Z - Stage 0 - setup
- Change type: process
- Affected files: design/PROJECT.md, design/README.md, design/TODO.md, design/JOURNAL.md, design/DECISIONS.md, design/RISKS.md, design/knowledge-base/INDEX.md
- Summary: Initialized UpBox Stage 0 scaffold and baseline documents.
- Rationale: Startup sequence requires scaffold before Stage 1 delegation.
- Impact: Pipeline can proceed to Stage 1 requirements capture.
