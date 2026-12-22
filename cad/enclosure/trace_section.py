"""Trace the Hammond 1455L1201 extrusion section from Hammond's drawing PDF into 1455L1201_section.json.

Usage:  python -I cad/enclosure/trace_section.py <1455L1201.pdf>

The drawing (https://www.hammfg.com/files/parts/pdf/1455L1201.pdf, page 1, EXTRUSION view) draws the section
with 0.54 pt strokes. The script samples its lines and Bézier curves, scales them to the printed
103.00 x 30.51 outside, and chains them into closed loops by the nearest free end (the drawing's segment ends
miss each other by up to 0.15 mm). It finds two loops: the U-shaped top shell (top, fin walls, corner screw
bosses) and the bottom plate that slides into its bottom grooves. Points are mm, X across, Z up, origin at the
section's centre, simplified to within 0.01 mm. Hammond's STEP model would be exact: the PDF is accurate to
about ±0.1 mm.
"""
import json
import math
import sys
from pathlib import Path

import pymupdf

W, H = 103.00, 30.51                     # printed outside of the extrusion
REGION_PX200 = (205, 270, 800, 465)      # EXTRUSION view, in 200 dpi render pixels
STROKE_MIN = 0.5                         # the outline's stroke (dimension lines are 0.18)
JOIN_TOL = 0.2                           # mm between a segment's end and the next one's start
SIMPLIFY = 0.01                          # mm, Ramer-Douglas-Peucker


def segments(page):
    k = 72 / 200
    x0, y0, x1, y1 = (v * k for v in REGION_PX200)
    out = []
    for d in page.get_drawings():
        if (d.get("width") or 0) < STROKE_MIN:
            continue
        for it in d["items"]:
            if it[0] not in ("l", "c"):
                continue
            pts = list(it[1:])
            if not all(x0 <= p.x <= x1 and y0 <= p.y <= y1 for p in pts):
                continue
            if it[0] == "l":
                out.append([(pts[0].x, pts[0].y), (pts[1].x, pts[1].y)])
            else:
                p0, c1, c2, p3 = pts
                samp = []
                for i in range(17):
                    t = i / 16
                    samp.append(((1-t)**3*p0.x + 3*(1-t)**2*t*c1.x + 3*(1-t)*t**2*c2.x + t**3*p3.x,
                                 (1-t)**3*p0.y + 3*(1-t)**2*t*c1.y + 3*(1-t)*t**2*c2.y + t**3*p3.y))
                out.append(samp)
    return out


def chain(mm):
    unused = set(range(len(mm)))
    loops = []
    while unused:
        i = min(unused)
        unused.discard(i)
        loop, nseg = list(mm[i]), 1
        while True:
            best = None
            for j in unused:
                for sg in (mm[j], mm[j][::-1]):
                    dd = math.dist(loop[-1], sg[0])
                    if dd < JOIN_TOL and (best is None or dd < best[0]):
                        best = (dd, j, sg)
            dstart = math.dist(loop[-1], loop[0])
            if nseg >= 3 and dstart < JOIN_TOL and (best is None or dstart <= best[0]):
                break
            if best is None:
                raise SystemExit(f"open loop after {nseg} segments at {loop[-1]}")
            loop += best[2][1:]
            unused.discard(best[1])
            nseg += 1
        loops.append(loop[:-1] if math.dist(loop[0], loop[-1]) < 1e-9 else loop)
    return loops


def rdp(pts, eps):
    if len(pts) < 3:
        return pts
    a, b = pts[0], pts[-1]
    ax, ay, bx, by = *a, *b
    L = math.hypot(bx - ax, by - ay) or 1e-12
    dmax, idx = 0.0, 0
    for i in range(1, len(pts) - 1):
        px, py = pts[i]
        d = abs((bx - ax) * (ay - py) - (ax - px) * (by - ay)) / L
        if d > dmax:
            dmax, idx = d, i
    if dmax <= eps:
        return [a, b]
    return rdp(pts[:idx + 1], eps)[:-1] + rdp(pts[idx:], eps)


def simplify_closed(loop, eps):
    # split at the point farthest from the first one, simplify both halves
    far = max(range(len(loop)), key=lambda i: math.dist(loop[0], loop[i]))
    a = rdp(loop[:far + 1], eps)
    b = rdp(loop[far:] + [loop[0]], eps)
    return a[:-1] + b[:-1]


def drop_reversals(loop):
    """Remove spikes where a segment end overshoots and the outline doubles back (turn over 120 degrees)."""
    changed = True
    while changed:
        changed = False
        n = len(loop)
        for i in range(n):
            a, b, c = loop[i - 1], loop[i], loop[(i + 1) % n]
            u = (b[0] - a[0], b[1] - a[1])
            v = (c[0] - b[0], c[1] - b[1])
            lu, lv = math.hypot(*u), math.hypot(*v)
            if lu < 1e-9 or lv < 1e-9 or (u[0] * v[0] + u[1] * v[1]) / (lu * lv) < -0.5:
                del loop[i]
                changed = True
                break
    return loop


def self_intersections(loop):
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    n, hits = len(loop), []
    for i in range(n):
        p1, p2 = loop[i], loop[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            q1, q2 = loop[j], loop[(j + 1) % n]
            if (cross(p1, p2, q1) * cross(p1, p2, q2) < 0) and (cross(q1, q2, p1) * cross(q1, q2, p2) < 0):
                hits.append((i, j))
    return hits


def area(loop):
    return 0.5 * sum(loop[i][0] * loop[i-1][1] - loop[i-1][0] * loop[i][1] for i in range(len(loop)))


def main():
    pdf = sys.argv[1]
    page = pymupdf.open(pdf)[0]
    segs = segments(page)
    xs = [p[0] for s in segs for p in s]
    ys = [p[1] for s in segs for p in s]
    sx, sy = W / (max(xs) - min(xs)), H / (max(ys) - min(ys))
    s = (sx + sy) / 2
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    mm = [[((x - cx) * s, -(y - cy) * s) for x, y in sg] for sg in segs]
    loops = []
    for lp in chain(mm):
        lp = drop_reversals(simplify_closed(drop_reversals(lp), SIMPLIFY))
        if self_intersections(lp):
            raise SystemExit(f"outline crosses itself at segments {self_intersections(lp)[:5]}")
        if area(lp) < 0:
            lp = lp[::-1]          # counter-clockwise
        loops.append(lp)
    loops.sort(key=lambda lp: -abs(area(lp)))
    names = ["shell", "bottom_plate"]
    if len(loops) != 2:
        raise SystemExit(f"expected 2 loops, got {len(loops)}")
    out = {"source": "Hammond 1455L1201 drawing, page 1, EXTRUSION view, traced by trace_section.py",
           "scale_mm_per_pt": [round(sx, 5), round(sy, 5)], "outside": [W, H]}
    for name, lp in zip(names, loops):
        lx, lz = [p[0] for p in lp], [p[1] for p in lp]
        out[name] = {"area_mm2": round(abs(area(lp)), 2),
                     "bbox": [round(min(lx), 3), round(min(lz), 3), round(max(lx), 3), round(max(lz), 3)],
                     "points": [[round(x, 3), round(z, 3)] for x, z in lp]}
        print(f"{name}: {len(lp)} points, area {abs(area(lp)):.1f} mm2, x {min(lx):.2f}..{max(lx):.2f}, "
              f"z {min(lz):.2f}..{max(lz):.2f}")
    p = Path(__file__).resolve().parent / "1455L1201_section.json"
    p.write_text(json.dumps(out), encoding="utf-8")
    print("wrote", p)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
