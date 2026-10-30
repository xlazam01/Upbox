"""Copper polish for pcbgen --polish, after --route (#208, docs/research/copper-polish.md T1, S1-S3): teardrops on
the routed joints and GND stitching vias in the outer pours ([[pour]]).

Teardrops: KiCad's own generator. pcbnew's Python can only set each pad's and via's teardrop parameters, so
--polish sets them and then lets kicad-cli refill and save the board (`drc --refill-zones --save-board`), which
draws the teardrop zones. Stitching: a row of vias 1 mm inside each pour's fill, every `pitch` along it, into the
L2 GND plane. Fill that stays farther than `pitch` from every via of the pour's net is listed, not deleted."""

import fnmatch
import math

import pcbnew
import layout
import pcbgen
from pcbgen import mm, to_mm, vec

STITCH = "pcbgen stitching"


def teardrops(board, cfg):
    """KiCad 10's defaults as decided: best length 50 % (max 1.0 mm), width 100 % (max 2.0 mm), straight edges,
    on joints where the track is narrower than 90 % of the pad, and none on a pad in a pour of its own net."""
    t = cfg.get("teardrops", {})
    items = [p for fp in board.GetFootprints() for p in fp.Pads()] + \
            [v for v in board.GetTracks() if v.GetClass() == "PCB_VIA"]
    for it in items:
        it.SetTeardropsEnabled(True)
        it.SetTeardropBestLengthRatio(t.get("length", 0.5))
        it.SetTeardropMaxLength(mm(t.get("max_length", 1.0)))
        it.SetTeardropBestWidthRatio(t.get("width", 1.0))
        it.SetTeardropMaxWidth(mm(t.get("max_width", 2.0)))
        it.SetTeardropCurved(False)
        it.SetTeardropPreferZoneConnections(True)
        it.SetTeardropMaxTrackWidth(t.get("max_track", 0.9))
    return len(items)


def circle(x, y, r, n=16):
    p = pcbnew.SHAPE_POLY_SET()
    p.NewOutline()
    for i in range(n):
        a = 2 * math.pi * i / n
        p.Append(mm(x + r * math.cos(a)), mm(y + r * math.sin(a)))
    return p


def pours(board, cfg):
    """The outer pours of [[pour]], with their fill per layer."""
    g = layout.group(board, layout.POURS)
    names = {p["name"] for p in cfg.get("pour", [])}
    return [z for z in (g.GetItems() if g else []) if isinstance(z, pcbnew.ZONE) and z.GetZoneName() in names]


