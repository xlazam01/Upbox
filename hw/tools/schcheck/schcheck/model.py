"""Read a KiCad project into plain objects: sheet files, placed symbols with world-space pins and
bodies, wires, labels, notes and the sheet hierarchy. Coordinates are sheet millimetres, y down."""
import math
import pathlib
from dataclasses import dataclass, field

from . import sexpr as sx
from .geometry import Box, text_size

PAPER = {  # landscape (w, h) in mm
    "A5": (210, 148), "A4": (297, 210), "A3": (420, 297), "A2": (594, 420), "A1": (841, 594),
    "A0": (1189, 841), "A": (279.4, 215.9), "B": (431.8, 279.4), "C": (558.8, 431.8),
    "D": (863.6, 558.8), "E": (1117.6, 863.6), "USLetter": (279.4, 215.9), "USLegal": (355.6, 215.9),
    "USLedger": (431.8, 279.4),
}


@dataclass
class Pin:
    number: str
    name: str
    etype: str
    pos: tuple   # connection point
    end: tuple   # where the pin line meets the body


@dataclass
class Text:
    """Any visible text on a sheet, reduced to its bounding box."""
    kind: str    # field, label, global_label, hierarchical_label, text_box, sheet_field, sheet_pin
    text: str
    box: Box
    owner: object = None
    angle: float = 0.0


@dataclass
class Symbol:
    lib_id: str
    ref: str
    value: str
    at: tuple
    rot: float
    fields: dict            # name -> value
    pins: list
    body: Box               # graphics only, no pins
    texts: list             # visible fields
    in_bom: bool
    power: bool             # power symbol (GND, +3V3, PWR_FLAG, ...)
    footprint: str = ""
    shown: set = field(default_factory=set)   # names of visible fields
    pin_numbers_hidden: bool = False


@dataclass
class Label:
    kind: str    # label, global_label, hierarchical_label
    name: str
    pos: tuple
    angle: float
    shape: str = ""


@dataclass
class SheetPin:
    name: str
    etype: str
    pos: tuple
    angle: float


@dataclass
class SheetSymbol:
    name: str
    file: str
    box: Box
    pins: list
    fields: dict        # custom fields only
    uuid: str


@dataclass
class SheetFile:
    path: pathlib.Path
    paper: tuple
    symbols: list = field(default_factory=list)
    wires: list = field(default_factory=list)       # ((x1, y1), (x2, y2))
    labels: list = field(default_factory=list)
    junctions: list = field(default_factory=list)
    no_connects: list = field(default_factory=list)
    notes: list = field(default_factory=list)       # text of text boxes and free text
    texts: list = field(default_factory=list)       # every visible text as a box
    sheets: list = field(default_factory=list)
    raw: str = ""


@dataclass
class Instance:
    """One use of a sheet file in the hierarchy."""
    file: SheetFile
    name: str        # sheet instance name, "" for root
    path: str        # /Power_Output_1/...
    depth: int       # root = 0


@dataclass
class Project:
    dir: pathlib.Path
    name: str
    root: SheetFile
    files: dict      # file name -> SheetFile
    instances: list
    settings: dict   # parsed .kicad_pro
    project_libs: set
    req_dir: pathlib.Path = None   # docs/requirements; found by walking up when None


# ---------------------------------------------------------------- transforms
def _transform(at, rot, mirror):
    """Library coords (y up) to sheet coords (y down), as KiCad places a symbol."""
    ax, ay = at
    a = math.radians(rot)
    c, s = round(math.cos(a)), round(math.sin(a))

    def f(p):
        lx, ly = p[0], -p[1]
        x, y = lx * c + ly * s, -lx * s + ly * c
        if mirror == "x":
            y = -y
        elif mirror == "y":
            x = -x
        return (round(ax + x, 4), round(ay + y, 4))
    return f


def _unit_parts(lib, unit, style=1):
    """Sub-symbols of a library symbol that apply to `unit` (unit 0 is common to all units)."""
    out = []
    for sub in sx.children(lib, "symbol"):
        parts = str(sub[1]).rsplit("_", 2)
        if len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit():
            u, st = int(parts[1]), int(parts[2])
            if u in (0, unit) and st in (0, style):
                out.append(sub)
    return out


