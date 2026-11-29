"""#236: compress the Flat Panel parts into one area above the eFuse and J13 (run with KiCad's python).

  python fp236_compress.py BOARD

The sink (BCP56, amplifier, setpoint divider, CDEC/RSUP, REN) moves 20.8 mm down and 1 mm right as one rigid group with its
internal tracks and vias, onto the free area above U902; the collector copper moves with it and the B.Cu Light+ zone
becomes one block under the sink plus the run to J13.3 (about the same collector area as before). The servo clamp
(R914, R915, D903, RSC) moves 6 mm down beside the sink, the pin 3 divider 2.5 mm down below it. Lines from the MCU
and the expander are shortened where that is a straight edit; SERVO_OUT and LIGHT_VSENSE are cut back to the MCU
side and routed again by netroute. Coordinates are KiCad mm.
"""
import sys

import pcbnew

mm, MM = pcbnew.ToMM, pcbnew.FromMM


def short(n):
    return n.split("/")[-1]


SINK_D = (1.0, 20.8)  # right of the stepper 2 signal band (x - y > -4.56), R1024 above C1701's GND vias
GROUPS = [
    # refs, offset, box the group's own copper lies in, nets of that copper that move with it
    (["Q1004", "R1016", "R1017", "R1018", "U1003", "C1010", "C1013", "R1024", "R1019", "R1020", "R1023", "C1011"],
     SINK_D, (106.4, 76.0, 126.6, 94.5),
     {"Net-(U1003--)", "Net-(U1003-+)", "Net-(C1010-Pad2)", "Net-(Q1004-E)", "Net-(Q1004-B)", "Net-(U1003-V+)",
      "GND", "LIGHT_EN", "FP_LED_K"}),
    (["R914", "R915", "D903", "R916"], (0.0, 6.0), (126.4, 101.5, 132.0, 112.0),
     {"Net-(D903-K)", "GND", "FP_SERVO_SIG"}),
    (["R1021", "R1022", "C1012"], (0.0, 2.5), (117.5, 112.2, 123.5, 115.0), {"FP_LED_K", "GND", "LIGHT_VSENSE"}),
]
NOT_SINK = (104.0, 73.0, 110.0, 81.0)  # the D1 anode GND vias inside the sink box stay
# B.Cu Light+: a block under the sink and the old run down to J13.3
LIGHT_B = [(113.0, 97.4), (128.4, 97.4), (128.4, 107.3), (124.0, 107.3), (124.0, 139.7), (124.5, 140.2), (126.7, 140.2),
           (126.7, 142.3), (126.55, 142.65), (126.55, 143.98), (125.0, 143.98), (125.0, 142.8), (124.5, 142.3),
           (122.1, 142.3), (122.1, 107.3), (113.0, 107.3)]
CUT = ("SERVO_OUT", "LIGHT_VSENSE", "LIGHT_SET")
KEEP_CUT = [  # pieces of the cut nets that stay: the MCU side
    ("SERVO_OUT", lambda x, y: x <= 106.8),
    ("LIGHT_VSENSE", lambda x, y: x <= 106.9 and y < 112),
    ("LIGHT_SET", lambda x, y: x <= 108.3 and y > 102.0),
]


def inb(box, x, y):
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


