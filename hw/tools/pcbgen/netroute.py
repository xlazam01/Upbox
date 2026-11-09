"""Script routes for power nets, written as board.toml `[[route]]` tables that pcbgen places before fan-out and the
autorouter (MartinLaza, #119). Reads the placed board and its kicad-cli DRC JSON and routes each NET's open
connections by grid A* (0.025 mm, 0/45/90) at the net class's width and clearance, each route an obstacle for the
next. Prints one line per leg and the legs it could not route. Board frame = KiCad - [board] origin.

usage: netroute.py board.kicad_pcb drc.json board.toml out.toml [options] NET [NET...]
  --layers F.Cu,In2.Cu,B.Cu   layers a route may use (default F.Cu,B.Cu); In2 stays off [[spine]] strips
  --cost F.Cu=3,B.Cu=3        per-layer step cost (default 1)
  --via D,DRILL               via size (default [rules] via); --via-cost N: cost of a layer change in cells
  --single                    one via per layer change; without it a hop is a via pair (a 1.1 A coil needs 2)
  --keep-fanout               keep clear of pcbgen's fan-out sites (layer-blind, + 0.15 mm), as pcbgen places it later
  --stitch REF.PAD[:N][~][@R],...  instead of routing: a short F.Cu stub and N vias from a plane-net pad to the
                              nearest legal via site; `~` allows 0.15 mm clearance, `@R` sets the search radius (mm)
  --ignore-zone NAME,...      zones not treated as obstacles; --name SUFFIX: route table name "<net> <suffix>"
  --only L=x0,y0,x1,y1;...|L2=...  allow layer L only inside these boxes (KiCad mm): plane escapes
  --fills                     a routed, filled board: pours block by their fill, not their outline
  --spine-cost C              In2 inside a [[spine]] strip costs C more per cell instead of being barred
  --soft-via NET,...          pours of these nets give way to new vias (not tracks): a via in a GND heat pour
  --soft-track NET,...        pours of these nets give way to tracks too, except heat and exposed-pad pours
  --width W                   track width for nets with no net class width (default 0.25)
STITCH_DIAG=1 saves a PNG of each stitch search. Runs in KiCad's python (pcbnew, numpy, PIL).

#119 runs (on a --place board with the coils already in board.toml):
  netroute.py ... --keep-fanout --layers F.Cu,In2.Cu,B.Cu --cost F.Cu=3,B.Cu=3 --via 0.45,0.2 --via-cost 40
                  --single --name trunk +3V3
  netroute.py ... --keep-fanout --via 0.45,0.2 --single --name stitch --stitch U1801.5~,U1001.5~,... +12V_IN GND
"""
import fnmatch
import heapq
import json
import os
import math
import re
import sys
import tomllib

import numpy as np
import pcbnew
from PIL import Image, ImageDraw, ImageFilter

board_p, drc_p, toml_p, out_p, *nets = sys.argv[1:]
cfg = tomllib.load(open(toml_p, "rb"))
OX, OY = cfg["board"]["origin"]
BW, BL = cfg["board"]["width"], cfg["board"]["length"]
G = 0.025
WX, WY, W, H = OX, OY, int(BW / G), int(BL / G)  # the search window, set per connection
mm, MM = pcbnew.ToMM, pcbnew.FromMM
b = pcbnew.LoadBoard(board_p)
classes = cfg.get("netclass", [])
MINC = cfg["rules"]["min_clearance"]
PLANE_NETS = ("GND", "+12V_IN")
NECK = 0.35  # the TMC2209 coil pin neck (#114), IPC-2221 0.34 mm for 1.1 A


def ncls(net):
    for c in classes:
        pats = c["pattern"] if isinstance(c["pattern"], list) else [c["pattern"]]
        if any(fnmatch.fnmatch(net, p) for p in pats):
            return c
    return None


RELAX = None  # a pad in a 0.15 mm DRC rule area: every clearance there is 0.15


