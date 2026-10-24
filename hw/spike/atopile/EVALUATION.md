# atopile schematic spike (issue #18)

Date 2026-10-24. Block: 2x Power Output (BTS7008-1EPP) + 4 root connectors, see the shared brief.

## Verdict

**atopile cannot generate a KiCad schematic.** It is code -> netlist/PCB (`.kicad_pcb` footprints + nets). `.kicad_sch` files are only *read* (importing an existing schematic into its connectivity model, `faebryk/libs/eda/kicad/convert/schematic/`); nothing writes one. The upstream feature request "Generate kicad schematic" (atopile/atopile#1472) was closed as stale, not implemented. So ERC, schematic SVG, hierarchical sheets, note text boxes, sheet pins and all layout rules (SCH-HIE-06, SCH-NOT-*, SCH-RDB-*) are **not achievable** with atopile. Score **1/10** against the rules spec (it is a different kind of tool: ato code -> PCB).

What I did produce: the full reference design as `.ato` code that builds, a generated `.kicad_pcb` with correct connectivity, a BOM with LCSC numbers, and a PCB SVG.

## Tool facts

| | |
|---|---|
| Version used | atopile 0.15.7 (latest on PyPI is 0.15.9, see blockers) |
| Licence | MIT (GitHub licence API; the sdist metadata embeds Apache-2.0 text, so check before relying on it) |
| Source | https://github.com/atopile/atopile , https://pypi.org/project/atopile/ , https://docs.atopile.io |
| Maturity | 4.0k stars, pushed 2026-10-14, PyPI releases roughly weekly (0.15.9 on 2026-09-12). Fast-moving, breaking changes between minors (0.2 -> 0.12 -> 0.14 -> 0.15, new Zig core in 0.14). Project had a multi-week outage in July-Aug 2026 (#1829, below). |
| Install | needs **Python >= 3.14** (0.15.x wheels are cp314 only; 3.12 only gets the 2024-era 0.2.69). `uv venv --python 3.14` with `UV_PYTHON_INSTALL_DIR` inside the worktree, then `uv pip install --no-deps atopile==0.15.7` plus its dependencies minus `zstd` (the `zstd` PyPI package has no 3.14 Windows wheel and needs MSVC; it was not needed at runtime). See `reqs-nozstd.txt`. |
| Run | `PYTHONUTF8=1 PYTHONIOENCODING=utf-8 ato build hw/spike/atopile/proj` (without UTF-8 the build crashes printing a check-mark on a cp1250 Windows console) |

## Pass / partial / fail

| Item | Result | Evidence |
|---|---|---|
| Multi-instance hierarchical sheet from one file | FAIL (partial as code) | No sheets exist. `module PowerOutput` is instantiated twice in `proj/main.ato`, but it is flattened into one PCB netlist. |
| Instance paths / per-instance references | FAIL | References are flat and global (U1, U2, R1..R14; BOM `proj/build/builds/default/default.bom.csv`). Instance identity survives only in net names (`Power_Output_2-IS`). |
| Sheet fields per instance (Channel) | FAIL | `Power_Output_1.channel = 1` is an ato parameter; no sheet-field concept. |
| Hierarchical pins left/right | FAIL | Module ports (`IN`, `OUT` ...) are code-level; no sheet symbol. |
| Note text box on the sheet | FAIL | A docstring only; nothing drawn. |
| Layout control / readability | FAIL (n/a) | No schematic. The PCB is placed at (0,0), (10,0), (20,0) ... in a single row, not routed (`render/pcb_default.svg`). Layout is left to KiCad or the paid-service autolayout. |
| KiCad standard symbols and footprints | PARTIAL | Footprints: yes, copied from the KiCad stdlib into `parts/<id>/` and used in the PCB. Symbols: only copied beside the part and never drawn. U1 uses the KiCad `BTS7004-1EPP` symbol renamed to BTS7008-1EPP (`gen_parts.py`). Every part needs its own generated folder + `.ato` file. |
| MPN / LCSC fields | PASS (BOM only) | `has_part_picked::by_supplier<supplier_id="lcsc", supplier_partno=...>` + `is_atomic_part<manufacturer, partnumber>`; BOM CSV shows MPN and `LCSC Part #`. Parts with `TBD` LCSC are dropped from the JLCPCB BOM with a warning ("Non-LCSC parts not supported in JLCPCB BOM"). No fields on a schematic symbol. |
| ERC | FAIL (n/a) | No `.kicad_sch`, so `kicad-cli sch erc` cannot run; there is no `erc.rpt`. Counts: 0 errors / 0 warnings is not claimable. atopile's own checks: build passed, 12 warnings (all "Non-LCSC parts" / "No pickers"). |
| Netlist for CI | PARTIAL | No `.net` is emitted. Connectivity is readable from `.kicad_pcb` (pads carry nets; `proj/nets-from-pcb.txt` was parsed by a small script) or from atopile's Python API / `build/builds/default/*.json` (BOM, pinout, power tree). I checked: PO1 and PO2 are separate (`OUT` vs `OUT-1`, U1/U2 pins separate), `+12V_IN` and GND shared as intended, 6 OUT pads tied per channel. Net names are auto-generated and unstable (`1`, `2`, `1-1` for 12 V and GND), which violates SCH-NAM-03 and is useless for pin-map checks without renaming. |
| Deterministic regeneration | PARTIAL | Two consecutive builds: BOM byte-identical, PCB differs only in whitespace/format (`(at 0 0 0)` vs `(at 0 0)`, 388 diff lines). atopile *updates* an existing `.kicad_pcb` (keeps placement/net names), it does not regenerate whole (SCH-STD-02 is a different model). |
| Windows + KiCad 10 | PARTIAL | Runs on Windows with the workarounds above. It targets KiCad 9 (it wrote a plugin loader to `Documents/KiCad/9.0/scripting/plugins/atopile.py` and enabled the plugin API in `%APPDATA%/kicad/9.0/kicad_common.json` on the first `ato` command; I did not intend or approve this, user may want to revert it). KiCad 10 opened the generated PCB fine (`kicad-cli pcb export svg` worked). |
| Code size | | `main.ato` 136 lines for the block, plus `gen_parts.py` (84 lines) to create 13 part folders by hand. Terse and readable. |

## Part picking (ADR 0005): net minus today

atopile's headline feature is solver-based picking of JLCPCB/LCSC parts from constraints (`resistance = 4.7kohm +/- 5%`), which fits ADR 0005's "JLCPCB drives part selection" and is a real plus in principle. In practice:

- The hosted component service `components.atopileapi.com` and `packages.atopileapi.com` are NXDOMAIN worldwide (verified with Google/Cloudflare DoH 2026-10-24; first `ato create part` failed with `getaddrinfo failed`). Upstream issue #1829 documents the outage since 2026-07-18; it was reported fixed in v0.15.8 ("picker issues fixed"), but I could not test that: 0.15.6, 0.15.8 and 0.15.9 native modules crash with an illegal instruction on this AMD Ryzen 7 5700X (Zen 3, no AVX-512; `pyzig` Zig extension, exit 0xC000001D). Only 0.15.7 and earlier (0.14.3, 0.15.0-0.15.5) load here. So the hosted-service dependency is a bus-factor risk, and the native core is a portability risk.
- Because of that I declared all parts manually (`is_atomic_part` + `has_part_picked`), which bypasses the solver. Verdict for ADR 0005: plus on paper, minus on dependency risk; stock checks would still have to be our own CI script.

## Biggest blockers and workarounds

1. **No schematic output at all** (decisive). Workaround: none; atopile would have to be paired with a separate schematic generator, defeating the purpose, or UpBox would drop the "schematic is the code output" idea and review the PCB/ato source instead.
2. Python 3.14 requirement, `zstd` wheel missing (workaround: omit it), and a prebuilt native module that crashes on some CPUs (workaround: pin 0.15.7).
3. Hosted part DB DNS outage (workaround: hand-written atomic parts).
4. Windows console encoding crash (workaround: `PYTHONUTF8=1`).
5. No global nets in ato: `+12V_IN` and `GND` must be threaded through every module port, the opposite of SCH-HIE-07.

## Files

- `proj/main.ato`, `proj/gen_parts.py`, `proj/parts/` (13 generated part folders), `proj/ato.yaml`
- `proj/layouts/default/default.kicad_pcb` (generated), `proj/build/builds/default/default.bom.csv` and `.bom.json`
- `proj/nets-from-pcb.txt` (netlist extracted from the PCB), `proj/build.log`, `proj/build2.log`
- `render/pcb_default.svg` (PCB, footprints in a row, unrouted)
- No `erc.rpt`, no schematic SVG: not possible.
