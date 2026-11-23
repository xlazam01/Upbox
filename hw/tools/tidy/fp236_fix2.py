"""#236: second round of hand fixes on the hand board (run with KiCad's python).  python fp236_fix2.py BOARD

- The pin 3 divider (RVS1 R1021, RVS2 R1022, CVS C1012) moves from the old Servo V+ spot, where FP_LED_K had no way
  in, to the left of the Light+ strip at y 113: RVS1 taps the strip through one via, and the PA2 run on B.Cu
  (LIGHT_VSENSE, beside the strip) ends in a via there instead of running on to J13.
- +3V3 to RPU (R915): from the via at (114.44, 98.59) on In2 under the SERVO_OUT run, up again at (126, 99.55).
- Leftovers: the old buck VIN stubs (+12V_IN) and the SERVO_OUT branch to the old clamp's via.
"""
import sys

import pcbnew

mm, MM = pcbnew.ToMM, pcbnew.FromMM


def track(b, net, pts, w, layer=pcbnew.F_Cu):
    code = b.FindNet(net).GetNetCode()
    for a, z in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])))
        t.SetEnd(pcbnew.VECTOR2I(MM(z[0]), MM(z[1])))
        t.SetWidth(MM(w))
        t.SetLayer(layer)
        t.SetNetCode(code)
        b.Add(t)


def via(b, net, x, y, d=0.45, drill=0.2):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    v.SetWidth(MM(d))
    v.SetDrill(MM(drill))
    v.SetNetCode(b.FindNet(net).GetNetCode())
    b.Add(v)


def inside(it, box):
    bb = it.GetBoundingBox()
    return box[0] <= mm(bb.GetLeft()) and mm(bb.GetRight()) <= box[2] and box[1] <= mm(bb.GetTop()) and mm(bb.GetBottom()) <= box[3]


def near(it, x, y, tol=0.02):
    q = it.GetPosition()
    return abs(mm(q.x) - x) < tol and abs(mm(q.y) - y) < tol


def main(path):
    b = pcbnew.LoadBoard(path)
    gone = 0
    for t in list(b.GetTracks()):
        n = t.GetNetname()
        v = t.Type() == pcbnew.PCB_VIA_T
        drop = (n == "+12V_IN" and (inside(t, (115.5, 110.0, 119.0, 113.5)) or (v and near(t, 118.575, 110.465))))
        drop |= n == "/SERVO_OUT" and (v and near(t, 128.895, 101.195) or
                                       (not v and inside(t, (122.2, 101.0, 129.0, 101.4))))
        if n == "/LIGHT_VSENSE":
            if not v and t.GetLayer() == pcbnew.B_Cu and abs(mm(t.GetStart().x) - 124.19) < 0.08 \
                    and abs(mm(t.GetEnd().x) - 124.19) < 0.08 and max(mm(t.GetStart().y), mm(t.GetEnd().y)) > 130:
                ys = sorted((mm(t.GetStart().y), mm(t.GetEnd().y)))
                t.SetStart(pcbnew.VECTOR2I(t.GetStart().x, MM(ys[0])))
                t.SetEnd(pcbnew.VECTOR2I(t.GetStart().x, MM(114.5)))   # the long B.Cu run now ends at the new divider
            elif inside(t, (124.0, 135.0, 126.5, 137.6)):
                drop = True                                              # its old end at the old divider
        if drop:
            b.Delete(t)
            gone += 1
    place = {"R1021": (120.9, 113.0, 180), "R1022": (119.3, 113.6, 270), "C1012": (118.2, 113.6, 270)}
    for ref, (x, y, r) in place.items():
        fp = b.FindFootprintByReference(ref)
        fp.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        fp.SetOrientationDegrees(r)
        print(ref, [(p.GetNumber(), round(mm(p.GetPosition().x), 2), round(mm(p.GetPosition().y), 2), p.GetNetname())
                    for p in fp.Pads()])
    vs = "/LIGHT_VSENSE"
    x_vs = 124.19
    via(b, vs, x_vs, 114.5)
    track(b, vs, [(x_vs, 114.5), (120.39, 114.5), (120.39, 113.0), (118.2, 113.0)], 0.2)
    via(b, "/FP_LED_K", 123.0, 113.0)
    track(b, "/FP_LED_K", [(123.0, 113.0), (121.41, 113.0)], 0.3)
    via(b, "GND", 118.75, 114.85)
    track(b, "GND", [(119.3, 114.11), (119.3, 114.3), (118.75, 114.85)], 0.25)
    track(b, "GND", [(118.2, 114.08), (118.2, 114.3), (118.75, 114.85)], 0.25)
    # +3V3 to R915.1
    track(b, "+3V3", [(114.435, 98.585), (115.4, 99.55), (126.0, 99.55)], 0.3, pcbnew.In2_Cu)
    via(b, "+3V3", 126.0, 99.55)
    track(b, "+3V3", [(126.0, 99.55), (130.0, 99.55), (130.6, 100.15), (130.6, 102.99)], 0.25)
    b.Save(path)
    print(f"deleted {gone}")


if __name__ == "__main__":
    main(sys.argv[1])
