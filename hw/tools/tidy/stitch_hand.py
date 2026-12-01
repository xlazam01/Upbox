"""GND via stitching for the hand board (docs/research/copper-polish.md S1-S3, pcb-layout CU-27, CU-49, GP-40,
RT-24, USB-26).

Passes, all adding 0.45/0.3 through vias on GND (the board's GND via size):
  fence   a row along the four board edges inside the slot bands, at most `--pitch` apart (S2)
  return  a GND via within 1.5 mm of every signal via that has none (GP-40)
  shield  GND vias in the pour beside sensitive tracks, every `--shield-pitch` along them (RT-24, USB-26)
  cover   every point of the outer GND pours within `--reach` of a GND via of the same pour piece (S1, S3)
  pairs   every outer GND pour piece over 1 mm2 reaches the plane through at least two vias (antenna / single-via)

A candidate is kept only when it is clear of every other net's copper on all four layers by the pair's net-class
clearance (+12V plane on In2 excepted: it clears itself), keeps the plane web to other nets' vias, keeps hole
clearance, lies outside via keep-outs, courtyards and SMD pads, and lies in GND copper on F.Cu or B.Cu.
The vias go into the group `GND stitching`. Then refill and DRC: every new via that DRC names is dropped, so is
any via that took another net. The report lists new necks in the In2 +12V plane (`new_plane_necks`).

KiCad's python, board closed in pcbnew. Writes OUT (a copy), never the input:
  python -I stitch_hand.py BOARD OUT [--pitch 5.5] [--reach 3.9] [--report report.json]
"""
import argparse, json, math, os, shutil, subprocess, sys, tempfile, collections
sys.stdout.reconfigure(encoding="utf-8")
import numpy as np
import pcbnew
import shapely
from shapely.geometry import Polygon, MultiPolygon, Point
from shapely.ops import unary_union

