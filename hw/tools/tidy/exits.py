"""Straighten track exits from rectangular pads on a routed KiCad board.

Rule: a track leaving a rectangular (rect, roundrect, oval, chamfered) pad starts at the pad centre and
leaves along one of the pad's axes (long axis preferred), straight until it is clear of the pad, and only
then bends at 45 degrees. Round and square pads and vias may be left at any multiple of 45 degrees, so
they are never changed. Pads with both sides >= BIG are left alone (wide power pads are entered anywhere).

For each bad exit (the first segment at 45 degrees to the pad axes), in this order:
  1. knee: start -> straight along an axis -> 45 degrees to the exit's end point, or to the end of the
     next or second-next segment when those joints are plain corners (no via, pad or branch);
  2. via slide: when the exit ends on a via (a dog-bone), move the via onto the pad axis, sliding it along
     the line of its one track on the other layer so that track keeps its angle; the exit becomes one
     straight stub.
No L shapes: an exit that fits neither stays as it is and is listed for hand work.

Every candidate must clear all other-net copper on its layers by max(own clearance) of the two items
(net classes and the rules file), keep-outs, and for a via the hole-to-hole minimum. A final kicad-cli
DRC confirms. With --apply the board is saved only if the unconnected count did not grow.

Usage (KiCad's python; the board must not be open in pcbnew):
  python -I exits.py BOARD [--region X1 Y1 X2 Y2] [--apply] [--refill]
"""
import argparse, math, sys, collections
sys.stdout.reconfigure(encoding="utf-8")
import pcbnew

mm, MM = pcbnew.ToMM, pcbnew.FromMM
CLEAR_PAD = MM(0.1)   # straight run beyond the pad edge before the first bend / gap from pad to via pad
BIG = MM(1.5)
DEBUG = False
DETOUR = MM(0.3)
RECT_SHAPES = {pcbnew.PAD_SHAPE_RECTANGLE, pcbnew.PAD_SHAPE_ROUNDRECT, pcbnew.PAD_SHAPE_OVAL,
               pcbnew.PAD_SHAPE_CHAMFERED_RECT}
COPPER = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]


def off45(deg):
    r = deg % 45
    return min(r, 45 - r)


def direction(a, e):
    return math.degrees(math.atan2(e.y - a.y, e.x - a.x)) % 360


def uid(x):
    return x.m_Uuid.AsString()


def pad_kind(p):
    s = p.GetSize(pcbnew.F_Cu) if p.IsOnLayer(pcbnew.F_Cu) else p.GetSize(pcbnew.B_Cu)
    shape = p.GetShape(pcbnew.PADSTACK.ALL_LAYERS)
    if shape == pcbnew.PAD_SHAPE_CIRCLE:
        return "round", s
    if shape in RECT_SHAPES and s.x != s.y:
        return "rect", s
    return "square", s


def half_extents(p, size):
    """Pad half-size along board x and y (pads at 0/90/180/270)."""
    rot = round(p.GetOrientationDegrees()) % 180
    hx, hy = size.x / 2, size.y / 2
    return (hy, hx) if rot == 90 else (hx, hy)


