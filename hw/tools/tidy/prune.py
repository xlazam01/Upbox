"""#236: delete copper the Flat Panel change left dangling (run with KiCad's python).

  python fp236_prune.py BOARD X1 Y1 X2 Y2 [NET ...]

Inside the box, repeatedly deletes tracks with a dangling end and vias that connect nothing (pcbnew connectivity),
until a pass deletes nothing. With NET arguments it also deletes every track and via of those nets inside the box
(stubs of a branch that went to a removed part but still touch the net's live copper).
"""
import sys

import pcbnew

mm = pcbnew.ToMM


def inside(it, box):
    bb = it.GetBoundingBox()
    x1, y1, x2, y2 = box
    return x1 <= mm(bb.GetLeft()) and mm(bb.GetRight()) <= x2 and y1 <= mm(bb.GetTop()) and mm(bb.GetBottom()) <= y2


def main(path, box, nets):
    b = pcbnew.LoadBoard(path)
    gone = 0
    for t in list(b.GetTracks()):
        if t.GetNetname() in nets and inside(t, box):
            b.Delete(t)
            gone += 1
    while True:
        b.BuildConnectivity()
        conn = b.GetConnectivity()
        dead = []
        for t in b.GetTracks():
            if not inside(t, box):
                continue
            if t.Type() == pcbnew.PCB_VIA_T:
                if conn.GetConnectedItems(t).size() == 0 if hasattr(conn.GetConnectedItems(t), "size") \
                        else len(conn.GetConnectedItems(t)) == 0:
                    dead.append(t)
            elif conn.TestTrackEndpointDangling(t, False):
                dead.append(t)
        if not dead:
            break
        for t in dead:
            b.Delete(t)
        gone += len(dead)
    b.Save(path)
    print(f"deleted {gone} tracks and vias")


if __name__ == "__main__":
    main(sys.argv[1], tuple(map(float, sys.argv[2:6])), set(sys.argv[6:]))
