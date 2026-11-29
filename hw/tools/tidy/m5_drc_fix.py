"""Fix the five DRC items left by MartinLaza's 2026-11-27 hand edits on the hand board (one-off, already applied).

- U401.2 GND lost its via when +3V3 came off In2 onto B.Cu at x 118.15 (with D1901-K at x 118.65): those two B runs
  move to x 117.55 / 119.1, and the old GND vias come back (U401.2 at (118.6, 42.9), C401.2 at (118.12, 44.815)).
- AMB_PWR_EN_N: Q401.1 reconnected to R401.2 on F.Cu.
- R401 / Q401 courtyards: R401 0.25 mm west, its two tracks follow.
- Dangling stubs: D1902-K 0.07 mm at (112.1, 52.6), FP_SERVO_SIG 0.8 mm at (128.44, 132.99).
Then refill with `kicad-cli pcb drc --refill-zones --save-board` (pours under the new vias are unfilled here).
usage: KiCad python -I m5_drc_fix.py in.kicad_pcb out.kicad_pcb"""
import sys

import pcbnew

sys.stdout.reconfigure(encoding="utf-8")
src, dst = sys.argv[1:3]
b = pcbnew.LoadBoard(src)
F, B = pcbnew.F_Cu, pcbnew.B_Cu
mmv, mm = pcbnew.FromMM, pcbnew.ToMM


def P(x, y):
    return pcbnew.VECTOR2I(mmv(x), mmv(y))


def near(a, c, tol=0.005):
    return abs(a[0] - c[0]) < tol and abs(a[1] - c[1]) < tol


def xy(v):
    return mm(v.x), mm(v.y)


def drop(net, layer, a, c):
    """Delete the one track of `net` on `layer` from a to c (either direction)."""
    hit = [t for t in b.Tracks() if t.Type() == pcbnew.PCB_TRACE_T and t.GetNetname() == net and t.GetLayer() == layer
           and ((near(xy(t.GetStart()), a) and near(xy(t.GetEnd()), c)) or (near(xy(t.GetStart()), c) and near(xy(t.GetEnd()), a)))]
    assert len(hit) == 1, (net, a, c, len(hit))
    b.Delete(hit[0])


def track(net, layer, pts, w):
    n = b.FindNet(net)
    for a, c in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(P(*a)); t.SetEnd(P(*c)); t.SetLayer(layer); t.SetWidth(mmv(w))
        b.Add(t); t.thisown = False
        t.SetNetCode(n.GetNetCode())


made = []


def via(net, at, d=0.45, drill=0.2):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(P(*at)); v.SetWidth(mmv(d)); v.SetDrill(mmv(drill))
    b.Add(v); v.thisown = False
    v.SetNetCode(b.FindNet(net).GetNetCode())
    made.append((v, net))


# 1. +3V3 B run under U401: x 118.15 -> 117.55
drop("+3V3", B, (117.238, 38.462), (118.15, 39.374))
drop("+3V3", B, (118.15, 39.374), (118.15, 46.3))
drop("+3V3", B, (118.15, 46.3), (116.15, 48.3))
track("+3V3", B, [(117.238, 38.462), (117.55, 38.774), (117.55, 46.9), (116.15, 48.3)], 0.3)
# 2. D1901-K B run: x 118.65 -> 119.1, the diagonal stays on its line x + y = 165.041
drop("Net-(D1901-K)", B, (118.775, 40.75), (118.65, 40.875))
drop("Net-(D1901-K)", B, (118.65, 40.875), (118.65, 46.391))
drop("Net-(D1901-K)", B, (118.65, 46.391), (115.591, 49.45))
track("Net-(D1901-K)", B, [(118.775, 40.75), (119.1, 41.075), (119.1, 45.941), (115.591, 49.45)], 0.127)
# 3. GND vias back (as before the hand edit)
track("GND", F, [(119.737, 42.9), (118.6, 42.9)], 0.3)
via("GND", (118.6, 42.9))
track("GND", F, [(118.12, 45.6), (118.12, 44.815)], 0.3)
via("GND", (118.12, 44.815))
# 4. R401 0.25 mm west, clear of Q401's courtyard; its tracks follow the pads
r401 = b.FindFootprintByReference("R401")
assert near(xy(r401.GetPosition()), (114.95, 48.9))
r401.SetPosition(P(114.70, 48.9))
drop("/AMB_PWR_EN_N", F, (114.44, 48.9), (114.44, 49.89))
drop("/AMB_PWR_EN_N", F, (114.44, 49.89), (114.631, 50.081))
track("/AMB_PWR_EN_N", F, [(114.19, 48.9), (114.19, 49.64), (114.631, 50.081)], 0.127)
drop("+3V3", F, (115.46, 48.9), (115.46, 48.31))
drop("+3V3", F, (115.46, 48.31), (115.45, 48.3))
track("+3V3", F, [(115.21, 48.9), (115.21, 48.54), (115.45, 48.3)], 0.3)
# 5. AMB_PWR_EN_N: Q401.1 back to R401.2
track("/AMB_PWR_EN_N", F, [(116.763, 47.25), (115.0, 47.25), (114.19, 48.06), (114.19, 48.9)], 0.127)
# 6. dangling stubs
drop("Net-(D1902-K)", B, (112.1, 52.6), (112.05, 52.65))
drop("/FP_SERVO_SIG", B, (128.436, 132.986), (128.999, 132.423))

pads = {p.GetNumber(): xy(p.GetPosition()) for p in r401.Pads()}
assert near(pads["2"], (114.19, 48.9), 0.01) and near(pads["1"], (115.21, 48.9), 0.01), pads
for z in b.Zones():
    for l in z.GetLayerSet().Seq():
        if z.HasFilledPolysForLayer(l) and any(z.GetFilledPolysList(l).Contains(v.GetPosition()) for v, _ in made):
            print("unfill", z.GetZoneName() or z.GetNetname())
            z.UnFill()
            break
b.BuildConnectivity()
for v, n in made:
    assert v.GetNetname() == n, ("LOST", xy(v.GetPosition()), v.GetNetname())
b.Save(dst)
print("saved", dst)