def clr(net):
    if RELAX:
        return RELAX
    c = ncls(net)
    return c.get("clearance", MINC) if c else MINC


def px(x, y):
    return ((x - WX) / G, (y - WY) / G)


def window(xa, ya, xb, yb, m=8.0):
    global WX, WY, W, H
    x0, y0 = max(OX, min(xa, xb) - m), max(OY, min(ya, yb) - m)
    x1, y1 = min(OX + BW, max(xa, xb) + m), min(OY + BL, max(ya, yb) + m)
    x0, y0 = OX + math.floor((x0 - OX) / G) * G, OY + math.floor((y0 - OY) / G) * G  # one grid for every job
    WX, WY, W, H = x0, y0, int((x1 - x0) / G), int((y1 - y0) / G)


OPT = {}
_rest = []
_it = iter(nets)
for _a in _it:
    if _a in ("--keep-fanout", "--single", "--fills"):
        OPT[_a] = True
    elif _a.startswith("--"):
        OPT[_a] = next(_it)
    else:
        _rest.append(_a)
nets = _rest
KEEP_FANOUT = "--keep-fanout" in OPT  # route around the placed fan-out: pcbgen places it after the routes
OWN, OWN_PITCH = set(), 0.7  # own vias: a free layer change there; a new one keeps 0.45 + 0.25 hole web
IGNORE_Z = set(filter(None, OPT.get("--ignore-zone", "").split(",")))
FO_M = 0.15  # pcbgen fan-out: via pitch = via + 0.25, stub vs any-layer track = 2 x clearance + widths
PLANE_ZONES = {p["name"] for p in cfg.get("plane", [])}  # a plane is fill: it clears around a route
SPINE_COST = float(OPT["--spine-cost"]) if "--spine-cost" in OPT else None  # In2 in a spine strip: dear, not barred
PEN = []


def spine_pen():
    """Extra cost per In2 cell inside a [[spine]] strip (--spine-cost), so a route crosses a strip short and square."""
    im = Image.new("L", (W, H), 0)
    dz = ImageDraw.Draw(im)
    for sp in cfg.get("spine", []):
        w = sp.get("layers", {}).get("In2.Cu")
        if w:
            pts = [px(OX + x, OY + y) for x, y in sp["path"]]
            dz.line(pts, fill=255, width=int(round(w / G)))
            for q in pts:
                dz.ellipse([q[0] - w / 2 / G, q[1] - w / 2 / G, q[0] + w / 2 / G, q[1] + w / 2 / G], fill=255)
    return (np.array(im) > 0) * SPINE_COST


FILLS = "--fills" in OPT
SOFT_VIA = set(filter(None, OPT.get("--soft-via", "").split(",")))
SOFT_TRACK = set(filter(None, OPT.get("--soft-track", "").split(",")))  # a filled board: other nets' pours block where their fill is, not their whole outline
ONLY = {}  # --only In1.Cu=x0,y0,x1,y1;x0,y0,x1,y1 (KiCad mm): that layer only inside these boxes
for _spec in filter(None, OPT.get("--only", "").split("|")):
    _ln, _boxes = _spec.split("=")
    ONLY[_ln] = [tuple(map(float, bx.split(","))) for bx in _boxes.split(";")]


def is_fanout(t):
    if KEEP_FANOUT or t.GetNetname() not in PLANE_NETS:
        return False
    if t.GetClass() == "PCB_VIA":
        return t.GetDrillValue() <= MM(0.21)
    return mm(t.GetLength()) < 2.0 and abs(mm(t.GetWidth()) - 0.3) < 0.01


