# Bob Framework: Session Persistence & Superpowers Integration Plan

**Version**: 1.0  
**Date**: 2026-04-09  
**Status**: DESIGN PHASE  
**Owner**: Architecture + Meta-Agent Team

---

## Executive Summary

Bob's orchestrator currently operates as a single-session agent. This plan adds two critical capabilities:

1. **Session persistence** — pause/resume across chat sessions using local memory (markdown + todo list)
2. **Superpowers integration** — adopt structured Socratic method for requirements, planning, and development phases

These changes enable:
- Multi-day projects without losing context
- Higher-quality requirements via proven Socratic patterns
- Deterministic, repeatable design-to-source workflows
- Better hand-offs between agents and humans

---

## Part 1: Session Persistence Architecture

### 1.1 Problem Statement

**Current state:**
- Orchestrator state stored only in Claude's context window (ephemeral)
- Switching tabs/sessions loses current stage, outputs, decisions, and risk tracking
- Users must re-read all outputs to resume

**Desired state:**
- Project state persists in local files (`design/` folder)
- README file in design/ folder serves as human-readable status checkpoint
- TODO list (`design/TODO.md`) tracks pending decisions and rework
- Memory keys updated for cross-session agent continuity

### 1.2 Design: Persistent State Model

#### State Artifacts (Mandatory)

All stored in `design/` folder:

| File | Purpose | Owner | Format |
|------|---------|-------|--------|
| `design/PROJECT.md` | Project metadata (name, user, created date) | stage 0/orch | YAML + Markdown |
| `design/README.md` | **Human checkpoint.** Current stage, status, blockers, next action | every agent | Markdown |
| `design/TODO.md` | Pending decisions, questions for user, rework items | orch + validators | Structured list |
| `design/requirements.md` | Stage 1 output | domain-idea-capture | Markdown + YAML front matter |
| `design/block-diagram.md` | Stage 2 output | arch-hw-architect | Markdown + PlantUML |
| `design/spec.md` | Stage 3 output | domain-spec-writer | Markdown + tables |
| `design/netlist.net` | Stage 4 KiCad output | exec-schematic-assistant | KiCad format |
| `design/review.md` | Stage 5 findings | analysis-schematic-reviewer | Markdown |
| `design/validation.md` | Stage 6 findings | analysis-design-validator | Markdown |
| `design/bom-sourced.md` | Stage 7 findings | integ-component-sourcer | Markdown |
| `design/DECISIONS.md` | Audit trail of user choices and trade-offs | orch | Markdown log |
| `design/RISKS.md` | Risk register extracted from spec + tracker | spec writer + validators | Structured table |
| `design/knowledge-base/INDEX.md` | Knowledge index and source map | analysis-knowledge-researcher + spec writer | Markdown |
| `design/knowledge-base/*.md` | Incremental knowledge slices (requirements/architecture/spec) | stage owner + researcher | Markdown |

#### Memory Keys (Persistent via Claude Memory)

Orchestrator updates after each agent completes:

```yaml
pipeline.session_id: <UUID>  # Unique session identifier
pipeline.project_name: <name>
pipeline.current_stage: <0-7>
pipeline.stage_history: [0, 1, 1, 2, 2, 3, ...]  # Track rework
pipeline.<stage>.status: Draft | Approved | Blocked
pipeline.<stage>.output: <filename>
pipeline.<stage>.attempts: <count>  # Track retries
pipeline.rework.reason: <blocker summary>
pipeline.rework.from_stage: <N>
design.risk_register_version: <enum: DRAFT, APPROVED>
design.kb.version: <int>
design.kb.last_updated_by: <agent>
design.kb.changed_sections: [<source-section-id>, ...]
```

### 1.3 README Format

File: `design/README.md`

**Purpose**: Five-minute status checkpoint for human reader (you or another team member).

