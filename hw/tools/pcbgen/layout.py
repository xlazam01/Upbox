"""Block placement, the script's power copper and autorouting for pcbgen (ADR 0012).

Board frame: origin = the board's top-left corner, x right, y down (KiCad sheet axes); `[board] origin` is where
that corner sits on the sheet. A block's parts are placed relative to its anchor part by schematic `Role`, from
`[placement.<sheet file stem>]`, once per `[[block]]` instance that has an `at`.

The script's copper (planes, block copper, spine pours and via arrays, fan-out) lives in the group COPPER and is
redrawn on every --place. The autorouter's tracks and vias live in ROUTED, locked between its stages, and the outer
pours of --route in POURS. Anything else that is copper was routed or locked by hand.
"""

import fnmatch
import math
import os
import re
import subprocess
import time

import pcbnew
import pcbgen
from pcbgen import mm, to_mm, vec

COPPER = "pcbgen copper"
POURS = "pcbgen pours"
ROUTED = "pcbgen routed"
DEFERRED = "deferred"  # the DSN class of the nets a `local` route stage leaves to later stages
TRACK_MAX = 4.0  # a straight script pour narrower than this (mm) is drawn as a track (MartinLaza, 2026-10-30)
LAYER_NO = {"F.Cu": 1, "In1.Cu": 2, "In2.Cu": 3, "B.Cu": 4}
# Freerouting 1.9.0 jar on Java 17: the 2.5.0 native Windows CLI crashes on loading a board (GraalVM
# serialization error) and 2.x jars need Java 21.
FREEROUTING = os.environ.get("FREEROUTING", "C:/Users/marti/tools/freerouting-1.9.0/freerouting-1.9.0.jar")


# --- groups and state ------------------------------------------------------------------------------------------

def group(board, name, create=False):
    g = next((g for g in board.Groups() if g.GetName() == name), None)
    if g is None and create:
        g = pcbnew.PCB_GROUP(board)
        g.SetName(name)
        board.Add(g)
    return g


def flat(g):
    """A group's items with nested groups opened: a strip's tracks sit in a group named after the strip (#207)."""
    for it in list(g.GetItems()):
        if isinstance(it, pcbnew.PCB_GROUP):
            yield from flat(it)
        else:
            yield it


def drop_items(board, g):
    for item in list(g.GetItems()):
        g.RemoveItem(item)
        if isinstance(item, pcbnew.PCB_GROUP):
            drop_items(board, item)
        board.Delete(item)


def drop_group(board, name):
    g = group(board, name)
    if g is None:
        return
    drop_items(board, g)
    board.Delete(g)


def footprint_state(board):
    """What routing depends on: every footprint's position (to 1 µm: the SES import snaps placements to the
    Specctra grid), side, footprint and pad nets."""
    return {fp.GetReference(): (round(fp.GetPosition().x, -3), round(fp.GetPosition().y, -3),
                                round(fp.GetOrientationDegrees(), 3),
                                fp.IsFlipped(), str(fp.GetFPID().GetLibItemName()),
                                tuple((p.GetNumber(), p.GetNetname()) for p in fp.Pads()))
            for fp in board.GetFootprints()}


def copper_signature(items):
    sig = []
    for it in items:
        if isinstance(it, pcbnew.ZONE):
            o = it.Outline()
            pts = tuple((o.CVertex(i).x, o.CVertex(i).y) for i in range(o.TotalVertices()))
            sig.append(("zone", it.GetZoneName(), it.GetNetname(), it.GetFirstLayer(), it.GetAssignedPriority(),
                        it.GetLocalClearance(), it.GetCornerSmoothingType(), it.GetCornerRadius(), pts))
        elif it.GetClass() == "PCB_VIA":
            sig.append(("via", it.GetPosition().x, it.GetPosition().y, it.GetNetname(), it.GetWidth(pcbnew.F_Cu),
                        it.GetDrill()))
        else:
            sig.append(("track", it.GetStart().x, it.GetStart().y, it.GetEnd().x, it.GetEnd().y, it.GetLayer(),
                        it.GetNetname(), it.GetWidth()))
    return sorted(sig, key=repr)


def clear_routing(board):
    """Delete the autorouted copper: the ROUTED group (locked between --route stages), and every other track and
    via that is neither the script's nor locked by hand."""
    g = group(board, COPPER)
    ours = {it.m_Uuid.AsString() for it in flat(g)} if g else set()
    r = group(board, ROUTED)
    n = len(list(flat(r))) if r else 0
    drop_group(board, ROUTED)
    gone = [t for t in board.GetTracks() if not t.IsLocked() and t.m_Uuid.AsString() not in ours]
    for t in gone:
        board.Delete(t)
    gone += [None] * n
    drop_group(board, POURS)
    drop_group(board, "pcbgen stitching")  # --polish (#208)
    for z in [z for z in board.Zones() if z.IsTeardropArea()]:  # KiCad's teardrops on the routed joints
        board.Delete(z)
    return len(gone)


# --- copper primitives -----------------------------------------------------------------------------------------

def zone(board, net, layer, pts, priority=0, name="", solid=False, poly=None):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNetCode(board.FindNet(net).GetNetCode())
    z.SetAssignedPriority(priority)
    z.SetZoneName(name or net)
    z.SetLocalClearance(0)  # KiCad's 0.5 mm zone default would beat the net-class clearance (0.15 / 0.3 mm)
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)  # KiCad's default today, set so it stays (#207)
    z.SetMinThickness(mm(0.2))
    z.SetThermalReliefGap(mm(0.3))
    z.SetThermalReliefSpokeWidth(mm(0.4))
    if solid:  # current path: solid, no thermal spokes
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    if poly is not None:
        z.Outline().Append(poly)  # a copy: SetOutline would take the Python-owned polygon and crash the save
    else:
        outline = z.Outline()
        outline.NewOutline()
        for x, y in pts:
            outline.Append(mm(x), mm(y))
    board.Add(z)
    return z


def keepout(board, name, pts):
    """A rule area that forbids tracks and vias but keeps pads, footprints and zone fills: the planes stay whole
    under it, and Freerouting gets it as a keep-out in the DSN."""
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetZoneName(name)
    z.SetLayerSet(pcbnew.LSET.AllCuMask(board.GetCopperLayerCount()))
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    z.SetDoNotAllowZoneFills(False)
    poly = z.Outline()
    poly.NewOutline()
    for x, y in pts:
        poly.Append(mm(x), mm(y))
    board.Add(z)
    return z


