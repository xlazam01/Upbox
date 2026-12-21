"""Copper near given footprints: their pads, and the F.Cu tracks and vias within R mm of the part's origin.
Read it before a footprint swap or a move, to see what a new pad or stub could touch.

KiCad's python:
  python -I near.py BOARD.kicad_pcb R REF [REF ...]
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import pcbnew

mm = pcbnew.ToMM
board = pcbnew.LoadBoard(sys.argv[1])
R = float(sys.argv[2])
for ref in sys.argv[3:]:
    fp = next(f for f in board.GetFootprints() if f.GetReference() == ref)
    p = fp.GetPosition()
    cx, cy = mm(p.x), mm(p.y)
    print(f"== {ref} {fp.GetFPIDAsString()} at ({cx:.3f}, {cy:.3f}) rot {fp.GetOrientationDegrees():g}")
    for pad in fp.Pads():
        q, s = pad.GetPosition(), pad.GetSize(pcbnew.F_Cu)
        bb = pad.GetBoundingBox()
        print(f"   pad {pad.GetNumber()} {pad.GetNetname():22} at ({mm(q.x):.3f}, {mm(q.y):.3f}) box x {mm(bb.GetLeft()):.3f}..{mm(bb.GetRight()):.3f} y {mm(bb.GetTop()):.3f}..{mm(bb.GetBottom()):.3f}")
    for t in board.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            q = t.GetPosition()
            if abs(mm(q.x) - cx) < R and abs(mm(q.y) - cy) < R:
                print(f"   via {t.GetNetname():22} at ({mm(q.x):.3f}, {mm(q.y):.3f}) d {mm(t.GetWidth(pcbnew.F_Cu)):.2f} drill {mm(t.GetDrill()):.2f}")
        elif t.GetLayer() == pcbnew.F_Cu:
            a, b = t.GetStart(), t.GetEnd()
            if min(abs(mm(a.x) - cx), abs(mm(b.x) - cx)) < R and min(abs(mm(a.y) - cy), abs(mm(b.y) - cy)) < R:
                print(f"   trk {t.GetNetname():22} ({mm(a.x):.3f}, {mm(a.y):.3f}) -> ({mm(b.x):.3f}, {mm(b.y):.3f}) w {mm(t.GetWidth()):.2f}")
