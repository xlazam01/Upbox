"""Writes small KiCad projects for the rule tests. `clean_design()` passes every rule; each test
breaks one thing. Library symbols are the real ones, cut from the spike output in tests/data."""
import json
import pathlib
import re
import uuid

DATA = pathlib.Path(__file__).parent / "data" / "spike"
ERC_OK = {k: "error" for k in ("four_way_junction", "endpoint_off_grid", "similar_labels",
                               "similar_label_and_power", "similar_power")}


def _lib_block(text, lib_id):
    i = text.index(f'\t\t(symbol "{lib_id}"\n')
    m = re.compile(r"\n\t\t\)\n").search(text, i)
    return text[i:m.end()]


def lib_symbols():
    po = (DATA / "power_output.kicad_sch").read_text(encoding="utf-8")
    rt = (DATA / "upbox_spike.kicad_sch").read_text(encoding="utf-8")
    out = {k: _lib_block(po, k) for k in ("Device:R", "Device:C", "power:+12V", "power:GND",
                                          "UpBox_Parts:BTS7008-1EPP")}
    out["Connector_Generic:Conn_01x02"] = _lib_block(rt, "Connector_Generic:Conn_01x02")
    return out


def q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def _uid():
    return str(uuid.uuid4())


def _effects(justify=None, hide=False):
    j = f"(justify {justify})" if justify else ""
    h = "(hide yes)" if hide else ""
    return f"(effects (font (size 1.27 1.27)) {j} {h})"


class Sheet:
    def __init__(self, title, paper="A4"):
        self.title, self.paper, self.items, self.libs = title, paper, [], set()

    def symbol(self, lib_id, ref, value, at, rot=0, fields=None, footprint="", text=None, in_bom=True):
        """text: {field: (x, y, angle, justify)}; fields: extra visible-or-hidden fields (hidden)."""
        self.libs.add(lib_id)
        text = text or {}
        props = []
        for name, val, hide in (("Reference", ref, ref.startswith("#")), ("Value", value, False),
                                ("Footprint", footprint, True)):
            x, y, a, j = text.get(name, (at[0], at[1], 0, None))
            props.append(f"(property {q(name)} {q(val)} (at {x} {y} {a}) {_effects(j, hide)})")
        for name, val in (fields or {}).items():
            props.append(f"(property {q(name)} {q(val)} (at {at[0]} {at[1]} 0) {_effects(None, True)})")
        self.items.append(f"(symbol (lib_id {q(lib_id)}) (at {at[0]} {at[1]} {rot}) (unit 1) "
                          f"(in_bom {'yes' if in_bom else 'no'}) (on_board yes) (uuid {q(_uid())}) {' '.join(props)})")

    def resistor(self, ref, at, value="4.7k", footprint="Resistor_SMD:R_0402_1005Metric", **f):
        """Horizontal resistor (rot 90): pins at x-3.81 and x+3.81, ref above, value below."""
        x, y = at
        fields = {"MPN": "RC0402FR-074K7L", "LCSC": "C25900"} | f
        self.symbol("Device:R", ref, value, at, 90, fields, footprint,
                    {"Reference": (x, y - 3.048, 270, None), "Value": (x, y + 3.048, 270, None)})
        return (x - 3.81, y), (x + 3.81, y)

    def cap(self, ref, at, value="100nF 50V", footprint="Capacitor_SMD:C_0402_1005Metric", **f):
        """Vertical capacitor: pins at y-3.81 and y+3.81, text to the right."""
        x, y = at
        fields = {"MPN": "CL05B104KB5NNNC", "LCSC": "C307331"} | f
        self.symbol("Device:C", ref, value, at, 0, fields, footprint,
                    {"Reference": (x + 2.54, y - 0.8, 0, "left"), "Value": (x + 2.54, y + 0.8, 0, "left")})
        return (x, y - 3.81), (x, y + 3.81)

    def power(self, value, at, ref):
        lib = "power:GND" if value.startswith("GND") else "power:+12V"
        dy = 5.08 if lib == "power:GND" else -5.08
        self.symbol(lib, ref, value, at, 0, text={"Value": (at[0], at[1] + dy, 0, None),
                                                   "Reference": (at[0], at[1], 0, None)})

    def wire(self, *pts):
        for a, b in zip(pts, pts[1:]):
            self.items.append(f"(wire (pts (xy {a[0]} {a[1]}) (xy {b[0]} {b[1]})) (stroke (width 0) (type default)) (uuid {q(_uid())}))")

    def junction(self, p):
        self.items.append(f"(junction (at {p[0]} {p[1]}) (diameter 0) (color 0 0 0 0) (uuid {q(_uid())}))")

    def label(self, name, p, angle=0, kind="label", shape="input"):
        just = {"label": "left bottom" if angle in (0, 90) else "right bottom"}.get(kind, "left" if angle == 0 else "right")
        sh = f"(shape {shape})" if kind != "label" else ""
        self.items.append(f"({kind} {q(name)} {sh} (at {p[0]} {p[1]} {angle}) {_effects(just)} (uuid {q(_uid())}))")

    def note(self, text, at=(12.7, 12.7), size=(142.24, 15.24)):
        self.items.append(f"(text_box {q(text)} (at {at[0]} {at[1]} 0) (size {size[0]} {size[1]}) "
                          f"(margins 0.9525 0.9525 0.9525 0.9525) (stroke (width 0) (type solid)) (fill (type none)) "
                          f"{_effects('left top')} (uuid {q(_uid())}))")

    def sheet(self, name, file, at, pins, fields=None, size=(30.48, 17.78)):
        """pins: [(name, type, edge, dy)] with edge 'left' or 'right'."""
        x, y = at
        w, h = size
        ps = []
        for n, t, edge, dy in pins:
            px, a = (x, 180) if edge == "left" else (x + w, 0)
            ps.append(f"(pin {q(n)} {t} (at {px} {y + dy} {a}) (uuid {q(_uid())}) {_effects('left' if a == 180 else 'right')})")
        fs = [f"(property \"Sheetname\" {q(name)} (at {x} {y - 0.71} 0) {_effects('left bottom')})",
              f"(property \"Sheetfile\" {q(file)} (at {x} {y + h + 0.68} 0) {_effects('left top')})"]
        for i, (k, v) in enumerate((fields or {}).items()):
            fs.append(f"(property {q(k)} {q(v)} (at {x} {y + h + 2.64 + 1.96 * i} 0) (show_name yes) {_effects('left top')})")
        self.items.append(f"(sheet (at {x} {y}) (size {w} {h}) (uuid {q(_uid())}) {' '.join(fs)} {' '.join(ps)})")

    def text(self, libs):
        body = "\n".join(libs[k] for k in sorted(self.libs))
        return (f'(kicad_sch (version 20250114) (generator "eeschema") (uuid {q(_uid())}) (paper {q(self.paper)})\n'
                f"(title_block (title {q(self.title)}))\n\t(lib_symbols\n{body}\t)\n" + "\n".join(self.items) + "\n)\n")


