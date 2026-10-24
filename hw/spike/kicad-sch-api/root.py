"""Per-block code: root sheet (connectors + two sheet symbols) and project-level post-processing."""
import json
import re

import helpers as h
from helpers import Page, uid

FP_MF = "Connector_Molex:Molex_Micro-Fit_3.0_43650-0215_1x02_P3.00mm_Vertical"
FP_HDR = "Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical"

SH_W, SH_H = 24, 14
SHEETS = [  # instance name, position (grid), channel
    ("Power_Output_1", (80, 30), 1),
    ("Power_Output_2", (80, 80), 2),
]


def conn_text(p, part, ref, n):
    """Reference above, value below a connector body (pins are 2 grid apart)."""
    ys = [part.pin(i)[1] for i in range(1, n + 1)]
    cx = part.at[0]
    p.set_text(ref, "Reference", (cx, min(ys) - 2.5))
    p.set_text(ref, "Value", (cx, max(ys) + 2.5))


def build(project):
    p = Page("UpBox spike root", "root", project)
    s = p.sch
    p.sheet_uuids, p.pinpos = {}, {}
    for name, (x, y), ch in SHEETS:
        su = uid(f"sheet/{name}")
        p.sheet_uuids[name] = su
        s.add_sheet(name, "power_output.kicad_sch", (h.mm(x), h.mm(y)), (h.mm(SH_W), h.mm(SH_H)),
                    project_name=project, page_number=str(ch + 1), uuid=su)
        # kicad-sch-api: left-edge pins are measured from the BOTTOM, right-edge pins from the TOP
        for nm, typ, edge, row in (("IN", "input", "left", 2), ("DEN", "input", "left", 4),
                                   ("SENSE", "output", "right", 8), ("OUT", "output", "right", 2)):
            s.add_sheet_pin(su, nm, typ, edge, h.mm(row if edge == "right" else SH_H - row))
            p.pinpos[(name, nm)] = (x + SH_W if edge == "right" else x, y + row)

    # J4 MCU stand-in, pins on the right (rot 180): pin 1 is at the bottom
    j4 = p.part("Connector_Generic:Conn_01x07", "J4", "MCU", (20, 55), 180, FP_HDR, MPN="TBD", LCSC="TBD")
    conn_text(p, j4, "J4", 7)
    for i, n in enumerate(["GND", "PO2_SENSE", "PO2_DEN", "PO2_IN", "PO1_SENSE", "PO1_DEN", "PO1_IN"], 1):
        a = j4.pin(i)
        if n == "GND":
            p.part("power:GND", "#PWR101", "GND", (a[0] + 4, a[1] + 2), txt=None)
            p.wire(a, (a[0] + 4, a[1]), (a[0] + 4, a[1] + 2))
        else:
            p.wire(a, (a[0] + 4, a[1])); p.label(n, (a[0] + 4, a[1]))
    # J3 input power: +12V_IN above, GND below, a PWR_FLAG on each (ERC power_pin_not_driven)
    j3 = p.part("Connector_Generic:Conn_01x02", "J3", "12V IN", (20, 110), 180, FP_MF, MPN="TBD", LCSC="TBD")
    conn_text(p, j3, "J3", 2)
    a1, a2 = j3.pin(1), j3.pin(2)   # rot 180: pin 1 below pin 2
    p.part("power:+12V", "#PWR102", "+12V_IN", (a2[0] + 4, a2[1] - 3), txt=None)
    p.wire(a2, (a2[0] + 4, a2[1]), (a2[0] + 4, a2[1] - 3))
    p.part("power:GND", "#PWR103", "GND", (a1[0] + 4, a1[1] + 2), txt=None)
    p.wire(a1, (a1[0] + 4, a1[1]), (a1[0] + 4, a1[1] + 2))
    for ref, a in (("#FLG101", a2), ("#FLG102", a1)):
        p.part("power:PWR_FLAG", ref, "PWR_FLAG", (a[0] + 10, a[1]), txt="flag")
        p.wire(a, (a[0] + 10, a[1])); p.junction((a[0] + 4, a[1]))
    # sheet-pin stubs with matching local labels (labels carry the nets, no long wires)
    for name, _, ch in SHEETS:
        for nm in ("IN", "DEN"):
            a = p.pinpos[(name, nm)]
            p.wire(a, (a[0] - 8, a[1])); p.label(f"PO{ch}_{nm}", (a[0] - 8, a[1]), 180)
        a = p.pinpos[(name, "SENSE")]
        p.wire(a, (a[0] + 8, a[1])); p.label(f"PO{ch}_SENSE", (a[0] + 8, a[1]))
    # load connectors on OUT
    for name, _, ch in SHEETS:
        a = p.pinpos[(name, "OUT")]
        j = p.part("Connector_Generic:Conn_01x02", f"J{ch}", f"PO{ch} load", (a[0] + 28, a[1]), 0, FP_MF,
                   MPN="TBD", LCSC="TBD")
        p.set_text(f"J{ch}", "Reference", (a[0] + 28, a[1] - 2.5))
        p.set_text(f"J{ch}", "Value", (a[0] + 28, a[1] + 5))
        p.wire(a, j.pin(1)); p.label(f"PO{ch}_OUT", (a[0] + 8, a[1]))
        q = j.pin(2)
        p.part("power:GND", f"#PWR{ch + 103}", "GND", (q[0] - 4, q[1] + 2), txt=None)
        p.wire(q, (q[0] - 4, q[1]), (q[0] - 4, q[1] + 2))
    return p


def postprocess(out, project, ch, rt):
    root_uuid = rt.sch._data["uuid"]
    f = out / "power_output.kicad_sch"
    t = h.fix_labels(h.restyle(f.read_text(encoding="utf8"), ch), ch)

    def refmap(n):  # per-instance references: channel 2 = +10 (R, C), +1 (U, D), +20 (power symbols)
        def fn(ref):
            if n == 1:
                return ref
            pre, k = re.match(r"(#[A-Z]+|[A-Z]+)(\d+)$", ref).groups()
            return f"{pre}{int(k) + (1 if pre in ('U', 'D') else 20 if pre[0] == '#' else 10)}"
        return fn

    t = h.multi_instance(t, project, root_uuid, [(rt.sheet_uuids[n], refmap(c)) for n, _, c in SHEETS])
    f.write_text(t, encoding="utf8")

    f = out / f"{project}.kicad_sch"
    t = h.fix_labels(h.restyle(f.read_text(encoding="utf8"), rt), rt)
    for n, (x, y), c in SHEETS:
        t = h.sheet_fields(t, rt.sheet_uuids[n], {"Channel": (str(c), h.mm(x), h.mm(y + SH_H + 3))})
    f.write_text(t, encoding="utf8")


def write_project_files(out, project, libs):
    (out / f"{project}.kicad_pro").write_text(
        json.dumps({"meta": {"filename": f"{project}.kicad_pro", "version": 3}}, indent=2), encoding="utf8")
    (out / "sym-lib-table").write_text(
        '(sym_lib_table\n  (version 7)\n  (lib (name "UpBox_Parts")(type "KiCad")(uri "${KIPRJMOD}/UpBox_Parts.kicad_sym")(options "")(descr ""))\n)\n',
        encoding="utf8")
    (out / "UpBox_Parts.kicad_sym").write_text((libs / "UpBox_Parts.kicad_sym").read_text(encoding="utf8"), encoding="utf8")