def draw_items(net, wide, layer=pcbnew.F_Cu, via=False):
    """Blocked cells for a `wide` track of `net` on `layer`; `via`: for a via site, so the track-only limits
    (spine strips, --only boxes) don't apply."""
    ims, ds = {}, {}  # one canvas per clearance: each copper item keeps its own class's clearance

    def canvas(c):
        c = round(c, 4)
        if c not in ims:
            ims[c] = Image.new("L", (W, H), 0)
            ds[c] = ImageDraw.Draw(ims[c])
        return ds[c]

    ds["lo"] = canvas(MINC)

    def d(n):
        return canvas(clr(n))

    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() == net or not p.IsOnLayer(layer):
                continue
            ps = p.GetEffectivePolygon(layer)
            for i in range(ps.OutlineCount()):
                o = ps.Outline(i)
                d(p.GetNetname()).polygon([px(mm(o.CPoint(k).x), mm(o.CPoint(k).y)) for k in range(o.PointCount())],
                                          fill=255)
    for t in b.GetTracks():
        if t.GetNetname() == net or is_fanout(t):
            continue
        fo = KEEP_FANOUT and not FILLS and t.GetNetname() in PLANE_NETS  # a filled board's fan-out is plain copper
        if t.GetClass() == "PCB_VIA":
            c, r = t.GetPosition(), (mm(t.GetWidth(pcbnew.F_Cu)) / 2 + (FO_M if fo else 0)) / G
            x, y = px(mm(c.x), mm(c.y))
            d(t.GetNetname()).ellipse([x - r, y - r, x + r, y + r], fill=255)
        elif t.IsOnLayer(layer) or (fo and mm(t.GetLength()) < 2.0):
            s, e = t.GetStart(), t.GetEnd()
            wd = max(1, int(round((mm(t.GetWidth()) + (2 * FO_M if fo else 0)) / G)))
            a, z = px(mm(s.x), mm(s.y)), px(mm(e.x), mm(e.y))
            d(t.GetNetname()).line([a, z], fill=255, width=wd)
            for q in (a, z):
                r = wd / 2
                d(t.GetNetname()).ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], fill=255)
    for z in b.Zones():
        if not z.IsOnLayer(layer):
            continue
        if z.GetIsRuleArea():
            if not z.GetDoNotAllowTracks():
                continue
            dd = ds["lo"]
        elif z.GetNetname() == net or z.GetZoneName() in PLANE_ZONES or z.GetZoneName() in IGNORE_Z:
            continue
        elif via and z.GetNetname() in SOFT_VIA:  # a GND pour refills round a new via: it gives way to vias only
            continue
        elif z.GetNetname() in SOFT_TRACK and not any(k in z.GetZoneName() for k in ("heat", "DAP")):
            continue  # a small GND pour refills round a track too; a heat spreader or exposed-pad pour does not
        else:
            dd = d(z.GetNetname())
        o = z.GetFilledPolysList(layer) if FILLS and not z.GetIsRuleArea() else z.Outline()
        for i in range(o.OutlineCount()):
            ol = o.Outline(i)
            dd.polygon([px(mm(ol.CPoint(k).x), mm(ol.CPoint(k).y)) for k in range(ol.PointCount())], fill=255)
    if layer == pcbnew.In2_Cu and not via and SPINE_COST is None:
        for sp in cfg.get("spine", []):
            w = sp.get("layers", {}).get("In2.Cu")
            if not w:
                continue
            pts = [px(OX + x, OY + y) for x, y in sp["path"]]
            ds["lo"].line(pts, fill=255, width=int(round(w / G)))
            for q in pts:
                rr = w / 2 / G
                ds["lo"].ellipse([q[0] - rr, q[1] - rr, q[0] + rr, q[1] + rr], fill=255)
    lname = b.GetLayerName(layer)
    if lname in ONLY and not via:  # a plane layer used for short escapes only: blocked outside its boxes
        im = Image.new("L", (W, H), 255)
        dz = ImageDraw.Draw(im)
        for x0, y0, x1, y1 in ONLY[lname]:
            dz.rectangle([px(x0, y0), px(x1, y1)], fill=0)
        ds["lo"].bitmap((0, 0), im, fill=255)
    hw = wide / 2
    out = np.zeros((H, W), bool)
    for c, im in ims.items():
        r = int(math.ceil((hw + max(c, clr(net))) / G))
        out |= np.array(im.filter(ImageFilter.MaxFilter(2 * r + 1))) > 0
    e = int(math.ceil((hw + 0.5) / G))  # board edge keep 0.5 mm, where the window meets it
    if WY <= OY + 1e-6:
        out[:e, :] = True
    if WY + H * G >= OY + BL - 1e-6:
        out[-e:, :] = True
    if WX <= OX + 1e-6:
        out[:, :e] = True
    if WX + W * G >= OX + BW - 1e-6:
        out[:, -e:] = True
    return out


