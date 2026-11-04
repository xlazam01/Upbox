"""Checks and renders for pcbgen (ADR 0012): DRC with schematic parity, current carriers by IPC-2221, part-to-pin
distances, and the spine cross-sections (#111), drawn on their own user layer so they show in KiCad."""

import fnmatch
import json
import math
import os
import shutil
import subprocess
import tempfile
import time

import pcbnew
import layout
import metrics
import polish
import pcbgen
from pcbgen import mm, to_mm, vec

# A Python with PyMuPDF rasterises the layer PDFs (KiCad's Python has no PDF or SVG renderer).
RASTER_PY = os.environ.get("RASTER_PY", "C:/Users/marti/AppData/Local/Programs/Python/Python312/python.exe")
RASTER = ("import fitz, sys; p = fitz.open(sys.argv[1])[0]; c = [float(v) * 72 / 25.4 for v in sys.argv[4:8]]; "
          "p.get_pixmap(dpi=int(sys.argv[3]), clip=fitz.Rect(*c)).save(sys.argv[2])")
SPINE_LAYER = ("User.2", "Spine")


def ipc2221_width(current, outer, oz, rise=10.0):
    """IPC-2221 track width (mm) for a current at a temperature rise; outer or inner layer."""
    k = 0.048 if outer else 0.024
    area_mil2 = (current / (k * rise ** 0.44)) ** (1 / 0.725)
    return area_mil2 / (1.378 * oz) * 0.0254


def oz(cfg, layer):
    c = cfg.get("copper", {})
    return c.get("outer_oz", 1.0) if layer in ("F.Cu", "B.Cu") else c.get("inner_oz", 0.5)


def filled(it, layer, pt, tol=0):
    """Copper of a zone's fill or of a track or via at `pt` on `layer`: since #207 a narrow script pour is a track."""
    if isinstance(it, pcbnew.ZONE):
        return it.HitTestFilledArea(layer, pt, tol)
    return it.IsOnLayer(layer) and it.HitTest(pt, tol)


def net_copper(board, net, layer):
    """A net's poured copper on a layer: zone fills and the script's strips (#207), not routed tracks, which carry
    no current a carrier or spine is sized for."""
    g = layout.group(board, layout.COPPER)
    strips = [t for sub in (g.GetItems() if g else []) if isinstance(sub, pcbnew.PCB_GROUP) for t in sub.GetItems()]
    return ([z for z in board.Zones() if not z.GetIsRuleArea() and z.GetNetname() == net and z.IsOnLayer(layer)]
            + [t for t in strips if t.GetNetname() == net and t.IsOnLayer(layer)])


def named(board, pattern):
    """The script's named copper matching `pattern`: (name, net, layer) of each pour, and of each strip, the
    track group a narrow pour became (#207)."""
    out = [(z.GetZoneName(), z.GetNetname(), z.GetFirstLayer()) for z in board.Zones()
           if not z.GetIsRuleArea() and fnmatch.fnmatch(z.GetZoneName(), pattern)]
    g = layout.group(board, layout.COPPER)
    for sub in ([it for it in g.GetItems() if isinstance(it, pcbnew.PCB_GROUP)] if g else []):
        items = list(sub.GetItems())
        if items and fnmatch.fnmatch(sub.GetName(), pattern):
            out.append((sub.GetName(), items[0].GetNetname(), items[0].GetLayer()))
    return out


def narrowest(zones, layer, switch, conn, step=0.1, res=0.05):
    """The narrowest cross-section (mm, and where) of a carrier's fill between its switch pads and the connector pad:
    the net's fill summed across the zone's short axis, sampled along the long one. Stops a pad radius short of the
    connector pad, whose drill hole the fill leaves open."""
    box = zones[0].GetBoundingBox()
    for z in zones[1:]:
        box.Merge(z.GetBoundingBox())
    horiz = box.GetWidth() > box.GetHeight()
    along = (lambda q: to_mm(q.x)) if horiz else (lambda q: to_mm(q.y))
    c = conn.GetPosition()
    toward = 1 if along(c) > sum(along(p.GetPosition()) for p in switch) / len(switch) else -1
    reach = [along(p.GetPosition()) + toward * to_mm(max(p.GetBoundingBox().GetWidth(), p.GetBoundingBox().GetHeight())) / 2
             for p in switch]
    u0 = max(reach) if toward > 0 else min(reach)
    u1 = along(c) - toward * to_mm(conn.GetBoundingRadius())
    lo, hi = ((to_mm(box.GetTop()), to_mm(box.GetBottom())) if horiz else (to_mm(box.GetLeft()), to_mm(box.GetRight())))
    best = (math.inf, None)
    n = int(abs(u1 - u0) / step)
    for i in range(n + 1):
        u = u0 + toward * i * step
        hits = 0
        for j in range(int((hi - lo) / res) + 1):
            v = lo + (j + 0.5) * res
            pt = vec(u, v) if horiz else vec(v, u)
            hits += any(filled(z, layer, pt) for z in zones)
        if hits * res < best[0]:
            best = (hits * res, (u, (lo + hi) / 2) if horiz else ((lo + hi) / 2, u))
    return best


