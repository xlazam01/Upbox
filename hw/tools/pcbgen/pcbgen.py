"""Write a project's mechanical PCB baseline from its board.toml and schematic netlist.

Run with KiCad's own Python (it needs pcbnew):

    "C:/Program Files/KiCad/10.0/bin/python.exe" hw/tools/pcbgen/pcbgen.py hw/base_unit

The board gets the outline, the panel connectors placed and locked against the
end plates, the internal parts and holes the toml fixes, keep-out rule areas,
and every other schematic footprint with its nets, grouped by sheet beside the
board for placement. Footprints carry their schematic paths, so "Update PCB
from Schematic" links to them instead of adding new ones.
"""

import argparse
import math
import os
import subprocess
import sys
import tomllib
import xml.etree.ElementTree as ET
from collections import defaultdict

import pcbnew

KICAD_FP = os.environ.get("KICAD10_FOOTPRINT_DIR", "C:/Program Files/KiCad/10.0/share/kicad/footprints")
KICAD_CLI = os.environ.get("KICAD_CLI", "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe")
PROJECT_LIB = os.path.join(os.path.dirname(__file__), "..", "..", "lib")

def mm(v):
    return pcbnew.FromMM(v)


def to_mm(v):
    return pcbnew.ToMM(v)


def vec(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


def load_footprint(lib_id):
    lib, name = lib_id.split(":", 1)
    project = os.path.join(PROJECT_LIB, f"{lib}.pretty")
    path = project if os.path.isdir(project) else os.path.join(KICAD_FP, f"{lib}.pretty")
    fp = pcbnew.FootprintLoad(path, name)
    if fp is None:
        raise SystemExit(f"footprint not found: {lib_id}")
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def read_netlist(sch):
    """Components and pad nets from kicad-cli's XML netlist of the root schematic."""
    out = os.path.splitext(sch)[0] + ".pcbgen.xml"
    subprocess.run([KICAD_CLI, "sch", "export", "netlist", "--format", "kicadxml", "-o", out, sch],
                   check=True, capture_output=True)
    root = ET.parse(out).getroot()
    os.remove(out)
    comps = {}
    for c in root.find("components"):
        props = {p.get("name"): p.get("value") for p in c.findall("property")}
        sheet = c.find("sheetpath")
        comps[c.get("ref")] = {
            "value": c.findtext("value") or "",
            "footprint": c.findtext("footprint") or "",
            "path": sheet.get("tstamps") + c.findtext("tstamps"),
            "sheet": sheet.get("names"),
            "sheetname": props.get("Sheetname", ""),
            "sheetfile": props.get("Sheetfile", ""),
            "dnp": "dnp" in props,
            "fields": {f.get("name"): f.text or "" for f in c.find("fields") if f.get("name") != "Footprint"},
        }
    nets = {}
    for n in root.find("nets"):
        for node in n.findall("node"):
            nets[(node.get("ref"), node.get("pin"))] = escape_net(n.get("name"))
    return comps, nets


def escape_net(name):
    """The XML netlist unescapes a pin name's "/" inside an auto net name; KiCad keeps it as {slash}."""
    head, sep, tail = name.partition("(")
    return head + sep + tail.replace("/", "{slash}")


def bbox(fp, layer):
    """Bounding box (mm) of the footprint's graphics on one layer, as placed."""
    xs, ys = [], []
    for g in fp.GraphicalItems():
        if g.GetLayer() == layer:
            b = g.GetBoundingBox()
            xs += [b.GetLeft(), b.GetRight()]
            ys += [b.GetTop(), b.GetBottom()]
    if not xs:
        b = fp.GetBoundingBox(False)
        xs, ys = [b.GetLeft(), b.GetRight()], [b.GetTop(), b.GetBottom()]
    return [to_mm(min(xs)), to_mm(max(xs)), to_mm(min(ys)), to_mm(max(ys))]


def add_outline(board, w, l, r, ox, oy):
    def line(a, b):
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(vec(*a))
        s.SetEnd(vec(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.05))
        board.Add(s)

    def arc(c, start_deg):
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_ARC)
        pts = [(c[0] + r * math.cos(math.radians(start_deg + d)), c[1] - r * math.sin(math.radians(start_deg + d)))
               for d in (0, 45, 90)]
        s.SetArcGeometry(vec(*pts[0]), vec(*pts[1]), vec(*pts[2]))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.05))
        board.Add(s)

    x0, y0, x1, y1 = ox, oy, ox + w, oy + l
    line((x0 + r, y0), (x1 - r, y0))
    line((x1, y0 + r), (x1, y1 - r))
    line((x1 - r, y1), (x0 + r, y1))
    line((x0, y1 - r), (x0, y0 + r))
    arc((x1 - r, y0 + r), 0)
    arc((x0 + r, y0 + r), 90)
    arc((x0 + r, y1 - r), 180)
    arc((x1 - r, y1 - r), 270)


