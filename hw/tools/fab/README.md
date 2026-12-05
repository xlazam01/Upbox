# fab: the order gate (G4, #261)

What goes to JLCPCB is built by one command from a tagged commit on main, never from a working copy, and never fixed afterwards in JLC's viewer. Checklist: [`docs/process/order-gate.md`](../../../docs/process/order-gate.md).

```bash
git tag -a base-v1.0 -m "Base Unit v1.0 order" && git push origin base-v1.0
python hw/tools/fab/fab.py build base-v1.0          # → release/base-v1.0/ (not in git)
python hw/tools/fab/fab.py verify release/base-v1.0 # before uploading, and on the files you uploaded
python hw/tools/fab/fab.py build --head             # trial from HEAD → release/head-<sha>/, not for ordering (CI runs it)
```

| File | What |
|---|---|
| `fab.py` | Builds the package in a scratch worktree of the tag; see its docstring for the refusals and the folder's contents |
| `jlcfix.py` | Reads [`hw/jlc_cpl_fixes.toml`](../../jlc_cpl_fixes.toml): rotation by footprint or by LCSC part, centre offsets, pending viewer fixes. `hw/tools/parts/proto_bom.py` uses it too |
| `tests/` | The corrections file, Q201/Q204, checksums, the hand-sourced list |

A part that JLC's 2D preview shows wrong is fixed in `hw/jlc_cpl_fixes.toml` (with `checked` and `note`), committed, tagged again and rebuilt. A fix that was made in the viewer anyway goes in as `[[pending]]` until it is measured: a release is refused while one is listed.
