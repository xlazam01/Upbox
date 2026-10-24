"""Thin helper layer over kicad-sch-api: explicit grid placement, own pin math,
deterministic UUIDs, KiCad 10 symdir -> .kicad_sym adapter, and the post-processing
that kicad-sch-api cannot do (multi-instance paths, sheet fields, property text)."""
import math
import pathlib
import re
import uuid as _uuid

import kicad_sch_api as ksa
from kicad_sch_api.library.cache import get_symbol_cache

G = 1.27  # 50 mil grid in mm
KICAD = pathlib.Path("C:/Program Files/KiCad/10.0")
SYMDIR = KICAD / "share/kicad/symbols"
NS = _uuid.UUID("0b0b0b0b-0000-4000-8000-00000000cafe")


def mm(g):
    return round(g * G, 4)


# ---------------------------------------------------------------- determinism
class DetUUID:
    """Replace uuid4 by a counter-based uuid5 so regenerating is byte-identical."""

    def __init__(self, seed):
        self.seed, self.n = seed, 0
        _uuid.uuid4 = self

    def __call__(self):
        self.n += 1
        return _uuid.uuid5(NS, f"{self.seed}/{self.n}")


def uid(seed):
    return str(_uuid.uuid5(NS, seed))


# ---------------------------------------------------------------- libraries
def build_libs(out, wanted, renames=None):
    """KiCad 10 stores stock libs as <Lib>.kicad_symdir/<Sym>.kicad_sym (one symbol per file).
    kicad-sch-api only reads <Lib>.kicad_sym, so merge the wanted symbols into one file per lib."""
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    renames = renames or {}
    for lib, syms in wanted.items():
        body = []
        for src, s in syms:
            t = (SYMDIR / f"{src}.kicad_symdir" / f"{s}.kicad_sym").read_text(encoding="utf8")
            b = t[t.index("\t(symbol "):t.rindex(")")].rstrip() + "\n"
            body.append(b)
        (out / f"{lib}.kicad_sym").write_text(
            '(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "upbox_spike")\n' + "".join(body) + ")\n",
            encoding="utf8")
    for lib, (old, new) in renames.items():  # option 2 of SCH-PRT-01: renamed std symbol
        t = re.sub(re.escape(old) + r'(?=["_])', new, (out / f"{lib}.kicad_sym").read_text(encoding="utf8"))
        (out / f"{lib}.kicad_sym").write_text(t, encoding="utf8")
    cache = get_symbol_cache()
    for f in sorted(out.glob("*.kicad_sym")):
        cache.add_library_path(str(f))


# ---------------------------------------------------------------- placement
class Part:
    def __init__(self, comp, at, rot):
        self.comp, self.at, self.rot = comp, at, rot

    def pin(self, n):
        """World position (grid units) of pin n. KiCad symbols are y-up, sheets y-down."""
        for p in self.comp.pins:
            if str(p.number) == str(n):
                lx, ly = p.position.x / G, -p.position.y / G
                a = math.radians(self.rot)
                x = lx * math.cos(a) + ly * math.sin(a)
                y = -lx * math.sin(a) + ly * math.cos(a)
                return (round(self.at[0] + x), round(self.at[1] + y))
        raise KeyError(n)


class Page:
    def __init__(self, name, seed, project, offset=(0, 0)):
        DetUUID(seed)
        self.sch = ksa.create_schematic(project)
        self.sch._data.setdefault("title_block", {})["title"] = name
        self.name, self.o = name, offset
        self.styles = {}  # ref -> {field: (x_mm, y_mm, justify|None, hidden)}
        self.rots, self.hl = {}, {}  # ref -> symbol rotation; hier. label name -> shape

    def cv(self, p):
        return (mm(p[0] + self.o[0]), mm(p[1] + self.o[1]))

    def part(self, lib_id, ref, value, at, rot=0, footprint=None, txt="auto", **fields):
        """txt: 'auto' (beside a vertical part / above+below a horizontal one), 'flag' (hide text),
        None (keep library placement) or {field: (dx_grid, dy_grid, justify)} relative to `at`."""
        c = self.sch.components.add(lib_id, ref, value, position=self.cv(at), rotation=rot,
                                    footprint=footprint, **fields)
        part = Part(c, at, rot)
        st = {f: (None, None, None, True) for f in fields}  # custom fields (MPN, LCSC, ...) hidden
        if txt == "auto" and len(c.pins) == 2:
            (x1, y1), (x2, y2) = part.pin(1), part.pin(2)
            if x1 == x2:   # vertical: text to the right
                tx = (2.5 if lib_id.endswith(":C") or "Zener" in lib_id else 2.0)
                txt = {"Reference": (tx, -0.8, "left"), "Value": (tx, 0.8, "left")}
            else:          # horizontal: ref above, value below
                txt = {"Reference": (0, -2.4, None), "Value": (0, 2.4, None)}
        if txt == "flag":
            st.update({"Reference": (None, None, None, True), "Value": (None, None, None, True)})
        elif isinstance(txt, dict):
            for f, (dx, dy, j) in txt.items():
                st[f] = (*self.cv((at[0] + dx, at[1] + dy)), j, False)
        self.styles[ref] = st
        self.rots[ref] = rot
        return part

    def set_text(self, ref, field, at, just=None):
        self.styles[ref][field] = (*self.cv(at), just, False)

    def wire(self, *pts):
        for a, b in zip(pts, pts[1:]):
            if a != b:
                self.sch.add_wire(self.cv(a), self.cv(b))

    def junction(self, p):
        self.sch.junctions.add(self.cv(p))

    def nc(self, p):
        self.sch.no_connects.add(self.cv(p))

    def label(self, text, p, rot=0):
        self.sch.add_label(text, self.cv(p), rotation=rot)

    def hlabel(self, text, p, shape, rot=0):
        self.sch.add_hierarchical_label(text, self.cv(p), shape=shape, rotation=rot)
        self.hl[text] = (shape, rot)  # lib drops shape and rotation on write; fixed in fix_labels()

    def note(self, text, at, size):
        self.sch.add_text_box(text, self.cv(at), (mm(size[0]), mm(size[1])),
                              font_size=1.27, margins=(0.9525, 0.9525, 0.9525, 0.9525))