def add_keepout(board, k, ox, oy):
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetZoneName(k["name"])
    footprints_only = k["layers"] == "bottom_parts"
    z.SetDoNotAllowFootprints(True)
    z.SetDoNotAllowTracks(not footprints_only)
    z.SetDoNotAllowVias(not footprints_only)
    z.SetDoNotAllowPads(not footprints_only)
    z.SetDoNotAllowZoneFills(not footprints_only)
    if footprints_only:
        z.SetLayer(pcbnew.B_Cu)
    else:
        z.SetLayerSet(pcbnew.LSET.AllCuMask())
    x0, y0, x1, y1 = k["rect"]
    poly = z.Outline()
    poly.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        poly.Append(mm(ox + x), mm(oy + y))
    board.Add(z)


def make_footprint(board, ref, comp, nets, netinfo):
    fp = load_footprint(comp["footprint"])
    fp.SetReference(ref)
    fp.SetValue(comp["value"])
    fp.SetPath(pcbnew.KIID_PATH(comp["path"]))
    fp.SetSheetname(comp["sheetname"])
    fp.SetSheetfile(comp["sheetfile"])
    for name, text in comp["fields"].items():
        fp.SetField(name, text)
        fp.GetField(name).SetVisible(False)
    if comp["dnp"]:
        fp.SetDNP(True)
    board.Add(fp)
    for pad in fp.Pads():
        name = nets.get((ref, pad.GetNumber()))
        if name:
            if name not in netinfo:
                netinfo[name] = pcbnew.NETINFO_ITEM(board, name)
                board.Add(netinfo[name])
            pad.SetNet(netinfo[name])
    return fp


def add_counterparts(board, cfg):
    """Redraw the mating-plug envelopes on the counterparts layer: a top view from
    each body face outward, and a view of each panel at the axis heights."""
    b, c = cfg["board"], cfg["counterparts"]
    ox, oy = b["origin"]
    layer = board.GetLayerID(c["layer"])
    board.SetLayerName(layer, c["layer_name"])
    for d in [d for d in board.GetDrawings() if d.GetLayer() == layer]:
        board.Delete(d)
    kinds = {k["footprint"]: k for k in cfg["counterpart"]}

    def shape(kind, a, z):
        s = pcbnew.PCB_SHAPE(board, kind)
        s.SetStart(vec(*a))
        s.SetEnd(vec(*z))
        s.SetLayer(layer)
        s.SetWidth(mm(0.1))
        board.Add(s)

    def text(s, at, size=1.0, angle=0):
        t = pcbnew.PCB_TEXT(board)
        t.SetText(s)
        t.SetPosition(vec(*at))
        t.SetLayer(layer)
        t.SetTextSize(vec(size, size))
        t.SetTextThickness(mm(size * 0.15))
        t.SetTextAngleDegrees(angle)
        board.Add(t)

    edges = {"back": [], "front": []}
    for fp in board.GetFootprints():
        k = kinds.get(str(fp.GetFPID().GetLibItemName()))
        if not k:
            continue
        x0, x1, y0, y1 = bbox(fp, pcbnew.F_Fab)
        back = (y0 + y1) / 2 < oy + b["length"] / 2
        sign = -1 if back else 1
        face = y0 + k.get("protrude", 0.0) if back else y1 - k.get("protrude", 0.0)
        ax, w = (x0 + x1) / 2, k["width"]
        h = w if k.get("round") else k["height"]
        tip = face + sign * k["length"]
        shape(pcbnew.SHAPE_T_RECT, (ax - w / 2, face), (ax + w / 2, tip))
        label = f"{fp.GetReference()} {'Ø' if k.get('round') else ''}{w:g}{'' if k.get('round') else f'×{h:g}'}"
        text(label, (ax, (face + tip) / 2), 0.8, 90)
        edges["back" if back else "front"].append((fp.GetReference(), k, ax, w, h))

    # Panel views, projected from the top view (not mirrored), z up the sheet.
    pw, ph = c["plate"]
    wall = (ph - c["inside_height"]) / 2
    cx = ox + b["width"] / 2
    for side, base in (("front", oy + b["length"] + 85.0), ("back", oy + b["length"] + 125.0)):
        def z(v):
            return base - v
        shape(pcbnew.SHAPE_T_RECT, (cx - pw / 2, z(-wall)), (cx + pw / 2, z(c["inside_height"] + wall)))
        shape(pcbnew.SHAPE_T_RECT, (cx - 50.0, z(0)), (cx + 50.0, z(c["inside_height"])))
        shape(pcbnew.SHAPE_T_RECT, (ox, z(c["board_top"] - b["thickness"])), (ox + b["width"], z(c["board_top"])))
        text(f"{side} panel, seen from inside the box (end plate, inside of the tube, board)",
             (cx, z(c["inside_height"] + wall + 3.0)))
        env = []
        for ref, k, ax, w, h in edges[side]:
            zc = c["board_top"] + k["axis"]
            if k.get("round"):
                s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_CIRCLE)
                s.SetCenter(vec(ax, z(zc)))
                s.SetEnd(vec(ax + w / 2, z(zc)))
                s.SetLayer(layer)
                s.SetWidth(mm(0.1))
                board.Add(s)
            else:
                shape(pcbnew.SHAPE_T_RECT, (ax - w / 2, z(zc - h / 2)), (ax + w / 2, z(zc + h / 2)))
            text(ref, (ax, z(-wall - 2.0)), 0.8)
            env.append((ref, ax - w / 2, ax + w / 2, zc - h / 2, zc + h / 2))
        env.sort(key=lambda e: e[1])
        for i, a in enumerate(env):
            for e in env[i + 1:]:
                if e[1] < a[2] and a[3] < e[4] and e[3] < a[4]:
                    print(f"  {side}: {a[0]} and {e[0]} envelopes overlap by {a[2] - e[1]:.1f} mm")
            print(f"  {side}: {a[0]:4} x {a[1] - ox:6.2f}..{a[2] - ox:6.2f}  z {a[3]:5.2f}..{a[4]:5.2f}")