def narrowest_along(layers, path, window, step=0.25):
    """The narrowest cross-section (mm, and where) of a carrier's fill along a board-frame polyline `path` from the
    switch to the connector pad: the fill within ±window across each leg, summed over `layers` ([(zones, layer)]),
    so a run that hops to another layer to cross a pour of another net is measured on both. Samples within `window` of a bend are
    skipped (the cross-section there runs along the other leg), as are the last `window` mm, round the connector
    pad's drill hole."""
    best = (math.inf, None)
    segs = list(layout.segments(path))
    for i, ((x0, y0), (x1, y1)) in enumerate(segs):
        ln = math.hypot(x1 - x0, y1 - y0)
        ux, uy = (x1 - x0) / ln, (y1 - y0) / ln
        t = step / 2
        while t < ln:
            if (i == 0 or t >= window) and ln - t >= window:
                x, y = x0 + ux * t, y0 + uy * t
                w = sum(coverage(zones, layer, x, y, -uy, ux, window)[0] for zones, layer in layers)
                if w < best[0]:
                    best = (w, (x, y))
            t += step
    return best


def carriers(board, cfg):
    """Track width against net-class current, and each current carrier: wide enough by IPC-2221 and holding every
    switch and connector pad of its net."""
    fails, lines = 0, []
    classes = cfg.get("netclass", [])
    worst = {}
    import layout
    g = layout.group(board, layout.COPPER)
    script = {it.m_Uuid.AsString() for it in layout.flat(g)} if g else set()
    for t in board.GetTracks():
        if t.GetClass() != "PCB_TRACK" or t.m_Uuid.AsString() in script:  # script taps and necks are sized in
            continue                                                         # board.toml on purpose (RT-64)
        net = t.GetNetname()
        c = next((c for c in classes if any(fnmatch.fnmatch(net, p) for p in pcbgen.patterns(c))), None)
        if c is None:
            continue
        w = to_mm(t.GetWidth())
        if net not in worst or w < worst[net][0]:
            worst[net] = (w, t.GetLayerName(), c)
    for net, (w, layer, c) in sorted(worst.items()):
        if "carrier" in c or "current" not in c:  # carrier branches (caps, pull-downs); a class with no rating
            continue
        need = ipc2221_width(c["current"], layer in ("F.Cu", "B.Cu"), oz(cfg, layer))
        ok = w >= need
        fails += not ok
        lines.append(f"{'ok  ' if ok else 'FAIL'} track {net}: narrowest {w:.2f} mm on {layer}, "
                     f"IPC-2221 needs {need:.2f} mm for {c['current']} A at 10 K")
    edge = board.GetBoardEdgesBoundingBox()
    nets_pads = {}
    for fp in board.GetFootprints():
        if not edge.Contains(fp.GetPosition()):
            continue  # still off board, waiting for its block
        for p in fp.Pads():
            nets_pads.setdefault(p.GetNetname(), []).append((fp.GetReference(), p))
    for c in (c for c in classes if "carrier" in c):
        k = c["carrier"]
        measured = set()
        if k.get("spine"):
            lines.append(f"info carrier {c['name']}: sized by the spine check")
            continue
        need = ipc2221_width(c["current"], k["outer"], oz(cfg, "F.Cu" if k["outer"] else "In1.Cu"))
        ok = k["width"] >= need
        fails += not ok
        lines.append(f"{'ok  ' if ok else 'FAIL'} carrier {c['name']}: {k['width']} mm wide "
                     f"{'outer' if k['outer'] else 'inner'}, IPC-2221 needs {need:.2f} mm for {c['current']} A at 10 K")
        for zname, znet, layer in named(board, k["zone"]):
            pads = [(r, p) for r, p in nets_pads.get(znet, []) if p.IsOnLayer(layer) and r[0] in "UJ"]
            # the net's copper on that layer, whichever pour, plane or track holds it
            same = net_copper(board, znet, layer)
            # tolerance = pad radius: a THT pad's centre is its drill hole, which the fill leaves open
            missing = [f"{r}.{p.GetNumber()}" for r, p in pads
                       if not any(filled(o, layer, p.GetPosition(), p.GetBoundingRadius()) for o in same)]
            # parts whose carrier copper a later ticket lays: listed, not failed
            pend = [m for m in missing if m.split(".")[0] in k.get("pending", [])]
            missing = [m for m in missing if m not in pend]
            fails += bool(missing)
            lines.append(f"{'FAIL' if missing else 'ok  '} carrier zone {zname} holds "
                         f"{len(pads) - len(missing) - len(pend)}/{len(pads)} switch and connector pads"
                         + (f", missing {' '.join(missing)}" if missing else "")
                         + (f"; pending ({k.get('pending_note', 'later ticket')}): {' '.join(pend)}" if pend else ""))
            # measured: the fill between switch and connector, where a pad of another net can narrow it
            sw = [p for r, p in pads if r[0] == "U"]
            cn = [p for r, p in pads if r[0] == "J"]
            if len(cn) > 1 and sw:  # RCA or Micro-Fit (#188): measure to the connector the pour runs straight to,
                # the one nearest the switch; the other hangs off a side piece, a review item in the layout doc
                sx = sum(p.GetPosition().x for p in sw) / len(sw)
                sy = sum(p.GetPosition().y for p in sw) / len(sw)
                cn = [min(cn, key=lambda p: math.hypot(p.GetPosition().x - sx, p.GetPosition().y - sy))]
            # a carrier with a `path` (a run of several pours) is measured once along it, from the switch side
            if k.get("measure") and k.get("path") and len(cn) == 1 and not missing:
                if znet in measured:
                    continue
                measured.add(znet)
                ox, oy = cfg["board"]["origin"]
                # the net's copper on both outer layers: the run may hop to F.Cu over another net's L4 pour
                outer = [(net_copper(board, znet, lid), lid) for lid in (pcbnew.F_Cu, pcbnew.B_Cu)]
                w, at = narrowest_along(outer, [(ox + x, oy + y) for x, y in k["path"]], k["width"])
                ok = w >= need
                fails += not ok
                lines.append(f"{'ok  ' if ok else 'FAIL'} carrier {c['name']} along its path: narrowest {w:.2f} mm "
                             f"at ({at[0] - ox:.1f}, {at[1] - oy:.1f}) to {cn[0].GetParentFootprint().GetReference()}."
                             f"{cn[0].GetNumber()}, IPC-2221 needs {need:.2f} mm for {c['current']} A at 10 K")
            elif k.get("measure") and sw and len(cn) == 1 and not missing:
                w, at = narrowest(same, layer, sw, cn[0])
                ok = w >= need
                fails += not ok
                lines.append(f"{'ok  ' if ok else 'FAIL'} carrier zone {zname}: narrowest {w:.2f} mm at "
                             f"({at[0] - cfg['board']['origin'][0]:.1f}, {at[1] - cfg['board']['origin'][1]:.1f}) between "
                             f"{cn[0].GetParentFootprint().GetReference()}.{cn[0].GetNumber()} and the switch, "
                             f"IPC-2221 needs {need:.2f} mm for {c['current']} A at 10 K")
    return fails, lines


