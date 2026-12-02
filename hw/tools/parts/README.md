# parts: approved parts checks

[`hw/parts.toml`](../../parts.toml) lists every approved part (ADR 0005): MPN, LCSC number, JLCPCB class, package, the ratings the calculations derate against, and a stocked alternative for every Extended, preferred or critical part. Standard library only, Python 3.11 or newer.

| Script | What it checks | Where it runs |
|---|---|---|
| `partscheck.py <netlist.xml>` | Every symbol's LCSC field names a part in parts.toml, its MPN matches, and its footprint is that part's package. Lists the board's setup-fee parts | CI job `schematic-generator`, on every project's netlist |
| `jlc_stock.py [--min-stock N]` | Live JLCPCB stock and class of every part in parts.toml | By hand before a review or order; weekly workflow `parts-stock` |
| `jlc_stock.py --codes C1,C2 / --csv FILE` | Live class, stock, MPN and price of a list of LCSC codes (a CSV's LCSC column) | Before an order or after a BOM change |
| `proto_bom.py [--prices]` | JLC BOM + CPL for the prototype's assembled subset: the hand board (via kicad-cli) filtered by `docs/prototype/bom-split.csv`; fails when the split and the board disagree | By hand before the prototype order (needs kicad-cli) |

Stock is read from the JLCPCB parts-library backend behind jlcpcb.com/parts, the stock JLCPCB assembles from. LCSC's own pages block scripts, so check the LCSC page once by hand before an order.

```bash
python -m pytest -q hw/tools/parts/tests
```