```markdown
# Project: [Name]

**Stage**: 3 (Specification)  
**Status**: 🔄 In Progress  
**Created**: 2026-04-09 | **Updated**: 2026-04-10 14:37 UTC

---

## Current State

✅ **Completed**:
- Stage 1: Requirements (APPROVED, 3 iterations)
- Stage 2: Architecture (APPROVED, block diagram in place)

🔄 **In Progress**:
- Stage 3: Specification — domain-spec-writer is drafting component BOM
  - Expected completion: 2026-04-10 16:00
  - Blocker: MCU selection (STM32G4 vs RP2040 — awaiting power analysis)

❌ **Blocked**:
- Stage 4 Schematic: Cannot start until MCU confirmed (power budget dependency)

---

## Key Decisions

- **Power**: Battery-only, ≥8h runtime
- **MCU**: Pending choice (see blocker above)
- **Wireless**: BLE 5.2 (cost-justified over pure WiFi)
- **Cost target**: <$15 BOM

---

## Critical Risks

| ID | Risk | Severity | Owner | Mitigation | Status |
|----|----|----------|-------|-----------|--------|
| R-01 | MCU selection incorrect for power budget | HIGH | You | Confirm via LDO ripple + sleep mode analysis by EOD 2026-04-10 | Open |
| R-02 | Antenna PCB layout affects range | MEDIUM | Hardware reviewer | Reference design from Silicon Labs | Monitoring |

---

## Next Action

**Immediate**: Answer MCU selection question → unblock spec completion.

Then: `arch-hw-architect` → `domain-spec-writer` → automatic transition when spec approved.

**To Resume**:
```
Read: design/spec.md (lines 1-50, decision section)
Then: Ask orchestrator "resume pipeline from Stage 3"
```

---

## Files

- Open: [design/spec.md](../../design/spec.md) (current work)
- Reference: [design/requirements.md](../../design/requirements.md)
- Reference: [design/block-diagram.md](../../design/block-diagram.md)
```

#### Update Rules

Every agent updates `design/README.md` before completing:
1. Update stage status
2. List blockers (if any)
3. Add one-line next action
4. Update "Updated" timestamp

### 1.4 TODO Format

File: `design/TODO.md`

```markdown
# Project: [Name] — Task List & Blockers

## Pending Decisions (Blocking Progress)

- [ ] **MCU Selection**: STM32G4 or RP2040? 
  - Asked by: domain-spec-writer @ 2026-04-10 14:15
  - Dependency: block stage 4 schematic start
  - Context: [link to spec.md decision section]
  
- [ ] **Cost Goal**: Confirm <$15 BOM is non-negotiable?
  - Asked by: integ-component-sourcer (prep)
  - Affects: component selection strategy

## Rework Items

- [ ] **Stage 2 Rework**: Update block diagram for new MCU power domains
  - Triggered: after MCU selection
  - Owner: arch-hw-architect
  - Reason: Power rail architecture depends on MCU choice

## Verification Checkpoints

- [ ] Requirements checklist complete (domain-idea-capture output)
- [ ] Architecture diagram ERC-clean (arch-hw-architect output)
- [ ] Spec risk register has owners for all High/Critical (domain-spec-writer output)
- [ ] Schematic ERC clean before review (exec-schematic-assistant output)
- [ ] All Critical risks have mitigation or acceptance (analysis-design-validator gate)

## Notes

- Session paused 2026-04-10 14:37 (waiting for MCU decision)
- Next resumption: Ask orch "continue pipeline" after providing MCU choice
```

#### Update Rules

Orchestrator updates `design/TODO.md`:
1. Add blocked questions (blocking_blocker: true)
2. Add rework items (triggered by failed review/validation)
3. Clear completed items after transition
4. Preserve Notes section (human context)

### 1.5 DECISIONS.md Format

File: `design/DECISIONS.md` (audit trail)

```markdown
# Design Decisions Log

> Immutable record of *why* we made choices. Updated only by appending.

## 2026-04-09 14:37 — MCU Family Selection

**Options Evaluated**:
1. STM32G4 (ARM Cortex-M4, lots of M4 peripherals)
2. RP2040 (Arm Cortex-M0+, cheaper, less integration)
3. ESP32-S3 (Wi-Fi native, but power-hungry)

**Decision**: STM32G4 (initially selected for power)

**Rationale**: "Power envelope tight, BLE offload needed, RP2040 requires external BLE chipset → cost wash. G4's analog integration wins."

**Owner**: you (user)

**Confidence**: 8/10 (power analysis not completed yet)

---

## 2026-04-09 13:00 — Battery Life Target

**Options**: 4h / 8h / 24h

**Decision**: 8 hours

**Rationale**: "Typical user session duration observed in market research. 4h too short, 24h requires supercap + complexity."

**Owner**: domain-idea-capture (requirements phase)

**Confidence**: 9/10 (firm customer input)
```

