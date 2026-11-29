"""#236 (ADR 0013): place the new Flat Panel and expander parts on the hand-routed board (run with KiCad's python).

  python fp236_place.py BOARD

Sink (Light Output) in the old LM3409 / Q2 area, the BCP56 tab on the old Q2 drain pour (FP_LED_K on F.Cu and the
Light+ strip on B.Cu down to J13.3, the transistor's heat copper); the amplifier between the setpoint divider (on the
old IADJ divider's pads) and the transistor; the pin 3 ESD clamp at J13.3; RSC2 beside RSC1; the expander spare
pull-downs at U1901 pins 5-8 into the F.Cu GND pour. Coordinates are KiCad mm; rotations in degrees.
"""
import sys

import pcbnew

PLACE = {
    # LED sink: the BCP56 tab up on the FP_LED_K pour (with the Light+ strip on B.Cu below it, the heat copper),
    # B / C / E down; the amplifier under it, turned so V+ and the setpoint face the incoming lines on the left
    "Q1004": (122.0, 81.0, 90),
    "R1016": (124.3, 87.9, 270),     # RS, emitter to GND
    "R1018": (121.3, 88.5, 90),      # RF, emitter node to -IN
    "R1017": (119.8, 87.6, 90),      # RB, amplifier output to the base
    "U1003": (116.8, 89.4, 180),     # TLV333: +IN / GND / OUT right, -IN / V+ left
    "C1010": (119.0, 91.6, 0),       # CF, -IN to OUT
    "C1013": (113.7, 90.0, 180),     # CDEC at V+
    "R1024": (112.0, 92.6, 0),       # RSUP from LIGHT_EN to V+
    "D1003": (126.1, 141.2, 0),      # DSK beside DSE, above J13.3, clear of H2, next to the Light+ via
    # (the expander spare pull-downs are placed and routed by fp236_spares.py)
}
# the collector pour: the old Q2 drain area moved left onto the tab, with a neck down to the middle pin
Q_DRAIN = [(112.0, 76.6), (126.0, 76.6), (126.0, 82.9), (122.75, 82.9), (122.75, 85.15), (121.25, 85.15), (121.25, 82.9),
           (112.0, 82.9)]
DROP = ("+12V_IN in Light_Output_1",)


def main(path):
    b = pcbnew.LoadBoard(path)
    for ref, (x, y, r) in PLACE.items():
        fp = b.FindFootprintByReference(ref)
        fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
        fp.SetOrientationDegrees(r)
        fp.Reference().SetVisible(True)
    for z in list(b.Zones()):
        if z.GetZoneName() in DROP:
            b.Delete(z)
        elif z.GetZoneName() in ("Q2 drain Light_Output_1", "Q1004 collector Light_Output_1"):
            z.SetZoneName("Q1004 collector Light_Output_1")
            o = z.Outline()
            o.RemoveAllContours()
            o.NewOutline()
            for x, y in Q_DRAIN:
                o.Append(pcbnew.FromMM(x), pcbnew.FromMM(y))
    b.Save(path)
    for ref in PLACE:
        fp = b.FindFootprintByReference(ref)
        print(ref, [(p.GetNumber(), round(pcbnew.ToMM(p.GetPosition().x), 2), round(pcbnew.ToMM(p.GetPosition().y), 2),
                     p.GetNetname()) for p in fp.Pads() if p.GetNumber()])


if __name__ == "__main__":
    main(sys.argv[1])
