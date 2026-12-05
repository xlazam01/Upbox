"""Design ledger (#260): the numbers that decide whether the board is OK, in one generated file.

Collects what the project already computes; it calculates nothing new:
  - every calculations-as-code check (hw/calc/*.py checks()): value, limit, margin, pass/fail
  - the copper solve of the board of record (hw/base_unit_hand/out/copper.json) and whether it is current
  - the spine lengths of the generated board (hw/base_unit/out/spine.json)
  - parts of the board of record: placements, BOM lines, setup-fee (Extended) parts and their fee
  - DRC counts of the board of record (kicad-cli; skipped with --no-drc)

    python hw/tools/ledger/ledger.py               # write hw/ledger.json and hw/LEDGER.md
    python hw/tools/ledger/ledger.py --check       # exit 1 if the committed ledger is not what this run gives
    python hw/tools/ledger/ledger.py --diff OLD NEW  # Markdown of what changed between two ledger.json files

Standard library only, Python 3.11 or newer.
"""
import argparse
import hashlib
import importlib
import io
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from contextlib import redirect_stdout

HW = pathlib.Path(__file__).resolve().parents[2]
REPO = HW.parent
CALC = HW / "calc"
BOARD = HW / "base_unit_hand" / "base_unit_unlocked.kicad_pcb"
COPPER = HW / "base_unit_hand" / "out" / "copper.json"
SPINE = HW / "base_unit" / "out" / "spine.json"
PARTS = HW / "parts.toml"
OUT_JSON = HW / "ledger.json"
OUT_MD = HW / "LEDGER.md"

# hw/parts.toml header: JLCPCB Economic PCBA feeder-loading fee per unique Extended part per board order
# (preferred parts are exempt), read 2026-10-27. Prototype batch: 5 boards per order.
FEE_USD = 3.07
BATCH = 5
SIG = 4  # significant digits kept, so a float printed differently on another platform is not a change


def rnd(x):
    if x is None or isinstance(x, (bool, int, str)):
        return x
    if not math.isfinite(x) or x == 0:
        return float(x)
    return float(f"{x:.{SIG}g}")


def rel(p):
    return pathlib.Path(p).resolve().relative_to(REPO).as_posix()


# ---------------------------------------------------------------- calculations

def calc_checks():
    """Every check of every hw/calc module, in module order. Report output of the imports is swallowed."""
    sys.path.insert(0, str(CALC))
    rows, assumptions = [], set()
    try:
        for f in sorted(CALC.glob("*.py")):
            with redirect_stdout(io.StringIO()):
                mod = importlib.import_module(f.stem)
            if not callable(getattr(mod, "checks", None)):
                continue
            with redirect_stdout(io.StringIO()):
                checks = mod.checks()
            seen = {}
            for c in checks:
                key = f"{c.req} {c.name}"
                seen[key] = seen.get(key, 0) + 1
                if seen[key] > 1:
                    key += f" #{seen[key]}"
                gap = abs(float(c.limit) - float(c.value))
                rows.append({
                    "module": f.stem, "id": key, "req": c.req, "name": c.name,
                    "value": rnd(float(c.value)), "limit": rnd(float(c.limit)), "unit": c.unit,
                    "ok": bool(c.ok),
                    # signed headroom: positive = inside the limit, negative = over it
                    "margin": rnd(gap if c.ok else -gap),
                    "margin_pct": rnd(100 * (gap if c.ok else -gap) / abs(float(c.limit))) if float(c.limit) else None,
                })
        calc = sys.modules.get("calc")
        if calc is not None:
            assumptions = {p.src for p in calc.Param.registry if p.src.startswith("ASSUMPTION")}
    finally:
        sys.path.remove(str(CALC))
    return rows, sorted(assumptions)


# ---------------------------------------------------------------- copper

def board_hashes(path):
    raw = path.read_bytes()
    lf = raw.replace(b"\r\n", b"\n")
    return {hashlib.sha256(b).hexdigest() for b in (raw, lf, lf.replace(b"\n", b"\r\n"))}


def copper():
    if not COPPER.exists():
        return None
    d = json.loads(COPPER.read_text(encoding="utf-8"))
    cases = {}
    for name, case in d.get("cases", {}).items():
        groups = {k: rnd(v) for k, v in case.get("groups", {}).items()}
        worst = {}
        for net, n in case.get("nets", {}).items():
            drops = n.get("drop_mV", {})
            if drops:
                worst[net] = rnd(max(abs(v) for v in drops.values()))
        cases[name] = {"loss_W": groups, "total_W": rnd(sum(case.get("groups", {}).values())),
                       "worst_drop_mV": dict(sorted(worst.items()))}
    return {"source": rel(COPPER), "board": d.get("board"),
            "current": d.get("board_sha256") in board_hashes(BOARD) if BOARD.exists() else None,
            "cases": cases}