### 1.6 RISKS.md Format

File: `design/RISKS.md` (risk register master)

```markdown
# Risk Register

Version: 2 (updated 2026-04-10 14:37)  
Owner: analysis-design-validator + domain-spec-writer  
Status: DRAFT → APPROVED (at stage 6)

| ID  | Category | Risk | Severity | Mitigation | Owner | Status | Reviewed | Notes |
|-----|----------|------|----------|-----------|-------|--------|----------|-------|
| R-01 | electrical | MCU power dissipation exceeds budget | HIGH | Power profile analysis + LDO thermal check | you | Open | — | Until MCU confirmed |
| R-02 | supply-chain | STM32G4 lead time 16 weeks | MEDIUM | Alternate RP2040; order now | hardware-lead | Open | Yes | Monitorable |
| R-03 | emi | BLE antenna couples to power planes | MEDIUM | Separate RF ground, reference SI Labs app note | reviewer | Monitoring | Yes | Standard mitigation |
| R-04 | manufacturability | No DFM review yet | MEDIUM | Engage PCBA vendor by stage 6 | you | Open | — | Gate: validation.md |

## Summary

- **Critical**: 0
- **High**: 1 (open, blocking)
- **Medium**: 3 (1 monitoring, 2 open)
- **Low**: 0

### Risk Acceptance Gate

Stage 6 validation SHALL NOT pass if:
- Any **Critical** risk is Open/Blocked (require acceptance memo)
- Any **High** mitigation is unverified (require evidence in review.md/validation.md)
```

---

## Part 2: Superpowers Integration

### 2.1 Superpowers Framework Overview

**What is Superpowers?**

Superpowers is a skills framework + workflow methodology emphasizing:

| Phase | Skill | Purpose |
|-------|-------|---------|
| **Design** | brainstorming | Socratic method: ask users clarifying questions, present design sections for approval |
| **Planning** | writing-plans | Break work into 2–5 minute tasks; verify completeness before coding |
| **Coding** | test-driven-development | RED → GREEN → REFACTOR cycle |
| **Review** | subagent-driven-development + code-review | Each task gets spec validation + code quality review |
| **Integration** | finishing-a-development-branch | Verify tests, decide merge/PR/cleanup |

**Key philosophy:**
- "Design before code" mandatory gate
- "Test-driven" enforced (write failing test first)
- "Systematic over ad-hoc" (no guessing)
- "Complexity reduction" (simplicity as primary goal)

**Core workflow:**
```
[Brainstorm] → [Plan] → [Implement (TDD)] → [Review] → [Finish]
   (1–2 sessions)  (30 min)  (2–4 sessions)  (1 session)  (30 min)
```

### 2.2 Comparison: Bob Domain.idea-capture vs. Superpowers Brainstorming

#### Current Bob Approach
✅ **Strengths**:
- 6-layer Socratic method (problem → boundaries → functional → non-functional → interface → stakeholder)
- Structured output (requirements.md with tables)
- Hardware-domain-specific (MCU families, wireless protocols)
- Explicit out-of-scope section

❌ **Gaps**:
- No "present back" step (confirm user understood)
- Questions grouped by layer, not interleaved
- No explicit design validation before moving to architecture
- Risk register is mentioned but not integrated into requirements phase

#### Superpowers Brainstorming Approach
✅ **Strengths**:
- "Present in sections" — show user understanding before moving on
- Progressive refinement (ask → clarify → document → show → approve)
- Explicit design validation ("Does this design match intent?")
- Atomic sections allow approval checkpoints

❌ **Weaknesses**:
- Generic (not hardware-specific)
- No component/interface guidance
- No risk/cost considerations baked in

