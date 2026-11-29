"""S1 (2026-11-23 layout review): move R301/F301/R302 to the tap origin on the hand board (one-off, already applied).

The ~145 mm tap run is re-netted to Net-(D301-A), so it is fused (R301 1R + F301 1A) from its start; R302 moves
too, so QUSB's gate net Net-(D302-A) (10k-limited) makes the long trip instead of +12V_TAP. The gate track is a
0.6 mm offset twin of the feed along the B leg, the bottom F run and the north B run; the middle (x 80-131,
y 113-124) is the path netroute found on F/B (via cost 300), snapped to 45 deg. Netlist unchanged.
Then: add Net-(F301-Pad1)/Net-(D301-A) to Power12V in the .kicad_pro and refill with
`kicad-cli pcb drc --refill-zones --save-board` (pours under the new vias are unfilled here, or KiCad gives the
vias the pour's net).
usage: KiCad python -I s1_tap_fuse.py in.kicad_pcb out.kicad_pcb"""
import math
import sys

import pcbnew

sys.stdout.reconfigure(encoding="utf-8")
src, dst = sys.argv[1:3]
b = pcbnew.LoadBoard(src)
F, B, IN2 = pcbnew.F_Cu, pcbnew.B_Cu, b.GetLayerID("In2.Cu")
mmv = pcbnew.FromMM
TAP, FEED, FPAD, GATE = (b.FindNet(n) for n in ("/+12V_TAP", "Net-(D301-A)", "Net-(F301-Pad1)", "Net-(D302-A)"))
assert all((TAP, FEED, FPAD, GATE))


def P(x, y):
    return pcbnew.VECTOR2I(mmv(x), mmv(y))


def xy(v):
    return pcbnew.ToMM(v.x), pcbnew.ToMM(v.y)


def near(a, b_, tol=0.03):
    return abs(a[0] - b_[0]) < tol and abs(a[1] - b_[1]) < tol


def track(a, c, layer, w, net):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(P(*a)); t.SetEnd(P(*c)); t.SetLayer(layer); t.SetWidth(mmv(w))
    b.Add(t); t.thisown = False
    t.SetNetCode(net.GetNetCode())
    return t


made = []


def via(at, d, drill, net):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(P(*at)); v.SetWidth(mmv(d)); v.SetDrill(mmv(drill))
    b.Add(v); v.thisown = False
    v.SetNetCode(net.GetNetCode())
    made.append((v, net))
    return v


# ---- 1. classify existing copper
VIAS = {"V1": (53.15, 122.75), "V2": (77.05, 122.95), "V3": (80.85, 122.95), "V4": (99.137, 118.456),
        "V5": (129.5, 118.15), "V6": (129.887, 79.3)}
far_tap = [((129.887, 80.9), (129.887, 79.3)), ((129.887, 80.9), (129.887, 80.9)), ((130.112, 79.3), (129.887, 79.3)),
           ((131.86, 77.552), (130.112, 79.3)), ((131.86, 76.2), (131.86, 77.552))]
leg = ((50.16, 102.75), (50.16, 120.01))
stub = ((80.85, 122.95), (80.7, 123.1))
delete, renet = [], []
for t in list(b.GetTracks()):
    net = t.GetNetname()
    if t.Type() == pcbnew.PCB_VIA_T:
        if net == "/+12V_TAP" and any(near(xy(t.GetPosition()), v) for v in VIAS.values()):
            renet.append(t)
        continue
    s, e = xy(t.GetStart()), xy(t.GetEnd())
    if net in ("Net-(F301-Pad1)", "Net-(D301-A)"):
        delete.append(t)
    elif net == "/+12V_TAP":
        if any((near(s, a) and near(e, c)) or (near(s, c) and near(e, a)) for a, c in far_tap + [leg, stub]):
            delete.append(t)
        elif abs(pcbnew.ToMM(t.GetWidth()) - 0.5) < 0.01 and (
                all(p[0] > 52.85 and p[1] > 117 for p in (s, e)) or all(p[0] > 129 and p[1] > 79.2 for p in (s, e))
                or (near(s, (50.16, 120.01)) and near(e, (52.9, 122.75)))):
            renet.append(t)
print(f"delete {len(delete)}, renet {len(renet)} ({sum(t.Type() == pcbnew.PCB_VIA_T for t in renet)} vias)")
assert len(delete) == 5 + 2 + 2 + 2, len(delete)
assert sum(t.Type() == pcbnew.PCB_VIA_T for t in renet) == 6
for t in delete:
    b.Remove(t)
for t in renet:
    t.SetNet(FEED)

# ---- 2. move the parts (rotation chosen so pad 1 is on top, y smallest)
def place(ref, x, y):
    fp = b.FindFootprintByReference(ref)
    for rot in (90, 270):
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(P(x, y))
        p1 = [p for p in fp.Pads() if p.GetNumber() == "1"][0]
        if xy(p1.GetPosition())[1] < y:
            break
    return {p.GetNumber(): xy(p.GetPosition()) for p in fp.Pads()}


r301 = place("R301", 48.0, 112.6)
f301 = place("F301", 48.0, 117.3)
r302 = place("R302", 45.9, 112.6 - 1.4625 + 0.51)
print("R301", r301, "F301", f301, "R302", r302)

