"""Writes a hierarchical KiCad 10 project from Pages: one .kicad_sch per Page, however often it is used.

A sheet file used N times carries N instance paths on every symbol, each with its own reference.
References: block code numbers each sheet locally (R1, C1, #PWR1); the root keeps them as written and
every other sheet instance becomes page x 100 + n (R1 on page 3 is R301). UUIDs are derived from content
names, so regenerating is byte-identical and a small edit gives a small diff."""
import json
import os
import pathlib
import re
import uuid as _uuid

from . import sexpr as sx
from .page import _FIELD_ANGLE, mm
from .sexpr import Str

FORMAT = 20260306  # KiCad 10.0 schematic file version
_NS = _uuid.UUID("5c4e1b0a-7f3d-4e2a-9b61-0d2c3a4b5e6f")
ERC_ERRORS = ("four_way_junction", "endpoint_off_grid", "similar_labels", "similar_label_and_power",
              "similar_power")  # SCH-STD-01


def _uid(*key):
    return Str(_uuid.uuid5(_NS, "/".join(str(k) for k in key)))


def _font(justify=None, size=1.27):
    eff = ["effects", ["font", ["size", size, size]]]
    if justify:
        eff.append(["justify", *justify.split()])
    return eff


def _prop(name, val, x, y, angle, justify=None, hide=False, show_name=False, autoplace=True):
    node = ["property", Str(name), Str(val), ["at", x, y, angle]]
    if hide:
        node.append(["hide", "yes"])
    node += [["show_name", "yes" if show_name else "no"], ["do_not_autoplace", "no" if autoplace else "yes"],
             _font(justify)]
    return node


class Instance:
    def __init__(self, page, path, number, parent_sheet=None):
        self.page, self.path, self.number, self.parent_sheet = page, path, number, parent_sheet

    @property
    def path_str(self):
        return "/" + "/".join(self.path)