### 2.3 Proposed Integration: "Superpowers-Enhanced" Bob Requirements Phase

#### New Workflow: Domain-Idea-Capture v2 (Superpowers + Bob)

**Stage 1: Requirements (Updated Process)**

```
INPUT: User idea (vague)
TARGET OUTPUT: design/requirements.md (Approved // + veto)
AGENTS: domain-idea-capture + user iteration

FLOW:

  1. [BRAINSTORM] Ask Layer 1–2 (problem + boundaries)
     └─ Ask max 4 questions
     └─ Wait for answers
     
  2. [PRESENT] Show back Layer 1–2 summary
     └─ "Is this correct?"
     └─ Wait for approval
     
  3. [BRAINSTORM] Ask Layer 3 (functional requirements)
     └─ Ask max 4 questions
     └─ Wait for answers
     
  4. [PRESENT] Show functional requirements table
     └─ "Any additions, removals, or priority shifts?"
     └─ Wait for approval
     
  5. [BRAINSTORM] Ask Layers 4–5 (non-functional + interfaces)
     └─ Ask max 4 questions
     └─ Wait for answers
     
  6. [PRESENT] Show non-functional table + interface diagram
     └─ "Confirm power/size/cost/wireless boundaries?"
     └─ Wait for approval
     
  7. [VALIDATE] Extract risk register seed
     └─ Identify high-impact decisions (MCU? wireless? power?)
     └─ Propose 3–5 seed risks
     └─ "Which risks worry you?"
     └─ Wait for approval
     
  8. [WRITE] Assemble design/requirements.md
     └─ Status: APPROVED (if all layers signed off)
     └─ Include risk seed (tag as "input for spec phase")
     
  9. [TRANSITION] Update memory + design/README.md
     └─ Set pipeline.stage = 2
     └─ Confirm?: "Ready for architecture design?"

APPROVAL CHECKPOINTS:
  - After layer 2: Problem + boundaries clear?
  - After layer 3: Must/should/nice-to-have separated?
  - After layer 4–5: Technical constraints enumerated?
  - Final: Does spec match original idea? (final user confirmation)

REWORK TRIGGER:
  - User rejects any section → return to [BRAINSTORM] for that layer
  - No limit on iterations; each full layer pair = 1 attempt
  - After 3 full rework cycles → escalate with blocker summary
```

**Key changes from current Bob:**

1. ✅ **Explicit present-back** (Superpowers pattern): After each layer pair, show user what we heard
2. ✅ **Risk seed extraction** (Bob-specific): Transition layer asks "what worries you?" — captures meta-risks
3. ✅ **Section approval** (Superpowers): Each layer/section can be approved independently
4. ✅ **Version control** in requirements.md: mark which decisions are FIRM vs. CONDITIONAL

#### Design/requirements.md: Enhanced Format

```markdown
---
title: "Requirements: [Project Name]"
version: "1.0"
status: "APPROVED"  # Draft | Approved | Blocked
created: "2026-04-09"
updated: "2026-04-10"
approval_sign_off: "2026-04-10 15:30 UTC by [user]"
---

# Requirements: [Project]

## Problem Statement
[Layers 1–2 captured and APPROVED by user]

- **What problem?**: ...
- **Current solution gap?**: ...
- **Success looks like**: ...

> **Layer 2 approved by user: 2026-04-10 13:00**

## Functional Requirements

| ID | Req | Priority | Confidence | Notes |
|----|-----|----------|-----------|-------|
| FR-01 | ... | Must | FIRM | Approved by user |
| FR-02 | ... | Must | FIRM | — |
| FR-03 | ... | Should | CONDITIONAL | "Defer if budget tight" — owner decision |

> **Layer 3 approved by user: 2026-04-10 13:45**

## Non-Functional Requirements

| ID | Cat | Req | Value | Confidence |
|----|-----|-----|-------|-----------|
| NFR-01 | Power | Battery life | ≥8h | FIRM |
| NFR-02 | Size | PCB area | <100 mm² | CONDITIONAL |
| NFR-03 | Wireless | Bandwidth | BLE only (no WiFi) | FIRM |

> **Layer 4–5 approved by user: 2026-04-10 14:30**

## Risk Seed (Input for Spec Phase)

Extracted during requirements closure. Approval confirms these are top blockers:

| ID | Risk | Severity | Owner | Mitigation (TBD in Spec) |
|----|------|----------|--------|-------------------------|
| R-01 | MCU selection (power vs. cost) | HIGH | you | Spec phase: detailed power analysis |
| R-02 | BLE antenna PCB layout | MEDIUM | hardware | Spec phase: reference design + simulation |
| R-03 | Manufacturing cost <$15 target | MEDIUM | sourcing | Spec phase: BOM verification |

> **Risk seed approved by user: 2026-04-10 15:00**

## Out of Scope (v1)
...

## Success Criteria
...
```

