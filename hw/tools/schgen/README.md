# schgen: schematic generator

The project-owned schematic generator from [ADR 0008](../../../docs/adr/0008-project-owned-schematic-generator.md). Block code places every symbol, wire and label at explicit grid positions on a `Page`; `Project` writes KiCad 10 `.kicad_sch` files and the `.kicad_pro` directly. There is no third-party writer and no output patching. Standard library only, Python 3.12, reads the KiCad 10 standard symbol library.

```python
from schgen import Page, Project

ch = Page("Power Output", "power_output")
r = ch.part("Device:R", "R1", "4.7k", (36, 66), 90, "Resistor_SMD:R_0402_1005Metric", MPN="...", LCSC="C25900")
ch.hlabel("IN", (26, 66), "input", 180)
ch.wire((26, 66), r.pin(1))
...
root = Page("Base Unit", "root")
root.sheet("Power_Output_1", ch, (80, 30), (24, 14), [("IN", 2), ...], Channel="1")
Project("base_unit", root).write("hw/base_unit")
```

## What the writer guarantees

| Item | How |
|---|---|
| One sheet file, many instances (SCH-HIE-02) | Each symbol carries one instance path per use of its sheet. Block code numbers a sheet locally (`R1`, `#PWR1`); the root keeps its references, every other sheet instance becomes page × 100 + n (`R1` on page 3 is `R301`), so local numbers must stay within 1–99 |
| Sheet pins on fixed sides (SCH-HIE-06) | A sheet pin takes its side from the child's hierarchical label: `input` left, `output` and `bidirectional` (buses such as I²C) right. A missing or extra pin is an error at build time |
| Grid (SCH-RDB-08) | Positions are 50 mil grid units; a pin that lands off the grid, or a diagonal wire, is an error |
| Per-instance sheet fields (SCH-NOT-06) | Keyword arguments to `Page.sheet()`, shown with their name |
| Title block (SCH-NOT-05) | Revision and date are `${REVISION}` and `${ISSUE_DATE}`, set in the project's text variables |
| ERC severities (SCH-STD-01) | Written into the `.kicad_pro` |
| ERC exclusions | KiCad reports a label as not connected when its net on that sheet reaches only sheet pins, and as isolated when its whole net has one pin. The generator works out the root's nets and writes an exclusion for exactly those labels, and for the labels of placeholder pages (`Page.placeholder`, interface only). A root label that reaches fewer than two sheet pins, or a one-pin net that does not touch a placeholder, stops the build instead. CI runs ERC on errors and warnings, so exclusions do not fail it |
| Deterministic output (SCH-STD-02) | UUIDs come from content names (sheet, reference, coordinates), so a rebuild is byte-identical and an edit gives a small diff |
| Stock symbols | Read from `<Lib>.kicad_symdir/`, derived (`extends`) symbols flattened, embedded as `Lib:Name` |
| Project symbols (SCH-PRT-01 option 3) | `hw/lib/<Lib>.kicad_symdir/` is searched before the stock library. Footprints named `<Lib>:...` with a `hw/lib/<Lib>.pretty/` are project footprints. A project that uses either gets a `sym-lib-table` / `fp-lib-table` pointing at it through `${KIPRJMOD}`, so KiCad and schcheck see where it comes from |

Symbols are found through `KICAD10_SYMBOL_DIR`, then the default Windows and Linux install paths. The embedded symbols come from that install, so the CI image (`kicad/kicad:10.0.0`) must match the KiCad version used to build; a library update shows up as a diff in the generated files.

## Text placement

`Part.pin_out(n)` gives the direction pointing out of the body at a pin, taken from the library pin's angle, so stubs and labels can be drawn away from any symbol.

`Page.part(..., txt=...)`: `"auto"` puts reference and value beside a vertical two-pin part and above/below a horizontal one; `"lib"` keeps the library positions (power symbols); `"hide"` shows nothing (flags); a dict `{field: (dx, dy, justify)}` places fields relative to the part. Custom fields (MPN, LCSC) are hidden. `Part.place_text()` moves one field to an absolute position.

## Side columns on block sheets

`Page.sides(FUNCTION)`, called once at the end of a block's `build()`, gives the sheet a **Function** text on the left of the circuit and a **Requirements** table on the right ([`schgen/sides.py`](schgen/sides.py)). The circuit, as placed, moves right; the design note is reflowed to the circuit's width above it; the paper becomes the smallest A-size that holds all three. The table lists the IDs on the note's `Requirements:` line, in that order, with the `Summary` and `Check` columns of their `docs/requirements/REQ-*.md` table; an ID without a summary stops the build. So `docs/requirements/` is a generator input, as `fw/pinmap/` is.

Every line break is made here, with the KiCad 10 stroke font's character widths, and each box or table row is sized to its lines, so KiCad never wraps the text again. In the Function text each source line is a paragraph, a line starting with `- ` is a bullet with a hanging indent, and a number stays on the same line as its unit.

## Projects and CI

A generated project is a directory under `hw/` with a `build.py` that writes its KiCad files next to itself. CI (job `schematic-generator`, in the `kicad/kicad:10.0.0` image) runs this tool's tests, runs every `build.py`, fails if the output differs from what is committed, and runs KiCad ERC with `--exit-code-violations` on every project. The `schematic-rules` job then runs [schcheck](../schcheck/README.md) on the same projects.

## Tests

```bash
python -m pytest -q hw/tools/schgen/tests
```

`tests/example_design.py` is the two-instance Power Output from the tooling spike (#18), used only as a fixture. The tests check placement maths, instance paths, determinism, a clean schcheck run, and KiCad ERC with zero errors and warnings plus netlist connectivity when `kicad-cli` is installed (CI requires it).
