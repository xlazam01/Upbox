"""Block-test project for the Logic Power sheet: one instance on a root with stand-in pin headers for the 12 V tap,
the USB-C receptacle and the MCU. Regenerate: python hw/blocktest/logic_power/build.py"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
HW = HERE.parent.parent
sys.path[:0] = [str(HW / "tools" / "schgen"), str(HW / "blocks")]

import logic_power  # noqa: E402
from schgen import Page, Project  # noqa: E402

HDR7, HDR2 = ("Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical",
              "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")

NOTE = """Logic Power block test
Purpose: root for testing the Logic Power sheet: one instance, stand-in pin headers for the 12 V tap, the USB-C receptacle and the MCU.
Requirements: LP-05, LP-07, LP-09
Status: DRAFT
Interface: none (root)
Key refs: REQ-LP; the real receptacle is chosen at the root of the Base Unit"""


def root(lp):
    p = Page("Logic Power block test", "root")
    p.note(NOTE, (12, 10), (120, 10))
    pwr, flg = iter(range(1, 99)), iter(range(1, 99))
    pins = [("+12V_TAP", 2), ("VBUS_CONN", 4), ("SHIELD", 6), ("VBUS_SENSE", 2), ("USB_DP", 4), ("USB_DM", 6),
            ("DP_CONN", 8), ("DM_CONN", 10), ("CC1", 12), ("CC2", 14)]
    s = p.sheet("Logic_Power_1", lp, (100, 40), (30, 16), pins)

    def rail(lib, value, at):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, txt="lib")

    def header(ref, n, fp, code, at, value, mirror="y"):
        j = p.part(f"Connector_Generic:Conn_01x{n:02d}", ref, value, at, 0, fp, mirror=mirror,
                   **logic_power.lcsc(code))
        ys = [j.pin(i)[1] for i in range(1, n + 1)]
        j.place_text("Reference", (at[0], min(ys) - 2.5))
        j.place_text("Value", (at[0], max(ys) + 2.5))
        return j

    def gnd_pin(a, dx=6):
        p.wire(a, (a[0] + dx, a[1]), (a[0] + dx, a[1] + 2))
        rail("GND", "GND", (a[0] + dx, a[1] + 2))

    def to_label(a, net, dx):
        p.wire(a, (a[0] + dx, a[1]))
        p.label(net, (a[0] + dx, a[1]), 180 if dx < 0 else 0)

    # J1, 12 V tap stand-in: +12V_TAP on pin 1, GND on pin 2; the PWR_FLAG marks GND as driven
    j1 = header("J1", 2, HDR2, "C492401", (20, 30), "12V TAP")
    to_label(j1.pin(1), "+12V_TAP", 16)
    a = j1.pin(2)
    gnd_pin(a)
    p.wire((a[0] + 6, a[1]), (a[0] + 12, a[1]))
    p.junction((a[0] + 6, a[1]))
    p.part("power:PWR_FLAG", f"#FLG{next(flg)}", "PWR_FLAG", (a[0] + 12, a[1]), txt="hide")

    # J2, USB-C receptacle stand-in
    j2 = header("J2", 7, HDR7, "C492406", (20, 66), "USB-C")
    for i, net in enumerate(["VBUS_CONN", "DP_CONN", "DM_CONN", "CC1", "CC2", "SHIELD", "GND"], 1):
        if net == "GND":
            gnd_pin(j2.pin(i))
        else:
            to_label(j2.pin(i), net, 16)

    # J3, MCU stand-in: +3V3 load, VBUS_SENSE, the USB pair; pins 6-7 unused
    j3 = header("J3", 7, HDR7, "C492406", (190, 66), "MCU", mirror=None)
    for i, net in enumerate(["+3V3", "VBUS_SENSE", "USB_DP", "USB_DM", "GND"], 1):
        a = j3.pin(i)
        if net == "+3V3":
            p.wire(a, (a[0] - 6, a[1]), (a[0] - 6, a[1] - 2))
            rail("+3V3", "+3V3", (a[0] - 6, a[1] - 2))
        elif net == "GND":
            gnd_pin(a, -6)
        else:
            to_label(a, net, -16)
    for i in (6, 7):
        p.nc(j3.pin(i))

    # sheet pins by label
    for nm in ("+12V_TAP", "VBUS_CONN", "SHIELD"):
        to_label(s.pin(nm), nm, -10)
    for nm in ("VBUS_SENSE", "USB_DP", "USB_DM", "DP_CONN", "DM_CONN", "CC1", "CC2"):
        to_label(s.pin(nm), nm, 10)
    return p


def project():
    return Project("logic_power_test", root(logic_power.build()))


if __name__ == "__main__":
    for f in HERE.glob("*.kicad_*"):
        f.unlink()
    project().write(HERE)
