"""#236: hand fixes after the netroute pass on the hand board (run with KiCad's python).  python fp236_fix.py BOARD

- FP_SERVO_SIG: the router ran it down the board edge over D902 and a GND stitch (it treats GND as a plane net).
  It goes on B.Cu instead, down the column the old SERVO_OUT used (x 128.9, left of the +12V_TAP run), into the
  existing via at J13.4's B.Cu run.
- Net-(D903-K): redrawn for R915 turned with its +3V3 pad up.
- +3V3: the two In2 segments that tie via (114.44, 98.59) to the In2 trunk are put back (deleted by mistake with the
  old Light eFuse pull-up branch); that via feeds R915 on F.Cu.
- Router vias left on the spare nets are deleted (the spares are hand-routed by fp236_spares.py).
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


def main(path):
    b = pcbnew.LoadBoard(path)
    gone = 0
    for t in list(b.GetTracks()):
        n = t.GetNetname()
        q = t.GetPosition()
        is_via = t.Type() == pcbnew.PCB_VIA_T
        if n == "/FP_SERVO_SIG" and not is_via and abs(mm(t.GetWidth()) - 0.25) < 1e-3:
            drop = True                                    # the router's edge run
        elif n == "/FP_SERVO_SIG" and is_via and abs(mm(q.x) - 130.763) < 0.005:
            drop = True                                    # its duplicate via
        elif n == "Net-(D903-K)":
            drop = True
        elif n.startswith("/IO_Expander_1/EXP_SPARE") and is_via:
            drop = True
        else:
            drop = False
        if drop:
            b.Delete(t)
            gone += 1
    # FP_SERVO_SIG: R916.2 -> via left of the +12V_TAP run -> B.Cu down the old SERVO_OUT column -> J13.4's B.Cu run
    track(b, "/FP_SERVO_SIG", [(130.6, 110.86), (129.4, 110.86), (128.9, 111.36), (128.9, 111.6)], 0.127)
    via(b, "/FP_SERVO_SIG", 128.9, 111.6)
    track(b, "/FP_SERVO_SIG", [(128.9, 111.6), (128.9, 126.78), (130.18, 128.06), (130.18, 131.85), (130.752, 132.423)],
          0.127, pcbnew.B_Cu)
    # Net-(D903-K): R914.2 -> R915.2 -> D903 K -> R916.1
    track(b, "Net-(D903-K)", [(128.9, 103.51), (129.4, 104.01), (130.6, 104.01), (130.6, 107.94)], 0.25)
    # +3V3: the In2 tie back to the trunk
    track(b, "+3V3", [(113.688, 96.337), (114.438, 97.087), (114.438, 98.587)], 0.3, pcbnew.In2_Cu)
    b.Save(path)
    print(f"deleted {gone}")


if __name__ == "__main__":
    main(sys.argv[1])
