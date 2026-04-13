# Bob HW Design Workflow (v2)

This document defines the hardware design process. The orchestrator executes this process but does not duplicate these rules.

## Scope

- In scope: embedded hardware design workflow from idea to sourceable BOM.
- Out of scope (for now): software-only workflows and homelab/infrastructure workflows.

## Stage map

| Stage | Name | Primary output | Producing agent |
|------:|------|----------------|-----------------|
| 0 | Idea intake + project setup | `design/PROJECT.md` + scaffolded `design/` | orch-orchestrator + meta-project-setup |
| 1 | Requirements | `design/requirements.md` | domain-idea-capture |
| 2 | Architecture | `design/block-diagram.md` (text + Mermaid) + `design/block-diagram.mmd` (standalone Mermaid source) | arch-hw-architect |
| 3 | Specification | `design/spec.md` | domain-spec-writer |
| 4 | Schematic build | KiCad project + `design/netlist.net` | exec-schematic-assistant |
| 5 | Schematic review | `design/review.md` | analysis-schematic-reviewer |
| 6 | Validation | `design/validation.md` | analysis-design-validator |
| 7 | Sourcing | `design/bom-sourced.md` | integ-component-sourcer |

## Required status fields

Each output file must contain:

- `Status: Draft | Approved | Blocked`
- `Updated: YYYY-MM-DD`

If status is omitted, orchestrator treats the stage as `Draft`.

## Transition rules

### Global preflight (all stages)
- Before any stage delegation, orchestrator must verify required env/tool readiness for the target stage.
- Missing keys/tools must return `Blocked` with one focused remediation question.
- Minimum required env set for research/sourcing: `RAGFLOW_BASE_URL`, `RAGFLOW_API_KEY`, `RAGFLOW_DATASET`.

### Session resume safety (all stages)
- On session start, orchestrator must reconcile stage from artifacts before delegation.
- Highest existing approved stage artifact is authoritative over README or orchestration metadata.
- Orchestrator must never regress pipeline to Stage 0/1 if `design/spec.md` or later artifacts already exist.
- If stage metadata conflicts with artifacts, orchestrator must log a reconciliation note in `design/JOURNAL.md` and continue from reconciled stage.

### 0 -> 1
- Auto-run when user provides a project idea.
- If `design/` scaffold is missing, orchestrator delegates setup to `meta-project-setup` before Stage 1.
- Setup completion requires required directories (`design/`, `design/knowledge-base/`, `design/exports/`, `design/attachments/`) and files (`design/PROJECT.md`, `design/README.md`, `design/TODO.md`, `design/JOURNAL.md`, `design/knowledge-base/INDEX.md`).
- Stage 0 setup must not be re-run when any non-setup stage artifact already exists (`design/requirements.md` or later).

### 1 -> 2
- Auto-run if `design/requirements.md` exists and has no unresolved Must-priority items.
- Pause if unresolved placeholders (`?`, `TBD`, `TODO`) remain in mandatory requirements.

### 2 -> 3
- Auto-run when `design/block-diagram.md` is Approved and `design/block-diagram.mmd` exists.
- Stage 3 begins with a research handoff to `analysis-knowledge-researcher` for datasheets/app-notes on selected architecture components.
- For preselected components declared in `design/PROJECT.md`, research output must include a pricing snapshot aligned with project sourcing defaults.
- Pricing snapshot fields are mandatory: MPN, supplier, quantity break, unit price, currency, stock state, source URL, UTC timestamp.
- Research results must update the design knowledge base incrementally (changed sections only), not by full rebuild.
- When the environment persists a standalone research note, prefer `agent-output/research-<TOPIC-SLUG>.md` over a generic `Research.md` filename.
- Architecture output must include functional decomposition only (no concrete component names) with Mermaid diagram matching interface table and traceability section.
- Stage 2 diagram artifact rule (mandatory):
   - `design/block-diagram.md` must include the Mermaid code block in-document.
   - `design/block-diagram.mmd` must be generated as a separate file containing only the Mermaid diagram source.
   - The Mermaid source in `.md` and `.mmd` must be kept synchronized.

### 3 -> 4
- Default behavior: do not enter Stage 4 until Stage 3 is fully complete.
- Auto-run when `design/spec.md` is Approved and Stage 3 completion checklist is fully satisfied.
- Stage 3 must also update `design/block-diagram.md` with static decomposition view (same blocks with selected main components).
- If Stage 3 changes the architecture Mermaid, `design/block-diagram.mmd` must be updated in the same change.
- Pause if BOM contains any `CRITICAL RISK` item.
- For critical protection-path components, require at least:
   - one in-stock primary source,
   - one fallback source path,
   - and evidence timestamp in Stage 3 notes.
- Stage 3 output must include per-functional-block comparison and assessment: alternatives, pros/cons, selection rationale, and fallback.
- Stage 3 completion checklist (all required):
   - no unresolved Stage 3 open items in `design/spec.md` (or all marked explicitly accepted by user),
   - no `Partial` requirement-mapping entries without owner + closure plan,
   - no open `High`/`Critical` risks without mitigation owner and next validation step,
   - critical-path component values/variants frozen (or explicitly marked as user-accepted provisional for Stage 4 drafting only),
   - sourcing evidence captured for critical protection-path parts (primary + fallback + timestamp).
