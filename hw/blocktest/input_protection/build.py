"""Block-test project for the Input Protection sheet: one instance on a root with stand-in pin headers for the
input, the MCU and the two output rails. Regenerate: python hw/blocktest/input_protection/build.py"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
HW = HERE.parent.parent
sys.path[:0] = [str(HW / "tools" / "schgen"), str(HW / "blocks")]

import input_protection  # noqa: E402
from schgen import Page, Project  # noqa: E402

HDR7, HDR2 = ("Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical",
              "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")

NOTE = """Input Protection block test
Purpose: root for testing the Input Protection sheet: one instance, stand-in pin headers for the 12 V input, the MCU and the loads on +12V_TAP and +12V_IN.
Requirements: IP-08, IP-09, IP-10
Status: DRAFT
Interface: none (root)
Key refs: REQ-IP; I2C pull-ups are on the MCU sheet, not here"""


def root(ip):
    p = Page("Input Protection block test", "root")
    p.note(NOTE, (12, 10), (120, 10))
    pwr, flg = iter(range(1, 99)), iter(range(1, 99))
    pins = [("VIN_RAW", 4), ("HSWAP_UVLO_LATCH", 10), ("+12V_TAP", 2), ("HSWAP_PGD", 6), ("INA_ALERT", 8),
            ("I2C_INT_SDA", 12), ("I2C_INT_SCL", 14)]
    s = p.sheet("Input_Protection_1", ip, (100, 40), (30, 18), pins)

    def rail(lib, value, at):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, txt="lib")

    def flag(at):
        p.part("power:PWR_FLAG", f"#FLG{next(flg)}", "PWR_FLAG", at, txt="hide")

    def header(ref, n, fp, code, at, value, mirror="y"):
        j = p.part(f"Connector_Generic:Conn_01x{n:02d}", ref, value, at, 0, fp, mirror=mirror,
                   **input_protection.lcsc(code))
        ys = [j.pin(i)[1] for i in range(1, n + 1)]
        j.place_text("Reference", (at[0], min(ys) - 2.5))
        j.place_text("Value", (at[0], max(ys) + 2.5))
        return j

    # J1, 12 V input: VIN_RAW on pin 1, GND on pin 2; PWR_FLAGs mark both as driven
    j1 = header("J1", 2, HDR2, "C492401", (20, 44), "12V IN")
    a1, a2 = j1.pin(1), j1.pin(2)
    p.wire(a1, (a1[0] + 6, a1[1]), s.pin("VIN_RAW"))
    p.label("VIN_RAW", (a1[0] + 20, a1[1]))
    p.wire((a1[0] + 6, a1[1]), (a1[0] + 6, a1[1] - 4))
    p.junction((a1[0] + 6, a1[1]))
    flag((a1[0] + 6, a1[1] - 4))
    p.wire(a2, (a2[0] + 6, a2[1]), (a2[0] + 6, a2[1] + 3))
    rail("GND", "GND", (a2[0] + 6, a2[1] + 3))
    p.wire((a2[0] + 6, a2[1]), (a2[0] + 12, a2[1]))
    p.junction((a2[0] + 6, a2[1]))
    flag((a2[0] + 12, a2[1]))

    # J2, MCU stand-in: +3V3 (flagged), the latch input, PGD, ALERT, the I2C pair, GND
    j2 = header("J2", 7, HDR7, "C492406", (20, 80), "MCU")
    nets = ["+3V3", "HSWAP_UVLO_LATCH", "HSWAP_PGD", "INA_ALERT", "I2C_INT_SDA", "I2C_INT_SCL", "GND"]
    for i, net in enumerate(nets, 1):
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
            p.wire(a, (a[0] + 24, a[1]))
            p.label(net, (a[0] + 24, a[1]))

    # sheet side: the latch input by label, the outputs and the I2C pair by label
    a = s.pin("HSWAP_UVLO_LATCH")
    p.wire(a, (a[0] - 14, a[1]))
    p.label("HSWAP_UVLO_LATCH", (a[0] - 14, a[1]), 180)
    for nm in ("HSWAP_PGD", "INA_ALERT", "I2C_INT_SDA", "I2C_INT_SCL"):
        a = s.pin(nm)
        p.wire(a, (a[0] + 10, a[1]))
        p.label(nm, (a[0] + 10, a[1]))

    # J3, load on +12V_TAP (logic power stand-in); J4, load on +12V_IN (the system rail)
    a = s.pin("+12V_TAP")
    j3 = header("J3", 2, HDR2, "C492401", (175, a[1] + 0), "TAP load", mirror=None)
    p.wire(a, j3.pin(1))
    p.label("+12V_TAP", (a[0] + 10, a[1]))
    q = j3.pin(2)
    p.wire(q, (q[0] - 4, q[1]), (q[0] - 4, q[1] + 2))
    rail("GND", "GND", (q[0] - 4, q[1] + 2))
    j4 = header("J4", 2, HDR2, "C492401", (175, 80), "+12V_IN load", mirror=None)
    q1, q2 = j4.pin(1), j4.pin(2)
    p.wire(q1, (q1[0] - 6, q1[1]), (q1[0] - 6, q1[1] - 3))
    rail("+12V", "+12V_IN", (q1[0] - 6, q1[1] - 3))
    p.wire(q2, (q2[0] - 6, q2[1]), (q2[0] - 6, q2[1] + 3))
    rail("GND", "GND", (q2[0] - 6, q2[1] + 3))
    return p


def project():
    return Project("input_protection_test", root(input_protection.build()))


if __name__ == "__main__":
    for f in HERE.glob("*.kicad_*"):
        f.unlink()
    project().write(HERE)