mm, MM = pcbnew.ToMM, pcbnew.FromMM
LAYERS = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]
OUTER = [pcbnew.F_Cu, pcbnew.B_Cu]
VIA_D, VIA_H = 0.45, 0.30
R = VIA_D / 2
GND = "GND"
PLANE_ZONES = {"+12V plane"}          # an In2 plane a GND via may cut (it clears itself round the via)
WEB = 0.3                             # plane web between two antipads (#209 V3)
HOLE2HOLE = 0.25
GROUP = "GND stitching"
KICAD_CLI = os.environ.get("KICAD_CLI", r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")
SENSITIVE = ("/USB_D", "/I2C_", "/IS_", "/LIGHT_SET", "/LIGHT_VSENSE", "/DEW_PROBE", "/VREF_PROBE", "/VBUS_SENSE",
             "/TMC_UART", "/SERVO_OUT", "/SERVO_DE", "/FAN_TACH", "/NRST", "/SWCLK", "/SWDIO", "/HOME",
             "Net-(U1003-", "Net-(U302-FB)", "/AMB_S", "/PROBE")
NOT_SIGNAL = {"/FP_LED_K", "/FP_12V", "/SHIELD"}
AVOID_COURTYARD = ("Y",)              # crystal: no vias under it (MCU-10, MCU-44)


def to_shapely(ps):
    polys = []
    for i in range(ps.OutlineCount()):
        o = ps.Outline(i)
        shell = [(mm(o.CPoint(k).x), mm(o.CPoint(k).y)) for k in range(o.PointCount())]
        holes = []
        for h in range(ps.HoleCount(i)):
            hh = ps.Hole(i, h)
            holes.append([(mm(hh.CPoint(k).x), mm(hh.CPoint(k).y)) for k in range(hh.PointCount())])
        if len(shell) >= 3:
            p = Polygon(shell, holes)
            polys.append(p if p.is_valid else p.buffer(0))
    return unary_union(polys) if polys else Polygon()


def item_poly(it, layer):
    ps = pcbnew.SHAPE_POLY_SET()
    it.TransformShapeToPolygon(ps, layer, 0, MM(0.005), pcbnew.ERROR_INSIDE)
    return to_shapely(ps)


class Board:
    def __init__(self, path):
        self.b = pcbnew.LoadBoard(path)
        b = self.b
        cls = {name: mm(nc.GetClearance()) for name, nc in b.GetAllNetClasses().items()}
        self.gnd_clr = cls.get("Ground", 0.15)

        def clr(net):
            ni = b.FindNet(net)
            c = cls.get(ni.GetNetClassName(), 0.127) if ni else 0.127
            return max(c, self.gnd_clr)

        # board outline, eroded by copper-to-edge + via radius
        ps = pcbnew.SHAPE_POLY_SET()
        b.GetBoardPolygonOutlines(ps, True)
        self.outline = to_shapely(ps)
        edge = mm(b.GetDesignSettings().m_CopperEdgeClearance)
        self.inside = self.outline.buffer(-(edge + R + 0.02))

        # no-go: via keep-outs, and the courtyards of the parts named in AVOID_COURTYARD (tented vias under other
        # bodies are fine; pads keep their clearance through the obstacles below)
        nogo = [to_shapely(z.Outline()) for z in b.Zones() if z.GetIsRuleArea() and z.GetDoNotAllowVias()]
        for f in b.GetFootprints():
            if not f.GetReference().startswith(AVOID_COURTYARD):
                continue
            for L in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
                c = f.GetCourtyard(L)
                if c.OutlineCount():
                    nogo.append(to_shapely(c))
        self.nogo = unary_union(nogo)

        # obstacles per copper layer, each buffered by its clearance to a GND via
        obst = {L: [] for L in LAYERS}
        holes = []        # (x, y, radius)
        self.other_vias = []   # (x, y, radius)
        self.gnd_vias = []     # (x, y)
        for f in b.GetFootprints():
            for p in f.Pads():
                if p.HasHole():
                    holes.append((mm(p.GetPosition().x), mm(p.GetPosition().y), mm(max(p.GetDrillSize().x, p.GetDrillSize().y)) / 2))
                for L in LAYERS:
                    if not p.IsOnLayer(L):
                        continue
                    if p.GetNetname() == GND:
                        if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:   # no via in a pad
                            obst[L].append(item_poly(p, L).buffer(0.1))
                        else:   # keep out of a THT pad's thermal relief, or the spokes starve
                            obst[L].append(item_poly(p, L).buffer(0.7))
                    else:
                        obst[L].append(item_poly(p, L).buffer(clr(p.GetNetname())))
        for t in b.GetTracks():
            n = t.GetNetname()
            if t.GetClass() == "PCB_VIA":
                x, y = mm(t.GetPosition().x), mm(t.GetPosition().y)
                holes.append((x, y, mm(t.GetDrillValue()) / 2))
                if n == GND:
                    self.gnd_vias.append((x, y))
                    continue
                self.other_vias.append((x, y, mm(t.GetWidth(pcbnew.F_Cu)) / 2, clr(n)))
                for L in LAYERS:
                    obst[L].append(Point(x, y).buffer(mm(t.GetWidth(pcbnew.F_Cu)) / 2 + clr(n), 12))
            elif n != GND:
                for L in LAYERS:
                    if t.IsOnLayer(L):
                        obst[L].append(item_poly(t, L).buffer(clr(n)))
        self.gnd_fill = {}
        planes, plane_reach = [], []
        for z in b.Zones():
            if z.GetIsRuleArea():
                continue
            for L in z.GetLayerSet().Seq():
                if L not in LAYERS:
                    continue
                if z.GetNetname() != GND and z.GetZoneName() not in PLANE_ZONES:
                    # the outline too: a stale or empty fill hides the zone, and pcbnew then gives a via
                    # inside it the zone's net on save (two vias became /FP_12V that way)
                    obst[L].append(to_shapely(z.Outline()).buffer(clr(z.GetNetname())))
                fill = z.GetFilledPolysList(L)
                if fill is None or fill.OutlineCount() == 0:
                    continue
                g = to_shapely(fill)
                if z.GetNetname() == GND:
                    self.gnd_fill.setdefault(L, []).append(g)
                elif z.GetZoneName() in PLANE_ZONES:
                    planes.append(g.buffer(-(R + clr(z.GetNetname()) + WEB)))   # antipad + web stay inside
                    plane_reach.append(g.buffer(R + clr(z.GetNetname()) + WEB))
                else:
                    obst[L].append(g.buffer(clr(z.GetNetname())))
        self.gnd_fill = {L: unary_union(v) for L, v in self.gnd_fill.items()}
        # a via in the plane keeps its antipad and the web inside the plane (no necks), or stays off the plane
        self.plane_in, self.plane_reach = unary_union(planes), unary_union(plane_reach)
        self.plane_ring = self.plane_reach.difference(self.plane_in)
        shapely.prepare(self.plane_ring)
        # every stitching via reaches the L2 GND plane through solid fill
        self.l2 = self.gnd_fill.get(pcbnew.In1_Cu, Polygon()).buffer(-(R + 0.05))
        shapely.prepare(self.l2)
        self.obst = {L: unary_union(v) for L, v in obst.items()}
        for g in self.obst.values():
            shapely.prepare(g)
        shapely.prepare(self.nogo); shapely.prepare(self.inside)
        self.holes = np.array(holes)
        self.ov = np.array(self.other_vias)
        # outer GND pieces
        self.pieces = {}
        for L in OUTER:
            g = self.gnd_fill.get(L, Polygon())
            parts = list(g.geoms) if isinstance(g, MultiPolygon) else ([g] if not g.is_empty else [])
            self.pieces[L] = parts
            for p in parts:
                shapely.prepare(p)
        # GND THT pads join the layers like a via
        self.gnd_tht = [(mm(p.GetPosition().x), mm(p.GetPosition().y)) for f in b.GetFootprints() for p in f.Pads()
                        if p.GetNetname() == GND and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]

    def valid(self, xs, ys):
        """Static validity of candidate points (arrays)."""
        xs, ys = np.asarray(xs, float), np.asarray(ys, float)
        ok = shapely.contains_xy(self.inside, xs, ys) & ~shapely.contains_xy(self.nogo, xs, ys)
        ok &= shapely.contains_xy(self.l2, xs, ys) & ~shapely.contains_xy(self.plane_ring, xs, ys)
        pts = shapely.points(xs, ys)
        # copper clearance, and hole clearance (0.25 mm from the drill) against obstacles buffered by >= 0.15 mm
        rchk = max(R, VIA_H / 2 + 0.25 - 0.15) + 0.01
        for L in LAYERS:
            ok &= ~shapely.dwithin(self.obst[L], pts, rchk)
        if len(self.holes):
            for i in np.nonzero(ok)[0]:
                d = np.hypot(self.holes[:, 0] - xs[i], self.holes[:, 1] - ys[i])
                if np.any(d < VIA_H / 2 + self.holes[:, 2] + HOLE2HOLE + 0.02):
                    ok[i] = False
                    continue
                if len(self.ov):
                    d = np.hypot(self.ov[:, 0] - xs[i], self.ov[:, 1] - ys[i])
                    if np.any(d < R + self.ov[:, 2] + 2 * self.ov[:, 3] + WEB):
                        ok[i] = False
        # useful only in outer GND copper
        inF = shapely.contains_xy(self.gnd_fill.get(pcbnew.F_Cu, Polygon()), xs, ys)
        inB = shapely.contains_xy(self.gnd_fill.get(pcbnew.B_Cu, Polygon()), xs, ys)
        return ok & (inF | inB), inF, inB


class Stitcher:
    def __init__(self, bd, min_gap):
        self.bd, self.min_gap = bd, min_gap
        self.vias = list(bd.gnd_vias) + list(bd.gnd_tht)
        self.new = []      # (x, y, pass)

    def free(self, x, y):
        return all(math.hypot(x - a, y - b) >= self.min_gap for a, b in self.vias)

    def near(self, x, y, r):
        return any(math.hypot(x - a, y - b) <= r for a, b in self.vias)

    def add(self, x, y, why):
        x, y = float(x), float(y)
        self.vias.append((x, y)); self.new.append((round(x, 3), round(y, 3), why))

    def first_valid(self, cands, why, prefer_both=False):
        if not cands:
            return None
        xs, ys = zip(*cands)
        ok, inF, inB = self.bd.valid(xs, ys)
        order = range(len(cands))
        if prefer_both:
            order = sorted(order, key=lambda i: (not (inF[i] and inB[i]), i))
        for i in order:
            if ok[i] and self.free(xs[i], ys[i]):
                self.add(xs[i], ys[i], why)
                return xs[i], ys[i]
        return None


def fence(st, pitch, gaps):
    bd = st.bd
    x0, y0, x1, y1 = bd.inside.bounds
    sb = [z for z in bd.b.Zones() if z.GetIsRuleArea() and z.GetDoNotAllowVias() and "slot band" in z.GetZoneName()]
    if sb:  # move the side rows inside the slot bands
        xl = max(mm(z.GetBoundingBox().GetRight()) for z in sb if "left" in z.GetZoneName()) + R + 0.1
        xr = min(mm(z.GetBoundingBox().GetLeft()) for z in sb if "right" in z.GetZoneName()) - R - 0.1
    else:
        xl, xr = x0 + 0.5, x1 - 0.5
    yb, yf = y0 + 0.55, y1 - 0.55
    # each side: (start, end, fixed coordinate, inward direction)
    sides = [("back", (xl, yb), (xr, yb), (0, 1)), ("right", (xr, yb), (xr, yf), (-1, 0)),
             ("front", (xr, yf), (xl, yf), (0, -1)), ("left", (xl, yf), (xl, yb), (1, 0))]
    for name, a, e, (nx, ny) in sides:
        L = math.hypot(e[0] - a[0], e[1] - a[1])
        ux, uy = (e[0] - a[0]) / L, (e[1] - a[1]) / L
        last = -pitch  # position of the last fence via along this side
        s = 0.0
        while s <= L:
            # an existing GND via near the line counts
            px, py = a[0] + ux * s, a[1] + uy * s
            hit = None
            for back in np.arange(0, min(pitch - 1.0, s - last - 1.0) + 1e-9, 0.25) if s - last > 1.0 else [0]:
                for inward in (0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0):
                    q = (px - ux * back + nx * inward, py - uy * back + ny * inward)
                    if st.near(q[0], q[1], 0.6):
                        hit = (s - back, q); break
                if hit:
                    break
            if not hit:
                cands = []
                for back in np.arange(0, max(0.0, min(pitch - 1.0, s - last - 1.0)) + 1e-9, 0.25):
                    for inward in (0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0):
                        cands.append((px - ux * back + nx * inward, py - uy * back + ny * inward, s - back))
                got = None
                if cands:
                    xs, ys, ss = zip(*cands)
                    ok, inF, inB = st.bd.valid(xs, ys)
                    for i in range(len(cands)):
                        if ok[i] and st.free(xs[i], ys[i]):
                            st.add(xs[i], ys[i], "fence"); got = (ss[i], (xs[i], ys[i])); break
                hit = got
            if hit:
                last = hit[0]
                s = last + pitch
            else:
                # nothing within this pitch: look forward for the next possible place
                s2 = s + 0.25
                found = False
                while s2 <= L and not found:
                    px, py = a[0] + ux * s2, a[1] + uy * s2
                    for inward in (0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0):
                        q = (px + nx * inward, py + ny * inward)
                        ok, _, _ = st.bd.valid([q[0]], [q[1]])
                        if (ok[0] and st.free(*q)) or st.near(q[0], q[1], 0.6):
                            if not st.near(q[0], q[1], 0.6):
                                st.add(q[0], q[1], "fence")
                            found = True; break
                    if not found:
                        s2 += 0.25
                gaps.append({"side": name, "from": [round(a[0] + ux * last, 1), round(a[1] + uy * last, 1)],
                             "to": [round(a[0] + ux * min(s2, L), 1), round(a[1] + uy * min(s2, L), 1)],
                             "gap_mm": round(min(s2, L) - last, 1)})
                last = s2
                s = s2 + pitch


def returns(st, missed):
    bd = st.bd
    for t in bd.b.GetTracks():
        if t.GetClass() != "PCB_VIA":
            continue
        n = t.GetNetname()
        ni = bd.b.FindNet(n)
        if n == GND or n in NOT_SIGNAL or not ni or ni.GetNetClassName() not in ("Default", "ServoOut"):
            continue
        x, y = mm(t.GetPosition().x), mm(t.GetPosition().y)
        if st.near(x, y, 1.5):
            continue
        cands = [(x + d * math.cos(a), y + d * math.sin(a)) for d in (0.9, 1.0, 1.1, 1.25, 1.4, 1.5)
                 for a in np.linspace(0, 2 * math.pi, 24, endpoint=False)]
        if not st.first_valid(cands, "return:" + n):
            missed.append({"net": n, "at": [round(x, 2), round(y, 2)]})


def shield(st, pitch):
    bd = st.bd
    for t in bd.b.GetTracks():
        if t.GetClass() != "PCB_TRACK":
            continue
        n = t.GetNetname()
        if not n.startswith(SENSITIVE):
            continue
        L = t.GetLayer()
        if L not in OUTER:
            continue
        a, e = t.GetStart(), t.GetEnd()
        ax, ay, ex, ey = mm(a.x), mm(a.y), mm(e.x), mm(e.y)
        ln = math.hypot(ex - ax, ey - ay)
        if ln < 1.0:
            continue
        ux, uy = (ex - ax) / ln, (ey - ay) / ln
        w = mm(t.GetWidth())
        p = pitch * (0.6 if n.startswith("/USB_D") else 1.0)
        fill = bd.gnd_fill.get(L, Polygon())
        for s in np.arange(min(ln / 2, p / 2), ln, p):
            cx, cy = ax + ux * s, ay + uy * s
            for side in (1, -1):
                nx, ny = -uy * side, ux * side
                cands = []
                for off in (0.05, 0.15, 0.3, 0.5, 0.75):
                    d = w / 2 + max(0.15, bd.gnd_clr) + R + off
                    for slide in (0, 0.4, -0.4, 0.8, -0.8):
                        q = (cx + nx * d + ux * slide, cy + ny * d + uy * slide)
                        if shapely.contains_xy(fill, q[0], q[1]):
                            cands.append(q)
                if cands and not st.near(cands[0][0], cands[0][1], p * 0.6):
                    st.first_valid(cands, "shield:" + n)


def cover(st, reach, unstitched):
    """Greedy cover of the outer GND pour pieces: every grid point within `reach` of a via in its piece."""
    bd = st.bd
    step = 0.5
    for L in OUTER:
        for k, piece in enumerate(bd.pieces[L]):
            if piece.area < 1.0:
                continue
            x0, y0, x1, y1 = piece.bounds
            gx, gy = np.meshgrid(np.arange(x0 + step / 2, x1, step), np.arange(y0 + step / 2, y1, step))
            gx, gy = gx.ravel(), gy.ravel()
            m = shapely.contains_xy(piece, gx, gy)
            gx, gy = gx[m], gy[m]
            if not len(gx):
                continue
            vin = [(a, b) for a, b in st.vias if piece.contains(Point(a, b)) or piece.distance(Point(a, b)) < R]
            cov = np.zeros(len(gx), bool)
            for a, b in vin:
                cov |= np.hypot(gx - a, gy - b) <= reach
            ok, _, _ = bd.valid(gx, gy)
            cand = np.nonzero(ok)[0]
            while not cov.all():
                i = np.nonzero(~cov)[0][0]
                c = cand[np.hypot(gx[cand] - gx[i], gy[cand] - gy[i]) <= reach]
                c = [j for j in c if st.free(gx[j], gy[j])]
                if not c:
                    cov[i] = True
                    unstitched.append((L, gx[i], gy[i]))
                    continue
                best = max(c, key=lambda j: int(np.count_nonzero(~cov & (np.hypot(gx - gx[j], gy - gy[j]) <= reach))))
                st.add(gx[best], gy[best], "cover")
                cov |= np.hypot(gx - gx[best], gy - gy[best]) <= reach


def pairs(st, single):
    bd = st.bd
    for L in OUTER:
        for piece in bd.pieces[L]:
            if piece.area < 1.0:
                continue
            vin = [(a, b) for a, b in st.vias if piece.distance(Point(a, b)) < R]
            if len(vin) >= 2:
                continue
            x0, y0, x1, y1 = piece.bounds
            gx, gy = np.meshgrid(np.arange(x0, x1, 0.2), np.arange(y0, y1, 0.2))
            gx, gy = gx.ravel(), gy.ravel()
            m = shapely.contains_xy(piece, gx, gy)
            gx, gy = gx[m], gy[m]
            ok, _, _ = bd.valid(gx, gy) if len(gx) else (np.array([], bool), None, None)
            idx = [j for j in np.nonzero(ok)[0] if st.free(gx[j], gy[j])]
            if vin and idx:
                a, b = vin[0]
                idx.sort(key=lambda j: -math.hypot(gx[j] - a, gy[j] - b))
            need = 2 - len(vin)
            for j in idx:
                if need == 0:
                    break
                if st.free(gx[j], gy[j]):
                    st.add(gx[j], gy[j], "pair"); need -= 1
            if need:
                c = piece.representative_point()
                single.append({"layer": bd.b.GetLayerName(L), "at": [round(c.x, 1), round(c.y, 1)],
                               "area_mm2": round(piece.area, 1), "vias": 2 - need})


def write(path_in, path_out, vias):
    b = pcbnew.LoadBoard(path_in)
    net = b.FindNet(GND)
    g = next((x for x in b.Groups() if x.GetName() == GROUP), None)
    if g is None:
        g = pcbnew.PCB_GROUP(b); g.SetName(GROUP); b.Add(g)
    for x, y, _ in vias:
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        v.SetWidth(MM(VIA_D)); v.SetDrill(MM(VIA_H))
        v.SetNet(net)
        b.Add(v); g.AddItem(v)
    # KiCad 10 gives a new via the net of a stale zone fill it sits in: unfill, kicad-cli refills
    for z in b.Zones():
        if not z.GetIsRuleArea():
            z.UnFill()
    pcbnew.SaveBoard(path_out, b)


def group_nets(path):
    b = pcbnew.LoadBoard(path)
    g = next((x for x in b.Groups() if x.GetName() == GROUP), None)
    return [(round(mm(i.GetPosition().x), 2), round(mm(i.GetPosition().y), 2), i.GetNetname())
            for i in (g.GetItems() if g else [])]


def vkey(v):
    return v["type"], tuple(i["description"] for i in v["items"])


def drc(board, out_json):
    subprocess.run([KICAD_CLI, "pcb", "drc", "--refill-zones", "--save-board", "--format", "json",
                    "-o", out_json, board], check=True, capture_output=True)
    return json.load(open(out_json, encoding="utf-8"))


def necks(path, zone="+12V plane", layer=pcbnew.In2_Cu, w=0.127):
    """Narrow places in a refilled plane: a morphological opening at width `w` splits the fill there.
    Two GND antipads 1.03 mm apart left such necks in the In2 12 V plane, hence `--min-gap 1.2`."""
    z = next((z for z in pcbnew.LoadBoard(path).Zones() if z.GetZoneName() == zone), None)
    if z is None:
        return []
    f = to_shapely(z.GetFilledPolysList(layer))
    op = f.buffer(-w / 2 * 0.99, join_style=2).buffer(w / 2 * 0.99, join_style=2)
    d = f.difference(op)
    ops = list(op.geoms) if hasattr(op, "geoms") else [op]
    out = []
    for p in (list(d.geoms) if hasattr(d, "geoms") else [d]):
        if p.area >= 1e-4 and sum(o.distance(p) < 1e-3 for o in ops) >= 2:
            c = p.centroid
            out.append((round(c.x, 1), round(c.y, 1)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("board"); ap.add_argument("out")
    ap.add_argument("--pitch", type=float, default=5.5)
    ap.add_argument("--reach", type=float, default=3.9)
    ap.add_argument("--shield-pitch", type=float, default=5.5)
    ap.add_argument("--min-gap", type=float, default=1.2,
                    help="from any GND via: two antipads in the +12V plane plus the web")
    ap.add_argument("--passes", default="fence,return,shield,cover,pairs")
    ap.add_argument("--report")
    a = ap.parse_args()

    bd = Board(a.board)
    st = Stitcher(bd, a.min_gap)
    rep = {"gaps": [], "returns_missed": [], "unstitched": [], "single_via_pieces": []}
    passes = a.passes.split(",")
    if "fence" in passes: fence(st, a.pitch, rep["gaps"])
    if "return" in passes: returns(st, rep["returns_missed"])
    if "shield" in passes: shield(st, a.shield_pitch)
    if "cover" in passes:
        un = []
        cover(st, a.reach, un)
        rep["unstitched"] = [[bd.b.GetLayerName(L), round(x, 1), round(y, 1)] for L, x, y in un]
    if "pairs" in passes: pairs(st, rep["single_via_pieces"])
    print("added", collections.Counter(w.split(":")[0] for _, _, w in st.new))

    # write, refill, DRC; drop every new via DRC names, until none
    work = tempfile.mkdtemp(prefix="stitch_")
    src_dir = os.path.dirname(os.path.abspath(a.board))
    stem = os.path.splitext(os.path.basename(a.board))[0]
    for ext in (".kicad_pro", ".kicad_dru"):
        if os.path.exists(os.path.join(src_dir, stem + ext)):
            shutil.copy(os.path.join(src_dir, stem + ext), os.path.join(work, stem + ext))
    tmp = os.path.join(work, stem + ".kicad_pcb")
    vias = list(st.new)
    dropped = []
    write(a.board, tmp, [])
    base = drc(tmp, os.path.join(work, "drc0.json"))
    known = collections.Counter(vkey(v) for v in base["violations"])
    rep["baseline"] = {"violations": len(base["violations"]), "unconnected": len(base["unconnected_items"])}
    neck0 = set(necks(tmp))
    for it in range(6):
        write(a.board, tmp, vias)
        d = drc(tmp, os.path.join(work, "drc.json"))
        pos = {(round(x, 2), round(y, 2)) for x, y, _ in vias}
        bad = set()
        seen = collections.Counter()
        for v in d["violations"]:
            k = vkey(v)
            seen[k] += 1
            if seen[k] <= known[k]:
                continue           # was there before the stitching
            for i in v["items"]:
                p = (round(i["pos"]["x"], 2), round(i["pos"]["y"], 2))
                if p in pos:
                    bad.add(p); dropped.append({"at": list(p), "why": v["type"]})
                elif not i["description"].startswith("Zone"):
                    for q in pos:   # a new via close to the named item
                        if math.hypot(q[0] - p[0], q[1] - p[1]) < 1.5:
                            bad.add(q); dropped.append({"at": list(q), "why": v["type"] + " near"})
        for x, y, n in group_nets(tmp):   # a via that took another net
            if n != GND:
                bad.add((x, y)); dropped.append({"at": [x, y], "why": "net " + n})
        new_unc = len(d["unconnected_items"]) - len(base["unconnected_items"])
        print(f"drc round {it}: {len(d['violations'])} violations (baseline {len(base['violations'])}), "
              f"unconnected {len(d['unconnected_items'])} ({new_unc:+d}), {len(bad)} new vias to drop")
        if not bad:
            break
        vias = [v for v in vias if (round(v[0], 2), round(v[1], 2)) not in bad]
    rep["final"] = {"violations": len(d["violations"]), "unconnected": len(d["unconnected_items"]),
                    "new": [{"type": v["type"], "items": [i["description"] for i in v["items"]]}
                            for v in d["violations"] if vkey(v) not in known]}
    rep["new_plane_necks"] = sorted(set(necks(tmp)) - neck0)   # In2 12 V plane, compare by eye if not empty
    shutil.copy(tmp, a.out)
    rep["added"] = len(vias)
    rep["by_pass"] = dict(collections.Counter(w.split(":")[0] for _, _, w in vias))
    rep["dropped_by_drc"] = dropped
    rep["vias"] = vias
    print("kept", rep["added"], rep["by_pass"], "dropped", len(dropped))
    print("fence gaps", rep["gaps"])
    print("returns missed", len(rep["returns_missed"]), "unstitched points", len(rep["unstitched"]),
          "pieces short of 2 vias", len(rep["single_via_pieces"]))
    print("new necks in the +12V plane", rep["new_plane_necks"] or "none")
    if a.report:
        json.dump(rep, open(a.report, "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