# ---------------------------------------------------------------- post-processing
def multi_instance(text, project, root_uuid, instances):
    """kicad-sch-api writes one instance path (the file's own uuid) per symbol.
    A child sheet used N times needs one path per parent sheet symbol, each with its own reference.
    instances: list of (sheet_uuid, ref_fn)."""
    pat = re.compile(r'\(path "/[0-9a-f-]+"\s*\(reference "([^"]+)"\)\s*\(unit (\d+)\)\s*\)', re.S)

    def rep(m):
        ref, unit = m.group(1), m.group(2)
        return "\n".join(
            f'(path "/{root_uuid}/{su}"\n\t\t\t\t\t(reference "{fn(ref)}")\n\t\t\t\t\t(unit {unit})\n\t\t\t\t)'
            for su, fn in instances)

    return pat.sub(rep, text)


def sheet_fields(text, sheet_uuid, fields):
    """Add custom sheet fields (SCH-NOT-06) after the Sheetfile property of one sheet symbol."""
    i = text.index(f'(uuid "{sheet_uuid}")')
    j = text.index('(property "Sheetfile"', i)
    k = text.index("\n\t\t(instances", j)
    add = ""
    for name, (val, x, y) in fields.items():
        add += (f'\n\t\t(property "{name}" "{val}"\n\t\t\t(at {x} {y} 0)\n\t\t\t(show_name yes)\n\t\t\t(do_not_autoplace yes)\n\t\t\t(effects\n\t\t\t\t(font\n'
                f'\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t\t(justify left top)\n\t\t\t)\n\t\t)')
    return text[:k] + add + text[k:]


_PROP = re.compile(r'\(property "([^"]+)" "((?:[^"\\]|\\.)*)"\n\t\t\t\(at ([^)]*)\)\n\t\t\t\(effects\n.*?\n\t\t\t\)\n\t\t\)', re.S)


def restyle(text, page):
    """kicad-sch-api puts every field at the part origin, visible. Re-place Reference/Value text and
    hide custom fields according to page.styles (text positions are not on any grid)."""
    cut = text.index("\n\t(symbol\n\t\t(lib_id")
    out = []
    for blk in re.split(r'(?=\n\t\(symbol\n\t\t\(lib_id)', text[cut:]):
        m = re.search(r'\(property "Reference" "([^"]+)"', blk)
        st = page.styles.get(m.group(1)) if m else None
        if st:
            def rep(pm):
                name, val, at = pm.group(1), pm.group(2), pm.group(3)
                if name not in st:
                    return pm.group(0)
                x, y, just, hide = st[name]
                if x is not None:
                    at = f"{x} {y}"
                else:
                    at = " ".join(at.split()[:2])
                j = f"\n\t\t\t\t(justify {just})" if just else ""
                hd = "\n\t\t\t\t(hide yes)" if hide else ""
                # field angle in the file is relative to the symbol; KiCad draws 180 upright by itself
                ang = {0: 0, 90: 270, 180: 0, 270: 90}[page.rots[m.group(1)]]
                return (f'(property "{name}" "{val}"\n\t\t\t(at {at} {ang})\n\t\t\t(effects\n\t\t\t\t(font\n'
                        f'\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t){j}{hd}\n\t\t\t)\n\t\t)')
            blk = _PROP.sub(rep, blk)
        out.append(blk)
    return text[:cut] + "".join(out)


_HL = re.compile(r'\(hierarchical_label "([^"]+)"\n\t\t\(shape \w+\)\n\t\t\(at (\S+) (\S+) [^)]*\)\n\t\t\(effects\n\t\t\t\(font\n\t\t\t\t\(size 1.27 1.27\)\n\t\t\t\)\n\t\t\t\(justify [a-z ]+\)\n\t\t\)')
_LB = re.compile(r'(\(label "[^"]+"\n\t\t\(at \S+ \S+ 180\)\n\t\t\(effects\n\t\t\t\(font\n\t\t\t\t\(size 1.27 1.27\)\n\t\t\t\)\n\t\t\t\(justify )left bottom')


def fix_labels(text, page):
    """kicad-sch-api ignores shape/rotation of hierarchical labels and never mirrors the justification
    of rotated labels. Rewrite them so the text sits away from the wire."""
    def hl(m):
        shape, rot = page.hl[m.group(1)]
        j = "right" if rot == 180 else "left"
        return (f'(hierarchical_label "{m.group(1)}"\n\t\t(shape {shape})\n\t\t(at {m.group(2)} {m.group(3)} {rot})\n'
                f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1.27 1.27)\n\t\t\t)\n\t\t\t(justify {j})\n\t\t)')
    return _LB.sub(r"\1right bottom", _HL.sub(hl, text))
