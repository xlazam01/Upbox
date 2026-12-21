---
name: kicad-regen
description: Stale check for UpBox's generated KiCad files (schematics, Base Unit board). Use after editing a generator input (hw/blocks, hw/calc, hw/parts.toml, board.toml, hw/lib, schgen, pcbgen, fw/pinmap, docs/requirements), when asked whether the KiCad files are up to date, or to regenerate them and show what changed.
---

The schematics come from each `hw/**/build.py` and each board from `hw/tools/pcbgen/pcbgen.py --place` with its `board.toml`. [`kicad_regen.py`](kicad_regen.py) rebuilds `hw/` in a scratch copy and compares the result with the files in `hw/`. Schematic and project files are compared byte for byte, because schgen is deterministic. The board is compared by content (footprints, nets, outline, zones, drawings), so pcbgen's UUID churn is ignored. Its output is a text summary, before/after/diff PNGs of only the changed pages, and an HTML report.

```
PY="C:/Program Files/KiCad/10.0/bin/python.exe"
"$PY" .claude/skills/kicad-regen/kicad_regen.py check --work <scratchpad>/kicad-regen
"$PY" .claude/skills/kicad-regen/kicad_regen.py apply <scratchpad>/kicad-regen
```

## Steps

1. **Check.** Run `check` from the repo root with a timeout of at least 5 minutes. It takes 20 to 60 s. Exit 0 means up to date, 1 means stale. The text summary is printed and also saved as `<work>/report.md`. Done when the summary is in hand.
2. **Show.** Post the summary in the chat: stale files, board and netlist changes, warnings. Send `<work>/report.html` with SendUserFile (`display: render`). For each changed page, send its `*-zoom.png` (before | diff | after, cropped to the change), or its `*-diff.png` when there is no zoom. In the diff, green is added, red is removed and orange is changed. Done when every changed sheet and the board have an image in the chat, or the report says up to date.
3. **Read the warnings** before asking:
   - *equals HEAD*: the file in `hw/` was edited outside the generator. Usually KiCad saved the open project's `.kicad_pro`. No input changed, so say that instead of calling it stale.
   - *placement at risk*: footprints that sit on the board now would go back off board. `--place` keeps placement and locked parts, so this means a part was removed from or renamed in the schematic. Name them in the question.
   - A board that changed only because routing was cleared (`--place` printed "routed tracks and vias cleared") needs `pcbgen --route` and `--check` after apply.
   - *mcu_pins.json out of date*: the pin map in `fw/pinmap/UpBox.ioc` is ahead of the json. That step comes first (`python fw/pinmap/pinmap.py`) and is the user's call.
4. **Ask once** whether to apply, listing the files. Regenerate only on a yes.
5. **Apply.** `apply` copies the previewed outputs into `hw/`, so they are byte-identical to what was shown. It skips any file KiCad has open (`~<file>.lck` beside it) and lists the skips. Tell the user to close that editor and run `apply` again. If a generator input changed since the check, it refuses: run `check` again. Done when every stale file is listed as applied or skipped with its lock.
6. **Ledger.** Run `python hw/tools/ledger/ledger.py` (about 25 s, with DRC) and post its headline lines. Any FAIL or STALE line that was not there before belongs in the report. CI fails when `hw/ledger.json` / `hw/LEDGER.md` are not what the tool gives (#260).
7. **Leave it uncommitted.** Report what was written. The user commits with a conventional message, ledger files included.

## Notes

- `apply` writes every stale file, also block-test boards under `hw/blocktest/` that were already behind before your edit. Unless the block test is the task, restore those with `git checkout -- <board>` and say so. If the edit changed a part on that block test's schematic (a value, an LCSC code), still run `pcbgen.py hw/blocktest/<x> --check` and commit its `out/summary.txt`: CI's board-checks compares the parity counts in it (PR #254 failed on this).
- ERC: `kicad-cli sch erc --severity-all` also lists excluded items. The 105 `label_dangling` items on the root sheet are the known exclusions (review 2026-12-01); a plain `kicad-cli sch erc` reports 0. Don't take the `--severity-all` count as real warnings.
- The hand board `hw/base_unit_hand/base_unit_unlocked.kicad_pcb` is not regenerated here: see the `hand-board` skill.
- A role renamed or split in a block (`RPB` became `RPBA` + `RPBB`) must be renamed in `hw/base_unit/board.toml` too, or the check stops with `no part with role …`.
- The check also copies `fw/pinmap/` (blocks read `board_pins.toml`) and `docs/requirements/` (schgen reads the Summary column for the requirement table on each block sheet) and hashes them with `hw/` as inputs.
- A board difference can be either a changed input or a hand edit made in KiCad. The text summary lists each moved footprint, so ask the user which one it is when the move isn't explained by the edit.
- Rendering uses `kicad-cli` SVG export and headless Edge (override with `KICAD_CLI` / `EDGE`). The board image shows `Edge.Cuts, F/B.Fab, F/B.Courtyard` and the Counterparts layer (`User.1`).
- **After a footprint or package change** (an 0805 -> 0402 swap, a new part), the generated board's `near` checks and the committed `out/summary.txt` files move with it, and CI's board-checks fails on both. Run `pcbgen.py hw/base_unit --place`, then `--check --unrouted`, and `--check` on the blocktest boards; commit the refreshed `out/summary.txt`. When a `near` row fails, move the part in `board.toml` toward its pin rather than loosening the limit. A smaller package moves pad 1 toward the part's centre, so an 0805 -> 0402 swap loses about 0.4 mm (8320201 broke #243 with 6 near FAILs and a stale summary).
