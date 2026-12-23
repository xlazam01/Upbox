# SPDX-License-Identifier: GPL-3.0-or-later
"""docs/PROFILES.md, the firmware's settings table and the CRC test vector must agree (FW-50, FW-52).

  python fw/tools/check_settings.py
"""
import json
import re
import sys
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DOC = REPO / "docs/PROFILES.md"
TABLE = REPO / "fw/lib/upbox_control/src/upbox/settings_table.inc"
VECTOR = REPO / "sw/protocol/testdata/example.upbox.json"
CHANNELS = {"dew": 4, "mot": 3, "po": 4}
RATING_MA = {"1": 5000, "2": 3000, "3": 3000, "4": 6000}  # Power Outputs, PROTOCOL section 2
ROW = re.compile(r'^UPBOX_SETTING\((\w+), "([^"]+)", (\d+), k(\w+), k(\w+), (-?\d+), (-?\d+), (-?\d+)\)$')


def table_rows(text):
    rows = {}
    for line in text.splitlines():
        if line.startswith("//") or not line:
            continue
        m = ROW.match(line)
        if not m:
            sys.exit(f"{TABLE.name}: cannot read {line!r}")
        rows[m[2]] = (m[4], m[5], int(m[6]), int(m[7]), int(m[8]))
        if m[1] != m[2].replace(".", "_"):
            sys.exit(f"{TABLE.name}: identifier {m[1]} does not match key {m[2]}")
    return rows


def expand(key):
    """`po.n.boot` stands for one key per channel; the Host Output has no `boot`."""
    if not re.search(r"\.n(\.|$)", key):
        return [key]
    family = key.split(".")[1] if key.startswith("cal.") else key.split(".")[0]
    first = 2 if key == "po.n.boot" else 1
    return [re.sub(r"\.n(?=\.|$)", f".{i}", key) for i in range(first, CHANNELS[family] + 1)]


def doc_rows(text):
    """key -> (scope, range cell, default cell)"""
    rows, scope = {}, None
    for line in text.splitlines():
        if line.startswith("### "):
            scope = {"### Rig Profile": "Profile", "### Box Setting": "Box"}.get(line[:15], None)
        if scope and line.startswith("| `"):
            cells = [c.strip().replace("−", "-") for c in line.strip("|").split("|")]
            for name in re.findall(r"`([^`]+)`", cells[0]):
                for key in expand(name):
                    rating = str(RATING_MA[key[3]]) if name == "po.n.trip_ma" else ""
                    rows[key] = (scope, *(c.replace("the rating", rating) if rating else c for c in cells[1:3]))
    return rows


def differences(doc, table):
    out = [f"{k}: only in the document" for k in doc.keys() - table.keys()]
    out += [f"{k}: only in the firmware" for k in table.keys() - doc.keys()]
    for key in doc.keys() & table.keys():
        scope, limits, default = doc[key]
        t_scope, kind, low, high, t_default = table[key]
        if scope != t_scope:
            out.append(f"{key}: scope {scope} in the document, {t_scope} in the firmware")
        numbers = [int(n) for n in re.findall(r"-?\d+", limits.replace("–", " "))]
        if kind == "Text":
            ok = "characters" in limits and high in numbers
        elif kind == "Bool":
            ok = limits == "0/1"
        else:
            ok = high in numbers and low in numbers
        if not ok:
            out.append(f"{key}: range {limits!r} in the document, {low}..{high} in the firmware")
        if kind != "Text" and t_default not in [int(n) for n in re.findall(r"-?\d+", default)]:
            out.append(f"{key}: default {default!r} in the document, {t_default} in the firmware")
    return sorted(out)


def vector_problems(table):
    """The shared profile has every key of the firmware, and its CRC is right."""
    settings = json.loads(VECTOR.read_text(encoding="utf-8"))["settings"]
    keys = sorted(k for k, row in table.items() if row[0] == "Profile")
    out = [] if list(settings) == keys else [f"{VECTOR.name}: other keys, or another order, than the firmware: "
                                             f"{sorted(set(settings) ^ set(keys))}"]
    crc = f"{zlib.crc32(''.join(f'{k}={v}' + chr(10) for k, v in settings.items()).encode('ascii')):08X}"
    stored = VECTOR.with_name("example.crc").read_text(encoding="ascii").strip()
    return out if crc == stored else out + [f"example.crc: {stored}, but the CRC is {crc}"]


def main():
    doc, table = doc_rows(DOC.read_text(encoding="utf-8")), table_rows(TABLE.read_text(encoding="utf-8"))
    problems = differences(doc, table) + vector_problems(table)
    for p in problems:
        print(p)
    print(f"{len(table)} settings in the firmware, {len(doc)} in the document, {len(problems)} differences")
    return 1 if problems or not doc else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
