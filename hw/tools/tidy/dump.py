"""Dump copper geometry of a board region to JSON for plot.py (run with KiCad's python).
  python -I dump.py BOARD X1 Y1 X2 Y2 OUT.json
"""
import sys, json
import pcbnew
mm = pcbnew.ToMM
path, x1, y1, x2, y2, out = sys.argv[1], *map(float, sys.argv[2:6]), sys.argv[6]
b = pcbnew.LoadBoard(path)
m = 1.0
def inside(*pts):
    return any(x1 - m <= x <= x2 + m and y1 - m <= y <= y2 + m for x, y in pts)
d = {"region": [x1, y1, x2, y2], "tracks": [], "vias": [], "pads": [], "zones": []}
for t in b.GetTracks():
    if t.Type() == pcbnew.PCB_VIA_T:
        p = t.GetPosition()
        if inside((mm(p.x), mm(p.y))):
            d["vias"].append([mm(p.x), mm(p.y), mm(t.GetWidth(pcbnew.F_Cu)), mm(t.GetDrillValue()), t.GetNetname()])
    elif t.Type() == pcbnew.PCB_TRACE_T:
        a, e = t.GetStart(), t.GetEnd()
        if inside((mm(a.x), mm(a.y)), (mm(e.x), mm(e.y))):
            d["tracks"].append([b.GetLayerName(t.GetLayer()), mm(a.x), mm(a.y), mm(e.x), mm(e.y), mm(t.GetWidth()), t.GetNetname()])
for f in b.GetFootprints():
    for p in f.Pads():
        q = p.GetPosition()
        if not inside((mm(q.x), mm(q.y))):
            continue
        for L in (pcbnew.F_Cu, pcbnew.B_Cu):
            if not p.IsOnLayer(L):
                continue
            poly = p.GetEffectivePolygon(L, pcbnew.ERROR_INSIDE)
            o = poly.Outline(0)
            d["pads"].append([b.GetLayerName(L), [[mm(o.CPoint(i).x), mm(o.CPoint(i).y)] for i in range(o.PointCount())],
                              f"{f.GetReference()}.{p.GetNumber()}", p.GetNetname()])
for z in b.Zones():
    if z.GetIsRuleArea() or not z.GetZoneName().startswith("poly"):
        continue
    for L in z.GetLayerSet().Seq():
        fp = z.GetFilledPolysList(L)
        for i in range(fp.OutlineCount()):
            o = fp.Outline(i)
            pts = [[mm(o.CPoint(k).x), mm(o.CPoint(k).y)] for k in range(o.PointCount())]
            if inside(*pts):
                d["zones"].append([b.GetLayerName(L), pts, z.GetNetname()])
json.dump(d, open(out, "w"))