def fillet(z):
    """Round the zone's outline corners, the radius growing with the pour: a fifth of its mean width
    (2 x area / perimeter), 0.25 to 1.0 mm, in 0.05 mm steps (#207; MartinLaza, 2026-10-30: small pours small
    fillets, large ones larger). KiCad takes one radius per zone, so the cap keeps a merged pour's narrow arm from
    turning into a half-circle. KiCad's fillet rounds only the outline's outward corners; the inward ones are
    rounded here by closing the outline (grow by r, shrink by r), which adds an r-radius arc in each."""
    o = z.Outline()
    area = o.Area() / 1e12
    perim = 0.0
    for k in range(o.OutlineCount()):
        ol = o.Outline(k)
        n = ol.PointCount()
        perim += sum(math.dist((ol.CPoint(i).x, ol.CPoint(i).y), (ol.CPoint((i + 1) % n).x, ol.CPoint((i + 1) % n).y))
                     for i in range(n)) / 1e6
    r = min(1.0, max(0.25, round(0.2 * 2 * area / perim / 0.05) * 0.05)) if perim else 0.25
    closed = pcbnew.SHAPE_POLY_SET(o)
    closed.Inflate(mm(r), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, mm(0.005))
    closed.Inflate(-mm(r), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, mm(0.005))
    closed.Simplify()
    o.RemoveAllContours()
    o.Append(closed)  # a copy: SetOutline would take the Python-owned polygon and crash the save
    z.SetCornerSmoothingType(pcbnew.ZONE_SETTINGS.SMOOTHING_FILLET)
    z.SetCornerRadius(mm(r))


def merge_pours(board, g, zones, planes, carriers=()):
    """One zone per connected piece of a net's script pours on a layer (#207): separate rects each round their own
    fill, which leaves notches where they meet. Pours merge when they share net, layer, pad connection and
    clearance; each piece takes the name of a pour inside it (one a net class's `carrier` pattern names first, so
    the carrier check still finds it, else the largest), the first pour's place in `zones` (the #170 order) and
    the highest priority of its pours."""
    keyed = {}
    for i, z in enumerate(zones):
        if z.GetZoneName() in planes:
            continue
        keyed.setdefault((z.GetNetname(), z.GetFirstLayer(), z.GetPadConnection(), z.GetLocalClearance()), []).append(i)
    out = list(zones)
    for (net, layer, conn, clear), idx in keyed.items():
        if len(idx) < 2:
            continue
        u = pcbnew.SHAPE_POLY_SET()
        for i in idx:
            u.BooleanAdd(zones[i].Outline())
        u.Simplify()
        prio = max(zones[i].GetAssignedPriority() for i in idx)
        pieces = []
        for k in range(u.OutlineCount()):
            p = pcbnew.SHAPE_POLY_SET()
            p.AddOutline(u.Outline(k))
            for h in range(u.HoleCount(k)):
                p.AddHole(u.Hole(k, h))
            inside = [zones[i] for i in idx if p.Contains(zones[i].GetBoundingBox().Centre())] or [zones[idx[0]]]
            named = [z for z in inside if any(fnmatch.fnmatch(z.GetZoneName(), c) for c in carriers)]
            name = (named or sorted(inside, key=lambda z: -z.Outline().Area()))[0].GetZoneName()
            z = zone(board, net, layer, None, priority=prio, name=name,
                     solid=conn == pcbnew.ZONE_CONNECTION_FULL, poly=p)
            z.SetLocalClearance(clear)
            g.AddItem(z)
            pieces.append(z)
        for i in idx:
            g.RemoveItem(zones[i])
            board.Delete(zones[i])
            out[i] = None
        out[idx[0]] = pieces
    merged = []
    for z in out:
        if isinstance(z, list):
            merged += z
        elif z is not None:
            merged.append(z)
    return merged


def strip(board, g, net, layer, box, name, anchors, blocked, pours):
    """A straight pour narrower than TRACK_MAX as a track along its centreline (#207), in a group named after it so
    the carrier checks still find it. The track is split at every same-net pad and via the centreline crosses, and
    inside every same-net pour it crosses, so each one holds a track end (KiCad connects by end points).
    The reason, and nothing drawn, when the strip has to stay a pour (None when drawn): a pad or via of the net touches it off the
    centreline, or copper of another net comes nearer the track than their clearance (`blocked`: pads, vias,
    tracks and pours, each with its clearance), which a pour flows round and a track would short."""
    x0, y0, x1, y1 = box
    w, ln = min(x1 - x0, y1 - y0), max(x1 - x0, y1 - y0)
    if ln - w < 0.05:
        return "square"
    horiz = x1 - x0 >= y1 - y0
    c = (y0 + y1) / 2 if horiz else (x0 + x1) / 2
    lo, hi = (x0, x1) if horiz else (y0, y1)  # to the strip's ends: the round caps overlap the copper met there
    seg = pcbnew.SEG(vec(lo, c), vec(hi, c)) if horiz else pcbnew.SEG(vec(c, lo), vec(c, hi))
    for shape, gap in blocked:
        if shape.Collide(seg, mm(gap + w / 2) - 1):
            return "another net's copper within clearance"
    cuts = {lo, hi}
    for z in pours:  # a same-net pour the strip meets: a cut inside it, or the strip stays a pour
        bb = z.GetBoundingBox()
        if (to_mm(bb.GetRight()) < x0 - 0.01 or to_mm(bb.GetLeft()) > x1 + 0.01
                or to_mm(bb.GetBottom()) < y0 - 0.01 or to_mm(bb.GetTop()) > y1 + 0.01):
            continue
        a, b = (to_mm(bb.GetLeft()), to_mm(bb.GetRight())) if horiz else (to_mm(bb.GetTop()), to_mm(bb.GetBottom()))
        a, b = max(a, lo), min(b, hi)
        t = (a + b) / 2
        if a > b or not z.Outline().Contains(vec(t, c) if horiz else vec(c, t)):
            return "meets a pour of its net along its side"  # a pour joins there, a track end would not
        cuts.add(t)
    for ax, ay, item in anchors:
        bb = item.GetBoundingBox()
        if to_mm(bb.GetRight()) < x0 or to_mm(bb.GetLeft()) > x1 or to_mm(bb.GetBottom()) < y0 or to_mm(bb.GetTop()) > y1:
            continue  # not touching the strip
        t = min(max(ax if horiz else ay, lo), hi)
        q = vec(t, c) if horiz else vec(c, t)
        if not item.HitTest(q, 0):
            return "a pad or via of its net off the centreline"
        cuts.add(t)
    sub = pcbnew.PCB_GROUP(board)
    sub.SetName(name)
    board.Add(sub)
    g.AddItem(sub)
    pts = sorted(cuts)
    for a, b in zip(pts, pts[1:]):
        if b - a > 1e-3:
            sub.AddItem(track(board, net, vec(a, c) if horiz else vec(c, a), vec(b, c) if horiz else vec(c, b), w,
                              layer))
    return None


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def offset(pts, d):
    """A polyline moved d mm to the left of its direction (board frame, y down), mitred at each bend so parallel
    copies keep their pitch through 45-degree corners."""
    ns = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        n = math.hypot(x1 - x0, y1 - y0)
        ns.append(((y1 - y0) / n, -(x1 - x0) / n))
    out = [(pts[0][0] + d * ns[0][0], pts[0][1] + d * ns[0][1])]
    for (x, y), a, b in zip(pts[1:-1], ns, ns[1:]):
        k = d / (1 + a[0] * b[0] + a[1] * b[1])
        out.append((x + k * (a[0] + b[0]), y + k * (a[1] + b[1])))
    out.append((pts[-1][0] + d * ns[-1][0], pts[-1][1] + d * ns[-1][1]))
    return out


