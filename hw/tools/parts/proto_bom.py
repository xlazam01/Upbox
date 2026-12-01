"""JLC BOM + CPL for the first prototype's assembled subset, filtered by the prototype BOM split.

The split (docs/prototype/bom-split.csv, one row per reference) says for every part whether JLCPCB places it
(route `jlc`), it is soldered by hand later (`hand`) or it stays empty (`dnp`). This script reads the placement
and the values from the hand-routed board of record through kicad-cli, keeps the `jlc` references and writes
JLCPCB's two upload files. It never writes the board.

    python hw/tools/parts/proto_bom.py [--out DIR] [--prices]

--prices looks every JLC line up live (jlc_stock.search) and prints the parts cost for --boards boards plus the
Extended feeder fees. Exit code 1 when the split and the board disagree (a reference missing from either side,
a different LCSC code) or a `jlc` part has no LCSC code.

kicad-cli comes from $KICAD_CLI, the PATH, or the default KiCad 10 install folder."""
import argparse
import csv
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
BOARD = ROOT / "hw/base_unit_hand/base_unit_unlocked.kicad_pcb"
SCH = ROOT / "hw/base_unit_hand/base_unit_unlocked.kicad_sch"
SPLIT = ROOT / "docs/prototype/bom-split.csv"
OUT = ROOT / "docs/prototype/jlc"
FEE_USD = 3.07  # JLC Economic PCBA feeder fee per unique Extended part (parts.toml header, read 2026-10-27)
# KiCad footprint orientation vs JLC's part models, checked in JLC's 2D placement preview on 2026-12-01 (board pads
# against JLC's pin-1 marker). Degrees added to KiCad's rotation. Footprints not listed matched as exported:
# D_SMA, D_SMC, D_SOD-123, D_SOD-323, LED_0603/0805, the RPW/DRR project footprints, USB-C, chip R/C/L/F.
ROTATION_OFFSETS = [
    (re.compile(r"^SOT-23$"), 180),        # Q203, Q301, Q401, Q1801: two leads landed on the single-pad side
    (re.compile(r"^SOIC-8_"), 270),        # U2001: leads across the pad columns, pin 1 a corner off
    (re.compile(r"^CP_Elec_"), 180),       # electrolytics: JLC's "+" on the KiCad "-" pad
]


def jlc_rotation(footprint, rot):
    for rx, add in ROTATION_OFFSETS:
        if rx.search(footprint):
            rot += add
            break
    rot = (rot + 180) % 360 - 180
    return 180.0 if rot == -180 else rot


def kicad_cli():
    for c in (os.environ.get("KICAD_CLI"), shutil.which("kicad-cli"),
              r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"):
        if c and pathlib.Path(c).exists():
            return c
    sys.exit("kicad-cli not found: set KICAD_CLI")


def export(tmp):
    cli = kicad_cli()
    pos, bom = tmp / "pos.csv", tmp / "bom.csv"
    subprocess.run([cli, "pcb", "export", "pos", str(BOARD), "--format", "csv", "--units", "mm", "--side", "both",
                    "-o", str(pos)], check=True, capture_output=True)
    subprocess.run([cli, "sch", "export", "bom", str(SCH), "--fields", "Reference,Value,Footprint,LCSC,${DNP}",
                    "--group-by", "", "-o", str(bom)], check=True, capture_output=True)
    return read_csv(pos), read_csv(bom)


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def filter_split(split, pos, bom):
    """Returns (bom_rows, cpl_rows, errors). bom_rows: one per LCSC code with its designators."""
    errors = []
    sch = {r["Reference"]: r for r in bom}
    placed = {r["Ref"]: r for r in pos}
    route = {}
    for r in split:
        ref = r["ref"]
        if ref in route:
            errors.append(f"{ref}: listed twice in the split")
        route[ref] = r
        if ref not in sch:
            errors.append(f"{ref}: in the split but not in the schematic")
        elif r["lcsc"] != sch[ref]["LCSC"]:
            errors.append(f"{ref}: split says {r['lcsc']}, schematic says {sch[ref]['LCSC']}")
        if r["route"] not in ("jlc", "hand", "dnp"):
            errors.append(f"{ref}: route {r['route']!r} is not jlc/hand/dnp")
    for ref in sch:
        if ref not in route:
            errors.append(f"{ref}: on the board but not in the split")
    lines, cpl = {}, []
    for ref, r in sorted(route.items(), key=lambda kv: ref_key(kv[0])):
        if r["route"] != "jlc" or ref not in sch:
            continue
        s = sch[ref]
        if not s["LCSC"]:
            errors.append(f"{ref}: routed to JLC without an LCSC code")
            continue
        if ref not in placed:
            errors.append(f"{ref}: routed to JLC but has no placement on the board")
            continue
        line = lines.setdefault(s["LCSC"], {"Comment": s["Value"], "Designator": [],
                                            "Footprint": s["Footprint"].split(":")[-1], "LCSC": s["LCSC"]})
        line["Designator"].append(ref)
        p = placed[ref]
        cpl.append({"Designator": ref, "Mid X": f"{float(p['PosX']):.4f}mm", "Mid Y": f"{float(p['PosY']):.4f}mm",
                    "Layer": p["Side"].capitalize(),
                    "Rotation": f"{jlc_rotation(line['Footprint'], float(p['Rot'])):g}"})
    bom_rows = [{**v, "Designator": ",".join(v["Designator"])} for v in lines.values()]
    return bom_rows, cpl, errors


def ref_key(ref):
    head = ref.rstrip("0123456789")
    return head, int(ref[len(head):] or 0)


def write(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def prices(bom_rows, boards):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import jlc_stock
    total, fees = 0.0, 0
    for r in bom_rows:
        x = jlc_stock.lookup(r["LCSC"])
        n = len(r["Designator"].split(",")) * boards
        if not x:
            print(f"{r['LCSC']:10} not found")
            continue
        steps = sorted(x.get("componentPrices") or [], key=lambda p: p["startNumber"])
        # JLC charges at least the minimum order; attrition is added on top by JLC and ignored here.
        qty = max(n, steps[0]["startNumber"] if steps else n)
        unit = next((p["productPrice"] for p in reversed(steps) if qty >= p["startNumber"]), 0)
        cls = jlc_stock.jlc_class(x)
        fees += cls == "extended"
        total += qty * unit
        print(f"{r['LCSC']:10} {cls:9} stock {x['stockCount']:>9}  {qty:>4} x ${unit:<7} = ${qty * unit:7.2f}")
    print(f"parts ${total:.2f} for {boards} boards, {fees} Extended feeder fee(s) ${fees * FEE_USD:.2f}")


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--split", type=pathlib.Path, default=SPLIT)
    ap.add_argument("--out", type=pathlib.Path, default=OUT)
    ap.add_argument("--prices", action="store_true")
    ap.add_argument("--boards", type=int, default=5)
    a = ap.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        pos, bom = export(pathlib.Path(tmp))
    bom_rows, cpl, errors = filter_split(read_csv(a.split), pos, bom)
    for e in errors:
        print("ERROR", e)
    write(a.out / "UpBox_BaseUnit_proto_BOM.csv", bom_rows, ["Comment", "Designator", "Footprint", "LCSC"])
    write(a.out / "UpBox_BaseUnit_proto_CPL.csv", cpl, ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    print(f"{len(cpl)} placements, {len(bom_rows)} BOM lines -> {a.out}")
    if a.prices:
        prices(bom_rows, a.boards)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