def find_item(net, x, y, desc):
    pt = pcbnew.VECTOR2I(MM(x), MM(y))
    if desc.startswith(("Pad", "PTH pad")):
        for f in b.GetFootprints():
            for p in f.Pads():
                if p.GetNetname() == net and p.HitTest(pt):
                    return p
    if desc.startswith(("Track", "Via")):
        for t in b.GetTracks():
            if t.GetNetname() == net and t.HitTest(pt):
                return t
    if desc.startswith("Zone"):
        nm = re.search(r"Zone '([^']+)'", desc).group(1)
        for z in b.Zones():
            if z.GetZoneName() == nm:
                return z
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() == net and p.HitTest(pt):
                return p
    return None


LAYERS = tuple(b.GetLayerID(n) for n in OPT.get("--layers", "F.Cu,B.Cu").split(","))
COST = [1.0] * len(LAYERS)
for _kv in filter(None, OPT.get("--cost", "").split(",")):
    _k, _v = _kv.split("=")
    COST[LAYERS.index(b.GetLayerID(_k))] = float(_v)
VIA = [float(v) for v in OPT["--via"].split(",")] if "--via" in OPT else cfg["rules"]["via"]
VIA_COST = float(OPT.get("--via-cost", 120))  # cells (3 mm): a coil hop only where F.Cu is blocked
SINGLE = "--single" in OPT
PAIR = 0.8              # mm between the two vias of a hop (0.6 pad + 0.2)


def cells_of(item, x, y, layer, R=4.0):
    """Grid cells inside the item on `layer`, within R mm of (x, y)."""
    cx, cy = px(x, y)
    res = []
    rr = int(R / G)
    for j in range(max(0, int(cy) - rr), min(H, int(cy) + rr)):
        for i in range(max(0, int(cx) - rr), min(W, int(cx) + rr)):
            p = pcbnew.VECTOR2I(MM(WX + (i + 0.5) * G), MM(WY + (j + 0.5) * G))
            if isinstance(item, pcbnew.ZONE):
                ok = item.IsOnLayer(layer) and item.Outline().Contains(p)
            elif isinstance(item, pcbnew.PAD):
                ok = item.IsOnLayer(layer) and item.GetEffectivePolygon(layer).Contains(p)
            else:
                ok = item.IsOnLayer(layer) and item.HitTest(p)
            if ok:
                res.append((j, i))
    return res


