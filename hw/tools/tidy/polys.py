"""Replace thick tracks by copper zones with mitred (45 degree) corners.

Every track at least --min-width wide becomes part of a polygon: each segment is a rectangle of its width
(no round end caps) and each end point an octagon of the same width, so joints get clean 45-degree mitres.
The shapes of one net on one layer are merged, every resulting outline becomes one zone (solid pad
connection, net-class clearance, priority above the existing pours), and the tracks are deleted. Vias stay.

Usage (KiCad's python; the board must not be open in pcbnew):
  python -I polys.py BOARD [--min-width 0.8] [--apply]
Afterwards refill with the real rule engine:  kicad-cli pcb drc --refill-zones --save-board BOARD
"""
import argparse, collections, math, sys
sys.stdout.reconfigure(encoding="utf-8")
import pcbnew

mm, MM = pcbnew.ToMM, pcbnew.FromMM


def poly(points):
    s = pcbnew.SHAPE_POLY_SET()
    s.NewOutline()
    for x, y in points:
        s.Append(int(round(x)), int(round(y)))
    return s


def seg_rect(a, e, w):
    dx, dy = e.x - a.x, e.y - a.y
    L = math.hypot(dx, dy)
    nx, ny = -dy / L * w / 2, dx / L * w / 2
    return poly([(a.x + nx, a.y + ny), (e.x + nx, e.y + ny), (e.x - nx, e.y - ny), (a.x - nx, a.y - ny)])


def octagon(c, w):
    """Regular octagon with flat sides at 0/45/90 degrees and width w across the flats."""
    r = w / 2
    k = r * math.tan(math.radians(22.5))
    pts = [(r, k), (k, r), (-k, r), (-r, k), (-r, -k), (-k, -r), (k, -r), (r, -k)]
    return poly([(c.x + x, c.y + y) for x, y in pts])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("board")
    ap.add_argument("--min-width", type=float, default=0.8)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    b = pcbnew.LoadBoard(a.board)
    b.BuildConnectivity()
    unconnected0 = b.GetConnectivity().GetUnconnectedCount(True)
    ds = b.GetDesignSettings()
    top_priority = max([z.GetAssignedPriority() for z in b.Zones()] + [0])

    groups = collections.defaultdict(list)
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_TRACE_T and t.GetWidth() >= MM(a.min_width) - 1:
            groups[(t.GetNetCode(), t.GetLayer())].append(t)

    made = []
    for (net, layer), tracks in sorted(groups.items(), key=lambda kv: (kv[1][0].GetNetname(), kv[0][1])):
        shape = pcbnew.SHAPE_POLY_SET()
        for t in tracks:
            w = t.GetWidth()
            if t.GetLength() > 0:
                shape.BooleanAdd(seg_rect(t.GetStart(), t.GetEnd(), w))
            for p in (t.GetStart(), t.GetEnd()):
                shape.BooleanAdd(octagon(p, w))
        shape.Simplify()
        name = tracks[0].GetNetname()
        clearance = tracks[0].GetOwnClearance(layer)
        for i in range(shape.OutlineCount()):
            outline = shape.Outline(i)
            area = abs(outline.Area()) / 1e12
            made.append((name, b.GetLayerName(layer), len(tracks), round(area, 2), outline.PointCount()))
            if not a.apply:
                continue
            z = pcbnew.ZONE(b)
            z.SetLayer(layer)
            z.SetNetCode(net)
            z.SetZoneName(f"poly {name}")
            z.SetAssignedPriority(top_priority + 1 + len(made))
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
            z.SetLocalClearance(clearance)
            z.SetMinThickness(MM(0.127))
            z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_NEVER)
            z.Outline().NewOutline()
            for k in range(outline.PointCount()):
                p = outline.CPoint(k)
                z.Outline().Append(p.x, p.y)
            b.Add(z)
            z.thisown = False
        if a.apply:
            for t in tracks:
                b.Remove(t)
    for r in made:
        print("  zone  %-30s %-6s from %3d tracks  %7.2f mm2  %d corners" % r)
    print(f"{len(made)} zones from {sum(len(v) for v in groups.values())} tracks")
    if a.apply:
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())  # only for the connectivity check; refill with kicad-cli after
        b.BuildConnectivity()
        u = b.GetConnectivity().GetUnconnectedCount(True)
        print("unconnected", unconnected0, "->", u)
        if u > unconnected0:
            print("ABORT: connectivity got worse, not saving")
            sys.exit(2)
        pcbnew.SaveBoard(a.board, b)
        print("saved", a.board)


if __name__ == "__main__":
    main()
