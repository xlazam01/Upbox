"""Rasterize the copper of some nets for the DC copper-loss solve (KiCad 10 python, pcbnew). Called by run.py.

usage: extract.py board.kicad_pcb out.npz GRID_MM NET,NET,...
Writes out.npz (per copper layer an int16 image of net index, 0 = none, i + 1 = NETS[i]; the via and THT barrels) and
out.json (grid, origin, nets, every pad's pixels per layer, board edge and courtyards for the plots). The zones are
taken as filled in the file: refill before (kicad-cli pcb drc --refill-zones --save-board)."""
import json
import sys

import numpy as np
import pcbnew
from PIL import Image, ImageDraw

src, out, G, nets = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4].split(",")
b = pcbnew.LoadBoard(src)
mm = pcbnew.ToMM
bb = b.GetBoardEdgesBoundingBox()
X0, Y0 = mm(bb.GetX()), mm(bb.GetY())
W, H = int(mm(bb.GetWidth()) / G) + 2, int(mm(bb.GetHeight()) / G) + 2
LAYERS = [pcbnew.F_Cu, b.GetLayerID("In1.Cu"), b.GetLayerID("In2.Cu"), pcbnew.B_Cu]
code = {}
for i, n in enumerate(nets):
    ni = b.FindNet(n)
    assert ni, f"no net {n} on the board"
    code[ni.GetNetCode()] = i + 1


def px(p):
    return ((mm(p.x) - X0) / G, (mm(p.y) - Y0) / G)


def poly(d, ps, val, holes=True):
    for i in range(ps.OutlineCount()):
        o = ps.Outline(i)
        d.polygon([px(o.CPoint(k)) for k in range(o.PointCount())], fill=val)
        if holes:
            for j in range(ps.HoleCount(i)):
                h = ps.Hole(i, j)
                d.polygon([px(h.CPoint(k)) for k in range(h.PointCount())], fill=0)


imgs = []
for L in LAYERS:
    im = Image.new("I;16", (W, H), 0)
    d = ImageDraw.Draw(im)
    for z in sorted(b.Zones(), key=lambda z: z.GetAssignedPriority()):
        if z.GetIsRuleArea() or z.GetNetCode() not in code or not z.IsOnLayer(L) or not z.HasFilledPolysForLayer(L):
            continue
        poly(d, z.GetFilledPolysList(L), code[z.GetNetCode()])
    for t in b.GetTracks():
        c = code.get(t.GetNetCode())
        if not c:
            continue
        if t.Type() == pcbnew.PCB_VIA_T:
            if t.IsOnLayer(L):
                x, y = px(t.GetPosition()); r = mm(t.GetWidth(L)) / 2 / G
                d.ellipse([x - r, y - r, x + r, y + r], fill=c)
            continue
        if t.GetLayer() != L:
            continue
        pts = [px(t.GetStart()), px(t.GetMid()), px(t.GetEnd())] if t.Type() == pcbnew.PCB_ARC_T else \
            [px(t.GetStart()), px(t.GetEnd())]
        w = max(1, int(round(mm(t.GetWidth()) / G)))  # a track narrower than the grid counts one cell wide
        d.line(pts, fill=c, width=w)
        for q in pts:
            r = w / 2
            d.ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], fill=c)
    for f in b.GetFootprints():
        for p in f.Pads():
            c = code.get(p.GetNetCode())
            if c and p.IsOnLayer(L):
                poly(d, p.GetEffectivePolygon(L), c, holes=False)
    imgs.append(np.array(im, dtype=np.int32).astype(np.int16))

padpix = {}  # "REF.PAD" -> {layer index: [pixel]}; a pad number used by several pads (an exposed pad) is their union
for f in b.GetFootprints():
    for p in f.Pads():
        if p.GetNetCode() not in code:
            continue
        for li, L in enumerate(LAYERS):
            if not p.IsOnLayer(L):
                continue
            im = Image.new("L", (W, H), 0)
            poly(ImageDraw.Draw(im), p.GetEffectivePolygon(L), 255, holes=False)
            ys, xs = np.nonzero(np.array(im))
            if len(xs) == 0:  # smaller than a cell: its centre
                x, y = px(p.GetPosition()); xs, ys = np.array([int(x)]), np.array([int(y)])
            padpix.setdefault(f"{f.GetReference()}.{p.GetNumber()}", {}).setdefault(str(li), []).extend((ys * W + xs).tolist())
barrels = []  # x, y (cells), net index, drill (mm)
for t in b.GetTracks():
    c = code.get(t.GetNetCode())
    if c and t.Type() == pcbnew.PCB_VIA_T:
        x, y = px(t.GetPosition()); barrels.append((x, y, c, mm(t.GetDrillValue())))
for f in b.GetFootprints():
    for p in f.Pads():
        c = code.get(p.GetNetCode())
        if c and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
            x, y = px(p.GetPosition()); ds = p.GetDrillSize()
            barrels.append((x, y, c, mm(min(ds.x, ds.y))))
edge = [[px(s.GetStart()), px(s.GetEnd())] for s in b.GetDrawings()
        if s.GetLayer() == pcbnew.Edge_Cuts and s.GetClass() == "PCB_SHAPE"]
fps = []
for f in b.GetFootprints():
    c = f.GetCourtyard(pcbnew.F_CrtYd if f.GetLayer() == pcbnew.F_Cu else pcbnew.B_CrtYd).BBox()
    if c.GetWidth() > 0:
        fps.append((f.GetReference(), *px(c.GetOrigin()), *px(c.GetEnd())))
np.savez_compressed(out, layers=np.stack(imgs), barrels=np.array(barrels, dtype=float))
json.dump({"G": G, "X0": X0, "Y0": Y0, "W": W, "H": H, "nets": nets, "pads": padpix, "edge": edge, "fps": fps},
          open(out[:-4] + ".json", "w"))
print(f"extract: {W}x{H} cells at {G} mm, {len(barrels)} barrels, {len(padpix)} pads")
