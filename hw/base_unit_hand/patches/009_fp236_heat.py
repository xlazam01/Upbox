"""#236: Q1004 collector copper (REQ-FP open point 1: >= 300 mm2 on F.Cu and B.Cu), run with KiCad's python.

  python fp236_heat.py BOARD

The F.Cu collector pour reaches left to x 112 (fp236_place.py); the B.Cu Light+ pour gets the same block under it,
and a grid of 0.6/0.3 vias ties the two between the tab and the pins. Prints the filled area of both after a refill.
"""
import sys

import pcbnew

mm, MM = pcbnew.ToMM, pcbnew.FromMM
B_EXT = [(112.0, 76.6), (120.95, 76.6), (120.95, 82.9), (112.0, 82.9)]
VIAS = [(x, y) for y in (80.3, 81.8) for x in (113.0, 114.5, 116.0, 117.5, 119.0, 120.5, 121.6, 122.8, 124.0, 125.2)
        if (x, y) != (125.2, 81.8)]  # the old Q2 drain via at (125.2, 82.1) stays


def main(path):
    b = pcbnew.LoadBoard(path)
    net = b.FindNet("/FP_LED_K")
    light = next(z for z in b.Zones() if z.GetZoneName() == "Light+ Light_Output_1")
    ext = next((z for z in b.Zones() if z.GetZoneName() == "Q1004 collector B Light_Output_1"), None)
    if ext is not None:
        ext.SetAssignedPriority(light.GetAssignedPriority() + 1)
    if ext is None:
        ext = pcbnew.ZONE(b)
        ext.SetLayer(pcbnew.B_Cu)
        ext.SetNet(net)
        ext.SetZoneName("Q1004 collector B Light_Output_1")
        ext.SetAssignedPriority(light.GetAssignedPriority() + 1)  # same net, its own priority: no zones_intersect
        ext.SetPadConnection(light.GetPadConnection())
        ext.SetMinThickness(light.GetMinThickness())
        ext.SetLocalClearance(light.GetLocalClearance())
        o = ext.Outline()
        o.NewOutline()
        for x, y in B_EXT:
            o.Append(MM(x), MM(y))
        b.Add(ext)
    for t in list(b.GetTracks()):
        q = t.GetPosition()
        if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == "/FP_LED_K" and (round(mm(q.x), 2), round(mm(q.y), 2)) == (125.2, 81.8):
            b.Delete(t)
    have = {(round(mm(t.GetPosition().x), 2), round(mm(t.GetPosition().y), 2)) for t in b.GetTracks()
            if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == "/FP_LED_K"}
    for x, y in VIAS:
        if (x, y) in have:
            continue
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        v.SetWidth(MM(0.6))
        v.SetDrill(MM(0.3))
        v.SetNet(net)
        b.Add(v)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    area = {}
    for z in b.Zones():
        if z.GetNetname() == "/FP_LED_K":
            area[z.GetZoneName()] = z.GetFilledArea() / 1e12
    b.Save(path)
    for k, a in area.items():
        print(f"{k}: {a:.1f} mm2")
    print(f"total {sum(area.values()):.1f} mm2")


if __name__ == "__main__":
    main(sys.argv[1])
