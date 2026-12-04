# ledger: the design ledger (#260)

`ledger.py` gathers the numbers that decide whether the board is OK into one generated file, so a regression shows up on the PR that causes it instead of at the next big review. It computes nothing itself; it reads what the project already produces:

| Section | Source |
|---|---|
| Calculation checks: value, limit, signed margin, PASS/FAIL, and open `assume()` values | every `hw/calc/*.py` module's `checks()` |
| Copper solve: loss by group per case, worst drop per net, and whether it matches the current board | `hw/base_unit_hand/out/copper.json` (`hw/tools/copper/run.py`) |
| Spine lengths of the generated board | `hw/base_unit/out/spine.json` |
| Parts: placements, BOM lines, by class, setup-fee parts and their fee per order and per box | LCSC fields of the board of record + `hw/parts.toml` |
| DRC counts by severity and type, schematic parity | `kicad-cli pcb drc` on the board of record |

Part prices are not in the repo, so "cost per box" is only the Extended-part fee share ($3.07 per unique Extended part per order, batch of 5).

```bash
python hw/tools/ledger/ledger.py                 # write hw/ledger.json and hw/LEDGER.md (~25 s with DRC)
python hw/tools/ledger/ledger.py --check         # CI: exit 1 when the committed ledger is stale
python hw/tools/ledger/ledger.py --diff OLD NEW  # Markdown table of changed entries: 🔴 new failure (listed first), 🟠 still failing, 🟢 fixed
python -m pytest -q hw/tools/ledger/tests
```

CI: `board-checks` runs `--check` (it has kicad-cli); `ledger-diff` posts the diff against the base branch as one PR comment that every push updates. Values keep 4 significant digits, so float noise between platforms is not a change.
