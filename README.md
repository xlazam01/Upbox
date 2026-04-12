# project-upbox

UpBox project repository separated from bob-core framework.

Status: Active
Updated: 2026-04-12

## What Changed

1. UpBox project work now lives in this repository.
2. Bob framework files are vendored under `.bob-core/`.
3. Framework updates are pulled from bob-core with `tools/bob_sync.py`.
4. Local edits to vendored files are allowed and preserved through merge-aware sync.

## New User Setup (60 Seconds)

1. Clone this repository.
2. Run sync verification:

```bash
python tools/bob_sync.py verify --require-manifest
```

3. Start design work in `design/`.

If bob-core has a newer release you need:

```bash
python tools/bob_sync.py pull --core-path <local-bob-core-path> --ref <tag-or-sha>
python tools/bob_sync.py verify --require-manifest
```

## Repository Model

This repo owns project artifacts only:

- design/
- project-specific docs/outputs
- project CI

Framework assets are vendored under `.bob-core/` and synced from bob-core.

## First Run (New User)

1. Clone this repository.
2. Ensure Python is available.
3. Verify sync state:

```bash
python tools/bob_sync.py verify --require-manifest
```

4. If you have a newer bob-core version to consume:

```bash
python tools/bob_sync.py pull --core-path <local-bob-core-path> --ref <tag-or-sha>
python tools/bob_sync.py verify --require-manifest
```

## Daily Commands

- Status:

```bash
python tools/bob_sync.py status
```

- Verify:

```bash
python tools/bob_sync.py verify --require-manifest
```

- Resolve conflicted vendored file:

```bash
python tools/bob_sync.py resolve --accept local --path .bob-core/agents/meta/orch-orchestrator.md
```

## Notes

- Direct edits in `.bob-core/` are allowed.
- Sync is managed with 3-way merge and lock manifest at `.bob-core/sync/manifest.json`.
- CI enforces sync integrity with `.github/workflows/bob-sync-verify.yml`.
