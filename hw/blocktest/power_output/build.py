"""Block-test project for the Power Output sheet: two instances on a root with stand-in pin headers.
Instance 1 is off at power-up (IN_BIAS to GND), instance 2 on (IN_BIAS to +3V3, the Host Output, #33, #125);
both share one DEN line, as a board does. Regenerate: python hw/blocktest/power_output/build.py"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
HW = HERE.parent.parent
sys.path[:0] = [str(HW / "tools" / "schgen"), str(HW / "blocks")]

import power_output  # noqa: E402
from schgen import Page, Project  # noqa: E402

HDR7, HDR2 = ("Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical",
              "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")

NOTE = """Power Output block test
Purpose: root for testing the Power Output sheet: two instances, stand-in pin headers for the MCU, input and loads.
Requirements: PO-07, PO-08
Status: DRAFT
Interface: none (root)
Key refs: #28; channel 1 off at power-up (IN_BIAS to GND), channel 2 on (IN_BIAS to +3V3); one shared DEN"""


def root(ch):
    p = Page("Power Output block test", "root")
    p.note(NOTE, (12, 10), (120, 10))
    pwr = iter(range(1, 99))
    pins = [("IN", 2), ("DEN", 4), ("IN_BIAS", 10), ("OUT", 3), ("SENSE", 9)]
    sheets = [p.sheet(f"Power_Output_{c}", ch, (90, y), (24, 12), pins, Channel=str(c))
              for c, y in ((1, 40), (2, 80))]

    def rail(lib, value, at):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, txt="lib")

    def header(ref, n, fp, code, at, value):
        j = p.part(f"Connector_Generic:Conn_01x{n:02d}", ref, value, at, 0, fp, mirror="y",
                   **power_output.lcsc(code))
        ys = [j.pin(i)[1] for i in range(1, n + 1)]
        j.place_text("Reference", (at[0], min(ys) - 2.5))
        j.place_text("Value", (at[0], max(ys) + 2.5))
        return j

    # J1, MCU stand-in: pins face right, labels carry the nets to the sheets
    j1 = header("J1", 7, HDR7, "C492406", (20, 66), "MCU")
    for i, net in enumerate(["+3V3", "DEN", "PO1_IN", "PO1_SENSE", "PO2_IN", "PO2_SENSE", "GND"], 1):
        a = j1.pin(i)
        if net == "+3V3":
            p.wire(a, (a[0] + 6, a[1]), (a[0] + 6, a[1] - 2))
            rail("+3V3", "+3V3", (a[0] + 6, a[1] - 2))
        elif net == "GND":
            p.wire(a, (a[0] + 6, a[1]), (a[0] + 6, a[1] + 2))
            rail("GND", "GND", (a[0] + 6, a[1] + 2))
        else:
            p.wire(a, (a[0] + 14, a[1]))
            p.label(net, (a[0] + 14, a[1]))

    # J2, 12 V input: +12V_IN on pin 1, GND on pin 2; PWR_FLAGs mark the rails as driven (also +3V3 from J1)
    j2 = header("J2", 2, HDR2, "C492401", (20, 112), "12V IN")
    a1, a2 = j2.pin(1), j2.pin(2)
    p.wire(a1, (a1[0] + 6, a1[1]), (a1[0] + 6, a1[1] - 3))
    rail("+12V", "+12V_IN", (a1[0] + 6, a1[1] - 3))
    p.wire(a2, (a2[0] + 6, a2[1]), (a2[0] + 6, a2[1] + 3))
    rail("GND", "GND", (a2[0] + 6, a2[1] + 3))
    for n, (a, dx) in enumerate(((a1, 12), (a2, 16)), 1):  # staggered so the flag symbols do not touch
        p.wire((a[0] + 6, a[1]), (a[0] + dx, a[1]))
        p.junction((a[0] + 6, a[1]))
        p.part("power:PWR_FLAG", f"#FLG{n}", "PWR_FLAG", (a[0] + dx, a[1]), txt="hide")
    b = j1.pin(1)
    p.wire((b[0] + 6, b[1]), (b[0] + 12, b[1]))
    p.junction((b[0] + 6, b[1]))
    p.part("power:PWR_FLAG", "#FLG3", "PWR_FLAG", (b[0] + 12, b[1]), txt="hide")

    # sheet inputs: IN, SENSE by label; the shared DEN; IN_BIAS to GND (ch 1) or +3V3 (ch 2)
    for c, s in enumerate(sheets, 1):
        for nm, net in (("IN", f"PO{c}_IN"), ("DEN", "DEN")):
            a = s.pin(nm)
            p.wire(a, (a[0] - 10, a[1]))
            p.label(net, (a[0] - 10, a[1]), 180)
        a = s.pin("IN_BIAS")
        p.wire(a, (a[0] - 6, a[1]))
        rail(*(("GND", "GND") if c == 1 else ("+3V3", "+3V3")), (a[0] - 6, a[1]))
        a = s.pin("SENSE")
        p.wire(a, (a[0] + 10, a[1]))
        p.label(f"PO{c}_SENSE", (a[0] + 10, a[1]))
        # load header on OUT
        a = s.pin("OUT")
        j = p.part("Connector_Generic:Conn_01x02", f"J{c + 2}", f"PO{c} load", (a[0] + 30, a[1]), 0, HDR2,
                   **power_output.lcsc("C492401"))
        j.place_text("Reference", (a[0] + 30, a[1] - 2.5))
        j.place_text("Value", (a[0] + 30, a[1] + 5))
        p.wire(a, j.pin(1))
        p.label(f"PO{c}_OUT", (a[0] + 10, a[1]))
        q = j.pin(2)
        p.wire(q, (q[0] - 4, q[1]), (q[0] - 4, q[1] + 2))
        rail("GND", "GND", (q[0] - 4, q[1] + 2))
    return p


def project():
    return Project("power_output_test", root(power_output.build()))


if __name__ == "__main__":
    for f in HERE.glob("*.kicad_sch"):   # the board and KiCad's board setup in the project file are kept (pcbgen)
        f.unlink()
    project().write(HERE)
