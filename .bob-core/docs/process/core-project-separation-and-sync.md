# Bob Core and Project Repo Separation with Sync

Status: Draft
Updated: 2026-04-12

## Goal

Separate framework development from project delivery while allowing project-side direct edits to synced framework files.

- Framework repo: bob-core
- Project repo: project-upbox (and future project repos)
- Sync model: vendored files with 3-way merge and lock manifest

## Repository Boundaries

### bob-core (framework)

Owns and version-controls:

- agents/
- docs/process/
- templates/
- .github/copilot-instructions.md
- deploy.py and framework-level utilities

### project-upbox (project)

Owns and version-controls:

- design/
- project-specific docs and outputs
- pcb/kicad artifacts
- project-level CI and release data
- vendored Bob framework snapshot under `.bob-core/`

## Vendor Layout in Project Repo

Use explicit vendoring target in each project repo:

- `.bob-core/agents/`
- `.bob-core/docs/process/`
- `.bob-core/templates/`
- `.bob-core/.github/copilot-instructions.md` (optional)
- `.bob-core/sync/manifest.json`
- `.bob-core/sync/report.md`

Project runtime should reference framework files from `.bob-core/`.

## Direct Edits Policy

Direct edits are allowed in project vendored files.

To keep this safe, each sync is a 3-way merge:

- Base: last synced bob-core revision
- Local: current project vendored file
- Upstream: new bob-core revision

Rules:

1. No silent overwrite of local edits.
2. Auto-merge only when hunks do not overlap.
3. Overlap produces conflict markers and conflict report.
4. Sync command exits non-zero if unresolved conflicts remain.

## Sync Manifest Contract

Manifest path: `.bob-core/sync/manifest.json`

Minimum schema:

```json
{
  "coreRepo": {
    "url": "https://github.com/<owner>/bob-core.git",
    "trackedRef": "v0.4.2",
    "resolvedCommit": "<sha>",
    "updatedAtUtc": "2026-04-12T20:00:00Z"
  },
  "paths": [
    {
      "source": "agents/meta/orch-orchestrator.md",
      "target": ".bob-core/agents/meta/orch-orchestrator.md",
      "mode": "tracked",
      "baseChecksum": "sha256:<...>",
      "localChecksum": "sha256:<...>",
      "upstreamChecksum": "sha256:<...>",
      "lastMergedFrom": "<sha>",
      "conflict": false
    }
  ],
  "policy": {
    "allowDirectEdits": true,
    "failOnConflict": true,
    "requireManifestUpdate": true
  }
}
```

`mode` values:

- `tracked`: normal 3-way merge.
- `pinned-local`: keep local version, never auto-overwrite.
- `upstream-only`: local edits are treated as policy violation.

## Sync Command Contract

Recommended CLI entrypoint in project repo:

- `python tools/bob_sync.py init --core-url <url> --ref <tag-or-sha>`
- `python tools/bob_sync.py status`
- `python tools/bob_sync.py pull --ref <tag-or-sha>`
- `python tools/bob_sync.py resolve --accept {local|upstream} --path <file>`
- `python tools/bob_sync.py verify`

Starter implementation is available in bob-core at `tools/bob_sync.py` and should be copied into project repos during migration.

Command behavior:

### init

- Pull selected paths from bob-core into `.bob-core/`
- Create `manifest.json`
- Create initial `report.md`

### status

- Show file groups:
  - local-only edits
  - upstream-only changes
  - overlap/conflict risk
  - mode violations (`upstream-only` edited locally)

### pull

- Fetch bob-core at target ref
- Perform 3-way merge for each tracked path
- Update manifest checksums and `resolvedCommit`
- Generate `report.md`

### resolve

- Resolve conflicted files explicitly
- Mark conflict state clear in manifest

### verify

- Fail if unresolved conflicts exist
- Fail if vendored files changed without manifest update
- Fail if policy mode violations exist

## Git Integration

Yes, your git repos should be first-class in this flow.

### In project repo (project-upbox)

Recommended branching:

- `main` (project development)
- `sync/bob-core-<tag-or-sha>` (sync update branches)

Recommended PR flow:

1. Run sync pull on sync branch.
2. Commit vendored changes + manifest + report together.
3. Open PR with sync summary.
4. Merge after review.

### Sending improvements back to bob-core

When project edits should become framework updates:

1. Generate patch set from changed `.bob-core/` files.
2. Apply patch in bob-core repo.
3. Open PR to bob-core.
4. After merge, pull new bob-core ref back into project.

This preserves clean ownership while still allowing project-side iteration.

## CI Checks

Project repo CI should include `bob-sync-verify` job:

1. Run `python tools/bob_sync.py verify`.
2. Fail if manifest/report not updated for vendored changes.
3. Fail on unresolved merge conflicts.
4. Fail on `upstream-only` local edits.

## Migration Plan (UpBox Pilot)

1. Create new `project-upbox` repository.
2. Move project artifacts (`design/`, project docs, outputs).
3. Add `.bob-core/` vendored framework structure.
4. Add initial manifest and sync tool.
5. Run first sync from bob-core tag.
6. Enable CI verify job.
7. Freeze and document policy modes per path.

## Known Trade-offs

Pros:

- Clean framework/project separation.
- Reproducible project behavior pinned to known bob-core ref.
- Project can customize fast without blocking on core releases.

Cons:

- Merge complexity grows with heavy local divergence.
- Requires discipline around manifest and conflict handling.
- Duplicate file footprint in each project repo.

## Decision Summary

Selected model:

- Two repos (bob-core + project repos)
- Vendored framework snapshot in project
- Direct edits allowed with mandatory 3-way merge and manifest policy
- Git-driven sync PR workflow for traceability and review
