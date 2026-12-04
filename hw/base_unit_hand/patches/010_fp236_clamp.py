"""#236: move the SERVO_OUT clamp (RSM, RPU, DZ, RSC) into the freed Servo Rail buck area, where the 1206 RSC fits,
and delete the copper that served only its old spot (run with KiCad's python).  python fp236_clamp.py BOARD"""
import sys

import pcbnew

mm = pcbnew.ToMM
PLACE = {"R914": (128.9, 103.0, 270), "R915": (130.6, 103.5, 90), "D903": (129.0, 105.6, 180), "R916": (130.6, 109.4, 270)}


def seg(t):
    s, e = t.GetStart(), t.GetEnd()
    return (round(mm(s.x), 2), round(mm(s.y), 2)), (round(mm(e.x), 2), round(mm(e.y), 2))


def main(path):
    b = pcbnew.LoadBoard(path)
    gone = 0
    for t in list(b.GetTracks()):
        n = t.GetNetname()
        a, z = seg(t)
        ys = (a[1], z[1])
        xs = (a[0], z[0])
        drop = False
        if n == "/SERVO_OUT" and min(ys) >= 101.18 and min(xs) >= 128.8 and not (t.Type() == pcbnew.PCB_VIA_T and a[1] < 101.3):
            drop = True                                   # the B.Cu run down to the old clamp, its via and stubs
        elif n == "Net-(D903-K)":
            drop = True
        elif n == "+3V3" and (min(xs) >= 123.8 and 129.0 <= min(ys) and max(ys) <= 130.6 or
                              (t.GetLayer() == pcbnew.In2_Cu and a == (121.54, 127.56) and z == (123.84, 129.86)) or
                              (t.GetLayer() == pcbnew.In2_Cu and z == (121.54, 127.56)) or
                              (t.GetLayer() == pcbnew.In2_Cu and a == (121.54, 127.56))):
            drop = True                                   # the In2 branch and via to the old RPU
        if drop:
            b.Delete(t)
            gone += 1
    for ref, (x, y, r) in PLACE.items():
        fp = b.FindFootprintByReference(ref)
        fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
        fp.SetOrientationDegrees(r)
        print(ref, [(p.GetNumber(), round(mm(p.GetPosition().x), 2), round(mm(p.GetPosition().y), 2), p.GetNetname())
                    for p in fp.Pads() if p.GetNumber()])
    b.Save(path)
    print(f"deleted {gone} tracks and vias")


if __name__ == "__main__":
    main(sys.argv[1])
