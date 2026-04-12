# Design Workspace

Status: Approved
Updated: 2026-04-12

## Pipeline
- Stage: 3 - Specification
- Status: In Progress
- Next action: Finalize HP silicon choice (TPS1HB08A/B vs BTS7008-1EPA/2EPA) and complete sourcing evidence before Stage 4 schematic build.

## Current State
- Backfilled prior UpBox protection research from Research.md into design artifacts.
- Protection architecture decision captured: smart high-side/eFuse default for robustness-first v1.
- Spec now includes per-functional-block alternatives comparison with pros/cons and assessment.
- Architecture now contains both functional decomposition and post-spec static decomposition views.
- Input protection primary path corrected to higher-current controller plus external FET after aggregate load headroom check.

## Structure
- design/: Stage outputs and working docs
- design/knowledge-base/: Incremental knowledge slices
- design/exports/: Generated exports
- design/attachments/: Supporting attachments