def spine():
    if not SPINE.exists():
        return None
    d = json.loads(SPINE.read_text(encoding="utf-8"))
    return {"source": rel(SPINE), **{k: rnd(v) if not isinstance(v, dict) else {a: rnd(b) for a, b in v.items()}
                                     for k, v in d.items()}}


# ---------------------------------------------------------------- parts of the board of record

FOOTPRINT = re.compile(r'^\t\(footprint "', re.M)


def board_parts():
    if not BOARD.exists():
        return None
    text = BOARD.read_text(encoding="utf-8")
    with open(PARTS, "rb") as f:
        approved = tomllib.load(f)["parts"]
    starts = [m.start() for m in FOOTPRINT.finditer(text)] + [len(text)]
    placed, no_lcsc, unknown, lines = 0, [], set(), {}
    for a, b in zip(starts, starts[1:]):
        fp = text[a:b]
        ref = re.search(r'\(property "Reference" "([^"]*)"', fp)
        ref = ref.group(1) if ref else "?"
        attr = re.search(r"\n\t\t\(attr ([^)]*)\)", fp)
        attrs = attr.group(1).split() if attr else []
        if "dnp" in attrs or "exclude_from_bom" in attrs or ref.startswith(("#", "H", "TP", "MH", "FID", "G")):
            continue
        lcsc = re.search(r'\(property "LCSC" "([^"]*)"', fp)
        if not lcsc or not lcsc.group(1).strip():
            no_lcsc.append(ref)
            continue
        code = lcsc.group(1).strip()
        placed += 1
        lines.setdefault(code, []).append(ref)
        if code not in approved:
            unknown.add(code)
    cls = {c: approved.get(c, {}).get("class", "unknown") for c in lines}
    fee = sorted(c for c, k in cls.items() if k == "extended")
    return {
        "board": rel(BOARD), "placements": placed, "bom_lines": len(lines),
        "by_class": {k: sum(1 for v in cls.values() if v == k) for k in sorted(set(cls.values()))},
        "fee_parts": fee, "fee_parts_count": len(fee),
        "fee_usd_per_order": rnd(len(fee) * FEE_USD), "fee_usd_per_box": rnd(len(fee) * FEE_USD / BATCH),
        "fee_rule": f"${FEE_USD} per unique Extended part per order (hw/parts.toml), batch of {BATCH}",
        "not_in_parts_toml": sorted(unknown), "no_lcsc": sorted(no_lcsc),
    }


# ---------------------------------------------------------------- DRC of the board of record

def kicad_cli():
    found = os.environ.get("KICAD_CLI") or shutil.which("kicad-cli")
    if found:
        return found
    for v in ("10.0", "9.0"):
        p = pathlib.Path(rf"C:\Program Files\KiCad\{v}\bin\kicad-cli.exe")
        if p.exists():
            return str(p)
    return None


# footprint-vs-library comparisons depend on which libraries the machine has installed (CI's container finds one
# footprint library fewer than a desktop install), so they would make the committed ledger differ per machine
MACHINE_DEPENDENT = {"lib_footprint_issues", "lib_footprint_mismatch"}


def drc():
    cli = kicad_cli()
    if not cli or not BOARD.exists():
        return {"skipped": "kicad-cli not found"}
    with tempfile.TemporaryDirectory() as tmp:
        out = pathlib.Path(tmp) / "drc.json"
        subprocess.run([cli, "pcb", "drc", "--schematic-parity", "--format", "json", "-o", str(out), str(BOARD)],
                       check=True, capture_output=True)
        d = json.loads(out.read_text(encoding="utf-8"))
    counts = {}
    for group in ("violations", "unconnected_items", "schematic_parity"):
        for v in d.get(group, []):
            if v.get("type") in MACHINE_DEPENDENT:
                continue
            key = f"{v.get('severity', '?')} {v.get('type', group)}"
            counts[key] = counts.get(key, 0) + 1
    sev = lambda s: sum(n for k, n in counts.items() if k.startswith(s + " "))  # noqa: E731
    return {"board": rel(BOARD), "errors": sev("error"), "warnings": sev("warning"),
            "parity": len(d.get("schematic_parity", [])), "unconnected": len(d.get("unconnected_items", [])),
            "by_type": dict(sorted(counts.items()))}


# ---------------------------------------------------------------- ledger

def build(with_drc=True):
    checks, assumptions = calc_checks()
    return {
        "generated_by": "hw/tools/ledger/ledger.py",
        "checks": checks,
        "assumptions": assumptions,
        "copper": copper(),
        "spine": spine(),
        "parts": board_parts(),
        "drc": drc() if with_drc else {"skipped": "--no-drc"},
    }


