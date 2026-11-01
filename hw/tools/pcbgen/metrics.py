"""Pre-route placement metrics for pcbgen --check (#165, pcb-layout §6.4): HPWL and ratsnest (MST) length,
ratsnest crossings, and a congestion map. Reported, never failed: they score placements against each other.

A net counts when it is a signal net: not a [[plane]] net, not a net with a pour (its copper is checked by the
carrier and spine checks), not in [metrics] `power` (reported on its own line), and with pads in two places."""

import fnmatch
import math
import os

import numpy as np
import pcbnew
import layout
from pcbgen import to_mm

PX = 10  # raster pixels per mm for the free-copper map


def match(name, patterns):
    return any(fnmatch.fnmatchcase(name, p) for p in patterns)


def mst(pts):
    """Prim's minimum spanning tree on pad centres: the ratsnest KiCad draws, as (a, b) point pairs."""
    n = len(pts)
    if n < 2:
        return []
    p = np.array(pts)
    used = np.zeros(n, bool)
    used[0] = True
    best = np.hypot(*(p - p[0]).T)
    frm = np.zeros(n, int)
    segs = []
    for _ in range(n - 1):
        d = np.where(used, np.inf, best)
        j = int(np.argmin(d))
        segs.append((pts[frm[j]], pts[j]))
        used[j] = True
        dj = np.hypot(*(p - p[j]).T)
        closer = dj < best
        best = np.where(closer, dj, best)
        frm = np.where(closer, j, frm)
    return segs


def crossings(segs):
    """Pairs of segments of different nets that cross (a shared end point is not a crossing). segs: (net, a, b)."""
    if len(segs) < 2:
        return np.zeros(0, int), np.zeros(0, int)
    a = np.array([s[1] for s in segs])
    b = np.array([s[2] for s in segs])
    net = np.array([s[0] for s in segs])
    i, j = np.triu_indices(len(segs), 1)
    keep = net[i] != net[j]
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    keep &= (lo[i] <= hi[j]).all(1) & (lo[j] <= hi[i]).all(1)  # bounding boxes overlap
    i, j = i[keep], j[keep]

    def side(p, q, r):
        return np.sign((q[:, 0] - p[:, 0]) * (r[:, 1] - p[:, 1]) - (q[:, 1] - p[:, 1]) * (r[:, 0] - p[:, 0]))

    s1, s2 = side(a[i], b[i], a[j]), side(a[i], b[i], b[j])
    s3, s4 = side(a[j], b[j], a[i]), side(a[j], b[j], b[i])
    x = (s1 * s2 < 0) & (s3 * s4 < 0)  # proper crossings only: touching or collinear pads are not counted
    return i[x], j[x]


def signal_layers(board):
    """The routing layers: the outer copper, less the layers a [[plane]] fills."""
    return [pcbnew.F_Cu, pcbnew.B_Cu]


def free_map(board, cfg, layer, nx, ny, ox, oy, planes):
    """1 where the router may still put copper on `layer`, at PX per mm: off the pads, pours (other than plane
    nets'), tracks and rule areas that forbid tracks."""
    from PIL import Image, ImageDraw
    im = Image.new("L", (nx * PX, ny * PX), 1)
    d = ImageDraw.Draw(im)
    gap = cfg["rules"].get("min_clearance", 0.15)
    px = lambda v, o: (to_mm(v) - o) * PX

    def poly(ps, value):
        for k in range(ps.OutlineCount()):
            ol = ps.Outline(k)
            d.polygon([(px(ol.CPoint(m).x, ox), px(ol.CPoint(m).y, oy)) for m in range(ol.PointCount())], fill=value)
            for h in range(ps.HoleCount(k)):
                hl = ps.Hole(k, h)
                d.polygon([(px(hl.CPoint(m).x, ox), px(hl.CPoint(m).y, oy)) for m in range(hl.PointCount())],
                          fill=1)

    for z in board.Zones():
        if z.GetIsRuleArea():
            if z.GetDoNotAllowTracks() and z.IsOnLayer(layer):
                o = pcbnew.SHAPE_POLY_SET(z.Outline())
                poly(o, 0)
        elif z.IsOnLayer(layer) and z.GetNetname() not in planes:
            f = z.GetFilledPolysList(layer)
            if f is not None:
                poly(pcbnew.SHAPE_POLY_SET(f), 0)
    for fp in board.GetFootprints():
        for p in fp.Pads():
            if p.IsOnLayer(layer):
                s = pcbnew.SHAPE_POLY_SET()
                p.TransformShapeToPolygon(s, layer, pcbnew.FromMM(gap), pcbnew.FromMM(0.01), pcbnew.ERROR_INSIDE)
                poly(s, 0)
    for t in board.GetTracks():
        if t.IsOnLayer(layer):
            w = (to_mm(t.GetWidth(layer) if t.GetClass() == "PCB_VIA" else t.GetWidth()) + 2 * gap) * PX
            s, e = t.GetStart(), t.GetEnd()
            d.line([(px(s.x, ox), px(s.y, oy)), (px(e.x, ox), px(e.y, oy))], fill=0, width=max(1, round(w)))
    a = np.asarray(im, float)
    return a.reshape(ny, PX, nx, PX).mean((1, 3))  # free fraction per 1 mm cell