def _graphic_points(g):
    head = g[0]
    if head == "rectangle":
        return [sx.xy(g, "start")[:2], sx.xy(g, "end")[:2]]
    if head in ("polyline", "bezier"):
        pts = sx.child(g, "pts")
        return [(float(p[1]), float(p[2])) for p in sx.children(pts, "xy")] if pts else []
    if head == "circle":
        cx, cy, _ = sx.xy(g, "center")
        r = float(sx.value(g, "radius", 0))
        return [(cx - r, cy - r), (cx + r, cy + r)]
    if head == "arc":
        return [sx.xy(g, k)[:2] for k in ("start", "mid", "end") if sx.child(g, k)]
    return []


def _font_size(node):
    eff = sx.child(node, "effects")
    font = sx.child(eff, "font") if eff else None
    size = sx.child(font, "size") if font else None
    return float(size[1]) if size else 1.27


def _justify(node):
    eff = sx.child(node, "effects")
    j = sx.child(eff, "justify") if eff else None
    return [str(x) for x in j[1:]] if j else []


def _hidden(node):
    eff = sx.child(node, "effects")
    return sx.has_flag(node, "hide") or (eff is not None and sx.has_flag(eff, "hide"))


def field_box(text, x, y, size, vertical, hjust):
    """Box of a field or free text centred vertically on (x, y), justified along its own axis."""
    w, h = text_size(text, size)
    if vertical:
        w, h = h, w
        if hjust == "left":          # vertical text reads bottom-up: starts at the anchor
            return Box(x - w / 2, y - h, x + w / 2, y)
        if hjust == "right":
            return Box(x - w / 2, y, x + w / 2, y + h)
        return Box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)
    if hjust == "left":
        return Box(x, y - h / 2, x + w, y + h / 2)
    if hjust == "right":
        return Box(x - w, y - h / 2, x, y + h / 2)
    return Box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)


def label_box(kind, text, x, y, angle, size, shape=""):
    """Local labels sit just above (or left of) their wire; hierarchical and global labels start
    with a shape at the anchor and run away from it along `angle`."""
    w, h = text_size(text, size)
    a = int(round(angle)) % 360
    if kind == "label":
        off = 0.15 * size
        return {0: Box(x, y - off - h, x + w, y - off),
                180: Box(x - w, y - off - h, x, y - off),
                90: Box(x - off - h, y - w, x - off, y),
                270: Box(x - off - h, y, x - off, y + w)}[a]
    run = w + size * (1.0 if kind == "hierarchical_label" else 1.4)
    half = h * (0.5 if kind == "hierarchical_label" else 0.75)
    return {0: Box(x, y - half, x + run, y + half),
            180: Box(x - run, y - half, x, y + half),
            90: Box(x - half, y - run, x + half, y),
            270: Box(x - half, y, x + half, y + run)}[a]