NOTE = """{title}
Purpose: test block.
Requirements: REQ-PWR-001
Status: DRAFT
Interface: {iface}
Key refs: BTS7008-1EPP DS Rev 1.11, Table 22 p51"""


def block_sheet(title="Block", note=True, iface="IN (in); OUT (out); +12V_IN, GND (system rails)"):
    """One switch channel: IN -> R1 -> U1 DEN, U1 OUT -> OUT, C1 decoupling VS."""
    s = Sheet(title)
    if note:
        s.note(NOTE.format(title=title, iface=iface))
    s.symbol("UpBox_Parts:BTS7008-1EPP", "U1", "BTS7008-1EPP", (127, 82.55), 0,
             {"MPN": "BTS7008-1EPP", "LCSC": "C534828"}, "Package_SO:Infineon_PG-TSDSO-14-22",
             {"Reference": (123.825, 75.565, 0, "right"), "Value": (129.54, 89.535, 0, "left")})
    s.power("+12V_IN", (127, 63.5), "#PWR01")
    s.wire((127, 63.5), (127, 74.93))
    c1, c2 = s.cap("C1", (139.7, 71.12))
    s.wire((127, 67.31), c1)
    s.junction((127, 67.31))
    s.power("GND", c2, "#PWR02")
    s.power("GND", (127, 90.17), "#PWR03")
    s.label("IN", (101.6, 82.55), 180, kind="hierarchical_label", shape="input")
    r1, r2 = s.resistor("R1", (110.49, 82.55))
    s.wire((101.6, 82.55), r1)
    s.wire(r2, (119.38, 82.55))
    s.wire((134.62, 82.55), (160.02, 82.55))
    s.label("OUT", (160.02, 82.55), 0, kind="hierarchical_label", shape="output")
    return s


def root_sheet(names=("Block_1", "Block_2"), file="block.kicad_sch", note=True, fields=True):
    s = Sheet("Root")
    if note:
        s.note(NOTE.format(title="Root", iface="-"))
    for i, name in enumerate(names):
        y = 38.1 + 63.5 * i
        s.sheet(name, file, (101.6, y), [("IN", "input", "left", 2.54), ("OUT", "output", "right", 2.54)],
                {"Channel": str(i + 1)} if fields else None)
        s.wire((93.98, y + 2.54), (101.6, y + 2.54))
        s.label(f"B{i + 1}_IN", (93.98, y + 2.54), 180)
        s.wire((132.08, y + 2.54), (139.7, y + 2.54))
        s.label(f"B{i + 1}_OUT", (139.7, y + 2.54), 0)
    return s


class Design:
    def __init__(self):
        self.root = root_sheet()
        self.sheets = {"block.kicad_sch": block_sheet()}
        self.erc = dict(ERC_OK)
        self.name = "t"

    def write(self, d):
        d = pathlib.Path(d)
        libs = lib_symbols()
        (d / f"{self.name}.kicad_sch").write_text(self.root.text(libs), encoding="utf-8")
        for f, s in self.sheets.items():
            (d / f).write_text(s.text(libs), encoding="utf-8")
        (d / f"{self.name}.kicad_pro").write_text(
            json.dumps({"meta": {"version": 3}, "erc": {"rule_severities": self.erc}}), encoding="utf-8")
        req = d / "req"
        req.mkdir(exist_ok=True)
        (req / "REQ-PWR.md").write_text("REQ-PWR-001 a requirement\n", encoding="utf-8")
        return d


def clean_design():
    return Design()
