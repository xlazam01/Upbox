"""Live JLCPCB stock and class for every part in hw/parts.toml (ADR 0005). Run by hand before a review or an
order, and weekly in CI (workflow parts-stock). Network access to jlcpcb.com is needed.

    python hw/tools/parts/jlc_stock.py [--min-stock N]

Exit code 1 when a part is out of stock (or below --min-stock) or its class differs from parts.toml.
The endpoint is the JLCPCB parts-library backend behind jlcpcb.com/parts; LCSC's own pages block scripts,
so LCSC warehouse stock is not read."""
import argparse
import json
import sys
import urllib.request

from partscheck import load_parts

URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"


def lookup(lcsc):
    body = json.dumps({"keyword": lcsc, "currentPage": 1, "pageSize": 5}).encode()
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json",
                                                          "User-Agent": "upbox-parts-check"})
    with urllib.request.urlopen(req, timeout=30) as r:
        rows = json.load(r)["data"]["componentPageInfo"]["list"] or []
    return next((x for x in rows if x["componentCode"] == lcsc), None)


def jlc_class(row):
    if row["componentLibraryType"] == "base":
        return "basic"
    return "preferred" if row.get("preferredComponentFlag") else "extended"


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-stock", type=int, default=1)
    args = ap.parse_args(argv)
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