# ---------------------------------------------------------------- readers
def _read_symbol(node, libs):
    lib_id = str(sx.value(node, "lib_id"))
    x, y, rot = sx.xy(node)
    mirror = sx.value(node, "mirror")
    unit = int(sx.value(node, "unit", 1))
    lib = libs.get(lib_id)
    tf = _transform((x, y), rot, mirror)
    props = {str(p[1]): p for p in sx.children(node, "property")}
    fields = {k: str(p[2]) for k, p in props.items()}
    pins, pts = [], []
    power = hidden_numbers = False
    if lib is not None:
        power = sx.child(lib, "power") is not None
        pn = sx.child(lib, "pin_numbers")
        hidden_numbers = pn is not None and sx.has_flag(pn, "hide")
        for sub in _unit_parts(lib, unit):
            for g in sub[1:]:
                if not isinstance(g, list):
                    continue
                if g[0] == "pin":
                    px, py, pa = sx.xy(g)
                    ln = float(sx.value(g, "length", 0))
                    ex = px + ln * math.cos(math.radians(pa))
                    ey = py + ln * math.sin(math.radians(pa))
                    pins.append(Pin(str(sx.child(g, "number")[1]), str(sx.child(g, "name")[1]), str(g[1]),
                                    tf((px, py)), tf((ex, ey))))
                else:
                    pts += [tf(p) for p in _graphic_points(g)]
    body = Box.around(pts) if pts else Box(x, y, x, y)
    vert_sym = int(round(rot)) % 180 == 90
    texts, shown = [], set()
    for name, p in props.items():
        if _hidden(p) or not fields[name] or name in ("Footprint", "Datasheet", "Description"):
            continue
        fx, fy, fa = sx.xy(p)
        vertical = (int(round(fa)) % 180 == 90) != vert_sym
        j = _justify(p)
        hj = "left" if "left" in j else "right" if "right" in j else "center"
        if not vertical and (int(round(rot)) % 360 == 180 or mirror == "y") and hj != "center":
            hj = "right" if hj == "left" else "left"   # KiCad keeps text upright and flips the justification
        shown.add(name)
        texts.append(Text("field", fields[name], field_box(fields[name], fx, fy, _font_size(p), vertical, hj),
                          owner=None, angle=90 if vertical else 0))
    sym = Symbol(lib_id, fields.get("Reference", ""), fields.get("Value", ""), (x, y), rot, fields, pins,
                 body, texts, sx.value(node, "in_bom", "yes") == "yes", power, fields.get("Footprint", ""),
                 shown, hidden_numbers)
    for t in texts:
        t.owner = sym
    return sym


def read_sheet(path):
    path = pathlib.Path(path)
    raw = path.read_text(encoding="utf-8")
    tree = sx.parse(raw)
    paper = sx.child(tree, "paper")
    size = PAPER.get(str(paper[1]), (297, 210)) if paper else (297, 210)
    if paper and str(paper[1]) == "User":
        size = (float(paper[2]), float(paper[3]))
    if paper and "portrait" in paper:
        size = (size[1], size[0])
    sf = SheetFile(path, size, raw=raw)
    libs = {str(s[1]): s for s in sx.children(sx.child(tree, "lib_symbols") or ["lib_symbols"], "symbol")}
    for node in sx.children(tree, "symbol"):
        sym = _read_symbol(node, libs)
        sf.symbols.append(sym)
        sf.texts += sym.texts
    for w in sx.children(tree, "wire"):
        pts = [(float(p[1]), float(p[2])) for p in sx.children(sx.child(w, "pts"), "xy")]
        sf.wires += list(zip(pts, pts[1:]))
    for kind in ("label", "global_label", "hierarchical_label"):
        for n in sx.children(tree, kind):
            x, y, a = sx.xy(n)
            lb = Label(kind, str(n[1]), (x, y), a, str(sx.value(n, "shape", "")))
            sf.labels.append(lb)
            sf.texts.append(Text(kind, lb.name, label_box(kind, lb.name, x, y, a, _font_size(n), lb.shape),
                                 owner=lb, angle=a))
    sf.junctions = [sx.xy(j)[:2] for j in sx.children(tree, "junction")]
    sf.no_connects = [sx.xy(j)[:2] for j in sx.children(tree, "no_connect")]
    for tb in sx.children(tree, "text_box"):
        x, y, _ = sx.xy(tb)
        w, h = (float(v) for v in sx.child(tb, "size")[1:3])
        sf.notes.append(str(tb[1]))
        sf.texts.append(Text("text_box", str(tb[1]), Box(x, y, x + w, y + h)))
    for tbl in sx.children(tree, "table"):                # a table is checked as one box, its outline
        cells = sx.children(sx.child(tbl, "cells"), "table_cell")
        boxes = []
        for c in cells:
            x, y, _ = sx.xy(c)
            w, h = (float(v) for v in sx.child(c, "size")[1:3])
            boxes.append(Box(x, y, x + w, y + h))
        if boxes:
            outline = Box(min(b.x1 for b in boxes), min(b.y1 for b in boxes), max(b.x2 for b in boxes),
                          max(b.y2 for b in boxes))
            sf.texts.append(Text("table", str(cells[0][1]), outline))
    for t in sx.children(tree, "text"):
        x, y, a = sx.xy(t)
        sf.notes.append(str(t[1]))
        j = _justify(t)
        hj = "left" if "left" in j else "right" if "right" in j else "center"
        lines = str(t[1]).split("\n")
        longest = max(lines, key=len)
        bx = field_box(longest, x, y, _font_size(t), int(round(a)) % 180 == 90, hj)
        sf.texts.append(Text("text", str(t[1]), Box(bx.x1, bx.y1, bx.x2, bx.y2 + (len(lines) - 1) * 1.6 * _font_size(t))))
    for s in sx.children(tree, "sheet"):
        x, y, _ = sx.xy(s)
        w, h = (float(v) for v in sx.child(s, "size")[1:3])
        props = {str(p[1]): p for p in sx.children(s, "property")}
        name = str(props["Sheetname"][2]) if "Sheetname" in props else ""
        file = str(props["Sheetfile"][2]) if "Sheetfile" in props else ""
        pins = []
        for p in sx.children(s, "pin"):
            px, py, pa = sx.xy(p)
            pins.append(SheetPin(str(p[1]), str(p[2]), (px, py), pa))
            size_ = _font_size(p)
            tw, th = text_size(str(p[1]), size_)
            inset = 0.5 * size_
            bx = (Box(px + inset, py - th / 2, px + inset + tw, py + th / 2) if int(pa) % 360 == 180
                  else Box(px - inset - tw, py - th / 2, px - inset, py + th / 2))
            sf.texts.append(Text("sheet_pin", str(p[1]), bx))
        custom = {k: str(p[2]) for k, p in props.items() if k not in ("Sheetname", "Sheetfile")}
        sheet = SheetSymbol(name, file, Box(x, y, x + w, y + h), pins, custom, str(sx.value(s, "uuid", "")))
        sf.sheets.append(sheet)
        for k, p in props.items():
            if _hidden(p) or not str(p[2]):
                continue
            fx, fy, fa = sx.xy(p)
            j = _justify(p)
            hj = "left" if "left" in j else "right" if "right" in j else "center"
            shown = f"{k}: {p[2]}" if k not in ("Sheetname", "Sheetfile") else str(p[2])
            if k == "Sheetfile":
                shown = f"File: {p[2]}"
            b = field_box(shown, fx, fy, _font_size(p), int(round(fa)) % 180 == 90, hj)
            if "bottom" in j:   # sheet fields hang from their anchor line
                b = Box(b.x1, fy - (b.y2 - b.y1), b.x2, fy)
            elif "top" in j:
                b = Box(b.x1, fy, b.x2, fy + (b.y2 - b.y1))
            sf.texts.append(Text("sheet_field", shown, b, owner=sheet))
    return sf