def via_mask(net):
    """Cells where a via of `net` can't stand: other copper on L1/L4, L3 islands (the +12 V plane clears around it),
    rule areas without vias, the net's own SMD pads (no via in pad), and other nets' [[spine]] L3 strips (#119)."""
    blk = draw_items(net, VIA[0], pcbnew.F_Cu) | draw_items(net, VIA[0], pcbnew.B_Cu)
    for L in (pcbnew.In1_Cu, pcbnew.In2_Cu):  # a via is on every layer, routed on or not: other nets' L2/L3 tracks too
        blk |= draw_items(net, VIA[0], L, via=True)
    im = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(im)
    for z in b.Zones():
        if z.GetIsRuleArea():
            if not z.GetDoNotAllowVias():
                continue
        elif z.GetZoneName() in IGNORE_Z or not (
                z.IsOnLayer(pcbnew.In2_Cu) and z.GetNetname() != net and z.GetZoneName() not in PLANE_ZONES):
            continue
        o = z.Outline()
        for i in range(o.OutlineCount()):
            ol = o.Outline(i)
            d.polygon([px(mm(ol.CPoint(k).x), mm(ol.CPoint(k).y)) for k in range(ol.PointCount())], fill=255)
    for f in b.GetFootprints():
        for pd in f.Pads():
            if pd.GetNetname() == net and pd.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                ps = pd.GetEffectivePolygon(pd.GetLayer())
                for i in range(ps.OutlineCount()):
                    o = ps.Outline(i)
                    d.polygon([px(mm(o.CPoint(k).x), mm(o.CPoint(k).y)) for k in range(o.PointCount())], fill=255)
    for sp in cfg.get("spine", []):  # another net's via clears a hole in the strip's L3 copper and narrows the spine
        w = sp.get("layers", {}).get("In2.Cu")
        if not w or sp.get("net") == net:
            continue
        pts = [px(OX + x, OY + y) for x, y in sp["path"]]
        d.line(pts, fill=255, width=int(round(w / G)))
        for q in pts:
            rr = w / 2 / G
            d.ellipse([q[0] - rr, q[1] - rr, q[0] + rr, q[1] + rr], fill=255)
    r = int(math.ceil((VIA[0] / 2 + clr(net)) / G))
    out = blk | (np.array(im.filter(ImageFilter.MaxFilter(2 * r + 1))) > 0)
    global OWN
    OWN = set()
    rp = int(math.ceil(OWN_PITCH / G))
    yy, xx = np.ogrid[:H, :W]
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA" and t.GetNetname() == net:
            x, y = mm(t.GetPosition().x), mm(t.GetPosition().y)
            j, i = int(round((y - WY) / G - 0.5)), int(round((x - WX) / G - 0.5))
            if -rp <= j < H + rp and -rp <= i < W + rp:
                out |= (yy - j) ** 2 + (xx - i) ** 2 <= rp * rp
                if 0 <= j < H and 0 <= i < W:
                    OWN.add((j, i))
    return out


D8 = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)]
ANG = [math.degrees(math.atan2(dj, di)) for dj, di in D8]


def turn_ok(d, k):
    """No 90-degree corners: a route turns 45 degrees at a time (chamfered corners, pcb-layout GP-30)."""
    if d in (-1, k):
        return True
    a = abs(ANG[d] - ANG[k]) % 360
    return min(a, 360 - a) <= 45.0 + 1e-6


