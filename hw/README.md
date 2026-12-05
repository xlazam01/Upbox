# Hardware

KiCad hardware design for the Base Unit and Extension Module, generated from code by the project-owned schematic generator (ADR 0008). Generated `.kicad_sch` files are never edited by hand. CERN-OHL-S-2.0.

| Path | Contents |
|---|---|
| `blocks/` | One module per sheet (block), e.g. `power_output.py`; the sheet's design note lives in its code |
| `base_unit/` | The Base Unit root: every block sheet and panel connector, `build.py` regenerates it |
| `base_unit_hand/` | **The Base Unit as it is ordered**: the hand-routed board (layout of record) with a copy of the `base_unit/` schematic, one KiCad project for the final checks. `base_unit/build.py` refreshes the copy (`tools/tidy/hand_schematic.py`); never edit the sheets here. Every change to the board is logged in `patches/applied.toml`, scripted ones as numbered patches (#262) |
| `blocktest/<block>/` | A small project per block: the block instantiated on a root with stand-in connectors; `build.py` regenerates it |
| `calc/` | Calculations as code per block contract (SCH-CAL-02) |
| `datasheets/` | Datasheets the calculations cite (SCH-CAL-03) |
| `lib/` | Project symbol and footprint libraries (`UpBox.kicad_symdir`, `UpBox.pretty`), only for parts with no fitting stock symbol or footprint (SCH-PRT-01 option 3) |
| `parts.toml` | Approved parts (ADR 0005) |
| `jlc_cpl_fixes.toml` | JLC placement corrections (rotation, centre) checked in JLC's 2D preview; the CPL is fixed here, never in JLC's viewer (#261) |
| `tools/` | `schgen` generator, `schcheck` rule checker, `parts` checks, `ledger` (#260), `tidy` hand-board tools (#262), `fab` order gate (#261) |

Every `build.py` under `hw/` runs in CI; the output must match the commit, pass KiCad ERC with no errors or warnings, schcheck, and the parts check.