def headline(L):
    """The few numbers worth reading first: (label, value, status)."""
    rows = []
    checks = L["checks"]
    fails = [c for c in checks if not c["ok"]]
    rows.append(("Calculation checks", f"{len(checks) - len(fails)}/{len(checks)} pass", "FAIL" if fails else "ok"))
    for req in ("PB-08", "PB-10"):
        mine = [c for c in checks if c["req"] == req]
        if mine:
            w = min(mine, key=lambda c: c["margin_pct"] if c["margin_pct"] is not None else c["margin"])
            rows.append((f"{req} tightest", f"{w['value']:g} / {w['limit']:g} {w['unit']} ({w['name']})",
                         "ok" if w["ok"] else "FAIL"))
    # value == limit is a consistency check (same number derived two ways), not a margin
    ok = [c for c in checks if c["ok"] and c["margin_pct"]]
    if ok:
        w = min(ok, key=lambda c: c["margin_pct"])
        rows.append(("Tightest passing check", f"{w['id']}: {w['margin_pct']:g} % headroom", "ok"))
    rows.append(("Open assumptions", str(len(L["assumptions"])), "ok" if not L["assumptions"] else "open"))
    cu = L["copper"]
    if cu:
        d = cu["cases"].get("design")
        if d:
            rows.append(("Copper loss, design case", f"{d['total_W']:g} W (spine {d['loss_W'].get('spine', 0):g} W)",
                         "ok" if cu["current"] else "STALE"))
        else:
            rows.append(("Copper solve", "current" if cu["current"] else "stale", "ok" if cu["current"] else "STALE"))
    p = L["parts"]
    if p:
        rows.append(("Placements / BOM lines", f"{p['placements']} / {p['bom_lines']}", "ok"))
        rows.append(("Setup-fee parts", f"{p['fee_parts_count']} = ${p['fee_usd_per_order']:g}/order, "
                     f"${p['fee_usd_per_box']:g}/box", "ok"))
        if p["not_in_parts_toml"] or p["no_lcsc"]:
            rows.append(("Parts not approved / no LCSC", f"{len(p['not_in_parts_toml'])} / {len(p['no_lcsc'])}", "FAIL"))
    dr = L["drc"]
    if "skipped" not in dr:
        rows.append(("DRC (board of record)", f"{dr['errors']} errors, {dr['warnings']} warnings, "
                     f"{dr['unconnected']} unconnected, {dr['parity']} parity",
                     "ok" if not (dr["errors"] or dr["parity"]) else "open"))
    return rows


def markdown(L):
    out = ["# Design ledger", "",
           "Generated by `python hw/tools/ledger/ledger.py` from the calculations, the copper solve, the board of record "
           "and its DRC. Do not edit by hand: CI fails when this file is not what the tool gives (#260).", "",
           "| Metric | Value | Status |", "|---|---|---|"]
    out += [f"| {a} | {b} | {c} |" for a, b, c in headline(L)]
    out += ["", "## Calculation checks", "",
            "Margin: headroom to the limit, negative when over it.", "",
            "| Block | ID | Check | Value | Limit | Margin | Status |", "|---|---|---|---|---|---|---|"]
    for c in L["checks"]:
        m = f"{c['margin_pct']:g} %" if c["margin_pct"] is not None else f"{c['margin']:g} {c['unit']}"
        out.append(f"| {c['module']} | {c['req']} | {c['name']} | {c['value']:g} {c['unit']} | "
                   f"{c['limit']:g} {c['unit']} | {m} | {'PASS' if c['ok'] else 'FAIL'} |")
    if L["assumptions"]:
        out += ["", "## Open assumptions", ""] + [f"- {a.removeprefix('ASSUMPTION ')}" for a in L["assumptions"]]
    cu = L["copper"]
    if cu:
        out += ["", "## Copper solve", "",
                f"From `{cu['source']}`; {'matches' if cu['current'] else '**does not match**'} the current board "
                f"(rerun `python hw/tools/copper/run.py` after power-copper edits).", "",
                "| Case | Loss by group (W) | Total (W) |", "|---|---|---|"]
        for name, c in cu["cases"].items():
            out.append(f"| {name} | {', '.join(f'{k} {v:g}' for k, v in c['loss_W'].items())} | {c['total_W']:g} |")
    sp = L["spine"]
    if sp:
        out += ["", "## Spine lengths (generated board)", "", f"From `{sp['source']}`.", ""]
        out += [f"- {k}: {v}" for k, v in sp.items() if k != "source"]
    p = L["parts"]
    if p:
        out += ["", "## Parts (board of record)", "",
                f"- Placements {p['placements']}, BOM lines {p['bom_lines']}, by class: "
                + ", ".join(f"{k} {v}" for k, v in p["by_class"].items()),
                f"- Setup-fee parts ({p['fee_rule']}): {', '.join(p['fee_parts']) or 'none'}",
                "- Part cost itself is not in the repo (hw/parts.toml stores no prices), so cost per box here is the "
                "fee share only."]
        if p["not_in_parts_toml"]:
            out.append(f"- **Not in hw/parts.toml:** {', '.join(p['not_in_parts_toml'])}")
        if p["no_lcsc"]:
            out.append(f"- **No LCSC field:** {', '.join(p['no_lcsc'])}")
    dr = L["drc"]
    out += ["", "## DRC (board of record)", ""]
    if "skipped" in dr:
        out.append(f"Skipped: {dr['skipped']}.")
    else:
        out += ["| Severity and type | Count |", "|---|---|"] + [f"| {k} | {v} |" for k, v in dr["by_type"].items()]
    return "\n".join(out) + "\n"


