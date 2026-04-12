# Agent Template Lifecycle

This process defines how Bob creates and updates agent files while keeping atomic roles.

## Roles

- Contract owner: `meta-agent-template-manager`
- Fleet creator/recreator: `meta-agent-recreator`
- Consistency + deployment: `meta-agent-deployer`

## Flow

1. User requests a shared structure or naming change.
2. `meta-agent-template-manager` updates `templates/agents/master-agent-template.md`.
3. `meta-agent-recreator` applies the template to target agents (single or fleet).
4. `meta-agent-deployer` validates references and performs deployment step.

## Communication protocol governance

- Protocol contract is defined in `templates/agents/master-agent-template.md`.
- `meta-agent-template-manager` owns protocol version and schema updates.
- `meta-agent-recreator` enforces protocol presence in all recreated agents.
- `meta-agent-deployer` reports protocol mismatches as consistency issues.

## Responsibility boundaries

- Template manager does not edit individual agent files.
- Recreator does not edit process policy files unless asked.
- Deployer does not create/recreate agents.

## Artifacts

- Master template: `templates/agents/master-agent-template.md`
- Template changelog: `docs/process/agent-template-changelog.md`
- Recreation report: `docs/journal/agent-recreation-[YYYY-MM-DD].md`
- Deployment report: `docs/journal/agent-deploy-[YYYY-MM-DD].md`
- Protocol version source: `templates/agents/master-agent-template.md`