class Board:
    def __init__(self, path):
        self.b = pcbnew.LoadBoard(path)
        self.keepouts = [z for z in self.b.Zones() if z.GetIsRuleArea()]
        self.pads = [p for f in self.b.GetFootprints() for p in f.Pads()]
        self.hole2hole = self.b.GetDesignSettings().m_HoleToHoleMin

    def tracks(self):
        return [t for t in self.b.GetTracks() if t.Type() == pcbnew.PCB_TRACE_T]

    def vias(self):
        return [t for t in self.b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]

    def obstacles(self, layer, net):
        for t in self.b.GetTracks():
            if t.GetNetCode() != net and t.IsOnLayer(layer):
                yield t
        for p in self.pads:
            if p.GetNetCode() != net and p.IsOnLayer(layer):
                yield p

    def clear(self, item, layers, skip=(), like=None):
        """True if item clears every other-net item on the given layers. A new item's net class is not
        resolved until the board is reloaded, so its own clearance is taken from `like` (the item it replaces)."""
        sb = item.GetBoundingBox()
        for layer in layers:
            shape = item.GetEffectiveShape(layer)
            own = (like or item).GetOwnClearance(layer)
            for o in self.obstacles(layer, item.GetNetCode()):
                if uid(o) in skip:
                    continue
                c = max(own, o.GetOwnClearance(layer))
                bb = o.GetBoundingBox()
                if (bb.GetRight() + c < sb.GetLeft() or sb.GetRight() + c < bb.GetLeft() or
                        bb.GetBottom() + c < sb.GetTop() or sb.GetBottom() + c < bb.GetTop()):
                    continue
                if shape.Collide(o.GetEffectiveShape(layer), c - 1):
                    return False
            for z in self.keepouts:
                if not z.IsOnLayer(layer):
                    continue
                is_via = item.Type() == pcbnew.PCB_VIA_T
                if (z.GetDoNotAllowTracks() and not is_via) or (z.GetDoNotAllowVias() and is_via):
                    if z.Outline().Collide(shape):
                        return False
        return True

    def holes_clear(self, via, skip):
        p, r = via.GetPosition(), via.GetDrillValue() / 2
        for v in self.vias():
            if uid(v) in skip:
                continue
            q = v.GetPosition()
            if math.hypot(p.x - q.x, p.y - q.y) < r + v.GetDrillValue() / 2 + self.hole2hole:
                return False
        for pad in self.pads:
            if pad.GetDrillSize().x == 0:
                continue
            q = pad.GetPosition()
            if math.hypot(p.x - q.x, p.y - q.y) < r + max(pad.GetDrillSize().x, pad.GetDrillSize().y) / 2 + self.hole2hole:
                return False
        return True


def at(items, pt, but_uid):
    return [t for t in items if uid(t) != but_uid and (t.GetStart() == pt or t.GetEnd() == pt)]


def knees(s, c, q, hx, hy, long_x):
    """Knee points for s -> straight along an axis -> 45 degrees -> q."""
    dx, dy = q.x - s.x, q.y - s.y
    out = []
    for ax in (["x", "y"] if long_x else ["y", "x"]):
        along, perp = (abs(dx), abs(dy)) if ax == "x" else (abs(dy), abs(dx))
        if along == 0:
            continue
        sgn = 1 if (dx if ax == "x" else dy) > 0 else -1
        h = hx if ax == "x" else hy
        t = along - perp
        k = pcbnew.VECTOR2I(s.x + sgn * t, s.y) if ax == "x" else pcbnew.VECTOR2I(s.x, s.y + sgn * t)
        if abs((k.x - c.x) if ax == "x" else (k.y - c.y)) < h + CLEAR_PAD:
            continue
        out.append((f"knee-{ax}", k))
    return out


def new_track(b, like, p0, p1):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(p0); t.SetEnd(p1); t.SetWidth(like.GetWidth()); t.SetLayer(like.GetLayer()); t.SetNet(like.GetNet())
    return t


DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]


def unit_dir(p0, p1):
    dx, dy = p1.x - p0.x, p1.y - p0.y
    L = math.hypot(dx, dy)
    return (dx / L, dy / L), L


def solve2(a1, b1, c1, a2, b2, c2):
    """Solve a1*x + b1*y = c1, a2*x + b2*y = c2."""
    det = a1 * b2 - a2 * b1
    if abs(det) < 1e-12:
        return None
    return (c1 * b2 - c2 * b1) / det, (a1 * c2 - a2 * c1) / det