def congestion(board, cfg, segs, ox, oy, nx, ny, planes):
    """RUDY demand over the free routing capacity of the signal layers, per 1 mm cell. Each ratsnest segment's
    L-route length is spread over its bounding box in proportion to each cell's free capacity, so copper the
    router has to go round (pours, header pins) takes none and pushes the demand onto the cells beside it.
    Capacity: free fraction x 1 mm / (track + clearance), summed over F.Cu and B.Cu."""
    r = cfg["rules"]
    pitch = r.get("track", 0.2) + r["min_clearance"]  # the Default net class's track, as write_rules sets it
    cap = sum(free_map(board, cfg, L, nx, ny, ox, oy, planes) for L in signal_layers(board)) / pitch
    demand = np.zeros((ny, nx))
    for _, (x0, y0), (x1, y1) in segs:
        xa, xb = sorted((x0 - ox, x1 - ox))
        ya, yb = sorted((y0 - oy, y1 - oy))
        w, h = max(xb - xa, 1.0), max(yb - ya, 1.0)  # at least one cell wide: a straight run still takes a track
        cx, cy = (xa + xb) / 2, (ya + yb) / 2
        xa, xb, ya, yb = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2
        i0, i1 = max(int(math.floor(xa)), 0), min(int(math.ceil(xb)), nx)
        j0, j1 = max(int(math.floor(ya)), 0), min(int(math.ceil(yb)), ny)
        if i0 >= i1 or j0 >= j1:
            continue
        fx = np.minimum(xb, np.arange(i0, i1) + 1) - np.maximum(xa, np.arange(i0, i1))
        fy = np.minimum(yb, np.arange(j0, j1) + 1) - np.maximum(ya, np.arange(j0, j1))
        area = np.outer(fy, fx)
        wgt = area * cap[j0:j1, i0:i1]
        if wgt.sum() < 1e-6:  # the whole box is blocked: spread it evenly, it shows as over capacity
            wgt = area
        demand[j0:j1, i0:i1] += (abs(x1 - x0) + abs(y1 - y0)) * wgt / wgt.sum()
    util = np.where(cap > 0.05, demand / np.maximum(cap, 1e-9), np.where(demand > 0, 9.99, 0.0))
    return util, demand


def heatmap(util, path):
    """Congestion as a PNG, 8 px per mm: white 0, yellow 0.5, red 0.7 and above."""
    from PIL import Image
    u = np.clip(util / 0.7, 0, 1)
    rgb = np.stack([np.full_like(u, 255), 255 * (1 - u * u), 255 * (1 - np.clip(2 * u, 0, 1))], -1)
    rgb[util > 0.7] = (200, 0, 0)
    Image.fromarray(rgb.astype(np.uint8)).resize((util.shape[1] * 8, util.shape[0] * 8), Image.NEAREST).save(path)


