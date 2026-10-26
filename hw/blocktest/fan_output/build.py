"""Block-test project for the Fan Output sheet: the sheet with the fan header itself (JST PH, PC fan pinout) and
stand-in headers for 12 V and the MCU / I/O expander lines.
Regenerate: python hw/blocktest/fan_output/build.py"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
HW = HERE.parent.parent
sys.path[:0] = [str(HW / "tools" / "schgen"), str(HW / "blocks")]

import fan_output  # noqa: E402
from schgen import Page, Project  # noqa: E402

HDR7, HDR2 = ("Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical",
              "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")
PH4 = "Connector_JST:JST_PH_B4B-PH-K_1x04_P2.00mm_Vertical"

NOTE = """Fan Output block test
Purpose: root for testing the Fan Output sheet with the fan header (1 GND, 2 +12 V, 3 tach, 4 PWM) and stand-in headers for 12 V and the control lines.
Requirements: FN-03, FN-07
Status: DRAFT
Interface: none (root)
Key refs: REQ-FN; the fan header is the one the Base Unit root uses"""


def root(fan):
    p = Page("Fan Output block test", "root", paper="A3")
    p.note(NOTE, (12, 10), (160, 10))
    pwr, flg = iter(range(1, 99)), iter(range(1, 99))
    s = p.sheet("Fan_Output_1", fan, (90, 50), (30, 10),
                [("FAN_EN", 2), ("FAN_PWM", 4), ("FAN_TACH_CONN", 6),
                 ("FAN_FLT", 2), ("FAN_TACH", 4), ("FAN_VP", 6), ("FAN_PWM_CONN", 8)])

    def rail(lib, value, at, rot=0):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, rot, txt="lib")

    def flag(at):
        p.part("power:PWR_FLAG", f"#FLG{next(flg)}", "PWR_FLAG", at, txt="hide")

    def header(ref, n, fp, code, at, value, mirror="y"):
        j = p.part(f"Connector_Generic:Conn_01x{n:02d}", ref, value, at, 0, fp, mirror=mirror,
                   **fan_output.lcsc(code))
        ys = [j.pin(i)[1] for i in range(1, n + 1)]
        j.place_text("Reference", (at[0], min(ys) - 2.5))
        j.place_text("Value", (at[0], max(ys) + 2.5))
        return j

    def to_label(a, net, dx):
        p.wire(a, (a[0] + dx, a[1]))
        p.label(net, (a[0] + dx, a[1]), 180 if dx < 0 else 0)

    # J1, 12 V in: +12V_IN and GND, flagged
    j1 = header("J1", 2, HDR2, "C492401", (20, 50), "12V IN")
    for i, (lib, val, dy) in enumerate((("+12V", "+12V_IN", -3), ("GND", "GND", 3)), 1):
        a = j1.pin(i)
        p.wire(a, (a[0] + 6, a[1]), (a[0] + 6, a[1] + dy))
        rail(lib, val, (a[0] + 6, a[1] + dy))
        p.wire((a[0] + 6, a[1]), (a[0] + 12 + 4 * i, a[1]))
        p.junction((a[0] + 6, a[1]))
        flag((a[0] + 12 + 4 * i, a[1]))

    # J2, control: +3V3 (flagged), eFuse EN/FLT from the expander, PWM and tach from the MCU; pin 7 unused
    j2 = header("J2", 7, HDR7, "C492406", (20, 90), "CTRL")
    for i, net in enumerate(["+3V3", "FAN_EN", "FAN_FLT", "FAN_PWM", "FAN_TACH", "GND"], 1):
        a = j2.pin(i)
        if net == "+3V3":
            p.wire(a, (a[0] + 6, a[1]), (a[0] + 6, a[1] - 2))
            rail("+3V3", "+3V3", (a[0] + 6, a[1] - 2))
            p.wire((a[0] + 6, a[1]), (a[0] + 12, a[1]))
            p.junction((a[0] + 6, a[1]))
            flag((a[0] + 12, a[1]))
        elif net == "GND":
            p.wire(a, (a[0] + 6, a[1]), (a[0] + 6, a[1] + 2))
            rail("GND", "GND", (a[0] + 6, a[1] + 2))
        else:
            to_label(a, net, 20)
    p.nc(j2.pin(7))

    # J3, the fan header (PC fan pinout)
    j3 = header("J3", 4, PH4, "C131334", (200, 55), "Fan", mirror=None)
    for i, net in ((2, "FAN_VP"), (3, "FAN_TACH_CONN"), (4, "FAN_PWM_CONN")):
        to_label(j3.pin(i), net, -12)
    g = j3.pin(1)
    p.wire(g, (g[0] - 6, g[1]), (g[0] - 6, g[1] - 2))
    rail("GND", "GND", (g[0] - 6, g[1] - 2), 180)

    for nm, dx in (("FAN_EN", -10), ("FAN_PWM", -10), ("FAN_TACH_CONN", -10),
                   ("FAN_FLT", 10), ("FAN_TACH", 10), ("FAN_VP", 10), ("FAN_PWM_CONN", 10)):
        to_label(s.pin(nm), nm, dx)
    return p


def project():
    return Project("fan_output_test", root(fan_output.build()))


if __name__ == "__main__":
    for f in HERE.glob("*.kicad_*"):
        f.unlink()
    project().write(HERE)