def joins(start, c, h_of, seg_from, seg_to, long_x):
    """Paths start -(axis u, t)-> k -(diagonal m, s)-> q on segment seg_from->seg_to, then on to seg_to.
    t is the shortest stub that clears the pad, or the stub that lands q on seg_from."""
    d2, L2 = unit_dir(seg_from, seg_to)
    out = []
    for ax in (["x", "y"] if long_x else ["y", "x"]):
        for sgn in (1, -1):
            u = (sgn, 0) if ax == "x" else (0, sgn)
            t_min = h_of[ax] + CLEAR_PAD + sgn * ((c.x - start.x) if ax == "x" else (c.y - start.y))
            # a diagonal segment 45 degrees off u: the stub meets its line directly (one bend)
            if abs(abs(u[0] * d2[0] + u[1] * d2[1]) - math.sqrt(0.5)) < 1e-3 and u[0] * d2[0] + u[1] * d2[1] > 0:
                r = solve2(u[0], -d2[0], seg_from.x - start.x, u[1], -d2[1], seg_from.y - start.y)
                if r:
                    t, lam = r
                    if t >= t_min and 0 <= lam < L2 - MM(0.05):
                        k = pcbnew.VECTOR2I(int(round(start.x + t * u[0])), int(round(start.y + t * u[1])))
                        out.append((f"meet-{ax}", k, k, t))
            for m in DIRS:
                if m[0] * u[0] + m[1] * u[1] <= 0 or (m[0] and m[1]) == 0:
                    continue  # m must be a diagonal 45 degrees off u, forward
                n = math.hypot(*m); m = (m[0] / n, m[1] / n)
                if m[0] * d2[0] + m[1] * d2[1] < 0.7:
                    continue  # the bend onto the segment must be 45 degrees, not sharper
                # start + t*u + s*m = seg_from + lam*d2 ; fix t = t_min, solve s, lam
                for t in (t_min,):
                    px, py = start.x + t * u[0] - seg_from.x, start.y + t * u[1] - seg_from.y
                    r = solve2(-m[0], d2[0], px, -m[1], d2[1], py)
                    if r is None:
                        continue
                    s, lam = r
                    if s <= MM(0.05) or lam < 0 or lam >= L2 - MM(0.05):
                        continue
                    k = pcbnew.VECTOR2I(int(round(start.x + t * u[0])), int(round(start.y + t * u[1])))
                    q = pcbnew.VECTOR2I(int(round(k.x + s * m[0])), int(round(k.y + s * m[1])))
                    out.append((f"join-{ax}", k, q, t))
    out.sort(key=lambda r: r[3])
    return out


def not_longer(new, old):
    """No detours: the new path may be at most DETOUR longer than the segments it replaces."""
    return sum(x.GetLength() for x in new) <= sum(x.GetLength() for x in old) + DETOUR


def rect_pad_at(B, pt, like):
    """The small rectangular pad of like's net and layer that contains pt, or None."""
    for p in B.pads:
        if p.GetNetCode() == like.GetNetCode() and p.IsOnLayer(like.GetLayer()) and p.HitTest(pt):
            kind, size = pad_kind(p)
            if kind == "rect" and min(size.x, size.y) < BIG and round(p.GetOrientationDegrees()) % 90 == 0:
                return p
    return None


def double_knees(start, c, h_of, far, q):
    """start -(axis u of this pad)-> k1 -(45)-> k2 -(axis v of the far pad)-> q.
    One stub is the shortest that clears its pad; the other follows from the 45-degree middle."""
    fc = far.GetPosition()
    fhx, fhy = half_extents(far, pad_kind(far)[1])
    fh_of = {"x": fhx, "y": fhy}
    out = []
    for ax in ("x", "y"):
        for sgn in (1, -1):
            u = (sgn, 0) if ax == "x" else (0, sgn)
            t1_min = h_of[ax] + CLEAR_PAD + sgn * ((c.x - start.x) if ax == "x" else (c.y - start.y))
            for bx in ("x", "y"):
                for sgn2 in (1, -1):
                    v = (sgn2, 0) if bx == "x" else (0, sgn2)   # direction of travel into the far pad
                    t2_min = fh_of[bx] + CLEAR_PAD + sgn2 * ((q.x - fc.x) if bx == "x" else (q.y - fc.y))
                    for m in DIRS:
                        if not (m[0] and m[1]):
                            continue
                        n = math.sqrt(2); m2 = (m[0] / n, m[1] / n)
                        if m2[0] * u[0] + m2[1] * u[1] <= 0 or m2[0] * v[0] + m2[1] * v[1] <= 0:
                            continue  # both bends must be 45 degrees
                        # start + t1*u + s*m2 + t2*v = q  -> two equations; fix t1 or t2 at its minimum
                        dx, dy = q.x - start.x, q.y - start.y
                        for fixed in ("t1", "t2"):
                            if fixed == "t1":
                                t1 = t1_min
                                r = solve2(m2[0], v[0], dx - t1 * u[0], m2[1], v[1], dy - t1 * u[1])
                                if not r:
                                    continue
                                s, t2 = r
                            else:
                                t2 = t2_min
                                r = solve2(u[0], m2[0], dx - t2 * v[0], u[1], m2[1], dy - t2 * v[1])
                                if not r:
                                    continue
                                t1, s = r
                            if t1 < t1_min - 1 or t2 < t2_min - 1 or s < MM(0.05):
                                continue
                            k1 = pcbnew.VECTOR2I(int(round(start.x + t1 * u[0])), int(round(start.y + t1 * u[1])))
                            k2 = pcbnew.VECTOR2I(int(round(q.x - t2 * v[0])), int(round(q.y - t2 * v[1])))
                            out.append((f"double-{ax}{bx}", [start, k1, k2, q], t1 + t2 + s))
    out.sort(key=lambda r: r[2])
    return [(n, pts) for n, pts, _ in out]


