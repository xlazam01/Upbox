"""Helpers for scripted edits of the hand board (run with KiCad's python). Taken out of the 2026-11-29 review
sync (patch 025) so new patches can use them (#262).

- free_spot(board, fp, x, y, taken): nearest spot to (x, y) clear of parts, vias, tracks and the board edge.
  Put a new part there: a part dropped onto a track is a short.
- crosses(...): does a segment touch a box (Liang-Barsky).
"""
import math

import pcbnew


def mm(v):
    return pcbnew.ToMM(v)


def body(fp):
    """Footprint extent from its pads and courtyard, as (x1, y1, x2, y2) in mm."""
    bb = fp.GetBoundingBox(False)
    return mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())


def free_spot(board, fp, x, y, taken, r_max=14.0, step=0.25, gap=0.25):
    """Nearest position to (x, y) where the footprint's box clears every other part, via and hole."""
    x1, y1, x2, y2 = body(fp)
    p = fp.GetPosition()
    ox1, oy1, ox2, oy2 = x1 - mm(p.x), y1 - mm(p.y), x2 - mm(p.x), y2 - mm(p.y)
    vias = [(mm(t.GetPosition().x), mm(t.GetPosition().y), mm(t.GetWidth(pcbnew.F_Cu)) / 2)
            for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    tht = any(pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH for pad in fp.Pads())
    segs = [(mm(t.GetStart().x), mm(t.GetStart().y), mm(t.GetEnd().x), mm(t.GetEnd().y), mm(t.GetWidth()) / 2)
            for t in board.GetTracks() if t.Type() != pcbnew.PCB_VIA_T and (tht or t.GetLayer() == pcbnew.F_Cu)]
    edge = board.GetBoardEdgesBoundingBox()
    ex1, ey1, ex2, ey2 = mm(edge.GetLeft()) + 2.7, mm(edge.GetTop()) + 0.6, mm(edge.GetRight()) - 2.7, mm(edge.GetBottom()) - 0.6

    def ok(cx, cy):
        a = (cx + ox1 - gap, cy + oy1 - gap, cx + ox2 + gap, cy + oy2 + gap)
        if a[0] < ex1 or a[1] < ey1 or a[2] > ex2 or a[3] > ey2:
            return False
        for b in taken:
            if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
                return False
        for vx, vy, vr in vias:
            if a[0] - vr < vx < a[2] + vr and a[1] - vr < vy < a[3] + vr:
                return False
        for sx1, sy1, sx2, sy2, hw in segs:
            if crosses(sx1, sy1, sx2, sy2, a[0] - hw, a[1] - hw, a[2] + hw, a[3] + hw):
                return False
        return True

    best = None
    n = int(r_max / step)
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            dx, dy = i * step, j * step
            d = math.hypot(dx, dy)
            if d <= r_max and (best is None or d < best[0]) and ok(x + dx, y + dy):
                best = (d, x + dx, y + dy)
    return best


def crosses(x1, y1, x2, y2, bx1, by1, bx2, by2):
    """True when the segment touches the box (Liang-Barsky)."""
    t0, t1 = 0.0, 1.0
    dx, dy = x2 - x1, y2 - y1
    for p, q in ((-dx, x1 - bx1), (dx, bx2 - x1), (-dy, y1 - by1), (dy, by2 - y1)):
        if p == 0:
            if q < 0:
                return False
            continue
        r = q / p
        if p < 0:
            t0 = max(t0, r)
        else:
            t1 = min(t1, r)
        if t0 > t1:
            return False
    return True
