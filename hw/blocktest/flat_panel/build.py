"""Block-test project for the Flat Panel sheets: the Servo Rail and the Light Output, with stand-in headers for 12 V, the MCU side, the expander lines and the Flat Panel connector.
Regenerate: python hw/blocktest/flat_panel/build.py"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
HW = HERE.parent.parent
sys.path[:0] = [str(HW / "tools" / "schgen"), str(HW / "blocks")]

import light_output  # noqa: E402
import servo_rail  # noqa: E402
from schgen import Page, Project  # noqa: E402

HDR7, HDR2 = ("Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical",
              "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")

NOTE = """Flat Panel block test
Purpose: root for testing the Flat Panel sheets: Servo Rail and Light Output on +12V_IN (neither has an I2C device since #126); stand-in headers for 12 V, the MCU side, the expander lines and the 4-pin Flat Panel connector (ADR 0004).
Requirements: FP-10, FP-11
Status: DRAFT
Interface: none (root)
Key refs: REQ-FP; on the Base Unit the MCU and I/O Expander sheets drive the inputs and J13 (Micro-Fit 4-pin) replaces J4"""

MCU = ["+3V3", "SERVO_VSENSE", "SERVO_OUT", "LIGHT_SET", "LIGHT_PWM", "GND"]                  # pin 7 unused
LINES = ["SERVO_EFUSE_EN", "SERVO_EFUSE_FLT", "LIGHT_EFUSE_EN", "LIGHT_EFUSE_FLT", "SERVO_VSEL0", "SERVO_VSEL1",
         "LIGHT_CC_EN"]
PANEL = ["GND", "FP_SERVO_V", "FP_LIGHT", "FP_SERVO_SIG"]                 # ADR 0004 pin order
SERVO = {"VSEL0": "SERVO_VSEL0", "VSEL1": "SERVO_VSEL1", "SERVO_EN": "SERVO_EFUSE_EN", "SERVO_FLT": "SERVO_EFUSE_FLT",
         "SERVO_VP": "FP_SERVO_V", "SERVO_TX": "SERVO_OUT", "SERVO_SIG": "FP_SERVO_SIG"}
LIGHT = {"LIGHT_EN": "LIGHT_EFUSE_EN", "LIGHT_FLT": "LIGHT_EFUSE_FLT", "CC_EN": "LIGHT_CC_EN", "LIGHT_P": "FP_LIGHT"}


def root(servo, light):
    p = Page("Flat Panel block test", "root", paper="A3")
    p.note(NOTE, (12, 10), (160, 10))
    pwr, flg = iter(range(1, 99)), iter(range(1, 99))

    def rail(lib, value, at):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, txt="lib")

    def flag(at):
        p.part("power:PWR_FLAG", f"#FLG{next(flg)}", "PWR_FLAG", at, txt="hide")

    def header(ref, n, fp, code, at, value):
        j = p.part(f"Connector_Generic:Conn_01x{n:02d}", ref, value, at, 0, fp, mirror="y",
                   **servo_rail.lcsc(code))
        ys = [j.pin(i)[1] for i in range(1, n + 1)]
        j.place_text("Reference", (at[0], min(ys) - 2.5))
        j.place_text("Value", (at[0], max(ys) + 2.5))
        return j

    def to_label(a, net, dx):
        p.wire(a, (a[0] + dx, a[1]))
        p.label(net, (a[0] + dx, a[1]), 180 if dx < 0 else 0)

    def sheet(name, child, at, nets):
        labels = child.hlabels_by_name()
        left = [n for n, s in labels if s == "input"]
        right = [n for n, s in labels if s != "input"]
        s = p.sheet(name, child, at, (30, 2 * max(len(left), len(right)) + 2),
                    [(n, 2 + 2 * i) for i, n in enumerate(left)] + [(n, 2 + 2 * i) for i, n in enumerate(right)])
        for n in left:
            to_label(s.pin(n), nets.get(n, n), -12)
        for n in right:
            to_label(s.pin(n), nets.get(n, n), 12)

    # J1, 12 V in: +12V_IN and GND, flagged
    j1 = header("J1", 2, HDR2, "C492401", (20, 40), "12V IN")
    for i, (lib, val, dy) in enumerate((("+12V", "+12V_IN", -3), ("GND", "GND", 3)), 1):
        a = j1.pin(i)
        p.wire(a, (a[0] + 6, a[1]), (a[0] + 6, a[1] + dy))
        rail(lib, val, (a[0] + 6, a[1] + dy))
        p.wire((a[0] + 6, a[1]), (a[0] + 12 + 4 * i, a[1]))
        p.junction((a[0] + 6, a[1]))
        flag((a[0] + 12 + 4 * i, a[1]))

    # J2, MCU side: +3V3 (flagged), SERVO_VSENSE, SERVO_OUT, LIGHT_SET, LIGHT_PWM, GND; J3, expander lines
    j2 = header("J2", 7, HDR7, "C492406", (20, 70), "MCU")
    for i, net in enumerate(MCU, 1):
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
    j3 = header("J3", 7, HDR7, "C492406", (20, 110), "LINES")
    for i, net in enumerate(LINES, 1):
        to_label(j3.pin(i), net, 20)

    # J4, Flat Panel connector stand-in: pins 1-4 as ADR 0004; pins 5-7 unused
    j4 = header("J4", 7, HDR7, "C492406", (20, 150), "FLAT PANEL")
    for i, net in enumerate(PANEL, 1):
        a = j4.pin(i)
        if net == "GND":                                          # turned, clear of pin 2's wire
            p.wire(a, (a[0] + 4, a[1]))
            p.part("power:GND", f"#PWR{next(pwr)}", "GND", (a[0] + 4, a[1]), 90, txt="lib")
        else:
            to_label(a, net, 20)
    for i in (5, 6, 7):
        p.nc(j4.pin(i))

    sheet("Servo_Rail_1", servo, (120, 40), SERVO)
    sheet("Light_Output_1", light, (120, 90), LIGHT)
    return p


def project():
    return Project("flat_panel_test", root(servo_rail.build(), light_output.build()))


if __name__ == "__main__":
    for f in HERE.glob("*.kicad_*"):
        f.unlink()
    project().write(HERE)
