"""Place, route and check a project's PCB from its board.toml and schematic netlist (ADR 0012).

Run with KiCad's own Python (it needs pcbnew):

    "C:/Program Files/KiCad/10.0/bin/python.exe" hw/tools/pcbgen/pcbgen.py hw/base_unit --place

Steps, each run on its own or in order in one call:

  --place   write the fab rules and net classes into the project, sync the footprints with the schematic, draw
            the outline, holes and keep-outs, place the fixed parts and every block instance from its
            role-relative placement, and draw the script's power copper (planes, block copper, spine, fan-out)
  --route   autoroute the rest with Freerouting over Specctra DSN/SES, then pour the outer layers
  --check   DRC with schematic parity and the project checks; draws the spine cross-sections on its user layer
  --render  copper views and 3D renders as PNG in <project>/out

The board is updated in place, never rebuilt: a locked footprint is never moved, and routing is kept unless a
footprint or the script's copper changed. Before writing, the tool stops if the board changed outside it since
its last write and differs from HEAD in footprint positions, or if KiCad has the board open.
"""

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import defaultdict

import pcbnew

KICAD_FP = os.environ.get("KICAD10_FOOTPRINT_DIR", "C:/Program Files/KiCad/10.0/share/kicad/footprints")
KICAD_CLI = os.environ.get("KICAD_CLI", "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe")
PROJECT_LIB = os.path.join(os.path.dirname(__file__), "..", "..", "lib")
MODELS = os.path.join(PROJECT_LIB, "UpBox.3dshapes")
LIB_MODELS = "${KIPRJMOD}/../lib/UpBox.3dshapes/"  # how footprints name a project model: right one level under hw/
STAMP = ".pcbgen-stamp"  # sha256 of the board as the tool last wrote it


def mm(v):
    return int(round(v * 1e6))  # nm, rounded: FromMM truncates 132.19999… to 132199999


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
    o = model_overrides().get(lib_id)
    if o:  # a stock footprint whose library model KiCad doesn't ship (hw/lib/UpBox.3dshapes/models.toml)
        m = pcbnew.FP_3DMODEL()
        m.m_Filename = o["model"] if o["model"].startswith("${") else LIB_MODELS + o["model"]
        m.m_Offset.x, m.m_Offset.y, m.m_Offset.z = o.get("offset", (0, 0, 0))
        m.m_Rotation.x, m.m_Rotation.y, m.m_Rotation.z = o.get("rotate", (0, 0, 0))
        fp.Models().clear()
        fp.Models().push_back(m)
    return fp


_overrides = None


def model_overrides():
    global _overrides
    if _overrides is None:
        import tomllib
        with open(os.path.join(MODELS, "models.toml"), "rb") as f:
            _overrides = tomllib.load(f).get("footprints", {})
    return _overrides


_lib_models = {}


def set_models(fp, project_dir):
    """Give a placed footprint its library footprint's 3D models, so a model change in hw/lib reaches the board.
    A project model is named relative to this project, which may sit deeper than one level under hw/."""
    lid = lib_id(fp)
    if lid not in _lib_models:
        xyz = lambda v: (v.x, v.y, v.z)
        _lib_models[lid] = [(m.m_Filename, xyz(m.m_Offset), xyz(m.m_Rotation), xyz(m.m_Scale))
                            for m in load_footprint(lid).Models()]
    prefix = "${KIPRJMOD}/" + os.path.relpath(MODELS, project_dir).replace(os.sep, "/") + "/"
    fp.Models().clear()
    for name, off, rot, scale in _lib_models[lid]:
        m = pcbnew.FP_3DMODEL()
        m.m_Filename = name.replace(LIB_MODELS, prefix)
        m.m_Offset.x, m.m_Offset.y, m.m_Offset.z = off
        m.m_Rotation.x, m.m_Rotation.y, m.m_Rotation.z = rot
        m.m_Scale.x, m.m_Scale.y, m.m_Scale.z = scale
        fp.Models().push_back(m)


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
        z.SetLayerSet(pcbnew.LSET.AllCuMask(board.GetCopperLayerCount()))
    x0, y0, x1, y1 = k["rect"]
    poly = z.Outline()
    poly.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        poly.Append(mm(ox + x), mm(oy + y))
    board.Add(z)