def distances(board, cfg, comps):
    """Part-to-pin distances of each placed block instance: `near` in its [placement]. A two-pad part must also
    face the pin (pcb-layout GP-25): its other pad may not be closer to it, unless the row says `face = false`."""
    fails, lines = 0, []
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    dist = lambda a, z: to_mm(int(math.hypot(a.x - z.x, a.y - z.y)))
    for blk, spec, by_role, xf, rot in layout.instances(cfg, comps, fps):
        for n in spec.get("near", []):
            u = by_role[n.get("to_role", spec["anchor"])]
            fp = by_role[n["role"]]
            z = u.FindPadByNumber(n["to"]).GetPosition()
            d = dist(fp.FindPadByNumber(n["pad"]).GetPosition(), z)
            other = [p for p in fp.Pads() if p.GetNumber() and p.GetNumber() != n["pad"]]
            backwards = (n.get("face", True) and len(other) == 1
                         and dist(other[0].GetPosition(), z) < d - 0.05)
            ok = d <= n["max"] and not backwards
            fails += not ok
            lines.append(f"{'ok  ' if ok else 'FAIL'} near {fp.GetReference()}.{n['pad']} to "
                         f"{u.GetReference()}.{n['to']}: {d:.2f} mm (max {n['max']})"
                         + (f", faces away (pad {other[0].GetNumber()} is closer)" if backwards else ""))
        # passives on an IC pin of the block without a `near` row: placed, but nothing holds them to the pin
        planes = {p["net"] for p in cfg.get("plane", [])}
        ics = {fp.GetReference(): fp for r, fp in by_role.items() if fp.GetReference()[0] in "UQ"}
        ic_nets = {p.GetNetname() for fp in ics.values() for p in fp.Pads()} - planes
        checked = {by_role[n[k]].GetReference() for n in spec.get("near", []) for k in ("role", "to_role") if k in n}
        loose = sorted(fp.GetReference() for r, fp in by_role.items()
                       if fp.GetReference()[0] in "RCL" and len(fp.Pads()) == 2 and fp.GetReference() not in checked
                       and any(p.GetNetname() in ic_nets for p in fp.Pads()))
        if loose:
            lines.append(f"warn near {blk['sheet']}: no row for {' '.join(loose)} (on an IC pin)")
    return fails, lines


def loops(board, cfg, comps):
    """Loop areas of each placed block instance (#165): `loop` in its [placement], each row a `path` of
    "ROLE.pad" in loop order (a hot loop such as Cin -> VIN -> GND -> Cin, or a decoupling loop cap -> supply pin ->
    GND pin -> cap). The area is the polygon through the pad centres, before routing; it fails above `max` mm²."""
    fails, lines = 0, []
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    for blk, spec, by_role, xf, rot in layout.instances(cfg, comps, fps):
        for lp in spec.get("loop", []):
            pts = []
            for step in lp["path"]:
                role, pad = step.rsplit(".", 1)
                c = by_role[role].FindPadByNumber(pad).GetPosition()
                pts.append((to_mm(c.x), to_mm(c.y)))
            area = abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))) / 2
            ok = area <= lp["max"]
            fails += not ok
            refs = " ".join(f"{by_role[s.rsplit('.', 1)[0]].GetReference()}.{s.rsplit('.', 1)[1]}" for s in lp["path"])
            lines.append(f"{'ok  ' if ok else 'FAIL'} loop {blk['sheet']} {lp['name']}: {area:.2f} mm² "
                         f"(max {lp['max']}), {refs}")
    return fails, lines


