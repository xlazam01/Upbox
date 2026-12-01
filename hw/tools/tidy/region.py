"""Look at one region of a board, or compare two boards (run with KiCad's python, `python -I`).

  region.py map BOARD X1 Y1 X2 Y2           parts (ref, value, position, rotation, side, courtyard, nets) and zones
  region.py drc DRC.json [X1 Y1 X2 Y2]      kicad-cli DRC JSON: counts by type, then the copper items in the box
  region.py cmp BOARD_A BOARD_B REF...      the parts' positions on both boards and the offset between them

Coordinates are KiCad mm. For a DRC JSON: kicad-cli pcb drc --refill-zones --schematic-parity --format json, with the
board's .kicad_pro and .kicad_dru beside it (a copy without them reports bogus counts). dump.py / plot.py draw a region.
"""
import collections
import json
import re
import sys


def board(path):
    import pcbnew
    return pcbnew, pcbnew.LoadBoard(path)


def cmd_map(path, x1, y1, x2, y2):
    pcbnew, b = board(path)
    mm = pcbnew.ToMM
    for fp in sorted(b.GetFootprints(), key=lambda f: f.GetReference()):
        p = fp.GetPosition()
        if not (x1 <= mm(p.x) <= x2 and y1 <= mm(p.y) <= y2):
            continue
        bb = fp.GetCourtyard(fp.GetLayer()).BBox()
        if bb.GetWidth() == 0:
            bb = fp.GetBoundingBox(False)
        nets = sorted({pd.GetNetname().split("/")[-1] for pd in fp.Pads()})
        print(f"{fp.GetReference():7s} {fp.GetValue()[:14]:14s} ({mm(p.x):6.2f},{mm(p.y):6.2f}) r{fp.GetOrientationDegrees():4.0f} "
              f"{'B' if fp.GetLayer() == pcbnew.B_Cu else 'F'} cy[{mm(bb.GetX()):.1f},{mm(bb.GetY()):.1f},"
              f"{mm(bb.GetRight()):.1f},{mm(bb.GetBottom()):.1f}] {' '.join(nets)[:90]}")
    print("-- zones")
    for z in b.Zones():
        bb = z.GetBoundingBox()
        if mm(bb.GetRight()) >= x1 and mm(bb.GetX()) <= x2 and mm(bb.GetBottom()) >= y1 and mm(bb.GetY()) <= y2:
            print(f"{z.GetZoneName()[:40]:40s} {z.GetNetname().split('/')[-1]:14s} {b.GetLayerName(z.GetFirstLayer()):6s} "
                  f"[{mm(bb.GetX()):.1f},{mm(bb.GetY()):.1f},{mm(bb.GetRight()):.1f},{mm(bb.GetBottom()):.1f}] "
                  f"prio {z.GetAssignedPriority()} keepout {z.GetIsRuleArea()}")


SKIP = {"silk_overlap", "silk_over_copper", "silk_edge_clearance", "text_height", "text_thickness",
        "lib_footprint_mismatch", "lib_footprint_issues"}


def cmd_drc(path, box=None):
    d = json.load(open(path, encoding="utf-8"))
    print("violations", dict(collections.Counter(v["type"] for v in d["violations"])))
    print("unconnected", len(d["unconnected_items"]), "parity", len(d.get("schematic_parity", [])))
    for v in d["violations"] + d["unconnected_items"]:
        if v["type"] in SKIP:
            continue
        if box and not any(box[0] <= i.get("pos", {}).get("x", -1e9) <= box[2] and box[1] <= i.get("pos", {}).get("y", -1e9) <= box[3]
                           for i in v["items"]):
            continue
        print(v["type"], "|", " / ".join(re.sub(r"\s+", " ", i["description"])[:70] + f" @({i['pos']['x']:.2f},{i['pos']['y']:.2f})"
                                         for i in v["items"]))


def cmd_cmp(path_a, path_b, refs):
    pcbnew, a = board(path_a)
    _, b = board(path_b)
    mm = pcbnew.ToMM
    for ref in refs:
        fa, fb = a.FindFootprintByReference(ref), b.FindFootprintByReference(ref)
        if fa is None or fb is None:
            print(f"{ref:6s} missing on {'A' if fa is None else 'B'}")
            continue
        pa, pb = fa.GetPosition(), fb.GetPosition()
        print(f"{ref:6s} A ({mm(pa.x):7.2f},{mm(pa.y):7.2f}) r{fa.GetOrientationDegrees():4.0f}  B ({mm(pb.x):7.2f},{mm(pb.y):7.2f}) "
              f"r{fb.GetOrientationDegrees():4.0f}  d ({mm(pb.x - pa.x):6.2f},{mm(pb.y - pa.y):6.2f}) {fa.GetValue()[:12]}")


def main(argv):
    if len(argv) < 2 or argv[0] not in ("map", "drc", "cmp"):
        sys.exit(__doc__)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    cmd, rest = argv[0], argv[1:]
    if cmd == "map":
        cmd_map(rest[0], *map(float, rest[1:5]))
    elif cmd == "drc":
        cmd_drc(rest[0], list(map(float, rest[1:5])) if len(rest) >= 5 else None)
    else:
        cmd_cmp(rest[0], rest[1], rest[2:])


if __name__ == "__main__":
    main(sys.argv[1:])