def _project_libs(d):
    t = d / "sym-lib-table"
    if not t.exists():
        return set()
    tree = sx.parse(t.read_text(encoding="utf-8"))
    return {str(sx.value(lib, "name")) for lib in sx.children(tree, "lib")}


def load(path):
    """Load a project from its .kicad_pro, its root .kicad_sch or its directory."""
    import json
    p = pathlib.Path(path)
    if p.is_dir():
        pros = sorted(p.glob("*.kicad_pro"))
        if not pros:
            raise FileNotFoundError(f"no .kicad_pro in {p}")
        p = pros[0]
    d, name = p.parent, p.stem
    pro = d / f"{name}.kicad_pro"
    settings = json.loads(pro.read_text(encoding="utf-8")) if pro.exists() else {}
    files = {}

    def get(fname):
        if fname not in files:
            files[fname] = read_sheet(d / fname)
        return files[fname]

    root = get(f"{name}.kicad_sch")
    instances = [Instance(root, "", "/", 0)]

    def walk(sf, path, depth, seen):
        for s in sf.sheets:
            if s.file in seen:
                raise ValueError(f"recursive sheet {s.file}")
            child = get(s.file)
            ipath = f"{path}{s.name}/"
            instances.append(Instance(child, s.name, ipath, depth + 1))
            walk(child, ipath, depth + 1, seen | {s.file})
    walk(root, "/", 0, {root.path.name})
    return Project(d, name, root, files, instances, settings, _project_libs(d))