# ---- 3. origin copper
x_leg = 50.16
vt = (x_leg, r301["1"][1])
vf = (x_leg, f301["2"][1])
track(leg[0], vt, B, 0.5, TAP)
via(vt, 0.6, 0.3, TAP)
track(vt, r301["1"], F, 0.5, TAP)
track(r302["1"], r301["1"], F, 0.25, TAP)
track(r301["2"], f301["1"], F, 0.5, FPAD)
track(f301["2"], vf, F, 0.5, FEED)
via(vf, 0.6, 0.3, FEED)
track(vf, (x_leg, 120.01), B, 0.5, FEED)

# far end: V6 down to D301 anode
d301a = xy([p for p in b.FindFootprintByReference("D301").Pads() if p.GetNumber() == "2"][0].GetPosition())
k = d301a[0] - VIAS["V6"][0]
track(VIAS["V6"], (VIAS["V6"][0], d301a[1] - k), F, 0.5, FEED)
track((VIAS["V6"][0], d301a[1] - k), d301a, F, 0.5, FEED)

# ---- 4. gate twin: offset 0.6 mm on the right of the feed (origin -> far end)
OFF, GV = 0.6, 0.75


def unit(a, c):
    dx, dy = c[0] - a[0], c[1] - a[1]
    n = math.hypot(dx, dy)
    return dx / n, dy / n


def right(a, c):
    ux, uy = unit(a, c)
    return -uy, ux


def offset(pts):
    out = []
    for i, p in enumerate(pts):
        ns = []
        if i > 0:
            ns.append(right(pts[i - 1], p))
        if i < len(pts) - 1:
            ns.append(right(p, pts[i + 1]))
        if len(ns) == 1:
            n = ns[0]; s = OFF
        else:
            n = (ns[0][0] + ns[1][0], ns[0][1] + ns[1][1])
            dot = ns[0][0] * ns[1][0] + ns[0][1] * ns[1][1]
            s = OFF / (1 + dot)
        out.append((p[0] + n[0] * s, p[1] + n[1] * s))
    return out


def gvia(prev, v, nxt):
    a, c = right(prev, v), right(v, nxt)
    n = (a[0] + c[0], a[1] + c[1]); m = math.hypot(*n)
    return v[0] + n[0] / m * GV, v[1] + n[1] / m * GV


V = VIAS
g0 = (r302["2"][0], r302["2"][1] + 0.84)  # gate via below R302
GV1, GV2 = (53.9, 123.32), (74.95, 123.65)  # hand-placed: clear of DEN_BASE (V1) and C1504/GND vias (V2)
gend = (130.84, 76.2)  # old R302.2 spot, where the D302-A copper ends
# offset twin along the B leg and the bottom F run
o_b = offset([(x_leg, 116.66), (x_leg, 120.01), (52.9, 122.75), V["V1"]])
o_f = offset([V["V1"], (53.346, 122.554), (65.304, 122.554), (65.968, 123.218), (71.856, 123.218), (72.124, 122.95), V["V2"]])
yf = o_f[-1][1]
# middle: path found by netroute (via cost 300, F/B only), snapped to 45 deg
M1, M2, M3, M4 = (92.75, 118.45), (103.2, 112.96), (121.54, 112.96), (130.75, 112.96)
# north run twin on B, 0.6 mm east of the feed
o_n = offset([(129.887, 112.697), V["V6"]])
legs = [
    (B, [g0] + o_b[:-1] + [GV1]),
    (F, [GV1, (GV1[0] + GV1[1] - yf, yf)] + o_f[2:-1] + [(GV2[0] - 0.1, yf), GV2]),
    (B, [GV2, (GV2[0] + 0.05, 123.6), (84.5, 123.6), (84.75, 123.85), (M1[0] - (123.85 - M1[1]), 123.85), M1]),
    (F, [M1, (M2[0] - (M1[1] - M2[1]), M1[1]), M2]),
    (B, [M2, M3]),
    (F, [M3, M4]),
    (B, [M4] + o_n + [(o_n[-1][0], gend[1] + gend[0] - o_n[-1][0]), gend]),
]
segs = []
for layer, o in legs:
    for a, c in zip(o, o[1:]):
        if math.hypot(c[0] - a[0], c[1] - a[1]) > 1e-3:
            track(a, c, layer, 0.127, GATE)
            segs.append((layer, a, c))
track(r302["2"], g0, F, 0.127, GATE)
gv = {i: p for i, p in enumerate((GV1, GV2, M1, M2, M3, M4))}
for p in (g0, gend, *gv.values()):
    via(p, 0.45, 0.2, GATE)
glen = sum(math.hypot(c[0] - a[0], c[1] - a[1]) for _, a, c in segs)
print(f"gate twin {len(segs)} segments, {glen:.1f} mm, vias {len(gv) + 2}: {[(round(x, 2), round(y, 2)) for x, y in gv.values()]}")
# stale pour fill under a new via makes KiCad hand the via the pour's net: unfill those pours (kicad-cli refills)
unfilled = set()
for z in b.Zones():
    for l in z.GetLayerSet().Seq():
        if z.HasFilledPolysForLayer(l) and any(z.GetFilledPolysList(l).Contains(v.GetPosition()) for v, _ in made):
            unfilled.add(z.GetZoneName() or z.GetNetname())
            z.UnFill()
            break
print("unfilled", sorted(unfilled))
b.BuildConnectivity()
for v, n in made:
    assert v.GetNetname() == n.GetNetname(), ("LOST", xy(v.GetPosition()), v.GetNetname())
b.Save(dst)
print("saved", dst)