def chamfer(pts, width):
    """A script path with every 90-degree corner cut to a 45-degree chamfer (pcb-layout RT-10): each arm loses
    1.1 x the width, so the chamfer is at least 1.5 x the width long (RT-12), never more than 45 % of an arm."""
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        (ax, ay), (px, py), (bx, by) = pts[i - 1], pts[i], pts[i + 1]
        ux, uy, wx, wy = px - ax, py - ay, bx - px, by - py
        lu, lw = math.hypot(ux, uy), math.hypot(wx, wy)
        if lu < 1e-6 or lw < 1e-6 or abs(ux * wx + uy * wy) > 1e-6 * lu * lw:
            out.append(pts[i])
            continue
        c = min(1.1 * width, 0.45 * lu, 0.45 * lw)
        out += [(px - ux / lu * c, py - uy / lu * c), (px + wx / lw * c, py + wy / lw * c)]
    return out + [pts[-1]]


def via(board, net, at, size):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(vec(*at))
    v.SetWidth(mm(size[0]))
    v.SetDrill(mm(size[1]))
    v.SetNetCode(board.FindNet(net).GetNetCode())
    v.SetLocked(True)  # the router keeps locked copper
    board.Add(v)
    return v


def track(board, net, a, b, width, layer=pcbnew.F_Cu):
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(a)
    t.SetEnd(b)
    t.SetWidth(mm(width))
    t.SetLayer(layer)
    t.SetNetCode(board.FindNet(net).GetNetCode())
    t.SetLocked(True)
    board.Add(t)
    return t


# --- block placement -------------------------------------------------------------------------------------------

def instances(cfg, comps, fps):
    """Each [[block]] with an `at`: its spec, footprints by role, and a block-to-sheet transform."""
    ox, oy = cfg["board"]["origin"]
    for blk in cfg.get("block", []):
        if "at" not in blk:
            continue
        path = f"/{blk['sheet']}/"
        refs = [r for r in fps if r in comps and comps[r]["sheet"] == path]  # holes are board-only
        if not refs:
            raise SystemExit(f"[[block]] {blk['sheet']}: no parts on that sheet")
        stem = blk.get("placement") or os.path.splitext(os.path.basename(comps[refs[0]]["sheetfile"]))[0]
        spec = cfg.get("placement", {}).get(stem)  # a block may name its own table when its rects need another shape
        if spec is None:
            raise SystemExit(f"[[block]] {blk['sheet']} has an `at` but there is no [placement.{stem}]")
        by_role = {comps[r]["fields"].get("Role"): fps[r] for r in refs}
        ax, ay = blk["at"]
        rot = blk.get("rotation", 0)
        if rot % 90:
            raise SystemExit(f"[[block]] {blk['sheet']}: rotation must be a multiple of 90°")
        c, s = round(math.cos(math.radians(rot))), round(math.sin(math.radians(rot)))

        def xf(dx, dy, ax=ax, ay=ay, c=c, s=s):  # KiCad rotation is counter-clockwise on screen, y down
            return ox + ax + dx * c + dy * s, oy + ay - dx * s + dy * c

        yield blk, spec, by_role, xf, rot


def place_blocks(board, cfg, comps, fps):
    """Stamp every block instance from its role-relative placement. Locked footprints stay where they are."""
    for blk, spec, by_role, xf, rot in instances(cfg, comps, fps):
        roles = [(spec["anchor"], (0.0, 0.0), spec.get("anchor_rotation", 0))] + [
            (p["role"], p["at"], p.get("rotation", 0)) for p in spec["place"]]
        missing = [r for r, _, _ in roles if r not in by_role]
        if missing:
            raise SystemExit(f"[[block]] {blk['sheet']}: no part with role {', '.join(missing)}")
        kept = []
        for role, (dx, dy), r in roles:
            fp = by_role[role]
            if fp.IsLocked():
                kept.append(fp.GetReference())
                continue
            g = fp.GetParentGroup()
            if g:
                g.RemoveItem(fp)
            fp.SetOrientationDegrees((r + rot) % 360)
            fp.SetPosition(vec(*xf(dx, dy)))
            if fp.GetAttributes() & pcbnew.FP_SMD or fp.GetReference().startswith("TP"):  # no room for references
                # on the silkscreen at 0402; test pads (#175) wait for the silkscreen decision (#108)
                fp.Reference().SetLayer(pcbnew.F_Fab)
        unplaced = sorted(fp.GetReference() for role, fp in by_role.items() if role not in {r for r, _, _ in roles})
        print(f"  {blk['sheet']}: {len(roles) - len(kept)} placed"
              + (f", locked kept {' '.join(kept)}" if kept else "")
              + (f", not in [placement]: {' '.join(unplaced)}" if unplaced else ""))


# --- power copper ----------------------------------------------------------------------------------------------