def coverage(zones, layer, x, y, nx, ny, window, step=0.1):
    """Copper of `zones` on the line through (x, y) along (nx, ny), within ±window: the summed width (mm) of every
    part inside the filled copper (copper on both sides of a hole carries current in parallel), and the outermost
    offsets reached, for the drawing. Returns (width, -a, +b)."""
    width, lo, hi = 0.0, 0.0, 0.0
    t = -window + step / 2
    while t < window:
        if any(filled(z, layer, vec(x + nx * t, y + ny * t)) for z in zones):
            width += step
            lo, hi = min(lo, t), max(hi, t)
        t += step
    return width, -lo, hi


def spines(board, cfg, roles_out=None):
    """Sample each spine's cross-section along its centreline: Σ width × oz of the spine net's copper on every layer
    inside the corridor, against the spine's floor `oz_mm`. Samples within half a pour width of a bend are skipped
    (the cross-section there runs along the other leg). The copper's resistance is reported as an equivalent length
    at the nominal cross-section (`[copper] spine_nominal`, 60 oz·mm, #111), summed per `role`: the lengths that
    the power budget (REQ-PB PB-10, hw/calc/power_budget.py) takes for J1 → bulk, bulk → switches and the J14
    branch. Draws the centreline and every sample on the Spine user layer, failing ones thicker and labelled."""
    layer_id = board.GetLayerID(SPINE_LAYER[0])
    board.SetLayerName(layer_id, SPINE_LAYER[1])
    result = []
    pcbgen.redraw(board, lambda: [d for d in board.GetDrawings() if d.GetLayer() == layer_id],
                  lambda: result.append(sample_spines(board, cfg, layer_id, roles_out)))
    return result[0]


