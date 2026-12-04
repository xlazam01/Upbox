"""#236: last tidy-up on the hand board (run with KiCad's python).  python fp236_finish.py BOARD

- The new parts' references go to F.Fab like every other SMD part (ADR 0012), so the silkscreen stays clear.
- Vias the change left on one layer only (old Light eFuse and buck feeds, the moved collector pour, junctions) go.
- The old buck's GND pours (D1 anode, DAP) go; the board GND pour covers the area.
- U1003's GND pin gets its own via (its pad starved in the pour).
"""
import sys

import pcbnew

mm, MM = pcbnew.ToMM, pcbnew.FromMM
NEW = ["U1003", "Q1004", "R1016", "R1017", "R1018", "R1019", "R1020", "R1021", "R1022", "R1023", "R1024", "C1010",
       "C1011", "C1012", "C1013", "D1003", "R1907", "R1908", "R1909", "R1910", "R916"]
DANGLING = [("+3V3", 114.44, 98.59), ("/FP_SERVO_SIG", 130.75, 132.42), ("/FP_LED_K", 126.4, 82.1),
            ("/FP_LED_K", 126.4, 83.3), ("/FP_LED_K", 125.85, 139.65), ("/FP_LED_K", 126.4, 84.5),
            ("/FP_LED_K", 127.6, 82.1), ("+12V_IN", 111.7, 101.8), ("+12V_IN", 109.1, 101.8), ("+12V_IN", 109.1, 102.5),
            ("+12V_IN", 114.53, 113.12), ("+12V_IN", 111.7, 102.5), ("/LIGHT_EN", 109.15, 91.3)]
DROP_ZONES = ("GND D1 Servo_Rail_1", "GND DAP Servo_Rail_1")


def main(path):
    b = pcbnew.LoadBoard(path)
    for ref in NEW:
        fp = b.FindFootprintByReference(ref)
        fp.Reference().SetLayer(pcbnew.F_Fab)
        fp.Reference().SetVisible(True)
        fp.Value().SetLayer(pcbnew.F_Fab)
    gone = 0
    for t in list(b.GetTracks()):
        if t.Type() != pcbnew.PCB_VIA_T:
            continue
        q = t.GetPosition()
        if any(t.GetNetname() == n and abs(mm(q.x) - x) < 0.01 and abs(mm(q.y) - y) < 0.01 for n, x, y in DANGLING):
            b.Delete(t)
            gone += 1
    for z in list(b.Zones()):
        if z.GetZoneName() in DROP_ZONES:
            b.Delete(z)
            gone += 1
    gnd = b.FindNet("GND").GetNetCode()
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(MM(117.94), MM(89.4)))
    t.SetEnd(pcbnew.VECTOR2I(MM(118.75), MM(89.4)))
    t.SetWidth(MM(0.25))
    t.SetLayer(pcbnew.F_Cu)
    t.SetNetCode(gnd)
    b.Add(t)
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(118.75), MM(89.4)))
    v.SetWidth(MM(0.45))
    v.SetDrill(MM(0.2))
    v.SetNetCode(gnd)
    b.Add(v)
    b.Save(path)
    print(f"deleted {gone} vias and zones")


if __name__ == "__main__":
    main(sys.argv[1])