def power_copper(board, cfg, comps, clear_routing_too):
    """Redraw the script's copper in COPPER: planes, block copper, spines, then the plane-net fan-out. Routing is
    cleared when a footprint moved or this copper came out different; otherwise it stays."""
    old = group(board, COPPER)
    if old:
        old.SetName(COPPER + " old")
    g = group(board, COPPER, create=True)
    b = cfg["board"]
    ox, oy = b["origin"]
    inset = 0.5
    bx0, by0, bx1, by1 = ox + inset, oy + inset, ox + b["width"] - inset, oy + b["length"] - inset
    keep = []  # no fan-out vias here: current-carrying pours
    zones = []
    strips = []  # block pours narrower than TRACK_MAX

    def add(item):
        g.AddItem(item)
        if item.GetClass() == "ZONE":
            zones.append(item)
        return item

    whole = rect(ox, oy, ox + b["width"], oy + b["length"])
    for p in cfg.get("plane", []):
        add(zone(board, p["net"], board.GetLayerID(p["layer"]), whole, name=p["name"]))

    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    for blk, spec, by_role, xf, rot in instances(cfg, comps, fps):
        anchor = by_role[spec["anchor"]]
        for c in spec.get("copper", []):
            if c["kind"] == "keepout":  # no tracks or vias of any net, on every copper layer (a crystal's MCU-10)
                (x0, y0), (x1, y1) = xf(*c["rect"][:2]), xf(*c["rect"][2:])
                g.AddItem(keepout(board, c["name"].format(sheet=blk["sheet"]),
                                  rect(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))))
                continue
            net = by_role[c.get("role", spec["anchor"])].FindPadByNumber(c["pad"]).GetNetname()
            if c["kind"] == "zone":
                (x0, y0), (x1, y1) = xf(*c["rect"][:2]), xf(*c["rect"][2:])
                x0, x1 = max(min(x0, x1), bx0), min(max(x0, x1), bx1)
                y0, y1 = max(min(y0, y1), by0), min(max(y0, y1), by1)
                layer = board.GetLayerID(c["layer"])
                name = c.get("name", "{net}").format(net=net, sheet=blk["sheet"])
                if min(x1 - x0, y1 - y0) < TRACK_MAX and "clearance" not in c and not c.get("pour"):
                    strips.append((net, layer, (x0, y0, x1, y1), name, c))  # drawn as a track once the vias exist
                    continue
                z = add(zone(board, net, layer, rect(x0, y0, x1, y1), priority=c.get("priority", 2),
                             name=c.get("name", "{net}").format(net=net, sheet=blk["sheet"]),
                             solid=c.get("solid", False)))
                if "clearance" in c:  # below KiCad's 0.5 mm zone default, for a pour that meets a fine-pitch pin
                    z.SetLocalClearance(mm(c["clearance"]))
                if c.get("no_fanout"):
                    keep.append((x0, y0, x1, y1))
            elif c["kind"] == "vias":
                for cx in c["cols"]:
                    for cy in c["rows"]:
                        add(via(board, net, xf(cx, cy), c.get("size", cfg["rules"]["via"])))
            elif c["kind"] == "track":  # a fixed escape from a fine-pitch pin the router can't reach (#114)
                pts = [vec(*p) for p in chamfer([xf(x, y) for x, y in c["path"]], c["width"])]
                for a, b in zip(pts, pts[1:]):
                    add(track(board, net, a, b, c["width"], board.GetLayerID(c.get("layer", "F.Cu"))))
            else:
                raise SystemExit(f"[placement] copper kind {c['kind']!r}: zone, vias, track or keepout")

    for r in cfg.get("route", []):  # #118: board-level routes the script owns across blocks, board frame as [[spine]]
        for leg in r["legs"]:
            pts = [vec(*p) for p in chamfer([(ox + x, oy + y) for x, y in leg["path"]], leg.get("width", r.get("width")))]
            for a, b in zip(pts, pts[1:]):
                add(track(board, r["net"], a, b, leg.get("width", r.get("width")),
                          board.GetLayerID(leg.get("layer", "F.Cu"))))
        for x, y in r.get("vias", []):
            add(via(board, r["net"], (ox + x, oy + y), r.get("via", cfg["rules"]["min_via"])))

    for a in cfg.get("area", []):  # #119: a named rule area with no restriction, for a [rules] custom condition
        z = pcbnew.ZONE(board)
        z.SetIsRuleArea(True)
        z.SetZoneName(a["name"])
        z.SetLayerSet(pcbnew.LSET.AllCuMask(board.GetCopperLayerCount()))
        for allow in ("Tracks", "Vias", "Pads", "Footprints", "ZoneFills"):
            getattr(z, f"SetDoNotAllow{allow}")(False)
        x0, y0, x1, y1 = a["rect"]
        poly = z.Outline()
        poly.NewOutline()
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            poly.Append(mm(ox + x), mm(oy + y))
        board.Add(z)
        g.AddItem(z)

    for bus in cfg.get("bus", []):  # #119: parallel trunks along one centre path; the router joins the pins to the ends
        w = bus.get("width", cfg["rules"].get("track", 0.2))
        nets = bus["nets"]
        for k, net in enumerate(nets):
            d = (k - (len(nets) - 1) / 2) * bus["pitch"]  # left of the path's direction for d > 0
            pts = [vec(*p) for p in chamfer([(ox + x, oy + y) for x, y in offset(bus["path"], d)], w)]
            for a, b in zip(pts, pts[1:]):
                add(track(board, net, a, b, w, board.GetLayerID(bus.get("layer", "F.Cu"))))

    classes = cfg.get("netclass", [])

    def clearance(a, b):  # the larger net-class clearance of two nets, as DRC takes it
        return max(next((c["clearance"] for c in classes if any(fnmatch.fnmatch(n, p) for p in pcbgen.patterns(c))),
                        cfg["rules"]["min_clearance"]) for n in (a, b))

    planes = {p["name"] for p in cfg.get("plane", [])}
    for net, layer, rbox, name, c in strips:
        anchors = [(to_mm(p.GetPosition().x), to_mm(p.GetPosition().y), p) for fp in board.GetFootprints()
                   for p in fp.Pads() if p.GetNetname() == net and p.IsOnLayer(layer)]
        anchors += [(to_mm(v.GetPosition().x), to_mm(v.GetPosition().y), v) for v in flat(g)
                    if v.GetClass() == "PCB_VIA" and v.GetNetname() == net]
        blocked = [(p.GetEffectiveShape(layer), clearance(net, p.GetNetname())) for fp in board.GetFootprints()
                   for p in fp.Pads() if p.GetNetname() != net and p.IsOnLayer(layer)]
        blocked += [(t.GetEffectiveShape(layer), clearance(net, t.GetNetname())) for t in flat(g)
                    if t.GetClass() in ("PCB_VIA", "PCB_TRACK") and t.GetNetname() != net and t.IsOnLayer(layer)]
        blocked += [(z.Outline(), clearance(net, z.GetNetname())) for z in zones
                    if z.GetNetname() != net and z.IsOnLayer(layer) and z.GetZoneName() not in planes]
        pours = [z for z in zones if z.GetNetname() == net and z.IsOnLayer(layer)]
        why = strip(board, g, net, layer, rbox, name, anchors, blocked, pours)
        if why:
            print(f"  {name}: kept as a pour, {why}")
            add(zone(board, net, layer, rect(*rbox), priority=c.get("priority", 2), name=name,
                     solid=c.get("solid", False)))

    obstacles = Obstacles(board, cfg, keep)
    obstacles.vias = [(to_mm(v.GetPosition().x), to_mm(v.GetPosition().y)) for v in flat(g)
                      if v.GetClass() == "PCB_VIA"]
    obstacles.tracks = [(to_mm(t.GetStart().x), to_mm(t.GetStart().y), to_mm(t.GetEnd().x), to_mm(t.GetEnd().y),
                         to_mm(t.GetWidth()) / 2, t.GetNetname()) for t in flat(g) if t.GetClass() == "PCB_TRACK"]
    for s in cfg.get("spine", []):
        spine(board, cfg, s, add, obstacles)
    fanout(board, cfg, add, obstacles)
    planes = {p["name"] for p in cfg.get("plane", [])}
    zones[:] = merge_pours(board, g, zones, planes,
                           [c["carrier"]["zone"] for c in cfg.get("netclass", []) if "zone" in c.get("carrier", {})])
    for z in zones:
        if z.GetZoneName() not in planes:
            fillet(z)
    # #170: two pours of different nets with the same priority share their gap with whichever one KiCad fills first,
    # and that follows the zones' UUIDs, which change on every rebuild. Spread each priority over the order the
    # pours are made in (board.toml order), so the first one wins every tie, however the file orders the zones.
    for i, z in enumerate(zones):
        z.SetAssignedPriority(z.GetAssignedPriority() * 1000 + len(zones) - i)

    same = old is not None and copper_signature(flat(old)) == copper_signature(flat(g))
    if same:  # keep the old copper and its fill: no UUID churn in the board file
        drop_group(board, COPPER)
        old.SetName(COPPER)
    elif old:
        drop_group(board, COPPER + " old")
    if clear_routing_too or not same:
        n = clear_routing(board)
        if n:
            print(f"  placement or power copper changed: {n} routed tracks and vias cleared, route again")


