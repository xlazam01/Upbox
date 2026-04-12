# Requirements: UpBox

Status: Approved
Updated: 2026-04-12

## Problem Statement
UpBox needs robust 12 V accessory output control for astronomy-style loads, including dew-heater channels and at least one higher-power channel, with predictable fault behavior under shorts and intermittent overloads.

## Functional Requirements
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-01 | Provide per-channel switched 12 V outputs for dew-heater and accessory loads. | Must |
| FR-02 | Enforce overcurrent and thermal protection per channel. | Must |
| FR-03 | Support auto-retry fault handling with diagnosable behavior. | Must |
| FR-04 | Handle light inductive-load switching safely. | Must |
| FR-05 | Expose enough telemetry/diagnostic hooks for firmware fault policy. | Should |

## Non-Functional Requirements
| ID | Category | Requirement | Value |
|----|----------|-------------|-------|
| NFR-01 | Current capability | High-power channel load capability | 5 A continuous, 8 A peak |
| NFR-02 | Current capability | Dew channels load capability | 3 A each |
| NFR-03 | Robustness | Protection behavior | Deterministic under short/overload |
| NFR-04 | Evidence quality | Critical limits must be source-backed | Datasheet/app-note citations required |

## Constraints
- Use supplier-aware part selection with primary/fallback sourcing paths.
- Avoid uncited electrical claims during architecture/spec decisions.

## Success Criteria
- Protection-path architecture selected and justified with cited evidence.
- Stage 3 spec includes selected parts, fallback paths, and risk ownership.