def stitch(board, cfg):
    """GND stitching vias (S1-S3): candidates every `pitch` along each pour's fill, inset by `edge`; a candidate
    is kept when it is clear of every other net's copper on every layer by that net's clearance, outside via
    keep-outs and the board-edge setback, and at least `pitch` / 2 from the net's other vias."""
    s = cfg.get("stitch", {})
    pitch, edge = s.get("pitch", 5.5), s.get("edge", 1.0)
    size = cfg["rules"]["min_via"]
    r = size[0] / 2
    b = cfg["board"]
    ox, oy = b["origin"]
    setback = cfg["rules"]["copper_edge"] + r
    keepouts = [z for z in board.Zones() if z.GetIsRuleArea() and z.GetDoNotAllowVias()]
    planes = {p["name"] for p in cfg.get("plane", [])}
    classes = cfg.get("netclass", [])

    def clearance(n):
        c = next((c for c in classes if any(fnmatch.fnmatch(n, p) for p in pcbgen.patterns(c))), None)
        return c["clearance"] if c else cfg["rules"]["min_clearance"]

    g = layout.group(board, STITCH, create=True)
    added = 0
    for z in pours(board, cfg):
        net = z.GetNetname()
        layer = z.GetFirstLayer()
        others = [(p.GetEffectiveShape(L), clearance(p.GetNetname()), L) for fp in board.GetFootprints()
                  for p in fp.Pads() for L in (pcbnew.F_Cu, pcbnew.B_Cu) if p.GetNetname() != net and p.IsOnLayer(L)]
        others += [(t.GetEffectiveShape(L), clearance(t.GetNetname()), L) for t in board.GetTracks()
                   for L in (pcbnew.F_Cu, pcbnew.B_Cu) if t.GetNetname() != net and t.IsOnLayer(L)
                   and t.GetClass() != "PCB_VIA"]
        # another net's via: both antipads cut the inner planes, so keep the plane's web between them (#209 V3);
        # closer, a stitching via can cut that via off its plane
        web = cfg.get("copper", {}).get("via_web", 0.3)
        others += [(v.GetEffectiveShape(pcbnew.F_Cu), 2 * clearance(v.GetNetname()) + web, pcbnew.F_Cu)
                   for v in board.GetTracks() if v.GetClass() == "PCB_VIA" and v.GetNetname() != net]
        zones = [o for o in board.Zones() if not o.GetIsRuleArea() and o.GetNetname() != net
                 and o.GetZoneName() not in planes]
        mine = [(to_mm(v.GetPosition().x), to_mm(v.GetPosition().y)) for v in board.GetTracks()
                if v.GetClass() == "PCB_VIA" and v.GetNetname() == net]
        fill = z.GetFilledPolysList(layer)
        if fill is None:
            continue
        inset = pcbnew.SHAPE_POLY_SET(fill)
        inset.Inflate(-mm(edge), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, mm(0.01))
        for k in range(inset.OutlineCount()):
            for ch in [inset.Outline(k)] + [inset.Hole(k, h) for h in range(inset.HoleCount(k))]:
                pts = [(to_mm(ch.CPoint(i).x), to_mm(ch.CPoint(i).y)) for i in range(ch.PointCount())]
                walked, nxt = 0.0, 0.0
                for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
                    ln = math.hypot(x1 - x0, y1 - y0)
                    while nxt <= walked + ln and ln > 0:
                        t = (nxt - walked) / ln
                        x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
                        nxt += pitch
                        if not (ox + setback <= x <= ox + b["width"] - setback
                                and oy + setback <= y <= oy + b["length"] - setback):
                            continue
                        if any(math.hypot(x - vx, y - vy) < pitch / 2 for vx, vy in mine):
                            continue
                        p = vec(x, y)
                        if any(k.Outline().Contains(p) for k in keepouts):
                            continue
                        if any(sh.Collide(p, mm(r + gap)) for sh, gap, _ in others):
                            continue
                        if any(o.HitTestFilledArea(L, p, mm(r + clearance(o.GetNetname())))
                               for o in zones for L in o.GetLayerSet().Seq()):
                            continue
                        v = layout.via(board, net, (x, y), size)
                        g.AddItem(v)
                        mine.append((x, y))
                        added += 1
                    walked += ln
    return added


def fingers(board, cfg):
    """Pour fill farther than `pitch` from every via of its net: each piece over 1 mm², as (x, y, area) in the
    board frame. Listed for review, not deleted (#208)."""
    pitch = cfg.get("stitch", {}).get("pitch", 5.5)
    ox, oy = cfg["board"]["origin"]
    out = []
    for z in pours(board, cfg):
        layer = z.GetFirstLayer()
        fill = z.GetFilledPolysList(layer)
        if fill is None:
            continue
        reach = pcbnew.SHAPE_POLY_SET()
        for v in board.GetTracks():
            if v.GetClass() == "PCB_VIA" and v.GetNetname() == z.GetNetname():
                reach.BooleanAdd(circle(to_mm(v.GetPosition().x), to_mm(v.GetPosition().y), pitch))
        left = pcbnew.SHAPE_POLY_SET(fill)
        left.BooleanSubtract(reach)
        for k in range(left.OutlineCount()):
            area = abs(left.Outline(k).Area()) / 1e12
            if area > 1.0:
                c = left.Outline(k).BBox().Centre()
                out.append((board.GetLayerName(layer), to_mm(c.x) - ox, to_mm(c.y) - oy, area))
    return sorted(out)


def report(board, cfg):
    """The summary lines: stitching vias and teardrops on the board, and the listed fingers."""
    g = layout.group(board, STITCH)
    n = sum(1 for v in g.GetItems()) if g else 0
    tds = sum(1 for z in board.Zones() if z.IsTeardropArea())
    if not n and not tds:
        return []
    lines = [f"info polish: {n} GND stitching vias at {cfg.get('stitch', {}).get('pitch', 5.5)} mm, {tds} teardrops"]
    f = fingers(board, cfg)
    lines += [f"warn polish finger {L} ({x:.1f}, {y:.1f}): {a:.1f} mm² farther than the pitch from a via"
              for L, x, y, a in f]
    lines.append(f"info polish: {len(f)} fingers listed for review")
    return lines