def sample_spines(board, cfg, layer_id, roles_out=None):
    def line(a, b, w):
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(vec(*a))
        s.SetEnd(vec(*b))
        s.SetLayer(layer_id)
        s.SetWidth(mm(w))
        board.Add(s)

    def text(s, at, angle):
        t = pcbnew.PCB_TEXT(board)
        t.SetText(s)
        t.SetPosition(vec(*at))
        t.SetLayer(layer_id)
        t.SetTextSize(vec(0.6, 0.6))
        t.SetTextThickness(mm(0.09))
        t.SetTextAngleDegrees(angle)
        board.Add(t)

    fails, lines, roles = 0, [], {}
    ox, oy = cfg["board"]["origin"]
    nominal = cfg.get("copper", {}).get("spine_nominal", 60.0)
    for s in cfg.get("spine", []):
        path = [(ox + x, oy + y) for x, y in s["path"]]
        names = [n for n in ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu")]
        zones = {n: net_copper(board, s["net"], board.GetLayerID(n)) for n in names}
        window = s.get("window", max(s["layers"].values()) / 2 + 0.5)  # the spine's corridor, planes included
        skip = s.get("skip", max(s["layers"].values()) / 2)
        step = s.get("sample", 1.0)
        worst, n_bad, n, length, l_eq, off_pad = None, 0, 0, 0.0, 0.0, 0.0
        for i, ((x0, y0), (x1, y1)) in enumerate(layout.segments(path)):
            line((x0, y0), (x1, y1), 0.1)
            ln = math.hypot(x1 - x0, y1 - y0)
            ux, uy = (x1 - x0) / ln, (y1 - y0) / ln
            nx, ny = -uy, ux
            angle = (math.degrees(math.atan2(-ny, nx)) + 90) % 180 - 90  # labels read left to right or upwards
            t = step / 2
            while t < ln:
                bend_before = i > 0 and t < skip
                bend_after = i < len(path) - 2 and ln - t < skip
                if not (bend_before or bend_after):
                    x, y = x0 + ux * t, y0 + uy * t
                    total, widest, top = 0.0, (0.0, 0.0, 0.0), 0.0
                    for name in names:
                        run = coverage(zones[name], board.GetLayerID(name), x, y, nx, ny, window)
                        total += run[0] * oz(cfg, name)
                        top += run[0] * oz(cfg, name) if name == "F.Cu" else 0.0
                        widest = max(widest, run)
                    off_pad += 1 - top / total if total else 0.0
                    ok = total >= s["oz_mm"]
                    n += 1
                    n_bad += not ok
                    length += step
                    l_eq += step * nominal / total if total else math.inf
                    if worst is None or total < worst[0]:
                        worst = (total, x - ox, y - oy)
                    a, b = (x - nx * widest[1], y - ny * widest[1]), (x + nx * widest[2], y + ny * widest[2])
                    line(a, b, 0.05 if ok else 0.3)
                    if not ok or abs((t - step / 2) % 10.0) < 1e-6:
                        text(f"{'FAIL ' if not ok else ''}{total:.1f}", (b[0] + nx * 1.2, b[1] + ny * 1.2), angle)
                t += step
        fails += n_bad > 0 or n == 0
        if n == 0:
            lines.append(f"FAIL spine {s['name']}: no cross-section sampled")
            continue
        lines.append(f"{'FAIL' if n_bad else 'ok  '} spine {s['name']} ({s['net']}): {n} cross-sections, "
                     f"narrowest {worst[0]:.1f} oz·mm at ({worst[1]:.1f}, {worst[2]:.1f}), floor {s['oz_mm']}"
                     + (f", {n_bad} below" if n_bad else "")
                     + f"; {length:.0f} mm sampled = {l_eq:.1f} mm at {nominal:g} oz·mm")
        f, ls, extra = transfers(board, cfg, s, off_pad / n)
        fails += f
        lines += ls
        l_eq += extra
        if "role" in s:
            roles[s["role"]] = roles.get(s["role"], 0.0) + l_eq
    if roles_out is not None:
        roles_out.update({r: round(l, 1) for r, l in roles.items()})
    for role, l in sorted(roles.items()):
        lines.append(f"info spine role {role}: {l:.1f} mm at {nominal:g} oz·mm (the power budget's length)")
    return fails, lines


def tracks(board, cfg):
    """Every track at 0, 45 or 90 degrees, as a person routes (pcb-layout GP-30); and the plane pads of the
    `[fanout] multi` parts (capacitors, TVS) with their two or three vias (PW-12, MOT-41)."""
    fails, lines, bad = 0, [], []
    for t in board.GetTracks():
        if t.GetClass() != "PCB_TRACK" or t.GetLength() < pcbnew.FromMM(0.01):
            continue
        s, e = t.GetStart(), t.GetEnd()
        a = math.degrees(math.atan2(e.y - s.y, e.x - s.x)) % 45
        if min(a, 45 - a) > 0.5:
            bad.append(f"{t.GetNetname()} at ({to_mm(s.x):.1f}, {to_mm(s.y):.1f})")
    fails += bool(bad)
    lines.append(f"{'FAIL' if bad else 'ok  '} track angles: {len(bad)} tracks off 0/45/90"
                 + (f": {', '.join(bad[:5])}" if bad else ""))
    f = cfg.get("fanout", {})
    multi, nets = tuple(f.get("multi", [])), set(f.get("nets", []))
    if multi:
        edge = board.GetBoardEdgesBoundingBox()
        vias = [v for v in board.GetTracks() if v.GetClass() == "PCB_VIA"]
        short = []
        for fp in board.GetFootprints():
            if not fp.GetReference().startswith(multi) or not edge.Contains(fp.GetPosition()):
                continue
            for p in fp.Pads():
                if p.GetNetname() not in nets or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                    continue
                bb = p.GetBoundingBox()
                want = 3 if to_mm(bb.GetWidth()) * to_mm(bb.GetHeight()) >= 4.0 else 2
                n = sum(1 for v in vias if v.GetNetname() == p.GetNetname()
                        and box_dist(bb, v.GetPosition()) <= 2.0)
                if n < want:
                    short.append(f"{fp.GetReference()}.{p.GetNumber()} {n}/{want}")
        lines.append(f"{'warn' if short else 'ok  '} plane vias of capacitors and TVS"
                     + (f": {' '.join(short)}" if short else ": every pad has its vias"))
    return fails, lines


def net_current(cfg, net):
    c = next((c for c in cfg.get("netclass", []) if any(fnmatch.fnmatch(net, p) for p in pcbgen.patterns(c))), {})
    return c.get("current")


def via_amps(cfg, v):
    """The current one via may carry: `[copper] via_current` for a 0.3 mm drill and up, `via_current_small` for a
    smaller one, the 0.45/0.2 fan-out via (#209, copper-polish V2)."""
    c = cfg.get("copper", {})
    return c.get("via_current", 1.0) if to_mm(v.GetDrillValue()) >= 0.3 - 1e-6 else c.get("via_current_small", 0.7)


def box_dist(bb, pt):
    """mm from a point to a box (0 inside). BOX2I.Distance(VECTOR2I) from Python returns 0 for far points in
    KiCad 10, which made every via of the net count as near an end (#209)."""
    dx = max(bb.GetLeft() - pt.x, 0, pt.x - bb.GetRight())
    dy = max(bb.GetTop() - pt.y, 0, pt.y - bb.GetBottom())
    return to_mm(int(math.hypot(dx, dy)))


def net_clearance(cfg, net):
    c = next((c for c in cfg.get("netclass", []) if any(fnmatch.fnmatch(net, p) for p in pcbgen.patterns(c))), None)
    return c["clearance"] if c else cfg["rules"]["min_clearance"]


def transfers(board, cfg, s, share):
    """The vias that move a carrier's current between layers at each of its `ends` (#111, #209): pads on F.Cu only
    (SMD), where `share` of the current (a spine's average off-F.Cu copper; 1 for a block carrier, or the end's
    own `share`) goes through the vias of the net within `end_radius` of the pads. Per end (copper-polish V2-V4):
    - count: at least 2 vias, carrying 1.25 x the share at `via_current` (`via_current_small` for a 0.2 mm drill);
    - pitch: two of them at least their pads' mean + 2 x the clearance to each [[plane]] net + 0.3 mm apart, so
      the plane keeps a 0.3 mm web between their antipads; fails below;
    - arrangement (warning): more than 3 in one line along the current, rather than rows across it.
    Their resistance is returned as extra equivalent length at the nominal cross-section: share² × R_vias (a fixed
    split; the real one dissipates less, so this is an upper bound)."""
    c = cfg.get("copper", {})
    fails, lines, extra = 0, [], 0.0
    if not s.get("ends"):
        return fails, lines, extra
    a_nom = c.get("spine_nominal", 60.0) * c.get("oz_mm", 0.0348)  # mm² of the nominal cross-section
    plating, thickness = c.get("via_plating", 0.020), cfg["board"]["thickness"]
    radius = s.get("end_radius", 3.0)
    margin = c.get("via_margin", 1.25)
    web = c.get("via_web", 0.3)
    plane_gap = max([max(net_clearance(cfg, s["net"]), net_clearance(cfg, p["net"])) for p in cfg.get("plane", [])
                     if p["net"] != s["net"]] or [net_clearance(cfg, s["net"])])
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    vias = [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == s["net"]]
    for e in s["ends"]:
        current = e.get("current") or s.get("current") or net_current(cfg, s["net"])
        sh = e.get("share", share)
        pads = [p for p in fps[e["ref"]].Pads() if p.GetNumber() in e["pads"]]
        near = [v for v in vias if any(box_dist(p.GetBoundingBox(), v.GetPosition()) <= radius for p in pads)]
        cap = sum(via_amps(cfg, v) for v in near)
        need_a = margin * sh * current
        need_n = max(2, math.ceil(need_a / c.get("via_current", 1.0)))
        ok_n = len(near) >= 2 and cap >= need_a
        if near:
            # the vias in parallel, each by its own drill (mm⁻¹, × ρ = resistance); the first via's drill for all of
            # them made the length follow the board's via order (0.2 mm fan-out vs 0.3 mm stitching vias)
            r_par = 1 / sum(math.pi * to_mm(v.GetDrillValue()) * plating / thickness for v in near)
            extra += sh ** 2 * r_par * a_nom
        # pitch: the closest pair against their own minimum
        worst = None
        for i, a in enumerate(near):
            for b in near[i + 1:]:
                d = to_mm(int((a.GetPosition() - b.GetPosition()).EuclideanNorm()))
                need = (to_mm(a.GetWidth(pcbnew.F_Cu)) + to_mm(b.GetWidth(pcbnew.F_Cu))) / 2 + 2 * plane_gap + web
                if worst is None or d - need < worst[0] - worst[1]:
                    worst = (d, need)
        ok_p = worst is None or worst[0] >= worst[1] - 1e-6
        pend = e.get("pending")  # a ticket that re-lays this end's vias: reported, not failed
        tag = lambda ok: "ok  " if ok else ("pend" if pend else "FAIL")
        fails += (not pend) * ((not ok_n) + (not ok_p))
        ref = f"{e['ref']}.{','.join(e['pads'])} ({s['net']})"
        note = f"; pending {pend}" if pend and not (ok_n and ok_p) else ""
        lines.append(f"{tag(ok_n)} via end {ref}: {len(near)} vias within {radius} mm carry "
                     f"{sh:.0%} of {current} A x {margin} = {need_a:.2f} A, capacity {cap:.2f} A (needs {need_n} "
                     f"of 0.3 mm){note if not ok_n else ''}")
        if worst is not None:
            lines.append(f"{tag(ok_p)} via pitch {ref}: closest {worst[0]:.2f} mm, min {worst[1]:.2f} "
                         f"(pad + 2 x {plane_gap} plane clearance + {web} web){note if not ok_p else ''}")
        # arrangement: the current leaves the pads towards the vias' centre; vias stacked along that line > 3 deep
        if len(near) > 3:
            pc = [sum(to_mm(p.GetPosition().x) for p in pads) / len(pads), sum(to_mm(p.GetPosition().y) for p in pads) / len(pads)]
            vc = [sum(to_mm(v.GetPosition().x) for v in near) / len(near), sum(to_mm(v.GetPosition().y) for v in near) / len(near)]
            ln = math.hypot(vc[0] - pc[0], vc[1] - pc[1])
            if ln > 1e-3:
                ux, uy = (vc[0] - pc[0]) / ln, (vc[1] - pc[1]) / ln
                across = sorted(round(-(to_mm(v.GetPosition().x) - vc[0]) * uy + (to_mm(v.GetPosition().y) - vc[1]) * ux, 1)
                                for v in near)
                deep = max(across.count(a) for a in set(across))
                if deep > 3:
                    lines.append(f"warn via rows {ref}: {deep} vias in one line along the current; rows across it "
                                 f"share it better (copper-polish V4)")
    if s.get("name"):
        lines.append(f"info spine {s['name']}: the end vias add {extra:.1f} mm at {c.get('spine_nominal', 60.0):g} oz·mm")
    return fails, lines, extra


def carrier_ends(board, cfg):
    """`ends` on a block carrier's net class (#209): the same via count, pitch and arrangement checks as a spine's
    ends, with the whole current through the vias unless the end gives its `share`."""
    fails, lines = 0, []
    for c in cfg.get("netclass", []):
        k = c.get("carrier", {})
        if not k.get("ends"):
            continue
        for net in sorted({p.GetNetname() for fp in board.GetFootprints() for p in fp.Pads()
                           if any(fnmatch.fnmatch(p.GetNetname(), pat) for pat in pcbgen.patterns(c))}):
            f, ls, _ = transfers(board, cfg, {"net": net, "ends": k["ends"], "current": c["current"],
                                              "end_radius": k.get("end_radius", 3.0)}, 1.0)
            fails += f
            lines += ls
    return fails, lines


def drc(pcb, out):
    report = os.path.join(out, "drc.json")
    subprocess.run([pcbgen.KICAD_CLI, "pcb", "drc", "--schematic-parity", "--severity-all", "--format", "json",
                    "-o", report, pcb], capture_output=True)
    with open(report, encoding="utf-8") as f:
        d = json.load(f)
    counts = {}
    for key in ("violations", "unconnected_items", "schematic_parity"):
        for v in d.get(key, []):
            k = (key, v.get("severity"), v.get("type"))
            counts[k] = counts.get(k, 0) + 1
    return counts


def routing(board, cfg):
    """The routing rules (pcb-layout routing.md, #119). On every track: no corner of 90 degrees or sharper where
    two segments meet away from a pad or via, and no acute angle at a junction (RT-10, RT-11, RT-14); a warning
    for a 45-degree chamfer shorter than 1.5 x the width (RT-12). On the autorouter's copper (layout.ROUTED): no
    track on L2/L3 (RT-05), the `[autoroute] l1_only` nets on L1 only (RT-44), the class width (RT-66), and a
    warning for a net with more than 2 vias (RT-50)."""
    import layout
    fails, lines = 0, []
    segs = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetLength() > 0]
    vias = {(v.GetPosition().x, v.GetPosition().y, v.GetNetname()) for v in board.GetTracks()
            if v.GetClass() == "PCB_VIA"}
    pads = {}
    for fp in board.GetFootprints():
        for p in fp.Pads():
            pads.setdefault(p.GetNetname(), []).append(p)
    nodes = {}
    for t in segs:
        for a, b in ((t.GetStart(), t.GetEnd()), (t.GetEnd(), t.GetStart())):
            nodes.setdefault((a.x // 1000, a.y // 1000, t.GetLayer(), t.GetNetname()), []).append((t, a, b))
    sharp, short = [], 0
    for (x, y, layer, net), ends in nodes.items():
        a = ends[0][1]
        if (a.x, a.y, net) in vias or any(p.IsOnLayer(layer) and p.HitTest(a) for p in pads.get(net, [])):
            continue
        vecs = [(b.x - a.x, b.y - a.y, t) for t, a, b in ends]
        worst = 180.0
        for i in range(len(vecs)):
            for j in range(i + 1, len(vecs)):
                (ux, uy, _), (wx, wy, _) = vecs[i], vecs[j]
                c = (ux * wx + uy * wy) / (math.hypot(ux, uy) * math.hypot(wx, wy))
                worst = min(worst, math.degrees(math.acos(max(-1.0, min(1.0, c)))))
        if (len(vecs) == 2 and worst <= 90.5) or worst < 89.5:
            sharp.append(f"{net} at ({to_mm(a.x):.2f}, {to_mm(a.y):.2f})")
    for t in segs:  # a 45-degree segment between two bends
        s_, e = t.GetStart(), t.GetEnd()
        dx, dy = abs(e.x - s_.x), abs(e.y - s_.y)
        if dx and dy and abs(dx - dy) <= 1000 and to_mm(t.GetLength()) < 1.5 * to_mm(t.GetWidth()):
            bends = sum(1 for q in (s_, e) if len(nodes.get((q.x // 1000, q.y // 1000, t.GetLayer(),
                                                              t.GetNetname()), [])) == 2)
            short += bends == 2
    warn_only = cfg.get("autoroute", {}).get("corners") == "warn"  # a board routed before RT-10
    fails += bool(sharp) and not warn_only
    lines.append(f"{('warn' if warn_only else 'FAIL') if sharp else 'ok  '} corners: {len(sharp)} of 90 degrees or sharper (RT-10, RT-11)"
                 + (f": {', '.join(sharp[:6])}" + (" ..." if len(sharp) > 6 else "") if sharp else ""))
    lines.append(f"{'warn' if short else 'ok  '} chamfers: {short} shorter than 1.5 x the track width (RT-12)")
    g = layout.group(board, layout.ROUTED)
    routed = list(layout.flat(g)) if g else []
    if not routed:
        return fails, lines
    inner = [t for t in routed if t.GetClass() == "PCB_TRACK" and t.GetLayer() not in (pcbnew.F_Cu, pcbnew.B_Cu)]
    fails += bool(inner)
    lines.append(f"{'FAIL' if inner else 'ok  '} layers: {len(inner)} routed tracks on L2/L3 (RT-05)")
    l1 = cfg.get("autoroute", {}).get("l1_only", [])
    off = sorted({t.GetNetname() for t in routed if any(fnmatch.fnmatch(t.GetNetname(), q) for q in l1)
                  and (t.GetClass() == "PCB_VIA" or t.GetLayer() != pcbnew.F_Cu)})
    fails += bool(off)
    lines.append(f"{'FAIL' if off else 'ok  '} L1-only nets: {len(off)} leave L1 (RT-44)"
                 + (f": {', '.join(off)}" if off else ""))
    classes = cfg.get("netclass", [])
    default = cfg["rules"].get("track", 0.2)
    thin = sorted({t.GetNetname() for t in routed if t.GetClass() == "PCB_TRACK"
                   and to_mm(t.GetWidth()) < next((c["track"] for c in classes if any(
                       fnmatch.fnmatch(t.GetNetname(), q) for q in pcbgen.patterns(c))), default) - 1e-3})
    fails += bool(thin)
    lines.append(f"{'FAIL' if thin else 'ok  '} class width: {len(thin)} nets routed below their class width (RT-66)"
                 + (f": {', '.join(thin[:8])}" if thin else ""))
    nv = {}
    for v in routed:
        if v.GetClass() == "PCB_VIA":
            nv[v.GetNetname()] = nv.get(v.GetNetname(), 0) + 1
    many = sorted((n for n, k in nv.items() if k > 2), key=lambda n: -nv[n])
    lines.append(f"{'warn' if many else 'ok  '} vias: {len(many)} routed nets with more than 2 (RT-50)"
                 + (f": {', '.join(f'{n} {nv[n]}' for n in many[:6])}" if many else ""))
    return fails, lines


def run(pcb, cfg, sch, out, unrouted=False):
    """All checks; draws the spine layer and saves the board when it changed. Exit status 0 only when DRC,
    parity and every project check pass; with `unrouted`, unconnected items are listed but do not fail (a board
    that is placed and not routed yet)."""
    os.makedirs(out, exist_ok=True)
    t = time.time()
    comps, _ = pcbgen.read_netlist(sch)
    board = pcbnew.LoadBoard(pcb)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    fails, lines = 0, []
    roles = {}
    for f, l in (carriers(board, cfg), carrier_ends(board, cfg), distances(board, cfg, comps),
                 loops(board, cfg, comps), tracks(board, cfg), spines(board, cfg, roles), routing(board, cfg)):
        fails += f
        lines += l
    lines += metrics.run(board, cfg, comps, out)  # reported, never failed (#165)
    lines += polish.report(board, cfg)  # --polish (#208): stitching vias, teardrops, fingers listed
    pcbgen.save(board, pcb)
    counts = drc(pcb, out)
    summary = ["DRC (kicad-cli, schematic parity):"]
    summary += [f"  {n:3} {k[0]} {k[1]} {k[2]}" for k, n in sorted(counts.items())] or ["  clean"]
    summary += ["Project checks:"] + ([f"  {s}" for s in lines] or ["  none declared"])
    summary += [f"Checked in {time.time() - t:.0f} s"]
    with open(os.path.join(out, "summary.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(summary) + "\n")
    if roles:  # the spine lengths hw/calc/power_budget.py reads, mm at spine_nominal
        with open(os.path.join(out, "spine.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump({"nominal_oz_mm": cfg.get("copper", {}).get("spine_nominal", 60.0), "roles_mm": roles}, f,
                      indent=2, sort_keys=True)
            f.write("\n")
    print("\n".join(summary))
    errors = [k for k in counts if k[1] == "error" and not (unrouted and k[0] == "unconnected_items")]
    return 1 if fails or errors else 0


def render(pcb, cfg, out):
    """Copper views as PNG (layer PDFs cropped to the board) and 3D renders of both sides."""
    os.makedirs(out, exist_ok=True)
    b = cfg["board"]
    ox, oy = b["origin"]
    views = {"top": "F.Cu,F.Silkscreen,Edge.Cuts", "bottom": "B.Cu,Edge.Cuts",
             "in1": "In1.Cu,Edge.Cuts", "in2": "In2.Cu,Edge.Cuts", "spine": f"{SPINE_LAYER[0]},Edge.Cuts"}
    for name, layers in views.items():
        pdf = os.path.join(out, f"{name}.pdf")
        subprocess.run([pcbgen.KICAD_CLI, "pcb", "export", "pdf", "--layers", layers, "--mode-single",
                        "--black-and-white", "-o", pdf, pcb], capture_output=True)
        subprocess.run([RASTER_PY, "-I", "-c", RASTER, pdf, os.path.join(out, f"{name}.png"), "600",
                        *map(str, (ox - 1, oy - 1, ox + b["width"] + 1, oy + b["length"] + 1))], capture_output=True)
        if os.path.exists(pdf):
            os.remove(pdf)
    with tempfile.TemporaryDirectory() as home:
        env = render_config(home)
        for side in ("top", "bottom"):
            subprocess.run([pcbgen.KICAD_CLI, "pcb", "render", "--side", side, "--width", "1600", "--height", "1200",
                            "--zoom", "1.0", "-o", os.path.join(out, f"render_{side}.png"), pcb], capture_output=True,
                           env=env)


def render_config(home):
    """kicad-cli render takes the 3D viewer's model switches from the user's KiCad settings, where through-hole
    models (show_footprints_normal) may be off: then the connectors are missing. Render from a copy with every
    fitted model shown, leaving the user's settings alone."""
    version = "10.0"
    user = os.environ.get("KICAD_CONFIG_HOME") or (os.path.join(os.environ["APPDATA"], "kicad") if os.name == "nt"
                                                    else os.path.expanduser("~/.config/kicad"))
    dst = os.path.join(home, version)
    if os.path.isdir(os.path.join(user, version)):
        shutil.copytree(os.path.join(user, version), dst, ignore=shutil.ignore_patterns("*-backups", "3d"))
    else:
        os.makedirs(dst)
    path = os.path.join(dst, "3d_viewer.json")
    settings = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            settings = json.load(f)
    settings.setdefault("render", {}).update(show_footprints_normal=True, show_footprints_insert=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)
    return dict(os.environ, KICAD_CONFIG_HOME=home)
