"""Boxes, segments and text extents. Text size is an estimate of KiCad's stroke font, so overlap
checks use a small tolerance (TOL) and only flag clear overlaps."""
from dataclasses import dataclass

TOL = 0.2  # mm shaved off every box before an overlap test
EPS = 1e-3


def text_size(text, size):
    """Approximate width and height of one line of KiCad stroke-font text."""
    lines = str(text).split("\n")
    longest = max(lines, key=len)
    w = 0.0
    for ch in longest:
        if ch in " .,:;'|!il":
            w += 0.45
        elif ch.islower():
            w += 0.75
        else:
            w += 0.85
    return w * size, size * (1 + 1.6 * (len(lines) - 1))


@dataclass(frozen=True)
class Box:
    x1: float
    y1: float
    x2: float
    y2: float

    @staticmethod
    def around(points):
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        return Box(min(xs), min(ys), max(xs), max(ys))

    def shrink(self, d=TOL):
        cx, cy = (self.x1 + self.x2) / 2, (self.y1 + self.y2) / 2
        return Box(min(self.x1 + d, cx), min(self.y1 + d, cy), max(self.x2 - d, cx), max(self.y2 - d, cy))

    def overlaps(self, o):
        a, b = self.shrink(), o.shrink()
        return a.x1 < b.x2 and b.x1 < a.x2 and a.y1 < b.y2 and b.y1 < a.y2

    def contains(self, p, margin=0.0):
        return (self.x1 - margin <= p[0] <= self.x2 + margin) and (self.y1 - margin <= p[1] <= self.y2 + margin)

    def inside(self, o):
        return self.x1 >= o.x1 and self.y1 >= o.y1 and self.x2 <= o.x2 and self.y2 <= o.y2

    def hits_segment(self, a, b, d=TOL):
        """True if segment a-b passes through the inside of the (shrunk) box."""
        bx = self.shrink(d)
        if bx.x1 >= bx.x2 and bx.y1 >= bx.y2:
            return False
        return _clip(a, b, bx)


def _clip(a, b, bx):
    """Liang-Barsky: does the open segment enter the open box?"""
    (x0, y0), (x1, y1) = a, b
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - bx.x1), (dx, bx.x2 - x0), (-dy, y0 - bx.y1), (dy, bx.y2 - y0)):
        if abs(p) < EPS:
            if q <= 0:
                return False
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 >= t1:
            return False
    return True


def on_segment(p, a, b):
    """p lies on segment a-b (endpoints included)."""
    (x, y), (x0, y0), (x1, y1) = p, a, b
    if abs((x1 - x0) * (y - y0) - (y1 - y0) * (x - x0)) > EPS * max(1.0, abs(x1 - x0) + abs(y1 - y0)):
        return False
    return min(x0, x1) - EPS <= x <= max(x0, x1) + EPS and min(y0, y1) - EPS <= y <= max(y0, y1) + EPS


def same(p, q):
    return abs(p[0] - q[0]) < EPS and abs(p[1] - q[1]) < EPS


def seg_intersection(a, b, c, d):
    """Intersection point of segments a-b and c-d, or None (collinear overlap returns 'overlap')."""
    (x1, y1), (x2, y2), (x3, y3), (x4, y4) = a, b, c, d
    den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(den) < EPS:
        if abs((x2 - x1) * (y3 - y1) - (y2 - y1) * (x3 - x1)) > EPS:
            return None   # parallel, not collinear
        shared = [p for p in (a, b) if on_segment(p, c, d)] + [p for p in (c, d) if on_segment(p, a, b)]
        if not shared:
            return None
        far = max(length(p, q) for p in shared for q in shared)
        return shared[0] if far < EPS else "overlap"   # touching at one point, or running along
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
    u = -((x1 - x2) * (y1 - y3) - (y1 - y2) * (x1 - x3)) / den
    if -EPS <= t <= 1 + EPS and -EPS <= u <= 1 + EPS:
        return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))
    return None


def length(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5
