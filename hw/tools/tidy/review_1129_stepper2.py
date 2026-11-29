"""Review 2026-11-29: Stepper Channel 2 gets Stepper Channel 1's coil routing (run with KiCad's python).

  python review_1129_stepper2.py BOARD WORKDIR

Channel 2 is channel 1 turned 180 degrees about a point (U1601 -> U1701, J11 -> J12 land exactly). MartinLaza
re-routed channel 1's coils on F.Cu only, with the 470 pF capacitors on the tracks; this copies that:
1. every track and via of the four STEPPER2 coil nets and of the two sense nets (BRA, BRB) is deleted, with the GND
   stubs and vias of the old capacitor places that the new tracks would cross;
2. C1711, C1712 and C1713 move to the turned places of C1611, C1612 and C1613 (C1710 already matches);
3. channel 1's coil and sense tracks are copied, turned, onto the channel 2 nets;
4. one change from the copy: OB2 beside H2 runs 0.3 mm wide at x 113.2 between y 132.6 and 137.1, between the VMOT
   vias and the standoff keep-out, where channel 1 has free space.
5. the VMOT stub at U1701 pin 22 takes channel 1's bent shape, which keeps 0.15 mm from the BRA escape; channel 1's
   0.14 mm dangling BRB stub at (95.975, 56.4765) is not copied.
The board is saved into WORKDIR and copied back after the save; the caller refills the zones with kicad-cli.
"""
import math
import os
import shutil
import sys

import pcbnew

CX, CY = 205.975, 190.6                      # (x, y) -> (CX - x, CY - y): U1601 (97.0, 59.8) onto U1701 (108.975, 130.8)
NETS = {f"/STEPPER1_{n}": f"/STEPPER2_{n}" for n in ("OA1", "OA2", "OB1", "OB2")}
NETS.update({f"Net-(U1601-{n})": f"Net-(U1701-{n})" for n in ("BRA", "BRB")})
CAPS = {"C1611": "C1711", "C1612": "C1712", "C1613": "C1713"}
OLD_GND_VIAS = [(104.2616, 140.32), (108.425, 139.565), (109.2884, 140.32)]     # in the way of the new tracks
OLD_GND_PADS = [(104.025, 140.32), (108.425, 140.32), (109.525, 140.32)]        # pad 2 of the caps' old places
# OB2 beside H2: the copied run at x 113.663 would enter the 4 mm keep-out
OB2_OLD = [((113.663, 140.212), (113.663, 133.138)), ((113.663, 133.138), (112.85, 132.325))]
SKIP = [((95.975, 56.4765), (95.875, 56.3765))]                 # channel 1's dangling BRB stub
VMOT_OLD = ((107.475, 133.25), (107.475, 133.75))               # channel 2's straight stub at pin 22
VMOT_SRC = (98.3, 56.8, 98.8, 57.5)                             # channel 1's bent stub at pin 22: both ends in this box
OB2_NEW = [((113.663, 140.212), (113.663, 137.55), 0.5), ((113.663, 137.55), (113.2, 137.087), 0.3),
           ((113.2, 137.087), (113.2, 132.675), 0.3), ((113.2, 132.675), (112.85, 132.325), 0.3)]


def mm(v):
    return pcbnew.ToMM(v)


def pt(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))


def near(p, xy, tol=0.02):
    return math.hypot(mm(p.x) - xy[0], mm(p.y) - xy[1]) < tol


def add_track(board, a, b, w, net):
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(pt(*a))
    t.SetEnd(pt(*b))
    t.SetWidth(pcbnew.FromMM(w))
    t.SetLayer(pcbnew.F_Cu)
    t.SetNet(net)
    board.Add(t)
    t.thisown = False


