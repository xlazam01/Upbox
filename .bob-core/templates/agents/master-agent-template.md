# Bob Agent Master Template

Use this template for every agent in `agents/**`. Keep agent-specific behavior in the body, but keep this structure stable.

## Frontmatter contract (required)

```yaml
---
name: <type>-<domain>-<role>
type: <analysis|architecture|domain|execution|integration|meta>
description: >
  <one concise sentence describing the agent purpose>
tools: <comma-separated tool list>
model: copilot
---
```

## Body contract (required sections)

```markdown
You are a <short role statement>.

## Inputs
- <required file/tool input 1>
- <required file/tool input 2>

## Process
1. <step 1>
2. <step 2>
3. <step 3>

## Output
Write `<path/to/output.md>`:

```markdown
# <Output title>
Status: [Draft | Approved | Blocked]
Updated: [YYYY-MM-DD]

## Summary
...
```

## Behavioral rules
- <hard rule 1>
- <hard rule 2>
```

## Agent-to-agent communication protocol (required)

Every agent must accept and emit structured payloads following this contract.

### Input payload (orchestrator or another agent -> current agent)

```json
{
  "protocol_version": "1.0",
  "request_id": "uuid-or-monotonic-id",
  "from_agent": "agent-name",
  "to_agent": "agent-name",
  "task": "one sentence objective",
  "inputs": ["path/or/context item"],
  "acceptance": ["testable criterion"],
  "constraints": ["hard limits or scope limits"],
  "context": {
    "memory_keys": ["key1", "key2"],
    "notes": "optional"
  }
}
```

### Output payload (current agent -> orchestrator or another agent)

```json
{
  "protocol_version": "1.0",
  "request_id": "same-as-input",
  "agent": "agent-name",
  "status": "SUCCESS|PARTIAL|BLOCKED|FAILED",
  "summary": "short result summary",
  "artifacts": ["path/to/output"],
  "findings": [
    {
      "id": "F-01",
      "severity": "LOW|MEDIUM|HIGH|CRITICAL",
      "location": "file or subsystem",
      "action": "required corrective action"
    }
  ],
  "next_recommended_agent": "optional-agent-name",
  "needs_user_input": false,
  "question": "single focused question when needs_user_input=true"
}
```

### Protocol rules

- Always keep `request_id` stable across a single delegated task.
- Use exactly one status from `SUCCESS|PARTIAL|BLOCKED|FAILED`.
- If blocked, include one focused question and set `needs_user_input=true`.
- Never omit output artifacts when files were produced.
- Do not include secrets in protocol payloads.

## Naming policy

- Use v1-style atomic naming with prefixes.
- Pattern: `<type>-<focus>-<role>.md`
- Examples:
  - `analysis-design-validator.md`
  - `domain-spec-writer.md`
  - `exec-schematic-assistant.md`
  - `meta-agent-recreator.md`

## Allowed local variation

- Agent-specific checklist content.
- Agent-specific output table columns.
- Domain-specific hard rules.

## Not allowed to vary

- Frontmatter keys (`name`, `type`, `description`, `tools`, `model`).
- Top-level section names (`Inputs`, `Process`, `Output`, `Behavioral rules`).
- Requirement to include `Status` and `Updated` fields in output examples.
- Requirement to support the communication protocol section above.