class Project:
    def __init__(self, name, root, text_variables=None):
        self.name, self.root = name, root
        self.text_variables = {"REVISION": "0", "ISSUE_DATE": "", **(text_variables or {})}
        self.root_uuid = _uid(name, "root")
        self.instances = []
        self._walk(root, (self.root_uuid,), None)
        self.pages = list({i.page.stem: i.page for i in self.instances}.values())
        stems = {}
        for i in self.instances:
            if stems.setdefault(i.page.stem, i.page) is not i.page:
                raise ValueError(f"two different Pages share the file name {i.page.stem}")

    def _walk(self, page, path, sheet):
        self.instances.append(Instance(page, path, len(self.instances) + 1, sheet))
        for s in page.sheets:
            self._walk(s.child, path + (self.sheet_uuid(page, s),), s)

    def sheet_uuid(self, page, sheet):
        return _uid(page.stem, "sheet", sheet.name)

    def file_uuid(self, page):
        return self.root_uuid if page is self.root else _uid(self.name, page.stem)

    def reference(self, inst, ref):
        if inst.page is self.root:
            return ref
        pre, n = re.fullmatch(r"(#?[A-Z]+)(\d+)", ref).groups()
        if not 0 < int(n) < 100:
            raise ValueError(f"{inst.page.stem}: local reference {ref} must be numbered 1-99")
        return f"{pre}{inst.number * 100 + int(n)}"

    # ------------------------------------------------------------ writing
    def write(self, out_dir):
        out = pathlib.Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        refs = {}
        for inst in self.instances:
            for p in inst.page.parts:
                r = self.reference(inst, p.ref)
                if r in refs:
                    raise ValueError(f"reference {r} used twice ({refs[r]} and {inst.path_str})")
                refs[r] = inst.path_str
        for page in self.pages:
            text = sx.dump(self._sheet_file(page)) + "\n"
            (out / f"{self._file_name(page)}").write_text(text, encoding="utf-8", newline="\n")
        pro = out / f"{self.name}.kicad_pro"
        old = json.loads(pro.read_text(encoding="utf-8")) if pro.exists() else {}
        pro.write_text(self._project_file(old), encoding="utf-8", newline="\n")
        for name, kind, ext, key in (("sym-lib-table", "sym_lib_table", "kicad_symdir", lambda p: p.symbol.lib_id),
                                     ("fp-lib-table", "fp_lib_table", "pretty", lambda p: p.footprint)):
            table = self._lib_table(out, kind, ext, key)
            if table:
                (out / name).write_text(table, encoding="utf-8", newline="\n")

    def _lib_table(self, out, kind, ext, key):
        """The project libraries (`hw/lib/<Lib>.<ext>`, SCH-PRT-01 option 3) the pages use, relative to the project
        directory: symbol libraries by the parts' lib_id, footprint libraries by their footprint field."""
        libs = {}
        for page in self.pages:
            for p in page.parts:
                lib = key(p).split(":", 1)[0]
                d = page.library.project_lib(lib, ext) if ":" in key(p) else None
                if d:
                    try:
                        libs[lib] = "${KIPRJMOD}/" + pathlib.Path(os.path.relpath(d.resolve(), out.resolve())).as_posix()
                    except ValueError:  # another drive (Windows): only outside the repo, e.g. a test's temp dir
                        libs[lib] = d.resolve().as_posix()
        if not libs:
            return ""
        rows = [["lib", ["name", Str(n)], ["type", Str("KiCad")], ["uri", Str(libs[n])],
                 ["options", Str("")], ["descr", Str("UpBox project library")]] for n in sorted(libs)]
        return sx.dump([kind, ["version", 7], *rows]) + "\n"

    def _file_name(self, page):
        return f"{self.name}.kicad_sch" if page is self.root else f"{page.stem}.kicad_sch"

    def _sheet_file(self, page):
        insts = [i for i in self.instances if i.page is page]
        stem = page.stem
        node = ["kicad_sch", ["version", FORMAT], ["generator", Str("upbox_schgen")],
                ["generator_version", Str("10.0")], ["uuid", self.file_uuid(page)], ["paper", Str(page.paper)],
                ["title_block", ["title", Str(page.title)], ["date", Str("${ISSUE_DATE}")],
                 ["rev", Str("${REVISION}")]]]
        libs = {p.symbol.lib_id: p.symbol.node for p in page.parts}
        node.append(["lib_symbols", *[libs[k] for k in sorted(libs)]])
        boxes = [(t, (mm(a[0]), mm(a[1])), (mm(z[0]), mm(z[1])), f) for t, a, z, f in page.notes] + page.mm_notes
        for i, (text, at, size, font) in enumerate(boxes):
            m = round(0.75 * font, 4)
            node.append(["text_box", Str(text), ["exclude_from_sim", "no"], ["at", *at, 0], ["size", *size],
                         ["margins", m, m, m, m], ["stroke", ["width", 0], ["type", "solid"]], ["fill", ["type", "none"]],
                         _font("left top", font), ["uuid", _uid(stem, "note", i)]])
        for text, at, font in page.texts:
            node.append(["text", Str(text), ["exclude_from_sim", "no"], ["at", *at, 0],
                         ["effects", ["font", ["size", font, font], ["thickness", round(font / 5, 4)], ["bold", "yes"]],
                          ["justify", "left", "top"]], ["uuid", _uid(stem, "text", text)]])
        for t, ((x, y), widths, heights, cells, font) in enumerate(page.tables):
            node.append(self._table(stem, t, x, y, widths, heights, cells, font))
        for p in sorted(set(page.junctions)):
            node.append(["junction", ["at", mm(p[0]), mm(p[1])], ["diameter", 0], ["color", 0, 0, 0, 0],
                         ["uuid", _uid(stem, "junction", *p)]])
        for p in sorted(set(page.no_connects)):
            node.append(["no_connect", ["at", mm(p[0]), mm(p[1])], ["uuid", _uid(stem, "nc", *p)]])
        seen = set()
        for a, b in page.wires:
            key = tuple(sorted((a, b)))
            if key in seen:
                raise ValueError(f"{stem}: wire {a} -> {b} drawn twice")
            seen.add(key)
            node.append(["wire", ["pts", ["xy", mm(a[0]), mm(a[1])], ["xy", mm(b[0]), mm(b[1])]],
                         ["stroke", ["width", 0], ["type", "default"]], ["uuid", _uid(stem, "wire", *key)]])
        for text, p, rot in page.labels:
            node.append(["label", Str(text), ["at", mm(p[0]), mm(p[1]), rot],
                         _font("right bottom" if rot == 180 else "left bottom"),
                         ["uuid", _uid(stem, "label", text, *p)]])
        for text, p, shape, rot in page.hlabels:
            node.append(["hierarchical_label", Str(text), ["shape", shape], ["at", mm(p[0]), mm(p[1]), rot],
                         _font("right" if rot == 180 else "left"), ["uuid", _uid(stem, "hlabel", text)]])
        for p in page.parts:
            node.append(self._symbol(p, insts))
        for s in page.sheets:
            node.append(self._sheet(page, s, insts))
        node.append(["sheet_instances", ["path", Str("/"), ["page", Str("1")]]])
        node.append(["embedded_fonts", "no"])
        return node

    @staticmethod
    def _table(stem, t, x, y, widths, heights, cells, font):
        """A KiCad table: header row on top, one cell per text, positions in mm."""
        m = round(0.75 * font, 4)
        line = ["stroke", ["width", 0], ["type", "solid"]]
        out = []
        cy = y
        for r, (h, row) in enumerate(zip(heights, cells)):
            cx = x
            for c, (w, text) in enumerate(zip(widths, row)):
                out.append(["table_cell", Str(text), ["exclude_from_sim", "no"], ["at", round(cx, 4), round(cy, 4), 0],
                            ["size", round(w, 4), round(h, 4)], ["margins", m, m, m, m], ["span", 1, 1],
                            ["fill", ["type", "none"]], _font("left top", font), ["uuid", _uid(stem, "table", t, r, c)]])
                cx += w
            cy += h
        return ["table", ["column_count", len(widths)], ["border", ["external", "yes"], ["header", "yes"], line],
                ["separators", ["rows", "yes"], ["cols", "yes"], line],
                ["column_widths", *[round(w, 4) for w in widths]], ["row_heights", *[round(h, 4) for h in heights]],
                ["cells", *out]]

    def _symbol(self, p, insts):
        x, y = mm(p.at[0]), mm(p.at[1])
        node = ["symbol", ["lib_id", Str(p.symbol.lib_id)], ["at", x, y, p.rot]]
        if p.mirror:
            node.append(["mirror", p.mirror])
        uid = _uid(p.page.stem, "symbol", p.ref)
        node += [["unit", p.unit], ["body_style", 1], ["exclude_from_sim", "no"], ["in_bom", "yes" if p.in_bom else "no"],
                 ["on_board", "yes"], ["in_pos_files", "yes" if p.in_bom else "no"], ["dnp", "yes" if p.dnp else "no"],
                 ["uuid", uid]]
        lib = {c[1]: c for c in sx.children(p.symbol.node, "property")}
        vals = {"Reference": p.ref, "Value": p.value, "Footprint": p.footprint,
                "Datasheet": lib["Datasheet"][2] if "Datasheet" in lib else "",
                "Description": lib["Description"][2] if "Description" in lib else ""}
        custom = {}
        for k, v in p.fields.items():
            (vals if k in ("Datasheet", "Description") else custom)[k] = v
        angle = _FIELD_ANGLE[p.rot]
        for name, val in [*vals.items(), *custom.items()]:
            if p.lib_text and name in lib:
                fx, fy = self._lib_field_pos(p, lib[name])
                hide = name in ("Footprint", "Datasheet", "Description") or _hidden(lib[name])
                node.append(_prop(name, val, fx, fy, angle, hide=hide))
            elif name in p.text:
                tx, ty, j = p.text[name]
                node.append(_prop(name, val, mm(tx), mm(ty), angle, justify=j))
            else:
                node.append(_prop(name, val, x, y, angle, hide=True))
        for n, _, _ in p.symbol.pins(p.unit):
            node.append(["pin", Str(n), ["uuid", _uid(uid, "pin", n)]])
        paths = [["path", Str(i.path_str), ["reference", Str(self.reference(i, p.ref))], ["unit", p.unit]]
                 for i in insts]
        node.append(["instances", ["project", Str(self.name), *paths]])
        return node

    def _lib_field_pos(self, p, prop):
        at = sx.child(prop, "at")
        gx, gy = p.to_sheet(float(at[1]), float(at[2]))
        return mm(gx), mm(gy)

    def _sheet(self, page, s, insts):
        x, y, w, h = (mm(v) for v in (*s.at, *s.size))
        su = self.sheet_uuid(page, s)
        node = ["sheet", ["at", x, y], ["size", w, h], ["exclude_from_sim", "no"], ["in_bom", "yes"],
                ["on_board", "yes"], ["dnp", "no"], ["fields_autoplaced", "yes"],
                ["stroke", ["width", 0.1524], ["type", "solid"]], ["fill", ["color", 0, 0, 0, 0]], ["uuid", su],
                _prop("Sheetname", s.name, x, round(y - 0.7116, 4), 0, justify="left bottom"),
                _prop("Sheetfile", self._file_name(s.child), x, round(y + h + 0.5846, 4), 0,
                      justify="left top")]
        for i, (name, (val, pos)) in enumerate(s.fields.items()):
            fx, fy = (mm(pos[0]), mm(pos[1])) if pos else (x, round(y + h + mm(2 + 1.5 * i), 4))
            node.append(_prop(name, val, fx, fy, 0, justify="left top", show_name=True, autoplace=False))
        for pname, (shape, side, row) in s.pins.items():
            px, py = s.pin(pname)
            node.append(["pin", Str(pname), shape, ["at", mm(px), mm(py), 180 if side == "left" else 0],
                         ["uuid", _uid(su, "pin", pname)], _font(side)])
        child_page = {i.path: i.number for i in self.instances if i.parent_sheet is s}
        paths = [["path", Str(i.path_str), ["page", Str(str(child_page[i.path + (su,)]))]] for i in insts]
        node.append(["instances", ["project", Str(self.name), *paths]])
        return node

    def _project_file(self, old=None):
        """The project file. What the generator does not own (board setup and net classes saved by KiCad) is kept
        from the existing file `old`; ERC severities and exclusions, meta and text variables are rewritten."""
        erc = {k: v for k, v in (old or {}).get("erc", {}).items() if k != "erc_exclusions"}
        erc["rule_severities"] = {**erc.get("rule_severities", {}), **{k: "error" for k in ERC_ERRORS}}
        exclusions = self._erc_exclusions()
        if exclusions:
            erc["erc_exclusions"] = exclusions
        pro = {**(old or {}), "erc": erc, "meta": {"filename": f"{self.name}.kicad_pro", "version": 3},
               "text_variables": self.text_variables}
        return json.dumps(pro, indent=2) + "\n"

    def _erc_exclusions(self):
        """ERC exclusions for what KiCad flags on a root made of sheets, though the netlist is right:
        - label_dangling: a root label whose net on the root reaches no symbol pin, only sheet pins. It must reach at
          least two sheet pins, so a really dangling label still fails the build.
        - isolated_pin_label: a root label whose whole net has one pin, because the other side is a placeholder
          sheet. Anywhere else one pin is a design error and fails the build.
        - label_dangling inside placeholder sheets: their labels have no circuit yet."""
        root = self.root
        sheet_pins = [(s, n, s.pin(n)) for s in root.sheets for n in s.pins]
        pins = [p.pin(n) for p in root.parts for n, _, _ in p.symbol.pins(p.unit)]
        nets = _page_nets(root)
        out = []
        for text, p, _ in root.labels:
            grp = nets.find(p)
            n_root = sum(nets.find(q) == grp for q in pins)
            mine = [(s, n) for s, n, q in sheet_pins if nets.find(q) == grp]
            if n_root == 0:
                if len(mine) < 2:
                    raise ValueError(f"root label {text} at {p} reaches {len(mine)} sheet pin(s) and no symbol pin")
                out.append(self._exclusion("label_dangling", root.stem, "label", text, p))
            total = n_root + sum(_pins_behind(s.child, n) for s, n in mine)
            if total == 1:
                if not any(s.child.placeholder for s, _ in mine):
                    raise ValueError(f"root label {text} at {p}: its net has a single pin")
                out.append(self._exclusion("isolated_pin_label", root.stem, "label", text, p))
                for s, n in mine:                                     # and the real sheet's own label on that net
                    if not s.child.placeholder:
                        path = f"/{self.root_uuid}/{self.sheet_uuid(root, s)}"
                        out += [self._exclusion("isolated_pin_label", s.child.stem, "hlabel", t, q, path)
                                for t, q, _, _ in s.child.hlabels if t == n]
        for inst in self.instances:                                   # placeholder sheets: interface only, no circuit
            if inst.page.placeholder:
                for text, p, _, _ in inst.page.hlabels:
                    out.append(self._exclusion("label_dangling", inst.page.stem, "hlabel", text, p, inst.path_str))
        return sorted(set(out))

    def _exclusion(self, kind, stem, item, text, p, path=None):
        uid = _uid(stem, item, text, *p) if item == "label" else _uid(stem, item, text)
        return (f"{kind}|{round(mm(p[0]) * 10000)}|{round(mm(p[1]) * 10000)}|{uid}|"
                f"00000000-0000-0000-0000-000000000000|{path or '/' + self.root_uuid}/||")