def board_net(board, name, netinfo):
    if name not in netinfo:
        netinfo[name] = board.FindNet(name)
        if netinfo[name] is None:
            netinfo[name] = pcbnew.NETINFO_ITEM(board, name)
            board.Add(netinfo[name])
    return netinfo[name]


def set_fields(board, fp, ref, comp, nets, netinfo):
    """Reference, value, schematic link, fields and pad nets from the netlist."""
    fp.SetReference(ref)
    fp.SetValue(comp["value"])
    fp.SetPath(pcbnew.KIID_PATH(comp["path"]))
    fp.SetSheetname(comp["sheetname"])
    fp.SetSheetfile(comp["sheetfile"])
    for name, text in comp["fields"].items():
        field = fp.GetField(name)
        if field is None:
            fp.SetField(name, text)
            fp.GetField(name).SetVisible(False)
        elif field.GetText() != text:  # SetField on an existing field would reset its font
            field.SetText(text)
    fp.SetDNP(comp["dnp"])
    for pad in fp.Pads():
        name = nets.get((ref, pad.GetNumber()))
        if name:
            pad.SetNet(board_net(board, name, netinfo))
        else:
            pad.SetNetCode(0)


def make_footprint(board, ref, comp, nets, netinfo):
    fp = load_footprint(comp["footprint"])
    board.Add(fp)
    set_fields(board, fp, ref, comp, nets, netinfo)
    return fp


def lib_id(fp):
    return f"{fp.GetFPID().GetLibNickname()}:{fp.GetFPID().GetLibItemName()}"