class Obstacles:
    """Where a script via may go: inside the board, outside copper keep-outs and current pours, clear of every pad
    by the larger net-class clearance, and clear of the vias placed so far and of the block copper's tracks."""

    def __init__(self, board, cfg, keep):
        r = cfg["rules"]
        self.size = r["min_via"]
        self.rad = self.size[0] / 2
        self.min_clear = r["min_clearance"]
        self.classes = cfg.get("netclass", [])
        self.keep = keep
        b = cfg["board"]
        ox, oy = b["origin"]
        self.edge = (ox + 0.5, oy + 0.5, ox + b["width"] - 0.5, oy + b["length"] - 0.5)
        self.rules = [z for z in board.Zones() if z.GetIsRuleArea() and z.GetDoNotAllowVias()]
        self.pads = [p for fp in board.GetFootprints() for p in fp.Pads()
                     if p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.B_Cu)]
        self.boxes = [(p, to_mm(bb.GetLeft()), to_mm(bb.GetTop()), to_mm(bb.GetRight()), to_mm(bb.GetBottom()))
                      for p in self.pads for bb in [p.GetBoundingBox()]]
        self.vias = []
        self.tracks = []  # block copper tracks: (x0, y0, x1, y1, half width, net)

    def clearance(self, net):
        c = next((c for c in self.classes if any(fnmatch.fnmatch(net, p) for p in pcbgen.patterns(c))), None)
        return c["clearance"] if c else self.min_clear

    def free(self, x, y, net, size=None, own=None, path=(), spacing=None):
        """Room for a via of `net` at (x, y), and for the straight track to it from the points in `path`;
        `own` is the pad the via serves (its own pad does not block the track). `spacing`: the least distance to
        the vias placed so far (default: pad + 0.25 mm)."""
        rad = (size or self.size)[0] / 2
        ex0, ey0, ex1, ey1 = self.edge
        if not (ex0 < x < ex1 and ey0 < y < ey1):
            return False
        if any(k[0] - rad < x < k[2] + rad and k[1] - rad < y < k[3] + rad for k in self.keep):
            return False
        if any(z.Outline().Contains(vec(x, y)) for z in self.rules):
            return False
        if any(math.hypot(x - vx, y - vy) < (spacing or (size or self.size)[0] + 0.25) for vx, vy in self.vias):
            return False
        for p, x0, y0, x1, y1 in self.boxes:
            gap = max(self.clearance(net), self.clearance(p.GetNetname()))
            x0, y0, x1, y1 = x0 - gap, y0 - gap, x1 + gap, y1 + gap
            if p is own:
                px, py = to_mm(own.GetPosition().x), to_mm(own.GetPosition().y)
                if x0 - rad < x < x1 + rad and y0 - rad < y < y1 + rad and math.hypot(x - px, y - py) < rad + 0.3:
                    return False
                continue
            if x0 - rad < x < x1 + rad and y0 - rad < y < y1 + rad:
                return False
            for sx, sy, w in path:  # sample points of the track to the via, with its half width
                if x0 - w < sx < x1 + w and y0 - w < sy < y1 + w:  # any other pad, same net included
                    return False
        for ax, ay, bx, by, hw, tnet in self.tracks:
            if tnet == net:
                continue
            gap = max(self.clearance(net), self.clearance(tnet)) + hw
            if seg_dist(x, y, ax, ay, bx, by) < gap + rad or any(
                    seg_dist(sx, sy, ax, ay, bx, by) < gap + w for sx, sy, w in path):
                return False
        return True


def seg_dist(x, y, ax, ay, bx, by):
    """Distance from (x, y) to the segment a-b."""
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(x - ax - t * dx, y - ay - t * dy)