def pair_site(vm, n):
    """The second via of a hop at PAIR from n, with the stub between them clear, or None."""
    if SINGLE:
        return n
    st = PAIR / G
    for dj, di in D8:
        u = math.hypot(dj, di)
        m = (int(round(n[0] + dj / u * st)), int(round(n[1] + di / u * st)))
        h = ((n[0] + m[0]) // 2, (n[1] + m[1]) // 2)
        if 0 <= m[0] < H and 0 <= m[1] < W and not vm[m] and not vm[h]:
            return m
    return None


MAX_POPS = int(float(os.environ.get("NR_MAX_POPS", 1.5e6)))  # search budget per leg; NR_MAX_POPS overrides


def astar(blk, vm, starts, goals):
    """States (layer, cell, dir); a layer change costs VIA_COST and needs a via pair site."""
    gs = set(goals)
    gj = np.mean([g[1][0] for g in goals])
    gi = np.mean([g[1][1] for g in goals])
    pq, best, prev, pairs = [], {}, {}, {}
    for s in starts:
        best[(s, -1)] = 0.0
        heapq.heappush(pq, (0.0, 0.0, s, -1))
    pops = 0
    while pq:
        pops += 1
        if pops > MAX_POPS:  # a walled-in pin otherwise floods every layer: 17 GB and hours, then "no path" (#119)
            return None, pairs
        _, c, n, d = heapq.heappop(pq)
        if n in gs:
            path, cur = [], (n, d)
            while cur in prev:
                path.append(cur[0])
                cur = prev[cur]
            path.append(cur[0])
            return path[::-1], pairs
        if best.get((n, d), 1e18) < c:
            continue
        L, cell = n
        moves = []
        for k, (dj, di) in enumerate(D8):
            m = (cell[0] + dj, cell[1] + di)
            if not (0 <= m[0] < H and 0 <= m[1] < W) or (blk[L][m] and (L, m) not in gs) or not turn_ok(d, k):
                continue
            pen = PEN[L][m] if PEN and PEN[L] is not None else 0.0
            moves.append(((L, m), k, c + (1.4142 if k >= 4 else 1.0) * (COST[L] + pen) + (0 if d in (-1, k) else 4.0)))
        if cell in OWN:
            pairs[cell] = cell
            moves += [((L2, cell), -1, c + 2.0) for L2 in range(len(LAYERS)) if L2 != L]
        elif not vm[cell]:
            if cell not in pairs:
                pairs[cell] = pair_site(vm, cell)
            if pairs[cell] is not None:
                moves += [((L2, cell), -1, c + VIA_COST) for L2 in range(len(LAYERS)) if L2 != L]
        for m, k, nc in moves:
            if nc < best.get((m, k), 1e18):
                best[(m, k)] = nc
                prev[(m, k)] = (n, d)
                heapq.heappush(pq, (nc + math.hypot(m[1][0] - gj, m[1][1] - gi) * 0.99, nc, m, k))
    return None, pairs


def xy(cell):
    j, i = cell
    return (round(WX + (i + 0.5) * G, 3), round(WY + (j + 0.5) * G, 3))


def legs_of(path, pairs):
    """Split a layered cell path into per-layer polylines (corners only) and the via pairs at each change."""
    runs, vias, run = [], [], [path[0]]
    for a, z in zip(path, path[1:]):
        if a[0] != z[0]:
            runs.append(run)
            vias.append((xy(a[1]), xy(pairs[a[1]])))
            run = [z]
        else:
            run.append(z)
    runs.append(run)
    out = []
    for r in runs:
        cs = [c for _, c in r]
        keep = [cs[0]] + [cs[i] for i in range(1, len(cs) - 1)
                          if (cs[i][0] - cs[i - 1][0], cs[i][1] - cs[i - 1][1])
                          != (cs[i + 1][0] - cs[i][0], cs[i + 1][1] - cs[i][1])]
        keep += [cs[-1]] if len(cs) > 1 else []
        out.append((r[0][0], [xy(c) for c in keep]))
    return out, vias


def add_track(net, a, z, wd, layer):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])))
    t.SetEnd(pcbnew.VECTOR2I(MM(z[0]), MM(z[1])))
    t.SetWidth(MM(wd))
    t.SetLayer(layer)
    t.SetNetCode(b.FindNet(net).GetNetCode())
    b.Add(t)


def add_via(net, p):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(p[0]), MM(p[1])))
    v.SetWidth(MM(VIA[0]))
    v.SetDrill(MM(VIA[1]))
    v.SetNetCode(b.FindNet(net).GetNetCode())
    b.Add(v)


drc = json.load(open(drc_p, encoding="utf-8"))
results, fails = {}, []
jobs = []  # every leg of every net, shortest first: a long leg routed early walls in a short one (#119)
for v in drc.get("unconnected_items", []):
    net = re.search(r"\[([^\]]+)\]", v["items"][0]["description"]).group(1)
    if net in nets:
        a, z = v["items"]
        jobs.append((math.dist((a["pos"]["x"], a["pos"]["y"]), (z["pos"]["x"], z["pos"]["y"])), net, a, z))
