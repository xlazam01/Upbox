# UpBox

## Agent skills

### Issue tracker

Issues are tracked in this repo's GitHub Issues, via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

### Areas

Before you change `fw/` or `sw/`, read its `CLAUDE.md`.

## Merging

`main` takes changes only through a pull request with green checks. MartinLaza merges by hand, with one exception they decided on 2026-12-23 ("Yes, conductor merges"): the `conductor` skill merges firmware and software pull requests that pass its gate (`.claude/skills/conductor/conductor.py merge`). No other session merges unless the user asks for that pull request.

## Approvals

Write an approval, an accepted deviation or a decision in MartinLaza's name (REQ, ADR, calc `decided(...)`, review status) only after they said so in chat, and quote their words in the commit message. Until then, write it as a proposal that awaits approval. (Review 2026-12-01: auto mode blocked an MC-04 edit that said "accepted" before the user had.)