def run(board, cfg, comps, out=None):
    """Lines for the summary: per block, the inter-block nets, the board total and the congestion map."""
    m = cfg.get("metrics", {})
    b = cfg["board"]
    ox, oy = b["origin"]
    nx, ny = int(math.ceil(b["width"])), int(math.ceil(b["length"]))
    planes = {p["net"] for p in cfg.get("plane", [])}
    poured = {z.GetNetname() for z in board.Zones() if not z.GetIsRuleArea()}
    g = layout.group(board, layout.COPPER)  # a narrow pour drawn as a strip of track still counts as poured (#207)
    poured |= {t.GetNetname() for sub in (g.GetItems() if g else []) if isinstance(sub, pcbnew.PCB_GROUP)
               for t in sub.GetItems()}
    power, critical, weight = m.get("power", []), m.get("critical", []), m.get("critical_weight", 3)

    sheet = lambda ref: comps.get(ref, {}).get("sheet", "/").strip("/") or "board"
    pads = {}
    for fp in board.GetFootprints():
        for p in fp.Pads():
            n = p.GetNetname()
            if n and not n.startswith("unconnected-"):
                c = p.GetPosition()
                pads.setdefault(n, {}).setdefault((round(to_mm(c.x), 3), round(to_mm(c.y), 3)), sheet(fp.GetReference()))

    blocks, segs, inter, power_len = {}, [], [], {}
    for n in sorted(pads):
        if n in planes or n in poured or len(pads[n]) < 2:
            continue
        pts = sorted(pads[n])
        s = mst(pts)
        length = sum(math.dist(a, c) for a, c in s)
        if match(n, power):
            power_len[n] = length
            continue
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        hpwl = (max(xs) - min(xs) + max(ys) - min(ys)) * (weight if match(n, critical) else 1)
        owners = set(pads[n].values())
        key = owners.pop() if len(owners) == 1 else None
        segs += [(n, a, c) for a, c in s]
        if key is None:
            inter.append((length, n, sorted(set(pads[n].values()))))
            key = "inter-block"
        e = blocks.setdefault(key, {"nets": 0, "hpwl": 0.0, "mst": 0.0, "x": 0})
        e["nets"] += 1
        e["hpwl"] += hpwl
        e["mst"] += length

    ci, cj = crossings(segs)
    net_block = {}
    for n in pads:
        o = set(pads[n].values())
        net_block[n] = o.pop() if len(o) == 1 else "inter-block"
    for i, j in zip(ci, cj):
        bi, bj = net_block[segs[i][0]], net_block[segs[j][0]]
        blocks[bi]["x"] += 1
        if bj != bi:
            blocks[bj]["x"] += 1

    lines = ["info metrics: HPWL (critical nets x%g), ratsnest length and crossings of the signal nets; planes, poured"
             " nets and power nets excluded (#165)" % weight]
    for k in sorted(blocks, key=lambda k: (k == "inter-block", k)):
        e = blocks[k]
        lines.append(f"info metrics {k}: {e['nets']} nets, HPWL {e['hpwl']:.0f} mm, ratsnest {e['mst']:.0f} mm, "
                     f"{e['x']} crossings")
    tot = {f: sum(e[f] for e in blocks.values()) for f in ("nets", "hpwl", "mst")}
    lines.append(f"info metrics board: {tot['nets']} nets, HPWL {tot['hpwl']:.0f} mm, ratsnest {tot['mst']:.0f} mm, "
                 f"{len(ci)} crossings")
    for n, length in sorted(power_len.items()):
        lines.append(f"info metrics power {n}: ratsnest {length:.0f} mm (not in the totals)")
    for length, n, owners in sorted(inter, reverse=True)[:m.get("longest", 10)]:
        lines.append(f"info metrics longest {n}: {length:.1f} mm, {' + '.join(owners)}")

    util, _ = congestion(board, cfg, segs, ox, oy, nx, ny, planes)
    blocked = util >= 9.99  # demand in a cell with no free copper: pin to pin inside a pin field, a fan-out's job
    util = np.where(blocked, 0.0, util)
    inside = util[util > 0]
    p95 = float(np.percentile(inside, 95)) if inside.size else 0.0
    over = int((util > 0.7).sum())
    j, i = np.unravel_index(int(np.argmax(util)), util.shape)
    lines.append(f"{'warn' if over else 'ok  '} congestion: max {util.max():.2f} at ({i + 0.5:.1f}, {j + 0.5:.1f}), "
                 f"95th percentile {p95:.2f}, {over} cells over 0.7 (1 mm grid, F.Cu + B.Cu); "
                 f"{int(blocked.sum())} blocked cells with demand left out")
    for blk in cfg.get("block", []):
        cells = [util[max(int(y0), 0):int(math.ceil(y1)), max(int(x0), 0):int(math.ceil(x1))]
                 for x0, y0, x1, y1 in blk.get("rects", [])]
        cells = [c for c in cells if c.size]
        if cells:
            mx = max(float(c.max()) for c in cells)
            n_over = sum(int((c > 0.7).sum()) for c in cells)
            lines.append(f"info congestion {blk['sheet']}: max {mx:.2f}, {n_over} cells over 0.7")
    if out:
        heatmap(util, os.path.join(out, "congestion.png"))
    return lines
