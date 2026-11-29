"""#236: hand routes at U1901 for the four spare pull-downs freed by ADR 0013 (run with KiCad's python).

  python fp236_spares.py BOARD

Pin 9 (GND) is tied to the exposed pad under the chip instead of a stub and via to the right, which frees the right
side for three 0402s in a column (P07, P06, P05) and a fourth (P04) to the right of the bottom one. Their GND pads
share a short bar with one via. Tracks 0.127 mm (Default class), 0/45/90 degrees.
"""
import sys

import pcbnew

mm, MM = pcbnew.ToMM, pcbnew.FromMM
SP = "/IO_Expander_1/EXP_SPARE"
PLACE = {"R1910": (97.25, 84.55, 0), "R1909": (97.25, 85.6, 0), "R1908": (97.25, 86.75, 0), "R1907": (99.65, 86.75, 0)}
W = 0.127
ROUTES = [
    (SP + "6", [(95.44, 84.55), (96.74, 84.55)]),
    (SP + "5", [(95.44, 85.05), (96.19, 85.05), (96.74, 85.6)]),
    (SP + "4", [(94.75, 85.74), (94.75, 86.75), (96.74, 86.75)]),
    (SP + "3", [(94.25, 85.74), (94.25, 86.45), (94.4, 86.6), (94.4, 87.3), (99.14, 87.3), (99.14, 86.75)]),
    ("GND", [(97.76, 84.55), (98.45, 84.55), (98.45, 86.75), (97.76, 86.75)]),
    ("GND", [(97.76, 85.6), (98.45, 85.6)]),
    ("GND", [(100.16, 86.75), (100.75, 86.75)]),
    ("GND", [(95.44, 84.05), (94.72, 84.05)]),          # pin 9 to the exposed pad
]
VIAS = [("GND", (98.45, 85.05)), ("GND", (100.75, 86.75))]


def main(path):
    b = pcbnew.LoadBoard(path)
    gone = 0
    for t in list(b.GetTracks()):
        n = t.GetNetname()
        q = t.GetPosition()
        if n.startswith(SP) or (n == "GND" and t.Type() == pcbnew.PCB_VIA_T and mm(q.x) in (98.2, 100.5)):
            b.Delete(t)
            gone += 1
        elif (n == "GND" and 94.7 <= mm(q.x) <= 100.8 and 83.9 <= mm(q.y) <= 87.0
              and (t.Type() == pcbnew.PCB_VIA_T or mm(t.GetWidth()) in (0.2, 0.3))):  # pin 9 stub, its via, earlier bars
            b.Delete(t)
            gone += 1
    for ref, (x, y, r) in PLACE.items():
        fp = b.FindFootprintByReference(ref)
        fp.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        fp.SetOrientationDegrees(r)
    for net, pts in ROUTES:
        code = b.FindNet(net).GetNetCode()
        for a, z in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])))
            t.SetEnd(pcbnew.VECTOR2I(MM(z[0]), MM(z[1])))
            t.SetWidth(MM(0.2 if net == "GND" else W))
            t.SetLayer(pcbnew.F_Cu)
            t.SetNetCode(code)
            b.Add(t)
    for net, (x, y) in VIAS:
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        v.SetWidth(MM(0.45))
        v.SetDrill(MM(0.2))
        v.SetNetCode(b.FindNet(net).GetNetCode())
        b.Add(v)
    b.Save(path)
    print(f"deleted {gone}, placed {len(PLACE)}, drew {sum(len(p) - 1 for _, p in ROUTES)} tracks and {len(VIAS)} vias")


if __name__ == "__main__":
    main(sys.argv[1])