for _, net, a, z in sorted(jobs, key=lambda j: j[0]):
    c = ncls(net)
    wide = c["track"] if c and "track" in c else float(OPT.get("--width", 0.25))
    if True:
        window(a["pos"]["x"], a["pos"]["y"], z["pos"]["x"], z["pos"]["y"])
        ia = find_item(net, a["pos"]["x"], a["pos"]["y"], a["description"])
        iz = find_item(net, z["pos"]["x"], z["pos"]["y"], z["description"])
        if ia is None or iz is None:
            fails.append(f"{net}: item not found {a['description']} / {z['description']}")
            continue
        S = [(n, q) for n, L in enumerate(LAYERS) for q in cells_of(ia, a["pos"]["x"], a["pos"]["y"], L)]
        T = [(n, q) for n, L in enumerate(LAYERS) for q in cells_of(iz, z["pos"]["x"], z["pos"]["y"], L)]
        if not S or not T:
            fails.append(f"{net}: no copper cells {a['description']} / {z['description']}")
            continue
        vm = via_mask(net)
        PEN[:] = [spine_pen() if SPINE_COST is not None and L == pcbnew.In2_Cu else None for L in LAYERS]
        p = None
        for wd in [wide] + ([NECK] if wide > NECK else []):  # the fine-pitch neck (#114) when the class width can't escape
            blk = [draw_items(net, wd, L) for L in LAYERS]
            for n, q in S + T:
                blk[n][q] = False
            p, pairs = astar(blk, vm, S, T)
            if p:
                break
        if not p:
            fails.append(f"{net}: no path {a['description']} -> {z['description']}")
            if os.environ.get("NR_DIAG"):  # blocked cells per layer (dark), via sites (green), ends (red/blue)
                tiles = []
                for n in range(len(LAYERS)):
                    rgb = np.full((H, W, 3), 255, np.uint8)
                    rgb[blk[n]] = (90, 90, 90)
                    rgb[~vm & ~blk[n]] = (190, 240, 190)
                    for m, q in S:
                        rgb[q] = (230, 0, 0)
                    for m, q in T:
                        rgb[q] = (0, 0, 230)
                    tiles.append(Image.fromarray(rgb))
                im = Image.new("RGB", (W * len(tiles) + 10 * len(tiles), H), "white")
                for n, t in enumerate(tiles):
                    im.paste(t, (n * (W + 10), 0))
                im.save(os.path.join(os.environ["NR_DIAG"], f"nr_{net.strip('/').replace('/', '_')}_{len(fails)}.png"))
            continue
        legs, vias = legs_of(p, pairs)
        length = sum(math.dist(u, v) for _, pts in legs for u, v in zip(pts, pts[1:]))
        r = results.setdefault(net, {"legs": [], "vias": []})
        for n, pts in legs:
            if len(pts) > 1:
                r["legs"].append((pts, wd, LAYERS[n]))
                for u, v in zip(pts, pts[1:]):
                    add_track(net, u, v, wd, LAYERS[n])
        for v1, v2 in vias:
            for v in ([v1] if SINGLE else [v1, v2]):
                if any(math.dist(v, (mm(t.GetPosition().x), mm(t.GetPosition().y))) < 0.01 for t in b.GetTracks()
                       if t.GetClass() == "PCB_VIA" and t.GetNetname() == net):
                    continue  # an own via reused, or F -> In2 -> B at one cell
                r["vias"].append(v)
                add_via(net, v)
            if not SINGLE:
                for L2 in LAYERS:
                    r["legs"].append(([v1, v2], wd, L2))
                    add_track(net, v1, v2, wd, L2)
        print(f"{net}: {a['description'][:34]} -> {z['description'][:34]}: {length:.1f} mm, "
              f"{len(vias)} hop(s), {wd} mm" + (" (neck)" if wd != wide else ""))
        sys.stdout.flush()

