"""Block-test project for the Storage and I/O sheets (Base Unit part): the EEPROM and the I/O Expander on one
internal I2C bus, with stand-in headers for the supply, the MCU side and the expander lines.
Regenerate: python hw/blocktest/storage_io/build.py"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
HW = HERE.parent.parent
sys.path[:0] = [str(HW / "tools" / "schgen"), str(HW / "blocks")]

import eeprom  # noqa: E402
import io_expander  # noqa: E402
from schgen import Page, Project  # noqa: E402

HDR7, HDR2 = ("Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical",
              "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")

NOTE = """Storage and I/O block test
Purpose: root for testing the Base Unit Storage and I/O sheets: EEPROM and I/O Expander sharing the internal I2C; stand-in headers for +3V3, the MCU side and the expander lines.
Requirements: IO-08, IO-12
Status: DRAFT
Interface: none (root)
Key refs: REQ-IO; on the Base Unit the MCU sheet drives the bus, NRST and EXP_INT, and the eFuse, servo, light and ambient sheets take the lines"""

MCU = ["I2C_INT_SDA", "I2C_INT_SCL", "NRST", "EXP_INT", "STEP_EFUSE_FLT", "SERVO_EFUSE_FLT"]   # pin 7 unused
LINES = ["STEP_EFUSE_EN", "SERVO_EFUSE_EN", "LIGHT_EN", "AMB_PWR_EN_N"]   # pins 5-7 unused (ADR 0013 freed four lines)


def root(ee, exp):
    p = Page("Storage and I/O block test", "root", paper="A3")
    p.note(NOTE, (12, 10), (160, 10))
    pwr, flg = iter(range(1, 99)), iter(range(1, 99))
    labels = exp.hlabels_by_name()
    left = [n for n, s in labels if s == "input"]
    right = [n for n, s in labels if s != "input"]
    rows = max(len(left), len(right))
    xs = p.sheet("IO_Expander_1", exp, (120, 40), (34, 2 * rows + 2),
                 [(n, 2 + 2 * i) for i, n in enumerate(left)] + [(n, 2 + 2 * i) for i, n in enumerate(right)])
    es = p.sheet("EEPROM_1", ee, (120, 80), (30, 6), [("I2C_INT_SDA", 2), ("I2C_INT_SCL", 4)])

    def rail(lib, value, at):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, txt="lib")

    def header(ref, n, fp, code, at, value):
        j = p.part(f"Connector_Generic:Conn_01x{n:02d}", ref, value, at, 0, fp, mirror="y", **eeprom.lcsc(code))
        ys = [j.pin(i)[1] for i in range(1, n + 1)]
        j.place_text("Reference", (at[0], min(ys) - 2.5))
        j.place_text("Value", (at[0], max(ys) + 2.5))
        return j

    def to_label(a, net, dx):
        p.wire(a, (a[0] + dx, a[1]))
        p.label(net, (a[0] + dx, a[1]), 180 if dx < 0 else 0)

    # J1, supply: +3V3 and GND, flagged
    j1 = header("J1", 2, HDR2, "C492401", (20, 40), "3V3 IN")
    for i, (lib, dy) in enumerate((("+3V3", -3), ("GND", 3)), 1):
        q = j1.pin(i)
        p.wire(q, (q[0] + 6, q[1]), (q[0] + 6, q[1] + dy))
        rail(lib, lib, (q[0] + 6, q[1] + dy))
        p.wire((q[0] + 6, q[1]), (q[0] + 12 + 4 * i, q[1]))
        p.junction((q[0] + 6, q[1]))
        p.part("power:PWR_FLAG", f"#FLG{next(flg)}", "PWR_FLAG", (q[0] + 12 + 4 * i, q[1]), txt="hide")

    # J2, MCU side and the fault lines; J3, the expander's output lines
    for ref, nets, y, value in (("J2", MCU, 70, "MCU"), ("J3", LINES, 110, "LINES")):
        j = header(ref, 7, HDR7, "C492406", (20, y), value)
        for i, net in enumerate(nets, 1):
            to_label(j.pin(i), net, 20)
        for i in range(len(nets) + 1, 8):
            p.nc(j.pin(i))
    j4 = header("J4", 2, HDR2, "C492401", (20, 135), "FAN")      # the fan eFuse lines (#83)
    for i, net in enumerate(("FAN_EFUSE_EN", "FAN_EFUSE_FLT"), 1):
        to_label(j4.pin(i), net, 20)

    # sheets by label
    for n in left:
        to_label(xs.pin(n), n, -12)
    for n in right:
        to_label(xs.pin(n), n, 12)
    for n in ("I2C_INT_SDA", "I2C_INT_SCL"):
        to_label(es.pin(n), n, 12)
    return p


def project():
    return Project("storage_io_test", root(eeprom.build(), io_expander.build()))


if __name__ == "__main__":
    for f in HERE.glob("*.kicad_*"):
        f.unlink()
    project().write(HERE)