def try_knee(B, t, start, c, e, hx, hy):
    b = B.b
    all_tracks = B.tracks()
    vias = B.vias()
    chain, targets, cur, pt = [t], [e], t, e
    for _ in range(2):
        nxt = [x for x in at(all_tracks, pt, uid(cur)) if x.GetLayer() == t.GetLayer()]
        if len(nxt) != 1 or any(v.GetPosition() == pt for v in vias) \
                or any(q.IsOnLayer(t.GetLayer()) and q.HitTest(pt) for q in B.pads):
            break
        cur = nxt[0]
        pt = cur.GetEnd() if cur.GetStart() == pt else cur.GetStart()
        chain.append(cur); targets.append(pt)
    h_of = {"x": hx, "y": hy}
    # 1. straight + 45 onto the end point of the exit or of a following segment; when that end point is
    #    in another rectangular pad, straight + 45 + straight so the track also enters it along an axis
    for i, q in enumerate(targets):
        far = rect_pad_at(B, q, t)
        if far is None:
            paths = [(name, [start, k, q]) for name, k in knees(start, c, q, hx, hy, hx >= hy)]
        else:
            paths = double_knees(start, c, h_of, far, q)
        for name, pts in paths:
            segs = [new_track(b, t, p0, p1) for p0, p1 in zip(pts, pts[1:]) if p0 != p1]
            if not_longer(segs, chain[:i + 1]) and all(B.clear(s, [t.GetLayer()], like=t) for s in segs):
                return f"{name} to point {i + 1}", chain[:i + 1], segs, None
    # 2. straight + 45 that joins a following segment part-way and runs on along it
    for i in range(1, len(chain)):
        seg_from, seg_to = targets[i - 1], targets[i]
        for name, k, q, _ in joins(start, c, h_of, seg_from, seg_to, hx >= hy):
            segs = [new_track(b, t, p0, p1) for p0, p1 in ((start, k), (k, q), (q, seg_to)) if p0 != p1]
            if not_longer(segs, chain[:i + 1]) and all(B.clear(s, [t.GetLayer()], like=t) for s in segs):
                return f"{name} onto segment {i + 1}", chain[:i + 1], segs, None
    return None