_NETS = {}


def _page_nets(page):
    """The page's wire nets, with every pin, sheet pin and label on them; same-name labels joined."""
    key = (id(page), len(page.wires), len(page.parts), len(page.labels))
    if key not in _NETS:
        _NETS[key] = _build_nets(page)
    return _NETS[key]


def _build_nets(page):
    nets = _Nets(page.wires)
    pts = [p.pin(n) for p in page.parts for n, _, _ in p.symbol.pins(p.unit)]
    pts += [s.pin(n) for s in page.sheets for n in s.pins] + [p for _, p, _ in page.labels]
    pts += [p for _, p, _, _ in page.hlabels]
    for pt in pts:
        nets.add(pt)
    by_name = {}
    for text, p, *_ in page.labels + page.hlabels:
        by_name.setdefault(text, []).append(p)
    for ps in by_name.values():
        for p in ps[1:]:
            nets.union(ps[0], p)
    return nets


def _pins_behind(page, label):
    """Symbol pins (power symbols included) a sheet pin reaches inside its child page, through nested sheets too."""
    nets = _page_nets(page)
    starts = [p for text, p, _, _ in page.hlabels if text == label]
    if not starts:
        return 0
    grp = nets.find(starts[0])
    n = sum(nets.find(p.pin(k)) == grp for p in page.parts for k, _, _ in p.symbol.pins(p.unit))
    return n + sum(_pins_behind(s.child, k) for s in page.sheets for k in s.pins if nets.find(s.pin(k)) == grp)


class _Nets:
    """Union-find over grid points joined by wires: a point on a wire (end or interior) belongs to that wire."""

    def __init__(self, wires):
        self.parent, self.wires = {}, [tuple(sorted(w)) for w in wires]
        for a, b in self.wires:
            self.union(a, b)
        for a, b in self.wires:                                       # a wire end on another wire is a T
            for c, d in self.wires:
                for e in (a, b):
                    if _on(e, c, d):
                        self.union(e, c)

    def add(self, p):
        self.find(p)
        for a, b in self.wires:
            if _on(p, a, b):
                self.union(p, a)

    def find(self, p):
        self.parent.setdefault(p, p)
        while self.parent[p] != p:
            self.parent[p] = self.parent[self.parent[p]]
            p = self.parent[p]
        return p

    def union(self, a, b):
        self.parent[self.find(a)] = self.find(b)


def _on(p, a, b):
    return min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1]) and (
        a[0] == b[0] == p[0] or a[1] == b[1] == p[1])


def _hidden(prop):
    return sx.child(prop, "hide") is not None or any(
        c == "hide" or (isinstance(c, list) and c[0] == "hide") for c in (sx.child(prop, "effects") or [])[1:])