- User override rule: if user explicitly requests proceeding to Stage 4 early, orchestrator may continue only after writing a journal note that lists unresolved Stage 3 items and marks the handoff as "Stage 4 draft with accepted Stage 3 debt".

### 4 -> 5
- Auto-run when `design/netlist.net` exists and ERC is clean.

### 5 -> 6
- Auto-run when `design/review.md` result is `PASS` or `CONDITIONAL PASS`.
- If `FAIL`, route back to `exec-schematic-assistant` with issue list.

### 6 -> 7
- Auto-run when `design/validation.md` result is `PASS`.
- Pause on `CONDITIONAL PASS` for user go/no-go.
- If `FAIL`, route back to the earliest failing stage (requirements, architecture, spec, or schematic).
- Stage 7 output must include per-line evidence metadata: source URL, checked timestamp, stock, price break used, confidence, fallback indicator.
- Stage 7 output must also include per-line MPN parser metadata: full MPN, root MPN, family class, suffix tags, and matched variant.

## Validation policy

Validation is a mandatory stage between review and sourcing.

The validator must check:

- Requirements traceability from `requirements.md` -> architecture/spec/netlist/review.
- Consistency across files (interfaces, rails, part numbers, pin names).
- Spec risk register completeness and mitigation ownership.
- Open Critical/High risks and whether they are accepted, mitigated, or unresolved.

## Risk management policy

`design/spec.md` must include an initial risk register section with at least:

- Risk ID
- Category (electrical, supply chain, thermal, EMC, manufacturability, schedule)
- Severity (Low/Medium/High/Critical)
- Mitigation
- Owner
- Status (Open/Monitoring/Closed)

This register will later drive stricter agent behavior and gates.

## Rework limits

- Allow up to 2 automatic rework cycles per stage.
- Escalate to user on third failure with one focused blocker question.

## Delegation contract

When invoking any specialist agent, orchestrator sends:

```text
Agent: <agent-name>
Task: <one sentence>
Input: <files to read>
Output: <expected file>
Acceptance: <pass criteria>
Context: <memory keys/decisions>
```

## Knowledge-base policy

Knowledge is maintained as an incremental artifact during the pipeline:

- Primary location: `design/knowledge-base/`
- Index file: `design/knowledge-base/INDEX.md`
- Stage-owned slices (examples):
   - `design/knowledge-base/requirements-kb.md`
   - `design/knowledge-base/architecture-kb.md`
   - `design/knowledge-base/spec-kb.md`

Update rules:

- Do not rebuild the full knowledge base when only part of requirements/architecture/spec changes.
- Detect changed source sections and refresh only impacted KB slices.
- Record update metadata (`updated`, source file, section hash/fingerprint) in each slice.
- Research side artifacts should use topic-based filenames when possible, following `agent-output/research-<TOPIC-SLUG>.md`.
- Stage 3 is the primary consolidation point: `domain-spec-writer` consumes the incremental KB and `analysis-knowledge-researcher` fills missing evidence.
- Any document upload to RAGflow must run duplicate check first (URL, normalized filename, title). If existing document is found, skip re-upload and reuse existing id.
- RAGflow retrieval must use resolved `dataset_id` and pass `dataset_ids` to retrieval calls.
- After document upload, parsing/chunking must be explicitly triggered with dataset-scoped chunks API and `document_ids`, then polled to `DONE` before relying on retrieval.
- If duplicate suffixed names are generated by server-side collision handling and API deletion is unavailable, mark cleanup as manual in stage output metadata.

## Research artifact naming policy

Preferred persisted research-note filename:

- `agent-output/research-<TOPIC-SLUG>.md`

Rules:

- Topic slug should start with the main MPN or subject, then the narrowed topic.
- Preserve uppercase MPN tokens when known.
- Use `-` separators only.
- Generic `Research.md` is legacy-compatible but not preferred for new runs.

Example:

- `agent-output/research-TPS1HB-current-sensing.md`

## Journal policy

Project journal location:

- `design/JOURNAL.md` (append-only, newest first)

Journal ownership:

- `meta-project-journaler` writes entries
- `orch-orchestrator` triggers journal updates after stage transitions and significant user-requested changes

Minimum journal entry content:

- UTC timestamp
- Stage context
- Change type (requirements, architecture, design, risk, process)
- Affected files
- Summary, rationale, and impact

Mandatory journal events:

- Requirements changed or reprioritized
- Architecture/topology/interface decisions changed
- Spec/BOM/risk-register changes that alter downstream work
- Rework loops and validation outcomes

## Reporting contract

After each stage completion:

```text
[OK] Stage N complete - <stage-name>
   Output: design/<file>
   Summary: <one line>
   Next: Stage N+1 - <stage-name> [auto] / [waiting: <question>]
```