for spec in filter(None, OPT.get("--stitch", "").split(",")):
    spec, _, rad = spec.partition("@")
    STITCH_R = float(rad or 3.0)
    RELAX = 0.15 if spec.endswith("~") else None
    spec = spec.rstrip("~")
    rp, _, cnt = spec.partition(":")
    ref, pn = rp.split(".")
    pad = b.FindFootprintByReference(ref).FindPadByNumber(pn)
    net = pad.GetNetname()
    cx, cy = mm(pad.GetPosition().x), mm(pad.GetPosition().y)
    window(cx, cy, cx, cy, m=STITCH_R + 1.0)
    for k in range(int(cnt or 1)):
        vm = via_mask(net)
        ok = False
        for wd in (0.3, 0.2):
            blk = [draw_items(net, wd, L) for L in LAYERS]
            S0 = [(0, q) for q in cells_of(pad, cx, cy, LAYERS[0])]
            for _, q in S0:
                blk[0][q] = False
            jc, ic = (cy - WY) / G, (cx - WX) / G
            rr = STITCH_R / G
            T = [(0, (j, i)) for j in range(H) for i in range(W)
                 if (j - jc) ** 2 + (i - ic) ** 2 <= rr * rr and not vm[j, i] and not blk[0][j, i]]
            if not S0 or not T:
                continue
            OWN.clear()
            p, pairs = astar(blk, vm, S0, T)
            if p:
                ok = True
                break
        if not ok:
            if os.environ.get("STITCH_DIAG"):
                im = np.zeros((H, W, 3), np.uint8)
                im[blk[0]] = (90, 90, 90)
                im[~vm] = (0, 160, 0)
                im[~vm & blk[0]] = (200, 120, 0)
                for _, q in S0:
                    im[q] = (255, 0, 0)
                Image.fromarray(im).resize((W * 2, H * 2)).save(os.path.join(os.path.dirname(out_p), f"st_{ref}_{pn}.png"))
            fails.append(f"{net}: no via site for {ref}.{pn} (via {k + 1}); start cells {len(S0)}, sites {len(T)}")
            break
        cs = [c for _, c in p]  # corners from the cell steps: rounded mm would keep every diagonal step
        keep = [xy(cs[0])] + [xy(cs[i]) for i in range(1, len(cs) - 1)
                              if (cs[i][0] - cs[i - 1][0], cs[i][1] - cs[i - 1][1])
                              != (cs[i + 1][0] - cs[i][0], cs[i + 1][1] - cs[i][1])] + [xy(cs[-1])]
        r = results.setdefault(net, {"legs": [], "vias": []})
        if len(keep) > 1:
            r["legs"].append((keep, wd, LAYERS[0]))
            for u, v in zip(keep, keep[1:]):
                add_track(net, u, v, wd, LAYERS[0])
        r["vias"].append(keep[-1])
        add_via(net, keep[-1])
        L = sum(math.dist(u, v) for u, v in zip(keep, keep[1:]))
        print(f"{net}: {ref}.{pn} via {k + 1} at ({keep[-1][0] - OX:.2f}, {keep[-1][1] - OY:.2f}), stub {L:.2f} mm x {wd}")
        sys.stdout.flush()

with open(out_p, "w", encoding="utf-8") as f:
    for net, r in results.items():
        f.write(f'[[route]]\nname = "{net} {OPT.get("--name", "coil")}"\nnet = "{net}"\nlegs = [\n')
        for pts, wd, L in r["legs"]:
            f.write("  { path = [" + ", ".join(f"[{round(x - OX, 3)}, {round(y - OY, 3)}]" for x, y in pts)
                    + f"], width = {wd}" + ("" if L == pcbnew.F_Cu else f', layer = "{b.GetLayerName(L)}"') + " },\n")
        f.write("]\n")
        if r["vias"]:
            f.write("vias = [" + ", ".join(f"[{round(x - OX, 3)}, {round(y - OY, 3)}]" for x, y in r["vias"])
                    + f"]\nvia = [{VIA[0]}, {VIA[1]}]\n")
        f.write("\n")
b.Save(out_p.rsplit(".", 1)[0] + ".kicad_pcb")
print("FAILED:" if fails else "all routed", *fails, sep="\n  ")