---

### 2.4 Expanding Superpowers to Later Stages

#### Stage 3: Specification (domain-spec-writer)

Adapt Superpowers "writing-plans" skill:

```
FLOW:
  1. [RESEARCH] Invoke analysis-knowledge-researcher for unresolved datasheet/app-note gaps
     └─ Inputs: requirements.md, block-diagram.md, known candidate parts
     └─ Outputs: citations + extracted constraints
  2. [KB-UPDATE] Update `design/knowledge-base/` incrementally
     └─ Refresh only changed slices (no full rebuild)
     └─ Update INDEX.md source map and section fingerprints
  3. [DRAFT] Create component selection table (BOM draft)
  4. [PRESENT] Show BOM with justifications
     └─ "Any component swaps? Cost acceptable?"
  5. [DRAFT] Risk register from requirements + new findings
  6. [PRESENT] Risk table + mitigation owners
     └─ "Accept these risk owners? Any disagreements?"
  7. [DRAFT] Power architecture + interface definitions
  8. [PRESENT] Architecture tables
     └─ "Confirm rails, connectors, protocols?"
  9. [VALIDATE] Link back to requirements + KB evidence
     └─ "Every FR has a spec section?"
 10. [WRITE] Assemble spec.md (Status: Approved)
```

Incremental KB trigger model during Stage 3:

- If only BOM value or preferred supplier changes: update `spec-kb.md` only.
- If interface or rail assignment changes: update `architecture-kb.md` and `spec-kb.md`.
- If requirement intent changes: update `requirements-kb.md` and affected downstream slices.
- Always keep source citations with page/section references for electrical constraints.

#### Stage 6: Validation (analysis-design-validator)

Adapt Superpowers "requesting-code-review" skill:

```
FLOW:
  1. [CHECK] Traceability: Requirements → Spec → Schematic → Review
  2. [CHECK] Risk register: all High/Critical have mitigation + owner
  3. [PRESENT] Validation findings (grouped by severity)
  4. [DECISION] 
     If Critical issues → BLOCKED (rework required)
     If Medium/Low → CONDITIONAL PASS (with mitigation plan)
     If clean → PASS
  5. [PRESENT] Recommended next agents + timeline
```

---

### 2.5 Memory Integration (New)

Superpowers + Bob session persistence requires persistent memory bookmarks:

```yaml
# Memory keys for Superpowers workflow

superpowers.brainstorm.layers_approved: [1, 2, 3]  # Which requirement layers signed off
superpowers.plan.tasks_created: <count>
superpowers.plan.tasks_completed: <count>
superpowers.development.current_task_id: "FR-01-impl"
superpowers.development.tests_written: <count>
superpowers.development.tests_passing: <count>

# Bob-specific
bob.requirements.risk_seed_version: <int>
bob.spec.bom_revisions: <int>
bob.validation.findings_severity_high: <count>
bob.kb.last_source_fingerprint: <hash>
bob.kb.incremental_updates: <count>
```

---

## Part 3: Implementation Roadmap

### Phase 1: Session Persistence (Week 1)

- [ ] Create design/ folder templates (PROJECT.md, TODO.md, DECISIONS.md, RISKS.md)
- [ ] Update orch-orchestrator to read/write design/README.md
- [ ] Update all stage agents to write design/README.md checkpoint before completion
- [ ] Update orch-orchestrator to restore pipeline state from memory keys
- [ ] Document "resume pipeline" command in orchestrator
- [ ] Test: pause stage 2, switch sessions, resume stage 2 → confirm state persists