def dump(L):
    return json.dumps(L, indent=1, ensure_ascii=False, sort_keys=False) + "\n"


# ---------------------------------------------------------------- diff

def _flat(L):
    """Comparable scalar entries: key -> (text, ok)."""
    f = {}
    if not L.get("checks"):
        return f
    for c in L.get("checks", []):
        f[f"check {c['id']}"] = (f"{c['value']:g} / {c['limit']:g} {c['unit']}", c["ok"])
    for a, b, c in headline(L):
        f[f"headline {a}"] = (b, c not in ("FAIL", "STALE"))
    for name, c in ((L.get("copper") or {}).get("cases") or {}).items():
        for g, v in c["loss_W"].items():
            f[f"copper {name} {g}"] = (f"{v:g} W", True)
    for k, v in (L.get("spine") or {}).items():
        if k != "source":
            f[f"spine {k}"] = (str(v), True)
    for k, v in ((L.get("drc") or {}).get("by_type") or {}).items():
        f[f"drc {k}"] = (str(v), True)
    for a in L.get("assumptions", []):
        f[f"assumption {a}"] = ("open", True)
    return f


MAX_ROWS = 150  # a GitHub comment holds 65536 characters


def diff(old, new):
    a, b = _flat(old), _flat(new)
    if not a:
        return (f"<!-- design-ledger -->\n**Design ledger** (`hw/LEDGER.md`, #260): added by this PR "
                f"({len(b)} entries).\n")
    rows = []
    for k in sorted(set(a) | set(b)):
        if a.get(k) == b.get(k):
            continue
        was, now = a.get(k), b.get(k)
        if now and not now[1]:
            mark = "🟠" if was and not was[1] else "🔴"   # still failing, or failing now
        else:
            mark = "🟢" if was and not was[1] else "•"
        rows.append(f"| {mark} | {k} | {was[0] if was else '—'} | {now[0] if now else '—'} |")
    if not rows:
        return "<!-- design-ledger -->\n**Design ledger:** no change.\n"
    rows.sort(key=lambda r: r[2] != "🔴")  # new failures first
    if len(rows) > MAX_ROWS:
        rows = rows[:MAX_ROWS] + [f"| | … {len(rows) - MAX_ROWS} more, see `hw/LEDGER.md` | | |"]
    return ("<!-- design-ledger -->\n**Design ledger** (`hw/LEDGER.md`, #260): what this PR changes\n\n"
            "| | Entry | Before | After |\n|---|---|---|---|\n" + "\n".join(rows) + "\n")


# ---------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="fail if the committed ledger is stale")
    ap.add_argument("--no-drc", action="store_true", help="skip the kicad-cli DRC run")
    ap.add_argument("--diff", nargs=2, metavar=("OLD", "NEW"), help="Markdown diff of two ledger.json files")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if a.diff:
        load = lambda p: json.loads(pathlib.Path(p).read_text(encoding="utf-8")) if pathlib.Path(p).exists() else {}  # noqa: E731
        # a missing OLD is a base branch without a ledger yet; a missing NEW is a mistake
        new = json.loads(pathlib.Path(a.diff[1]).read_text(encoding="utf-8"))
        print(diff(load(a.diff[0]), new), end="")
        return 0
    L = build(with_drc=not a.no_drc)
    j, m = dump(L), markdown(L)
    if a.check:
        stale = [p for p, t in ((OUT_JSON, j), (OUT_MD, m))
                 if not p.exists() or p.read_text(encoding="utf-8").replace("\r\n", "\n") != t]
        if stale:
            old = json.loads(OUT_JSON.read_text(encoding="utf-8")) if OUT_JSON.exists() else {}
            print(diff(old, L), end="")
            print(f"stale: {', '.join(rel(p) for p in stale)}: run python hw/tools/ledger/ledger.py and commit")
            return 1
        print("ledger is current")
        return 0
    OUT_JSON.write_text(j, encoding="utf-8", newline="\n")
    OUT_MD.write_text(m, encoding="utf-8", newline="\n")
    for a_, b_, c_ in headline(L):
        print(f"{c_:5} {a_}: {b_}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
