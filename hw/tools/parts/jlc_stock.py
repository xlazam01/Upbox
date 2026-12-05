"""Live JLCPCB stock and class for every part in hw/parts.toml (ADR 0005). Run by hand before a review or an
order, and weekly in CI (workflow parts-stock). Network access to jlcpcb.com is needed.

    python hw/tools/parts/jlc_stock.py [--min-stock N]
    python hw/tools/parts/jlc_stock.py --keyword MPN_OR_LCSC [--datasheet DIR]
    python hw/tools/parts/jlc_stock.py --codes C25744,C49851 [--csv BOM.csv] [--min-stock N]

--codes / --csv check a list of LCSC codes (a CSV's LCSC column, e.g. a JLC BOM or docs/prototype/bom-split.csv)
instead of parts.toml: class, stock, MPN and the price at the first quantity break, one line each.

--keyword looks a part up that is not in parts.toml yet (an MPN or an LCSC code; generic words find nothing) and
prints class, stock, package and price of every match. --datasheet saves the first match's datasheet PDF into DIR
as <LCSC>_<MPN>.pdf: rename it to the repo's datasheet naming before a calc cites it.

Exit code 1 when a part is out of stock (or below --min-stock) or its class differs from parts.toml.
The endpoint is the JLCPCB parts-library backend behind jlcpcb.com/parts; LCSC's own pages block scripts,
so LCSC warehouse stock is not read."""
import argparse
import json
import pathlib
import sys
import urllib.request

from partscheck import load_parts

URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"


def search(keyword, n=5):
    body = json.dumps({"keyword": keyword, "currentPage": 1, "pageSize": n}).encode()
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json",
                                                          "User-Agent": "upbox-parts-check"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["data"]["componentPageInfo"]["list"] or []


def lookup(lcsc):
    return next((x for x in search(lcsc) if x["componentCode"] == lcsc), None)


def keyword(word, datasheet_dir):
    rows = search(word, 10)
    for x in rows:
        price = (x.get("componentPrices") or [{}])[0].get("productPrice", "?")
        print(f"{x['componentCode']:10} {x['componentModelEn']:28} {jlc_class(x):9} {x['stockCount']:>9}  "
              f"{x.get('componentSpecificationEn') or '':14} ${price}  {x.get('componentBrandEn') or ''}")
    if not rows:
        print(f"nothing found for {word!r}")
        return 1
    if datasheet_dir:
        x, url = rows[0], rows[0].get("dataManualFileAccessIdUrl")
        if not url:
            print(f"{x['componentCode']} has no datasheet at JLCPCB")
            return 1
        out = pathlib.Path(datasheet_dir) / f"{x['componentCode']}_{x['componentModelEn'].replace('/', '-')}.pdf"
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "upbox-parts-check"}),
                                    timeout=60) as r:
            data = r.read()
        if not data.startswith(b"%PDF"):
            print(f"{x['componentCode']}: the datasheet link did not return a PDF")
            return 1
        out.write_bytes(data)
        print(f"saved {out} ({len(data) // 1024} kB)")
    return 0


def codes_from_csv(path):
    """LCSC codes from a CSV's LCSC/lcsc column (a JLC BOM, docs/prototype/bom-split.csv), unique, in file order."""
    import csv
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    col = next((c for c in (rows[0] if rows else {}) if c.lower() == "lcsc"), None)
    if col is None:
        sys.exit(f"{path}: no LCSC column")
    return list(dict.fromkeys(r[col].strip() for r in rows if r[col].strip()))


def check_codes(codes, min_stock):
    """One line per code: class, stock, MPN, price at the first break. Exit 1 if one is missing or below min_stock."""
    failed = False
    for lcsc in codes:
        row = lookup(lcsc)
        if row is None:
            print(f"FAIL  {lcsc:10} not found at JLCPCB")
            failed = True
            continue
        stock = row["stockCount"]
        price = (sorted(row.get("componentPrices") or [], key=lambda p: p["startNumber"]) or [{}])[0]
        bad = stock < min_stock
        failed |= bad
        print(f"{'FAIL' if bad else 'ok  '}  {lcsc:10} {row['componentModelEn']:28} {jlc_class(row):9} {stock:>10}  "
              f"${price.get('productPrice', '?')} (min {price.get('startNumber', '?')})")
    return 1 if failed else 0


def jlc_class(row):
    if row["componentLibraryType"] == "base":
        return "basic"
    return "preferred" if row.get("preferredComponentFlag") else "extended"


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-stock", type=int, default=1)
    ap.add_argument("--keyword", help="look one part up by MPN or LCSC code instead of checking parts.toml")
    ap.add_argument("--datasheet", metavar="DIR", help="with --keyword: save the first match's datasheet PDF")
    ap.add_argument("--codes", help="comma-separated LCSC codes to check instead of parts.toml")
    ap.add_argument("--csv", metavar="FILE", help="check the LCSC column of a CSV (JLC BOM, bom-split) instead")
    args = ap.parse_args(argv)
    if args.datasheet and not args.keyword:
        ap.error("--datasheet needs --keyword")
    if args.codes or args.csv:
        codes = [c.strip() for c in (args.codes or "").split(",") if c.strip()]
        return check_codes(codes + (codes_from_csv(args.csv) if args.csv else []), args.min_stock)
    if args.keyword:
        return keyword(args.keyword, args.datasheet)
    failed = False
    for lcsc, p in sorted(load_parts().items()):
        row = lookup(lcsc)
        if row is None:
            print(f"FAIL  {lcsc:10} {p['mpn']:22} not found at JLCPCB")
            failed = True
            continue
        cls, stock = jlc_class(row), row["stockCount"]
        problems = []
        if stock < args.min_stock:
            problems.append(f"stock {stock} < {args.min_stock}")
        if cls != p["class"]:
            problems.append(f"class is {cls}, parts.toml says {p['class']}")
        print(f"{'FAIL' if problems else 'ok  '}  {lcsc:10} {p['mpn']:22} {cls:9} {stock:>10}  {'; '.join(problems)}")
        failed |= bool(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