def main(path, work):
    board = pcbnew.LoadBoard(path)
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    assert near(fps["U1701"].GetPosition(), (CX - mm(fps["U1601"].GetPosition().x), CY - mm(fps["U1601"].GetPosition().y)))
    assert near(fps["J12"].GetPosition(), (CX - mm(fps["J11"].GetPosition().x), CY - mm(fps["J11"].GetPosition().y)), 0.01)

    # 1. old channel 2 coil copper and the GND stubs of the old capacitor places
    gone = 0
    for t in list(board.GetTracks()):
        name = t.GetNetname()
        if name in NETS.values():
            board.Delete(t)
            gone += 1
        elif name == "GND" and t.Type() == pcbnew.PCB_VIA_T and any(near(t.GetPosition(), v) for v in OLD_GND_VIAS):
            board.Delete(t)
            gone += 1
        elif name == "GND" and t.Type() != pcbnew.PCB_VIA_T and t.GetLayer() == pcbnew.F_Cu and \
                any(near(e, q) for e in (t.GetStart(), t.GetEnd()) for q in OLD_GND_PADS + OLD_GND_VIAS):
            board.Delete(t)
            gone += 1
    print(f"  deleted {gone} tracks and vias of channel 2 (coil nets, old capacitor GND stubs)")

    # 2. capacitors
    for src, dst in CAPS.items():
        a, b = fps[src], fps[dst]
        x, y = CX - mm(a.GetPosition().x), CY - mm(a.GetPosition().y)
        b.SetOrientationDegrees((a.GetOrientationDegrees() + 180) % 360)
        b.SetPosition(pt(x, y))
        print(f"  {dst} at ({x:.3f}, {y:.3f}) rot {b.GetOrientationDegrees():g}")

    # 3. channel 1's coil tracks, turned
    n = 0
    for t in list(board.GetTracks()):
        name = t.GetNetname()
        if name not in NETS:
            continue
        assert t.Type() != pcbnew.PCB_VIA_T and t.GetLayer() == pcbnew.F_Cu, "channel 1 coil and sense nets are F.Cu tracks only"
        a = (round(CX - mm(t.GetStart().x), 4), round(CY - mm(t.GetStart().y), 4))
        b = (round(CX - mm(t.GetEnd().x), 4), round(CY - mm(t.GetEnd().y), 4))
        net = board.FindNet(NETS[name])
        if any(near(t.GetStart(), p, 0.01) and near(t.GetEnd(), q, 0.01) or
               near(t.GetStart(), q, 0.01) and near(t.GetEnd(), p, 0.01) for p, q in SKIP):
            continue
        if name.endswith("OB2") and any((math.dist(a, p) < 0.01 and math.dist(b, q) < 0.01) or
                                        (math.dist(a, q) < 0.01 and math.dist(b, p) < 0.01) for p, q in OB2_OLD):
            continue                                              # replaced by the run beside H2
        add_track(board, a, b, mm(t.GetWidth()), net)
        n += 1
    ob2 = board.FindNet("/STEPPER2_OB2")
    for a, b, w in OB2_NEW:
        add_track(board, a, b, w, ob2)
        n += 1
    print(f"  added {n} F.Cu tracks on the channel 2 coil and sense nets")

    # 5. VMOT stub at pin 22
    vmot = board.FindNet("/VMOT")
    x1, y1, x2, y2 = VMOT_SRC
    src = [t for t in board.GetTracks() if t.GetNetname() == "/VMOT" and t.Type() != pcbnew.PCB_VIA_T
           and t.GetLayer() == pcbnew.F_Cu
           and all(x1 < mm(e.x) < x2 and y1 < mm(e.y) < y2 for e in (t.GetStart(), t.GetEnd()))]
    old = [t for t in board.GetTracks() if t.GetNetname() == "/VMOT" and t.Type() != pcbnew.PCB_VIA_T
           and t.GetLayer() == pcbnew.F_Cu and near(t.GetStart(), VMOT_OLD[0], 0.01) and near(t.GetEnd(), VMOT_OLD[1], 0.01)
           or t.GetNetname() == "/VMOT" and t.Type() != pcbnew.PCB_VIA_T and t.GetLayer() == pcbnew.F_Cu
           and near(t.GetStart(), VMOT_OLD[1], 0.01) and near(t.GetEnd(), VMOT_OLD[0], 0.01)]
    assert len(src) == 2 and len(old) == 1, (len(src), len(old))
    board.Delete(old[0])
    for s in src:
        add_track(board, (round(CX - mm(s.GetStart().x), 4), round(CY - mm(s.GetStart().y), 4)),
                  (round(CX - mm(s.GetEnd().x), 4), round(CY - mm(s.GetEnd().y), 4)), mm(s.GetWidth()), vmot)
    print("  VMOT stub at U1701 pin 22 reshaped like channel 1's")

    os.makedirs(work, exist_ok=True)
    tmp = os.path.join(work, os.path.basename(path))
    pcbnew.SaveBoard(tmp, board)
    shutil.copyfile(tmp, path)
    print("saved", path)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