def sync(board, comps, nets, project_dir):
    """Bring the board's footprints in line with the netlist, matched by schematic path: new parts are added,
    removed parts deleted, a changed footprint swapped in place, every pad gets its net and every footprint its
    library's 3D models. Returns the footprints by reference and the references that are new."""
    netinfo = {}
    by_path = {fp.GetPath().AsString(): fp for fp in board.GetFootprints() if fp.GetPath().AsString()}
    paths = {c["path"] for c in comps.values()}
    for path, fp in by_path.items():
        if path not in paths:
            print(f"  removed {fp.GetReference()} (not in the schematic)")
            board.Delete(fp)
    fps, new = {}, []
    for ref, c in sorted(comps.items()):
        fp = by_path.get(c["path"])
        if fp is not None and lib_id(fp) != c["footprint"]:
            print(f"  {ref}: footprint {lib_id(fp)} -> {c['footprint']}")
            swap = load_footprint(c["footprint"])
            if fp.IsFlipped():
                swap.Flip(swap.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
            swap.SetOrientation(fp.GetOrientation())
            swap.SetPosition(fp.GetPosition())
            swap.SetLocked(fp.IsLocked())
            group = fp.GetParentGroup()
            board.Delete(fp)
            board.Add(swap)
            if group:
                group.AddItem(swap)
            fp = swap
        if fp is None:
            fp = load_footprint(c["footprint"])
            board.Add(fp)
            new.append(ref)
        set_fields(board, fp, ref, c, nets, netinfo)
        set_models(fp, project_dir)
        fps[ref] = fp
    return fps, new


def item_key(it):
    """What an item looks like, without its UUID: class, layers, extent, text and zone outline."""
    bb = it.GetBoundingBox()
    key = (it.GetClass(), it.GetLayerSet().FmtHex(), bb.GetX(), bb.GetY(), bb.GetWidth(), bb.GetHeight())
    if isinstance(it, pcbnew.PCB_TEXT):
        key += (it.GetText(),)
    if isinstance(it, pcbnew.ZONE):
        o = it.Outline()
        key += (it.GetZoneName(), it.GetNetname(), it.GetAssignedPriority(), it.GetIsRuleArea(),
                tuple((o.CVertex(i).x, o.CVertex(i).y) for i in range(o.TotalVertices())))
    return repr(key)


def redraw(board, items, draw):
    """Run `draw` for the items that `items()` lists, and keep the old items when the new ones come out the same,
    so an unchanged run does not churn UUIDs in the board file. Returns True when something changed."""
    old = items()
    ids = {it.m_Uuid.AsString() for it in old}
    draw()
    new = [it for it in items() if it.m_Uuid.AsString() not in ids]
    same = sorted(map(item_key, old)) == sorted(map(item_key, new))
    for it in (new if same else old):
        board.Delete(it)
    return not same


def add_counterparts(board, cfg):
    """Redraw the mating-plug envelopes on the counterparts layer: a top view from
    each body face outward, and a view of each panel at the axis heights."""
    layer = board.GetLayerID(cfg["counterparts"]["layer"])
    redraw(board, lambda: [d for d in board.GetDrawings() if d.GetLayer() == layer],
           lambda: draw_counterparts(board, cfg))


def draw_counterparts(board, cfg):
    b, c = cfg["board"], cfg["counterparts"]
    ox, oy = b["origin"]
    layer = board.GetLayerID(c["layer"])
    board.SetLayerName(layer, c["layer_name"])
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


def at_spec(fp, x, y, rot, bottom=False):
    p = fp.GetPosition()
    d = (fp.GetOrientationDegrees() - rot) % 360
    return (abs(to_mm(p.x) - x) < 0.001 and abs(to_mm(p.y) - y) < 0.001 and min(d, 360 - d) < 0.01
            and fp.IsFlipped() == bottom)


def fix(fp, x, y, rot, bottom, locked, fresh, errors, refix=False):
    """A footprint the spec fixes: placed when new; later only checked, because the board keeps hand edits.
    `refix` (a variant) moves it to the spec instead: a variant may move fixed parts and holes."""
    if fresh:
        if fp.IsFlipped() != bottom:
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(vec(x, y))
        fp.SetLocked(locked)
    elif not at_spec(fp, x, y, rot, bottom) and locked and refix:
        fix(fp, x, y, rot, bottom, locked, True, errors)
    elif not at_spec(fp, x, y, rot, bottom) and locked:
        p = fp.GetPosition()
        errors.append(f"{fp.GetReference()} sits at ({to_mm(p.x):.3f}, {to_mm(p.y):.3f}) "
                      f"{fp.GetOrientationDegrees():g}°, board.toml fixes it at ({x:.3f}, {y:.3f}) {rot:g}°: "
                      "update board.toml or move it back")


def in_copper(item):
    """Block keep-outs (a `keepout` in a placement's copper) belong to the script's copper, not to `[[keepout]]`."""
    import layout

    g = item.GetParentGroup()
    return g is not None and g.GetName().startswith(layout.COPPER)


def mechanical(board, cfg, fps, new, comps, fresh_board):
    """Outline, keep-outs and holes are the script's: redrawn every run. Fixed parts and holes are placed once."""
    b = cfg["board"]
    ox, oy = b["origin"]
    redraw(board, lambda: [d for d in board.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts],
           lambda: add_outline(board, b["width"], b["length"], b["corner_radius"], ox, oy))
    redraw(board, lambda: [z for z in board.Zones() if z.GetIsRuleArea() and not in_copper(z)],
           lambda: [add_keepout(board, k, ox, oy) for k in cfg.get("keepout", [])])

    errors = []
    for e in cfg.get("part", []):
        fix(fps[e["ref"]], ox + e["at"][0], oy + e["at"][1], e.get("rotation", 0), e.get("side") == "bottom",
            True, e["ref"] in new, errors, cfg.get("_variant", False))
    holes = {fp.GetReference(): fp for fp in board.GetFootprints() if not fp.GetPath().AsString()}
    for h in cfg.get("hole", []):
        fp = holes.get(h["ref"])
        if fp is None:
            fp = load_footprint(cfg["holes"]["footprint"])
            fp.SetReference(h["ref"])
            fp.SetValue("M3 standoff")
            fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_BOM
                             | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
            board.Add(fp)
        fix(fp, ox + h["at"][0], oy + h["at"][1], 0, False, h.get("locked", True), h["ref"] not in holes, errors,
            cfg.get("_variant", False))
    if errors:
        raise SystemExit("fixed parts moved outside board.toml:\n  " + "\n  ".join(errors))

    fixed = {e["ref"] for e in cfg.get("part", [])}
    rest = {r: fps[r] for r in new if r not in fixed}
    if rest:
        x0 = cfg.get("panel", {}).get("offboard_x", ox + b["width"] + 20.0)
        if not fresh_board:  # beside what is already off board
            x0 = max([x0] + [bbox(fp, pcbnew.F_CrtYd)[1] + 8.0 for fp in board.GetFootprints()
                             if fp.GetReference() not in rest])
        place_offboard(board, rest, comps, x0, oy)
        print(f"  {len(rest)} new parts off board")


# --- project rules ---------------------------------------------------------------------------------------------

def write_rules(project_dir, name, cfg):
    """Fab rules and net classes from [rules] / [[netclass]] into the .kicad_pro (schgen keeps both), custom rules
    into the .kicad_dru. A project without a board setup yet takes the Base Unit's as its template."""
    r = cfg.get("rules")
    if r is None:
        return
    path = os.path.join(project_dir, f"{name}.kicad_pro")
    with open(path, encoding="utf-8") as f:
        pro = json.load(f)
    if "board" not in pro:
        with open(os.path.join(os.path.dirname(__file__), "..", "..", "base_unit", "base_unit.kicad_pro"),
                  encoding="utf-8") as f:
            template = json.load(f)
        pro["board"], pro["net_settings"] = template["board"], template["net_settings"]
    pro["board"]["design_settings"]["rules"].update(
        min_clearance=r["min_clearance"], min_track_width=r["min_track"], min_via_diameter=r["min_via"][0],
        min_through_hole_diameter=r["min_via"][1], min_copper_edge_clearance=r["copper_edge"],
        min_resolved_spokes=r.get("resolved_spokes", 2), min_connection=r.get("min_connection", 0.0))
    pro["board"]["design_settings"].setdefault("rule_severities", {}).update(r.get("severities", {}))
    ns = pro["net_settings"]
    default = ns["classes"][0]
    default.update(clearance=r["min_clearance"], track_width=r.get("track", 0.2), via_diameter=r["via"][0],
                   via_drill=r["via"][1])
    classes = cfg.get("netclass", [])
    named = [dict(default, name=c["name"], clearance=c["clearance"], track_width=c["track"], priority=i)
             for i, c in enumerate(classes)]
    sv = r.get("signal_via", r["via"])  # the router's via for Default nets; script and spine vias keep `via`
    default.update(via_diameter=sv[0], via_drill=sv[1])
    ns["classes"] = [default] + sorted(named, key=lambda c: c["name"])  # KiCad saves them by name
    ns["netclass_patterns"] = [{"netclass": c["name"], "pattern": p} for c in classes for p in patterns(c)]
    write_if_changed(path, json.dumps(pro, indent=2) + "\n")
    if r.get("custom"):
        write_if_changed(os.path.join(project_dir, f"{name}.kicad_dru"), r["custom"])


def patterns(netclass):
    """A net class's net patterns: `pattern` is one pattern or a list."""
    p = netclass["pattern"]
    return [p] if isinstance(p, str) else p


def write_if_changed(path, text):
    """Leave a file alone when its content is already `text` (line endings aside: git may have checked it out
    with CRLF)."""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


# --- guard: the board changes only through the tool or a commit --------------------------------------------------

def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def positions(board):
    return {fp.GetReference(): (round(to_mm(fp.GetPosition().x), 4), round(to_mm(fp.GetPosition().y), 4),
                                round(fp.GetOrientationDegrees(), 2), fp.IsFlipped(), fp.IsLocked())
            for fp in board.GetFootprints()}


def guard(pcb):
    """Stop before writing if KiCad has the board open, or if the board changed outside the tool since its last
    write and its footprint positions differ from HEAD (hand edits that are not committed yet)."""
    folder, name = os.path.split(pcb)
    if os.path.exists(os.path.join(folder, f"~{name}.lck")):
        raise SystemExit(f"KiCad has {name} open: close it first")
    if not os.path.exists(pcb):
        return
    stamp = os.path.join(folder, STAMP)
    if os.path.exists(stamp) and open(stamp, encoding="utf-8").read().strip() == digest(pcb):
        return
    top = subprocess.run(["git", "-C", folder, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if top.returncode:
        print("  guard: not in a git work tree, board not compared with HEAD")
        return
    rel = os.path.relpath(pcb, top.stdout.strip()).replace("\\", "/")
    head = subprocess.run(["git", "-C", folder, "show", f"HEAD:{rel}"], capture_output=True)
    if head.returncode:
        raise SystemExit(f"{rel} is not in HEAD and was not written by pcbgen: commit it or delete it")
    with tempfile.TemporaryDirectory() as tmp:
        old = os.path.join(tmp, name)
        with open(old, "wb") as f:
            f.write(head.stdout)
        a, b = positions(pcbnew.LoadBoard(old)), positions(pcbnew.LoadBoard(pcb))
    moved = sorted(r for r in a.keys() | b.keys() if a.get(r) != b.get(r))
    if moved:
        raise SystemExit(f"{rel} changed outside pcbgen and is not committed ({', '.join(moved[:12])}"
                         f"{' …' if len(moved) > 12 else ''}): lock what you moved, commit, then run again")


def save(board, pcb):
    pcbnew.SaveBoard(pcb, board)
    with open(os.path.join(os.path.dirname(pcb), STAMP), "w", encoding="utf-8") as f:
        f.write(digest(pcb) + "\n")


# --- steps -------------------------------------------------------------------------------------------------------

def place(project_dir, name, cfg, pcb, out):
    import layout

    comps, nets = read_netlist(os.path.join(project_dir, f"{name}.kicad_sch"))
    write_rules(project_dir, name, cfg)
    b = cfg["board"]
    fresh = not os.path.exists(pcb)
    if fresh:
        board = pcbnew.NewBoard(out)
        board.SetCopperLayerCount(b["copper_layers"])
        board.GetDesignSettings().SetBoardThickness(mm(b["thickness"]))
        for layer in (pcbnew.In1_Cu, pcbnew.In2_Cu)[:b["copper_layers"] - 2]:
            board.SetLayerType(layer, pcbnew.LT_POWER)
    else:
        board = pcbnew.LoadBoard(pcb)
    before = layout.footprint_state(board)
    fps, new = sync(board, comps, nets, project_dir)
    mechanical(board, cfg, fps, new, comps, fresh)
    layout.place_blocks(board, cfg, comps, fps)
    if "counterparts" in cfg:
        add_counterparts(board, cfg)
    moved = layout.footprint_state(board) != before
    layout.power_copper(board, cfg, comps, clear_routing_too=moved)
    print(f"{len(fps)} footprints, {board.GetNetCount() - 1} nets")
    pcbnew.SaveBoard(out, board)
    board = pcbnew.LoadBoard(out)  # the fill needs the board bound to its project (net classes, rules)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    save(board, out)
    print(f"wrote {out}")


def variant_copy(project_dir, variant):
    """A scratch copy of the project beside it (same depth, so ${KIPRJMOD}/../lib still resolves), fresh each run."""
    name = os.path.splitext(os.path.basename(variant))[0]
    vdir = f"{project_dir}.variant-{name}"
    if os.path.isdir(vdir):
        shutil.rmtree(vdir)
    os.makedirs(os.path.join(vdir, "out"))
    for f in os.listdir(project_dir):
        if f.endswith((".kicad_sch", ".kicad_pro", ".kicad_dru", ".kicad_pcb", "-lib-table")):
            shutil.copy2(os.path.join(project_dir, f), vdir)
    return vdir


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("project_dir")
    ap.add_argument("--place", action="store_true", help="sync, place and draw the power copper")
    ap.add_argument("--route", action="store_true", help="autoroute with Freerouting and pour the outer layers")
    ap.add_argument("--polish", action="store_true",
                    help="after --route: teardrops and GND stitching vias in the outer pours (#208)")
    ap.add_argument("--check", action="store_true", help="DRC with schematic parity and the project checks")
    ap.add_argument("--unrouted", action="store_true",
                    help="with --check: unconnected items are listed but do not fail (placed, not routed yet)")
    ap.add_argument("--render", action="store_true", help="copper views and 3D renders as PNG")
    ap.add_argument("--counterparts", action="store_true",
                    help="only redraw the counterparts layer of the existing board, leaving everything else")
    ap.add_argument("--out", help="write here instead of the project's board (the guard does not apply)")
    ap.add_argument("--variant", help="lay this TOML over board.toml and work on a scratch copy of the project, "
                                      "<project>.variant-<name>/ beside it; the committed board is never written")
    a = ap.parse_args()
    if not (a.place or a.route or a.polish or a.check or a.render or a.counterparts):
        ap.error("name a step: --place, --route, --polish, --check, --render or --counterparts")
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import config
    project_dir = os.path.abspath(a.project_dir)
    cfg = config.load(project_dir, a.variant)
    if a.variant:
        project_dir = variant_copy(project_dir, a.variant)
        cfg["_variant"] = True
        print(f"variant: working in {project_dir}")
    pros = [f for f in os.listdir(project_dir) if f.endswith(".kicad_pro")]
    if len(pros) != 1:
        raise SystemExit(f"expected one .kicad_pro in {project_dir}, found {len(pros)}")
    name = pros[0][:-len(".kicad_pro")]
    pcb = os.path.join(project_dir, f"{name}.kicad_pcb")
    out = os.path.abspath(a.out) if a.out else pcb
    if not a.out and not a.variant and (a.place or a.route or a.polish or a.check or a.counterparts):  # --check writes the spine layer
        guard(pcb)

    if a.counterparts:
        board = pcbnew.LoadBoard(pcb)
        add_counterparts(board, cfg)
        save(board, out)
        print(f"wrote {out}")
    if a.place:
        place(project_dir, name, cfg, pcb, out)
    if a.route:
        import layout
        board = pcbnew.LoadBoard(out)
        layout.route(board, cfg, os.path.join(project_dir, "out"), name)
        save(board, out)
        print(f"wrote {out}")
    if a.polish:
        import layout
        import polish
        board = pcbnew.LoadBoard(out)
        layout.drop_group(board, polish.STITCH)
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        n = polish.stitch(board, cfg)
        t = polish.teardrops(board, cfg)
        save(board, out)
        # pcbnew's Python sets teardrop parameters but cannot draw them; kicad-cli's refill does
        subprocess.run([KICAD_CLI, "pcb", "drc", "--refill-zones", "--save-board", "-o",
                        os.path.join(project_dir, "out", "polish-drc.rpt"), out], capture_output=True)
        os.remove(os.path.join(project_dir, "out", "polish-drc.rpt"))
        with open(os.path.join(os.path.dirname(out), STAMP), "w", encoding="utf-8") as f:  # kicad-cli wrote it last
            f.write(digest(out) + "\n")
        print(f"polish: {n} stitching vias, teardrops enabled on {t} pads and vias")
    status = 0
    if a.check:
        import check
        status = check.run(out, cfg, os.path.join(project_dir, f"{name}.kicad_sch"), os.path.join(project_dir, "out"),
                           unrouted=a.unrouted)
    if a.render:
        import check
        check.render(out, cfg, os.path.join(project_dir, "out"))
    return status


if __name__ == "__main__":
    sys.exit(main())
