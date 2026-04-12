# UpBox Migration Checklist (bob-core -> project-upbox)

Status: Draft
Updated: 2026-04-12

## Purpose

Move UpBox project development out of bob-core into its own repository while preserving reproducibility and syncability with bob-core.

## Preconditions

1. bob-core repo is clean and pushed.
2. UpBox project artifacts in bob-core are identified.
3. Target repository exists (or will be created): `project-upbox`.

## Scope to Move

Move project-owned assets from bob-core into project-upbox:

- `design/`
- project-specific docs not part of framework process
- generated project outputs (if you want history retained)

Keep framework-owned assets in bob-core:

- `agents/`
- `docs/process/`
- `templates/`
- framework-level `.github/` settings and instructions

## Step-by-Step

1. Create new repository `project-upbox`.
2. Copy/move UpBox project files into `project-upbox`.
3. Bootstrap project repo from bob-core tools:
   - `python tools/bootstrap_project_repo.py --target-path <local-project-upbox-path> --core-url <bob-core-url> --core-ref <tag-or-sha>`
4. Add vendored framework root in project repo (if not already created by init):
   - `.bob-core/agents/`
   - `.bob-core/docs/process/`
   - `.bob-core/templates/`
5. Initialize sync state in project repo:
   - `python tools/bob_sync.py init --core-path <local-bob-core-path> --core-url <bob-core-url> --ref <tag-or-sha>`
   - Alternative (one step): rerun bootstrap with `--init-sync --core-path <local-bob-core-path>`
6. Commit initial migration:
   - moved project files
   - `.bob-core/` vendored snapshot
   - `.bob-core/sync/manifest.json`
   - `.bob-core/sync/report.md`
7. CI workflow in project repo must use strict mode:
   - `.github/workflows/bob-sync-verify.yml` with `python tools/bob_sync.py verify --require-manifest`
8. Run verify command:
   - `python tools/bob_sync.py verify --require-manifest`
9. Open PR and review migration as one change set.

## Acceptance Criteria

1. Project can run pipeline using vendored framework files in `.bob-core/`.
2. Manifest exists and maps all vendored files with checksums.
3. CI passes with `bob_sync.py verify --require-manifest`.
4. No project-owned files are edited in bob-core after migration.

## Post-Migration Operating Model

1. Framework updates come via sync branches in project repo.
2. Local project customizations in `.bob-core/` are allowed and tracked.
3. Upstream-worthy improvements are contributed back to bob-core via PR.

## Rollback Plan

If migration blocks active work:

1. Keep bob-core branch with pre-migration state.
2. Continue development in bob-core temporarily.
3. Fix migration blockers in project-upbox and retry.