def place_offboard(board, fps, comps, x0, y0):
    """Group the unplaced footprints by sheet, in columns beside the board."""
    groups = defaultdict(list)
    for ref, fp in fps.items():
        groups[comps[ref]["sheet"]].append(fp)
    x, y, col_w, max_h = x0, y0, 0.0, 160.0
    for sheet in sorted(groups):
        items = sorted(groups[sheet], key=lambda f: f.GetReference())
        g = pcbnew.PCB_GROUP(board)
        g.SetName(sheet.strip("/") or "root")
        board.Add(g)
        rx, ry, row_h, gw = x, y, 0.0, 0.0
        for fp in items:
            fp.SetPosition(vec(0, 0))
            c = bbox(fp, pcbnew.F_CrtYd)
            w, h = c[1] - c[0], c[3] - c[2]
            if rx - x + w > 45.0:
                rx, ry, row_h = x, ry + row_h + 1.0, 0.0
            fp.SetPosition(vec(rx - c[0], ry - c[2]))
            g.AddItem(fp)
            rx += w + 1.0
            row_h = max(row_h, h)
            gw = max(gw, rx - x)
        y = ry + row_h + 6.0
        col_w = max(col_w, gw)
        if y - y0 > max_h:
            x, y, col_w = x + col_w + 8.0, y0, 0.0


def place_parts(cfg, fps):
    ox, oy = cfg["board"]["origin"]
    for e in cfg["part"]:
        fp = fps[e["ref"]]
        if e.get("side") == "bottom":
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientationDegrees(e.get("rotation", 0))
        fp.SetPosition(vec(ox + e["at"][0], oy + e["at"][1]))
        fp.SetLocked(True)


def generate(project_dir, cfg, out):
    name = os.path.basename(os.path.normpath(project_dir))
    comps, nets = read_netlist(os.path.join(project_dir, f"{name}.kicad_sch"))
    b = cfg["board"]
    ox, oy = b["origin"]

    board = pcbnew.NewBoard(out)
    board.SetCopperLayerCount(b["copper_layers"])
    board.GetDesignSettings().SetBoardThickness(mm(b["thickness"]))
    add_outline(board, b["width"], b["length"], b["corner_radius"], ox, oy)

    netinfo = {}
    fps = {ref: make_footprint(board, ref, c, nets, netinfo) for ref, c in sorted(comps.items())}
    place_parts(cfg, fps)

    for h in cfg.get("hole", []):
        fp = load_footprint(cfg["holes"]["footprint"])
        fp.SetReference(h["ref"])
        fp.SetValue("M3 standoff")
        fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_BOM
                         | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        fp.SetPosition(vec(ox + h["at"][0], oy + h["at"][1]))
        fp.SetLocked(h.get("locked", True))
        board.Add(fp)

    for k in cfg.get("keepout", []):
        add_keepout(board, k, ox, oy)

    placed = {e["ref"] for e in cfg["part"]}
    rest = {ref: fp for ref, fp in fps.items() if ref not in placed}
    place_offboard(board, rest, comps, cfg["panel"]["offboard_x"], oy)
    print(f"{len(fps)} footprints, {len(netinfo)} nets, {len(rest)} off board")
    return board


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("project_dir")
    ap.add_argument("--counterparts", action="store_true",
                    help="only redraw the counterparts layer of the existing board, leaving everything else")
    ap.add_argument("--out", help="write here instead of <project>.kicad_pcb")
    a = ap.parse_args()
    with open(os.path.join(a.project_dir, "board.toml"), "rb") as f:
        cfg = tomllib.load(f)
    name = os.path.basename(os.path.normpath(a.project_dir))
    pcb = os.path.abspath(os.path.join(a.project_dir, f"{name}.kicad_pcb"))
    out = os.path.abspath(a.out) if a.out else pcb
    board = pcbnew.LoadBoard(pcb) if a.counterparts else generate(a.project_dir, cfg, out)
    add_counterparts(board, cfg)
    pcbnew.SaveBoard(out, board)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