def try_via_slide(B, t, start, c, e, hx, hy):
    b = B.b
    via = next((v for v in B.vias() if v.GetPosition() == e), None)
    if via is None:
        return None
    others = at(B.tracks(), e, uid(t))
    if any(o.GetLayer() == t.GetLayer() for o in others) or len(others) > 1:
        return None
    r = via.GetWidth(pcbnew.F_Cu) / 2
    for ax in (["x", "y"] if hx >= hy else ["y", "x"]):
        u = (1, 0) if ax == "x" else (0, 1)
        h = hx if ax == "x" else hy
        sgn = 1 if ((e.x - start.x) if ax == "x" else (e.y - start.y)) > 0 else -1
        u = (u[0] * sgn, u[1] * sgn)
        mu_min = abs((c.x - start.x) if ax == "x" else (c.y - start.y)) + h + r + CLEAR_PAD
        if others:
            o = others[0]
            w = o.GetEnd() if o.GetStart() == e else o.GetStart()
            d2 = (e.x - w.x, e.y - w.y)
            cross = d2[0] * u[1] - d2[1] * u[0]
            if cross == 0:
                continue
            # w + lam*d2 = start + mu*u
            mu = ((w.x - start.x) * d2[1] - (w.y - start.y) * d2[0]) / (u[0] * d2[1] - u[1] * d2[0])
            lam = ((start.x - w.x) * u[1] - (start.y - w.y) * u[0]) / (d2[0] * u[1] - d2[1] * u[0])
            if mu < mu_min or lam <= 0:
                continue
        else:
            mu = max(mu_min, abs((e.x - start.x) if ax == "x" else (e.y - start.y)))
        P = pcbnew.VECTOR2I(int(round(start.x + u[0] * mu)), int(round(start.y + u[1] * mu)))
        if others and off45(direction(w, P)) > 0.5:
            continue  # rounding moved P off the other track's line
        stub = new_track(b, t, start, P)
        v2 = pcbnew.PCB_VIA(via)
        v2.SetPosition(P)
        checks = [(stub, [t.GetLayer()], t)]
        o2 = None
        if others:
            o2 = new_track(b, o, w, P)
            checks.append((o2, [o.GetLayer()], o))
        checks.append((v2, COPPER, via))
        res = [B.clear(x, L, like=lk) for x, L, lk in checks]
        holes = B.holes_clear(v2, {uid(via)})
        if DEBUG:
            print("   slide", ax, "P", (round(mm(P.x), 3), round(mm(P.y), 3)), "clear", res, "holes", holes)
        if all(res) and holes:
            return f"via slide-{ax}", [t] + ([o] if others else []), [stub] + ([o2] if o2 else []), (via, P)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("board")
    ap.add_argument("--region", nargs=4, type=float, metavar=("X1", "Y1", "X2", "Y2"))
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--passes", type=int, default=4, help="repeat until a pass fixes nothing (default 4)")
    a = ap.parse_args()
    B = Board(a.board)
    b = B.b

    def in_region(pt):
        if not a.region:
            return True
        x, y = mm(pt.x), mm(pt.y)
        return a.region[0] <= x <= a.region[2] and a.region[1] <= y <= a.region[3]

    b.BuildConnectivity()
    unconnected0 = b.GetConnectivity().GetUnconnectedCount(True)
    fixed, gone, graveyard = [], set(), []
    for pass_no in range(1, (a.passes if a.apply else 1) + 1):
      stats = collections.Counter()
      left, n_before = [], len(fixed)
      for p in B.pads:
          kind, size = pad_kind(p)
          if kind != "rect" or not in_region(p.GetPosition()):
              continue
          if round(p.GetOrientationDegrees()) % 90:
              stats["rect pad not at 0/90, skipped"] += 1
              continue
          big = min(size.x, size.y) >= BIG
          c = p.GetPosition()
          hx, hy = half_extents(p, size)
          for t in B.tracks():
              if int(t.this) in gone:
                  continue
              if not p.IsOnLayer(t.GetLayer()) or t.GetNetCode() != p.GetNetCode():
                  continue
              for s, e in ((t.GetStart(), t.GetEnd()), (t.GetEnd(), t.GetStart())):
                  if not p.HitTest(s) or p.HitTest(e):
                      continue
                  d = direction(s, e)
                  if off45(d) > 0.5 or round(d) % 90 == 0:
                      stats["straight exits"] += 1
                      break
                  if big:
                      stats["45 exits from big pads, left"] += 1
                      break
                  stats["45 exits"] += 1
                  ref = f"{p.GetParentFootprint().GetReference()}.{p.GetNumber()} {t.GetNetname()} {b.GetLayerName(t.GetLayer())}"
                  joined = [x for x in at(B.tracks(), s, uid(t)) if x.GetLayer() == t.GetLayer()]
                  start = s if joined else c
                  res = try_knee(B, t, start, c, e, hx, hy) or try_via_slide(B, t, start, c, e, hx, hy)
                  if res is None:
                      left.append((ref,))
                      break
                  name, remove, add, via_move = res
                  fixed.append((ref, name))
                  if a.apply:
                      for x in remove:
                          b.Remove(x)
                          gone.add(int(x.this))
                          graveyard.append(x)  # keep the wrapper; never touch it again
                      for x in add:
                          b.Add(x)
                          x.thisown = False  # the board owns it now; Python must not free it
                      if via_move:
                          via_move[0].SetPosition(via_move[1])
                  break
      print(f"pass {pass_no}: fixed {len(fixed) - n_before}")
      if len(fixed) == n_before:
          break
    print(dict(stats))
    print(f"fixed {len(fixed)}  left {len(left)}")
    print("  by kind:", dict(collections.Counter(n.split(" to")[0] for _, n in fixed)))
    for r in fixed:
        print("  fix ", *r)
    for r in left:
        print("  left", *r)
    if a.apply:
        b.BuildConnectivity()
        u = b.GetConnectivity().GetUnconnectedCount(True)
        print("unconnected", unconnected0, "->", u)
        if u > unconnected0:
            print("ABORT: connectivity got worse, not saving")
            sys.exit(2)
        pcbnew.SaveBoard(a.board, b)
        print("saved", a.board)
        print("Refill zones with the real rule engine (pcbnew's python filler mis-reads new tracks' net classes):")
        print("  kicad-cli pcb drc --refill-zones --save-board BOARD")


if __name__ == "__main__":
    main()