def main(path):
    b = pcbnew.LoadBoard(path)
    moved = set()
    nets_of = {}
    for refs, (dx, dy), box, nets in GROUPS:
        for ref in refs:
            fp = b.FindFootprintByReference(ref)
            fp.Move(pcbnew.VECTOR2I(MM(dx), MM(dy)))
        for t in list(b.GetTracks()):
            if t.m_Uuid.AsString() in moved or short(t.GetNetname()) not in nets:
                continue
            if t.Type() == pcbnew.PCB_VIA_T:
                pts = [t.GetPosition()]
            else:
                pts = [t.GetStart(), t.GetEnd()]
            if all(inb(box, mm(p.x), mm(p.y)) and not inb(NOT_SINK, mm(p.x), mm(p.y)) for p in pts):
                if short(t.GetNetname()) == "LIGHT_VSENSE" and any(mm(p.x) > 123.0 for p in pts):
                    continue
                code = t.GetNetCode()
                t.Move(pcbnew.VECTOR2I(MM(dx), MM(dy)))
                t.SetNetCode(code)  # a moved via otherwise picks up the net of the copper it lands on
                moved.add(t.m_Uuid.AsString())
                nets_of[t.m_Uuid.AsString()] = code
    cut = 0
    for t in list(b.GetTracks()):
        n = short(t.GetNetname())
        if n not in CUT or t.m_Uuid.AsString() in moved:
            continue
        pts = [t.GetPosition()] if t.Type() == pcbnew.PCB_VIA_T else [t.GetStart(), t.GetEnd()]
        keep = any(k == n and all(f(mm(p.x), mm(p.y)) for p in pts) for k, f in KEEP_CUT)
        if not keep and all(mm(p.x) >= 105.5 for p in pts):
            b.Delete(t)
            cut += 1
    # stretched lines: LIGHT_EN B.Cu spine, FP_SERVO_SIG B.Cu drop, +3V3 to R915
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            continue
        n, s, e = short(t.GetNetname()), t.GetStart(), t.GetEnd()
        if n == "LIGHT_EN" and t.GetLayer() == pcbnew.B_Cu and abs(mm(s.x) - 110.02) < 0.01 and abs(mm(s.y) - 89.39) < 0.01:
            t.SetStart(pcbnew.VECTOR2I(s.x, MM(89.39 + SINK_D[1] - SINK_D[0])))
        if n == "FP_SERVO_SIG" and t.GetLayer() == pcbnew.B_Cu and abs(mm(s.x) - 128.9) < 0.01 and abs(mm(s.y) - 111.6) < 0.05:
            t.SetStart(pcbnew.VECTOR2I(s.x, s.y + MM(6.0)))
        if n == "+3V3" and t.GetLayer() == pcbnew.F_Cu and abs(mm(s.x) - 130.6) < 0.01 and abs(mm(e.y) - 103.0) < 0.05:
            pad = b.FindFootprintByReference("R915").FindPadByNumber("1")
            t.SetEnd(pcbnew.VECTOR2I(e.x, pad.GetPosition().y))
    en = b.FindFootprintByReference("R1024").FindPadByNumber("1").GetNetCode()
    for t in b.GetTracks():
        q = t.GetPosition()
        if t.Type() == pcbnew.PCB_VIA_T and abs(mm(q.x) - 109.1026 - SINK_D[0]) < 0.01 and abs(mm(q.y) - 90.3 - SINK_D[1]) < 0.01:
            t.SetNetCode(en)
    jog = pcbnew.PCB_TRACK(b)  # spine end to the moved diagonal's top, 45 degrees
    jog.SetStart(pcbnew.VECTOR2I(MM(110.02), MM(89.39 + SINK_D[1] - SINK_D[0])))
    jog.SetEnd(pcbnew.VECTOR2I(MM(110.02 + SINK_D[0]), MM(89.39 + SINK_D[1])))
    jog.SetWidth(MM(0.127))
    jog.SetLayer(pcbnew.B_Cu)
    jog.SetNetCode(en)
    b.Add(jog)
    # LIGHT_SET: from the kept via straight down to RSET1
    pad = b.FindFootprintByReference("R1019").FindPadByNumber("1").GetPosition()
    code = b.FindFootprintByReference("R1019").FindPadByNumber("1").GetNetCode()
    for a, z in [((108.26, 102.69), (108.26, mm(pad.y))), ((108.26, mm(pad.y)), (mm(pad.x), mm(pad.y)))]:
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])))
        t.SetEnd(pcbnew.VECTOR2I(MM(z[0]), MM(z[1])))
        t.SetWidth(MM(0.127))
        t.SetLayer(pcbnew.F_Cu)
        t.SetNetCode(code)
        b.Add(t)
    for z in list(b.Zones()):
        name = z.GetZoneName()
        if name.startswith("Q1004 collector B"):
            b.Remove(z)
        elif name.startswith("Q1004 collector"):
            z.Move(pcbnew.VECTOR2I(MM(SINK_D[0]), MM(SINK_D[1])))
        elif name.startswith("Light+") and z.GetLayer() == pcbnew.B_Cu:
            ol = z.Outline()
            ol.RemoveAllContours()
            ol.NewOutline()
            for x, y in LIGHT_B:
                ol.Append(MM(x), MM(y))
    # hand routes for the two cut lines (0.127 mm, 0/45/90): LIGHT_VSENSE on In2 from the MCU side to the divider,
    # SERVO_OUT on B.Cu under the sink, In2 across the Light+ run, F.Cu into R914
    for t in list(b.GetTracks()):
        q = t.GetPosition()
        if t.Type() == pcbnew.PCB_VIA_T and short(t.GetNetname()) == "LIGHT_SET" and abs(mm(q.x) - 108.26) < 0.02 and abs(mm(q.y) - 102.69) < 0.02:
            b.Delete(t)  # F.Cu arrives and leaves on F.Cu now
    for t in b.GetTracks():  # the kept MCU-side diagonal of LIGHT_VSENSE ends short of the band's corner
        if short(t.GetNetname()) == "LIGHT_VSENSE" and t.Type() != pcbnew.PCB_VIA_T:
            for get, put in ((t.GetStart, t.SetStart), (t.GetEnd, t.SetEnd)):
                q = get()
                if abs(mm(q.x) - 106.85) < 0.02 and abs(mm(q.y) - 111.05) < 0.02:
                    put(pcbnew.VECTOR2I(MM(105.8), MM(110.0)))
    r914 = b.FindFootprintByReference("R914").FindPadByNumber("1")
    vs = b.FindFootprintByReference("R1022").FindPadByNumber("1").GetNetCode()
    so = r914.GetNetCode()
    py = mm(r914.GetPosition().y)
    for code, layer, pts in [
        (vs, pcbnew.F_Cu, [(105.8, 110.0), (106.6, 110.0)]),  # off the stepper band's diagonal, 0.8 mm from DIAG2
        (vs, pcbnew.In2_Cu, [(106.6, 110.0), (106.6, 111.8), (115.19, 111.8), (120.39, 117.0)]),
        (so, pcbnew.B_Cu, [(106.73, 113.25), (121.4, 113.25)]),
        (so, pcbnew.In2_Cu, [(121.4, 113.25), (127.85, 113.25), (127.85, py)]),
        (so, pcbnew.F_Cu, [(127.85, py), (mm(r914.GetPosition().x), py)]),
    ]:
        for a, z in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])))
            t.SetEnd(pcbnew.VECTOR2I(MM(z[0]), MM(z[1])))
            t.SetWidth(MM(0.127))
            t.SetLayer(layer)
            t.SetNetCode(code)
            b.Add(t)
    for code, (x, y) in [(vs, (106.6, 110.0)), (vs, (120.39, 117.0)), (so, (121.4, 113.25)), (so, (127.85, py))]:
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        v.SetWidth(MM(0.45))
        v.SetDrill(MM(0.2))
        v.SetNetCode(code)
        b.Add(v)
        nets_of[v.m_Uuid.AsString()] = code
    for t in b.GetTracks():  # once more after the zone edits, which reassign vias too
        if t.m_Uuid.AsString() in nets_of:
            t.SetNetCode(nets_of[t.m_Uuid.AsString()])
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())  # a stale fill makes KiCad give the moved vias the plane's net on load
    b.Save(path)
    print(f"moved {len(moved)} tracks/vias with their parts, cut {cut} on {', '.join(CUT)}")


if __name__ == "__main__":
    main(sys.argv[1])