def fanout(board, cfg, add, obs):
    """Vias per SMD pad of the plane nets, next to the pad and clear of every other pad and via, each with a short
    track at 0, 45 or 90 degrees: the plane connections are placed, not left to the autorouter. Parts whose
    reference starts with a `[fanout] multi` prefix (capacitors, TVS) get two vias a pad, three on a pad of 4 mm² or
    more, so a bypass or clamp current does not share one via's inductance (pcb-layout PW-12, MOT-41).

    With `[fanout] ep_ties`, a pin of a fine-pitch package on the net of the package's exposed pad gets no via: a
    straight track under the package ties it to the exposed pad, whose vias reach the plane (TMC2209 §21.2: all GND
    pins to the die pad). The vias would otherwise stand in a row 0.5 mm apart outside the pins, where the signal
    pins between them have to escape (#114)."""
    nets = cfg.get("fanout", {}).get("nets", [])
    multi = tuple(cfg.get("fanout", {}).get("multi", []))
    ties = cfg.get("fanout", {}).get("ep_ties", False)
    g = group(board, COPPER)
    pours = [z for z in g.GetItems() if isinstance(z, pcbnew.ZONE) and z.GetFirstLayer() == pcbnew.F_Cu]
    # runs that cross other blocks, measured along their `path`: a via there notches the run (#207)
    carriers = [c["carrier"]["zone"] for c in cfg.get("netclass", []) if "path" in c.get("carrier", {})]
    foreign = [z for z in g.GetItems() if isinstance(z, pcbnew.ZONE)
               and any(fnmatch.fnmatch(z.GetZoneName(), p) for p in carriers)]
    width = 0.3
    rad = obs.rad
    placed = tied = 0
    net_vias = [(to_mm(v.GetPosition().x), to_mm(v.GetPosition().y), v.GetNetname()) for v in flat(g)
                if v.GetClass() == "PCB_VIA"]
    for pad in obs.pads:  # the same proxies as the obstacle boxes: `own` is compared by identity
        fp = pad.GetParentFootprint()
        net = pad.GetNetname()
        if net not in nets or pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD or not pad.IsOnLayer(pcbnew.F_Cu):
            continue
        px, py = to_mm(pad.GetPosition().x), to_mm(pad.GetPosition().y)
        if not (obs.edge[0] < px < obs.edge[2] and obs.edge[1] < py < obs.edge[3]):
            continue  # a part still off board, waiting for its block
        if any(pad.HitTest(vec(vx, vy)) for vx, vy in obs.vias):
            continue  # thermal or spine vias already in the pad
        if any(q.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and q.GetNetname() == net and pad.HitTest(q.GetPosition())
               for q in fp.Pads()):
            continue  # the footprint's own thermal vias (an exposed pad with vias in its land pattern)
        is_multi = bool(multi) and fp.GetReference().startswith(multi)
        in_pour = any(z.GetNetname() == net and z.Outline().Contains(pad.GetPosition()) for z in pours)
        if in_pour and not is_multi:
            continue  # inside a pour of its own net, which has its own vias
        if ties and ep_tie(board, pad, net, obs, add, pours):
            tied += 1
            continue
        dx, dy = px - to_mm(fp.GetPosition().x), py - to_mm(fp.GetPosition().y)
        base = round(math.degrees(math.atan2(dy, dx)) / 90) * 90  # away from the part, snapped to an axis
        bb = pad.GetBoundingBox()
        w, h = to_mm(bb.GetWidth()), to_mm(bb.GetHeight())
        want = (3 if w * h >= 4.0 else 2) if is_multi else 1
        own = [z for z in pours if z.GetNetname() == net]

        strips = [t for t in obs.tracks if t[5] == net and t[4] >= rad]
        others = [z for z in foreign if z.GetNetname() != net]

        def where(x, y):
            """'in' its net's pour or strip, 'graze' (just outside, joined through a sliver: connection_width, #207),
            'foreign' (in another net's carrier run on any layer, checked first) or 'out'."""
            if any(z.Outline().Contains(vec(x + (rad + obs.clearance(z.GetNetname())) * math.cos(k * math.pi / 4),
                                            y + (rad + obs.clearance(z.GetNetname())) * math.sin(k * math.pi / 4)))
                   for z in others for k in range(8)):
                return "foreign"
            if any(z.Outline().Contains(vec(x, y)) for z in own) or any(
                    seg_dist(x, y, ax, ay, bx, by) <= hw for ax, ay, bx, by, hw, _ in strips):
                return "in"
            if any(seg_dist(x, y, ax, ay, bx, by) < hw + rad + 0.1 for ax, ay, bx, by, hw, _ in strips) or any(
                    z.Outline().Contains(vec(x + (rad + 0.1) * math.cos(k * math.pi / 8),
                                             y + (rad + 0.1) * math.sin(k * math.pi / 8)))
                    for z in own for k in range(16)):
                return "graze"
            return "out"

        if in_pour:  # the pour's vias within 2 mm of the pad count, as in the check; top up the rest
            x0, y0 = to_mm(bb.GetLeft()), to_mm(bb.GetTop())
            want -= sum(1 for vx, vy, n in net_vias if n == net and math.hypot(
                max(x0 - vx, 0, vx - x0 - w), max(y0 - vy, 0, vy - y0 - h)) <= 2.0)
            if want <= 0:
                continue
        got = 0
        for _ in range(want):
            spot = None
            for ok in (("in",), ("in", "out")):  # a spot in its own copper first: it ties pad and pour together
                for d in (0.25, 0.6, 1.0):
                    for turn in (0, 90, -90, 45, -45, 135, -135, 180):
                        a = math.radians(base + turn)
                        ca, sa = round(math.cos(a), 6), round(math.sin(a), 6)
                        # from the pad centre out past the pad edge along this direction
                        reach = (w / 2 / abs(ca) if abs(ca) > 1e-6 else math.inf)
                        reach = min(reach, h / 2 / abs(sa) if abs(sa) > 1e-6 else math.inf)
                        x, y = px + (reach + rad + d) * ca, py + (reach + rad + d) * sa
                        path = [(px + (x - px) * t, py + (y - py) * t, width / 2) for t in (0.25, 0.5, 0.75)]
                        if where(x, y) in ok and obs.free(x, y, net, own=pad, path=path):
                            spot = (x, y)
                            break
                    if spot:
                        break
                if spot:
                    break
            if not spot:
                break
            add(via(board, net, spot, obs.size))
            add(track(board, net, pad.GetPosition(), vec(*spot), width))
            obs.vias.append(spot)
            net_vias.append((*spot, net))
            got += 1
        placed += got
        if got < want:
            print(f"  fan-out: {fp.GetReference()}.{pad.GetNumber()} ({net}) got {got} of {want} vias")
    if nets:
        print(f"  fan-out: {placed} vias" + (f", {tied} pins tied to their exposed pad" if tied else ""))


def ep_tie(board, pad, net, obs, add, pours=()):
    """A track from `pad` straight in to its footprint's exposed pad of the same net: the F.Cu pad whose box holds
    the footprint centre and whose own vias reach the plane. The track is no wider than the pin and
    must keep the net-class clearance to every other pad of another net. False when there is no such exposed pad
    or no room."""
    fp = pad.GetParentFootprint()
    c = fp.GetPosition()
    ep = next((q for q in fp.Pads() if q.GetNetname() == net and q.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
               and q.IsOnLayer(pcbnew.F_Cu) and q.GetBoundingBox().Contains(c)), None)
    if ep is None or ep.GetBoundingBox().Contains(pad.GetPosition()):
        return False
    vias = any(q.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and q.GetNetname() == net and ep.HitTest(q.GetPosition())
               for q in fp.Pads()) or any(ep.HitTest(vec(vx, vy)) for vx, vy in obs.vias)
    if not vias and not any(z.GetNetname() == net and z.Outline().Contains(ep.GetPosition()) for z in pours):
        return False  # neither its own vias nor a pour of its net (U1901: the F.Cu GND pour) to reach the plane
    px, py = to_mm(pad.GetPosition().x), to_mm(pad.GetPosition().y)
    bb, eb = pad.GetBoundingBox(), ep.GetBoundingBox()
    x0, y0, x1, y1 = to_mm(eb.GetLeft()), to_mm(eb.GetTop()), to_mm(eb.GetRight()), to_mm(eb.GetBottom())
    w = min(0.3, to_mm(bb.GetWidth()), to_mm(bb.GetHeight()))
    bx0, by0, bx1, by1 = to_mm(bb.GetLeft()), to_mm(bb.GetTop()), to_mm(bb.GetRight()), to_mm(bb.GetBottom())
    if not (x0 < px < x1 or y0 < py < y1):
        # a corner pin whose pad still overlaps a span by a hair (U1901 pin 18: 0.1 mm): tie at the span edge,
        # narrowed to stay on the pad, rather than a via in the corner where the side pins escape (#119)
        if bx0 < x0 < bx1 or bx0 < x1 < bx1:
            px = x0 if bx0 < x0 < bx1 else x1
            w = min(w, 2 * min(px - bx0, bx1 - px))
        elif by0 < y0 < by1 or by0 < y1 < by1:
            py = y0 if by0 < y0 < by1 else y1
            w = min(w, 2 * min(py - by0, by1 - py))
        else:
            return False  # a corner pin, off both spans: no straight track
        if w < 0.1:
            return False
    if x0 <= px <= x1:  # a pin above or below the exposed pad: straight up or down to its edge
        end = (px, y1 if py > y1 else y0)
    else:  # beside it
        end = (x1 if px > x1 else x0, py)
    for t in (0.25, 0.5, 0.75, 1.0):
        sx, sy = px + (end[0] - px) * t, py + (end[1] - py) * t
        for q, bx0, by0, bx1, by1 in obs.boxes:
            if q.GetNetname() == net:  # the pin, the exposed pad and same-net neighbours
                continue
            gap = max(obs.clearance(net), obs.clearance(q.GetNetname())) + w / 2
            if bx0 - gap < sx < bx1 + gap and by0 - gap < sy < by1 + gap:
                return False
    add(track(board, net, vec(px, py), vec(*end), w))
    return True


