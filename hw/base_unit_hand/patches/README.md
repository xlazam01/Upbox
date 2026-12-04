# Hand board change history (#262)

`base_unit_unlocked.kicad_pcb` is the layout of record, so it can't be regenerated. What this folder gives instead is a complete history: every change made to the board has one entry in [`applied.toml`](applied.toml), in the order it was made, and every scripted change is a file here.

| Kind | What | Rerun? |
|---|---|---|
| `patch` | `NNN_slug.py` made with `handpatch.py new`: `applied()` checks whether the change is there, `change()` makes it | Safe, it does nothing the second time |
| `script` | One-off scripts from before #262 (entries 6–27), moved here from `hw/tools/tidy/` | **Never.** They moved parts by offsets on the board of that day |
| `tool` | A reusable tool from `hw/tools` (`file` is its path, `args` how it ran) | As the tool's own docs say |
| `manual` | A hand-routing session in KiCad | — |

```bash
python hw/tools/tidy/handpatch.py new move_c209                      # → patches/035_move_c209.py
python hw/tools/tidy/handpatch.py apply hw/base_unit_hand/patches/035_move_c209.py           # dry run: DRC change by type
python hw/tools/tidy/handpatch.py apply hw/base_unit_hand/patches/035_move_c209.py --write   # board written, entry added
python hw/tools/tidy/handpatch.py apply hw/tools/tidy/stitch_hand.py --write                 # a tool run, logged as "tool"
python hw/tools/tidy/handpatch.py manual "J14 moved to the top side, its link re-routed"     # before committing a KiCad session
python hw/tools/tidy/handpatch.py check                              # CI
```

Commit the board and `applied.toml` together. CI (job `hand-board-history`) fails when a patch file has no entry, an entry has no file, the numbers have a gap, or a PR changes the board without adding an entry. `commit` stays `""` in a new entry: the entry belongs to the commit that adds it, which `git log -- applied.toml` finds.

Entries 1–34 were rebuilt on 2026-12-04 from `git log -- base_unit_unlocked.kicad_pcb`. Inside commit 4a5b801 (#236) the order of the scripts is a best guess.

Old script names, as the dated reviews and commit messages cite them:

| Was `hw/tools/tidy/…` | Now |
|---|---|
| `fp236_sync.py`, `fp236_place.py`, `fp236_heat.py`, `fp236_clamp.py`, `fp236_fix.py`, `fp236_fix2.py`, `fp236_spares.py`, `fp236_finish.py`, `fp236_compress.py` | `006`, `007`, `009`, `010`, `012`, `013`, `014`, `015`, `017_…` here |
| `s1_tap_fuse.py`, `m5_drc_fix.py` | `019_s1_tap_fuse.py`, `021_m5_drc_fix.py` |
| `review_1129_sync.py`, `review_1129_stepper2.py`, `package_audit_sync.py` | `025_…`, `026_…`, `027_…` (`free_spot`, `crosses`, `body` are now in `hw/tools/tidy/handlib.py`) |
| `fp236_prune.py` | `hw/tools/tidy/prune.py` (a reusable tool) |
