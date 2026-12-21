"""Compare two KiCad DRC json reports: counts by type, then the items new in the second and gone from the first.

Reports come from `kicad-cli pcb drc --schematic-parity --format json -o X.json BOARD`. Any python:
  python -I drc_diff.py BEFORE.json AFTER.json
"""
import json, sys, collections
sys.stdout.reconfigure(encoding="utf-8")


def load(p):
    d = json.load(open(p, encoding="utf-8"))
    rows = []
    for key in ("violations", "unconnected_items", "schematic_parity"):
        for v in d.get(key, []):
            items = tuple(sorted(i["description"] for i in v.get("items", [])))
            rows.append((key, v["type"], v["severity"], v["description"], items))
    return rows


a, b = load(sys.argv[1]), load(sys.argv[2])
ca, cb = collections.Counter(r[:3] for r in a), collections.Counter(r[:3] for r in b)
for k in sorted(set(ca) | set(cb)):
    print(f"{k[0]:18} {k[1]:28} {k[2]:8} {ca[k]:4} -> {cb[k]:4}")
ma, mb = collections.Counter(a), collections.Counter(b)
print("\nnew:")
for r in (mb - ma):
    print("  +", r[1], "|", r[3][:90], "|", " ; ".join(r[4])[:230])
print("gone:")
for r in (ma - mb):
    print("  -", r[1], "|", r[3][:90], "|", " ; ".join(r[4])[:230])