def segments(path):
    return [(path[i], path[i + 1]) for i in range(len(path) - 1)]


def spine(board, cfg, s, add, obs):
    """A current spine (#111): along the centreline `path` (board frame), a pour of the given width on each
    layer, named "<name> L<n>", tied by rows of vias across the narrowest pour every `vias.pitch` mm."""
    ox, oy = cfg["board"]["origin"]
    path = [(ox + x, oy + y) for x, y in s["path"]]
    for layer, width in s["layers"].items():
        h = width / 2
        poly = None
        pour = s.get("pour", [])
        pour = pour.get(layer, []) if isinstance(pour, dict) else pour
        for x0, y0, x1, y1 in pour:  # explicit rects, per layer or for all: a wide, short stretch
            seg = pcbnew.SHAPE_POLY_SET()
            seg.NewOutline()
            for x, y in rect(ox + x0, oy + y0, ox + x1, oy + y1):
                seg.Append(mm(x), mm(y))
            if poly is None:
                poly = seg
            else:
                poly.BooleanAdd(seg)
        for (x0, y0), (x1, y1) in segments(path) if "pour" not in s else []:
            ln = math.hypot(x1 - x0, y1 - y0)
            ux, uy = (x1 - x0) / ln, (y1 - y0) / ln
            nx, ny = -uy, ux
            a, b = (x0 - ux * h, y0 - uy * h), (x1 + ux * h, y1 + uy * h)  # square caps cover the corners
            seg = pcbnew.SHAPE_POLY_SET()
            seg.NewOutline()
            for x, y in ((a[0] + nx * h, a[1] + ny * h), (b[0] + nx * h, b[1] + ny * h),
                         (b[0] - nx * h, b[1] - ny * h), (a[0] - nx * h, a[1] - ny * h)):
                seg.Append(mm(x), mm(y))
            if poly is None:
                poly = seg
            else:
                poly.BooleanAdd(seg)
        if poly is None:  # `pour = []`: checked only, the copper is a plane's
            continue
        add(zone(board, s["net"], board.GetLayerID(layer), None, priority=s.get("priority", 1),
                 name=f"{s['name']} L{LAYER_NO[layer]}", solid=True, poly=poly))
    v = s.get("vias")
    if not v or len(s["layers"]) < 2:
        return
    size = cfg["rules"]["via"]
    half = v.get("half", min(s["layers"].values()) / 2 - size[0] / 2 - 0.3)
    # #209 V3: the planes keep a web between two antipads: pad + 2 x the net's clearance + via_web
    spacing = size[0] + 2 * obs.clearance(s["net"]) + cfg.get("copper", {}).get("via_web", 0.3)
    placed = 0
    for (x0, y0), (x1, y1) in segments(path):
        ln = math.hypot(x1 - x0, y1 - y0)
        ux, uy = (x1 - x0) / ln, (y1 - y0) / ln
        t = v["pitch"] / 2
        while t < ln:
            k = -half
            while k <= half + 1e-6:
                x, y = x0 + ux * t - uy * k, y0 + uy * t + ux * k
                if obs.free(x, y, s["net"], size=size, spacing=spacing):
                    add(via(board, s["net"], (x, y), size))
                    obs.vias.append((x, y))
                    placed += 1
                k += v["across"]
            t += v["pitch"]
    print(f"  {s['name']}: {len(s['layers'])} layers, {placed} stitching vias")


# --- routing ---------------------------------------------------------------------------------------------------

def net_class(cfg, net):
    """The [[netclass]] a net falls in, or KiCad's default class as Freerouting names it."""
    return next((c["name"] for c in cfg.get("netclass", []) if any(fnmatch.fnmatch(net, p)
                                                                   for p in pcbgen.patterns(c))), "kicad_default")


def ratsnest_axis(board, cfg):
    """The routed nets' dominant direction (RT-03): the sums of each signal net's pad spread in x and in y, over
    the nets in the default class. L4 takes this axis, L1 the other."""
    pads = {}
    for fp in board.GetFootprints():
        for p in fp.Pads():
            n = p.GetNetname()
            if n and net_class(cfg, n) == "kicad_default":
                pads.setdefault(n, []).append(p.GetPosition())
    dx = sum(max(q.x for q in v) - min(q.x for q in v) for v in pads.values() if len(v) > 1)
    dy = sum(max(q.y for q in v) - min(q.y for q in v) for v in pads.values() if len(v) > 1)
    return "vertical" if dy >= dx else "horizontal"


def sexpr_end(text, i):
    """Index just past the S-expression that opens at text[i] == '('."""
    depth, quoted = 0, False
    while True:
        ch = text[i]
        if ch == '"':
            quoted = not quoted
        elif not quoted and ch == "(":
            depth += 1
        elif not quoted and ch == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1


