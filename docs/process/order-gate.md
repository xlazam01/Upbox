# G4 order gate checklist (#261)

The factory gets exactly what a tag on main holds. Run through this before every JLCPCB order; the order issue links the filled-in list.

**Before tagging**
- [ ] Every PR for this order is merged; CI on main is green (ledger current, hand-board history consistent, parity).
- [ ] `hw/LEDGER.md`: no new failing check, or each one has an approved deviation.
- [ ] `hw/jlc_cpl_fixes.toml` has no `[[pending]]` entry, and every new package in the CPL was checked in JLC's 2D preview.
- [ ] `docs/prototype/bom-split.csv` routes every part (`jlc` / `hand` / `dnp`) as intended for this order.

**Build**
- [ ] `git tag -a <tag> -m "..."` on main, pushed.
- [ ] `python hw/tools/fab/fab.py build <tag>` passes. It refuses stale zone fills, a stale ledger, split/board disagreements and pending viewer fixes.
- [ ] `python hw/tools/fab/fab.py verify release/<tag>` passes.

**Upload (jlc-order skill)**
- [ ] Only the files from `release/<tag>/` are uploaded, and `verify` still passes on them afterwards.
- [ ] JLC's 2D placement preview checked part by part for every non-chip package (skill §3).
- [ ] **No viewer-only fixes.** A part that is wrong: fix `hw/jlc_cpl_fixes.toml`, merge, tag again, rebuild, re-upload. A fix made in the viewer anyway: list it here, add it as `[[pending]]`. Each one is a blocker for the next order until it is measured and committed.
- [ ] Parts in `release/<tag>/hand-sourced.csv` ordered (LCSC / Mouser / own stock).

**Afterwards**
- [ ] Record in the order issue: the tag, the `SHA256SUMS` of the uploaded files, the JLC order number and quote, the LCSC/Mouser orders, and any viewer fixes (should be none).