### Phase 2: Superpowers Integration — Phase 1 (Week 2)

- [ ] Update domain-idea-capture with Superpowers "present back" pattern
- [ ] Add layer-by-layer approval checkpoints
- [ ] Add risk seed extraction (Layer 6)
- [ ] Update design/requirements.md template with approval sign-off + risk seed
- [ ] Test: brainstorm a simple project, verify approval checkpoints work

### Phase 3: Superpowers Integration — Phase 2 (Week 3)

- [ ] Update domain-spec-writer with Superpowers "present sections" pattern
- [ ] Update analysis-design-validator with Superpowers "code review" pattern (adapted)
- [ ] Add Stage 3 researcher handoff: `analysis-knowledge-researcher` before BOM/risk finalization
- [ ] Implement incremental KB updater (`design/knowledge-base/INDEX.md` + slice updates)
- [ ] Document Superpowers skill usage in each agent's frontmatter
- [ ] Cross-link to https://github.com/obra/superpowers skills where applicable

### Phase 4: End-to-End Testing (Week 4)

- [ ] Run full pipeline on test project (see test proposal below)
- [ ] Verify session persistence across pause/resume
- [ ] Verify Superpowers patterns increase requirements quality
- [ ] Gather user feedback on approval checkpoint UX
- [ ] Document lessons learned in docs/journal/

---

## Part 4: Test Project Proposal

### Project: **"Pocket Environmental Monitor"**

A small battery-powered device that measures temperature, humidity, and CO₂ in a room and displays on a 1.5" OLED screen.

**Why this project?**

- ✅ Moderate complexity (MCU, sensors, display, battery)
- ✅ Strong requirements (battery life, display, sensor accuracy)
- ✅ Interesting risk (power budget; sensor calibration)
- ✅ Real-world constraints (cost, manufacturability)
- ✅ Familiar to hardware engineers (reusable design)
- ✅ Completable in 1–2 weeks of part-time work

**Scope (v1):**

- **In**: Monitor assembly, firmware outline, BOM, sourcing validation
- **Out**: Firmware implementation, enclosure CAD, manufacturing ramp

**Rough timeline:**

```
Day 1 (2h):  Stage 0–2 (idea + architecture)
Day 2 (2h):  Stage 3 (spec + BOM)
Day 3 (2h):  Stage 4–5 (schematic + review)
Day 4 (2h):  Stage 6–7 (validation + sourcing)
Day 5 (2h):  Retrospective + lessons learned
```

**Success criteria:**

- ✅ Project completes all 7 stages without blocker escalations
- ✅ Validated BOM under $50
- ✅ Schematic ERC clean
- ✅ Risk register updated at each stage
- ✅ Session persistence demonstrated (at least one pause/resume)
- ✅ Superpowers "present back" approval checkpoints used in requirements + spec

---

## Appendix: Memory Layout for Multi-Session Bob

After orchestrator startup, memory keys checked:

```yaml
# Session initialization
IF pipeline.session_id exists:
  "Resuming project: [pipeline.project_name] at Stage [pipeline.current_stage]"
  READ design/README.md (human checkpoint)
  READ design/TODO.md (pending decisions)
  RESTORE pipeline.current_stage, pipeline.stage_history, pipeline.rework
ELSE:
  "Starting new project"
  WAIT for user to provide idea (Stage 0)
  CREATE design/PROJECT.md + design/README.md + design/TODO.md
  SET new pipeline.session_id
```

---

## Appendix: Glossary

| Term | Meaning |
|------|---------|
| **Stage** | One of 8 phases (0=idea, 1=requirements, ..., 7=sourcing) |
| **Layer** (brainstorm) | One of 6 question groupings within requirements phase (problem → stakeholder) |
| **Approval** | User explicit sign-off on a deliverable (Superpowers pattern) |
| **Rework** | Return to earlier stage to fix findings or user feedback |
| **Risk seed** | Initial risk register extracted during requirements; matured during spec |
| **Session** | One Chat session; may span multiple stages or pause/resume |