def prepare_dsn(text, board, cfg, stage, axis):
    """KiCad's DSN made fit for the router (pcb-layout routing.md):
    - `autoroute_settings` straight after the last layer scope, before any plane or keep-out, where Freerouting
      1.9.0 still reads it (RT-80): inner layers off (RT-05), a preferred direction per outer layer with its
      costs, L4 on the ratsnest's axis (RT-02, RT-03), via costs (RT-84);
    - every script pour on an outer layer whose net this stage doesn't route becomes a keep-out of its fill, so
      no foreign track cuts it (RT-81: KiCad exports zones as planes, which Freerouting lets other nets cross)."""
    rc = cfg.get("autoroute", {})
    other = "horizontal" if axis == "vertical" else "vertical"
    rules = []
    for ln, active in (("F.Cu", True), ("In1.Cu", False), ("In2.Cu", False), ("B.Cu", True)):
        lr = rc.get("layers", {}).get(ln, {})
        rules.append(f"      (layer_rule {ln}\n        (active {'on' if active else 'off'})\n"
                     f"        (preferred_direction {axis if ln == 'B.Cu' else other})\n"
                     f"        (preferred_direction_trace_costs {lr.get('along', 1.0)})\n"
                     f"        (against_preferred_direction_trace_costs {lr.get('against', 2.0)})\n      )")
    settings = ("    (autoroute_settings\n      (fanout off)\n      (autoroute on)\n      (postroute on)\n"
                f"      (vias on)\n      (via_costs {rc.get('via_costs', 50)})\n      (plane_via_costs 5)\n"
                "      (start_ripup_costs 100)\n      (start_pass_no 1)\n" + "\n".join(rules) + "\n    )\n")
    for ln in ("In1.Cu", "In2.Cu"):  # `(active off)` alone left 78 signal wires on L2/L3: a power layer takes none
        text = text.replace(f"(layer {ln}\n      (type signal)", f"(layer {ln}\n      (type power)", 1)
    ox, oy = cfg["board"]["origin"]
    for a in cfg.get("area", []):  # KiCad exports every rule area as a keep-out, even one that forbids nothing
        x0, y0 = a["rect"][:2]
        for lay in ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu"):
            i = text.find(f'(keepout "" (polygon {lay} 0  {(ox + x0) * 1000:g} {-(oy + y0) * 1000:g} ')
            if i >= 0:
                text = text[:i] + text[sexpr_end(text, i):]
    s = text.index("(structure")
    stop = text.index("\n    (boundary", s)
    last = s
    while True:
        i = text.find("\n    (layer ", last)
        if i < 0 or i > stop:
            break
        last = sexpr_end(text, i + 5)
    skip = set(stage.get("skip", []))
    g = group(board, COPPER)
    keep = []
    for z in [z for z in flat(g) if isinstance(z, pcbnew.ZONE)] if g else []:
        if z.GetIsRuleArea() or net_class(cfg, z.GetNetname()) not in skip:
            continue
        for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
            if not z.IsOnLayer(layer):
                continue
            fill = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(layer))
            fill.Fracture()
            for k in range(fill.OutlineCount()):
                o = fill.Outline(k)
                pts = "  ".join(f"{o.CPoint(m).x / 1000:g} {-o.CPoint(m).y / 1000:g}" for m in range(o.PointCount()))
                keep.append(f'    (keepout "" (polygon {board.GetLayerName(layer)} 0  {pts}))\n')
    text = text[:last + 1] + settings + "".join(keep) + text[last + 1:]
    if stage.get("local"):
        text = defer_global(text, board)
    return text


def defer_global(text, board):
    """A `local` stage routes each block's own nets (MartinLaza, #119): every default-class net whose pads sit on
    more than one schematic sheet, or on board-level parts, moves to the class DEFERRED, which route() skips."""
    sheets = {}
    for fp in board.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname():
                sheets.setdefault(p.GetNetname(), set()).add(fp.GetSheetname())
    i = text.index("(class kicad_default ")
    j = text.index("(circuit", i)
    end = sexpr_end(text, i)
    names = re.findall(r'"[^"]*"|\S+', text[i + len("(class kicad_default "):j])
    local = [n for n in names if len(sheets.get(n.strip('"'), {""})) == 1 and "" not in sheets[n.strip('"')]]
    other = [n for n in names if n not in local]
    body = text[j:end]
    scope = lambda cls, nets: f"(class {cls} " + " ".join(nets) + "\n      " + body
    return text[:i] + scope("kicad_default", local) + "\n    " + scope(DEFERRED, other) + text[end:]


def route(board, cfg, out, name):
    """Freerouting over Specctra in the `[autoroute] stages` (pcb-layout routing.md, #119): each stage exports the
    board, prepares the DSN (prepare_dsn), routes headless with its net classes skipped (`-inc`), imports the
    session and locks what it routed in ROUTED, so the next stage keeps it (RT-62: an SES import deletes every
    unlocked track). Then the outer layers are poured ([[pour]]) into POURS."""
    os.makedirs(out, exist_ok=True)
    clear_routing(board)
    rc = cfg.get("autoroute", {})
    axis = ratsnest_axis(board, cfg)
    for st in rc.get("stages", [{"name": "all", "skip": []}]):
        dsn, ses = os.path.join(out, f"{name}-{st['name']}.dsn"), os.path.join(out, f"{name}-{st['name']}.ses")
        for f in (dsn, ses):
            if os.path.exists(f):
                os.remove(f)
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        if not pcbnew.ExportSpecctraDSN(board, dsn):
            raise SystemExit("DSN export failed")
        with open(dsn, encoding="utf-8") as f:
            text = prepare_dsn(f.read(), board, cfg, st, axis)
        with open(dsn, "w", encoding="utf-8") as f:
            f.write(text)
        args = ["java", "-jar", FREEROUTING, "-de", dsn, "-do", ses, "-mp", str(rc.get("passes", 30)),
                "-mt", str(rc.get("threads", 1)), "-oit", str(rc.get("improve", 1.0)), "-l", "en"]
        skip = st.get("skip", []) + ([DEFERRED] if st.get("local") else [])
        if skip:
            args += ["-inc", ",".join(skip)]
        t0 = time.time()
        log = os.path.join(out, f"freerouting-{st['name']}.log")
        with open(log, "w", encoding="utf-8") as f:
            p = subprocess.Popen(args, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=out)
            try:
                p.wait(timeout=rc.get("timeout", 5400))
            except subprocess.TimeoutExpired:
                # The JVM goes on routing, and writes its session late, unless it is killed. On Windows `java` is
                # the javapath launcher, so the JVM is its child: kill the tree.
                if os.name == "nt":
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
                else:
                    p.kill()
                p.wait()
                raise SystemExit(f"Freerouting stage {st['name']} timed out, see {log}")
        if not os.path.exists(ses):
            raise SystemExit(f"Freerouting stage {st['name']} wrote no session (exit {p.returncode}), see {log}")
        with open(log, encoding="utf-8", errors="replace") as f:
            if "Exception" in f.read():  # a crash mid-route still saves the session, with the passes cut short
                raise SystemExit(f"Freerouting stage {st['name']} threw an exception, see {log}")
        before = {t.m_Uuid.AsString() for t in board.GetTracks()}
        if not pcbnew.ImportSpecctraSES(board, ses):
            raise SystemExit("SES import failed")
        g = group(board, ROUTED, create=True)
        new = [t for t in board.GetTracks() if t.m_Uuid.AsString() not in before]
        for t in new:
            t.SetLocked(True)
            g.AddItem(t)
        print(f"  route {st['name']}: {len(new)} tracks and vias in {time.time() - t0:.0f} s, L4 {axis}"
              + (f", skipping {', '.join(st['skip'])}" if st.get("skip") else ""))
    b = cfg["board"]
    ox, oy = b["origin"]
    g = group(board, POURS, create=True)
    for p in cfg.get("pour", []):
        for layer in p["layers"]:
            g.AddItem(zone(board, p["net"], board.GetLayerID(layer), rect(ox, oy, ox + b["width"], oy + b["length"]),
                           name=p["name"]))
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
