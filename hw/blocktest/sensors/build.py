"""Block-test project for the Sensors sheets: the Ambient Sensor and its Probe Head joined as by the TRRS cable,
and two Dew Probes, with stand-in headers for the supply, the MCU side and the jacks.
Regenerate: python hw/blocktest/sensors/build.py"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
HW = HERE.parent.parent
sys.path[:0] = [str(HW / "tools" / "schgen"), str(HW / "blocks")]

import ambient_sensor  # noqa: E402
import dew_probe  # noqa: E402
import probe_head  # noqa: E402
from schgen import Page, Project  # noqa: E402

HDR7, HDR2 = ("Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical",
              "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")

NOTE = """Sensors block test
Purpose: root for testing the Sensors sheets: Ambient Sensor and Probe Head joined by labels as the TRRS cable joins them, two Dew Probes on one VREF_PROBE; stand-in headers for +3V3, the MCU side and the jacks.
Requirements: SN-05, SN-10
Status: DRAFT
Interface: none (root)
Key refs: REQ-SN; on the Base Unit the jacks (PJ-242, PJ-320D) replace J3"""


def root(amb, head, dew):
    p = Page("Sensors block test", "root", paper="A3")
    p.note(NOTE, (12, 10), (160, 10))
    pwr, flg = iter(range(1, 99)), iter(range(1, 99))
    a = p.sheet("Ambient_Sensor_1", amb, (100, 40), (30, 12),
                [("AMB_PWR_EN_N", 2), ("AMB_VDD", 2), ("I2C_AMB_SDA", 4), ("I2C_AMB_SCL", 6), ("AMB_SDA", 8),
                 ("AMB_SCL", 10)])
    h = p.sheet("Probe_Head_1", head, (200, 40), (24, 8), [("VDD", 2), ("SCL", 4), ("SDA", 2)])
    dews = [p.sheet(f"Dew_Probe_{c}", dew, (100, y), (24, 6), [("VREF_PROBE", 2), ("ADC", 2), ("PROBE", 4)],
                    Channel=str(c)) for c, y in ((1, 80), (2, 100))]

    def rail(lib, value, at):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, txt="lib")

    def header(ref, n, fp, code, at, value):
        j = p.part(f"Connector_Generic:Conn_01x{n:02d}", ref, value, at, 0, fp, mirror="y",
                   **ambient_sensor.lcsc(code))
        ys = [j.pin(i)[1] for i in range(1, n + 1)]
        j.place_text("Reference", (at[0], min(ys) - 2.5))
        j.place_text("Value", (at[0], max(ys) + 2.5))
        return j

    def to_label(pt, net, dx):
        p.wire(pt, (pt[0] + dx, pt[1]))
        p.label(net, (pt[0] + dx, pt[1]), 180 if dx < 0 else 0)

    # J1, supply: +3V3 and GND, flagged
    j1 = header("J1", 2, HDR2, "C492401", (20, 40), "3V3 IN")
    for i, (lib, dy) in enumerate((("+3V3", -3), ("GND", 3)), 1):
        q = j1.pin(i)
        p.wire(q, (q[0] + 6, q[1]), (q[0] + 6, q[1] + dy))
        rail(lib, lib, (q[0] + 6, q[1] + dy))
        p.wire((q[0] + 6, q[1]), (q[0] + 12 + 4 * i, q[1]))
        p.junction((q[0] + 6, q[1]))
        p.part("power:PWR_FLAG", f"#FLG{next(flg)}", "PWR_FLAG", (q[0] + 12 + 4 * i, q[1]), txt="hide")

    # J2, MCU side: the expander line, I2C2, VREF+ and the two ADC inputs
    j2 = header("J2", 7, HDR7, "C492406", (20, 70), "MCU")
    for i, net in enumerate(["AMB_PWR_EN_N", "I2C_AMB_SDA", "I2C_AMB_SCL", "VREF_PROBE", "DEW_PROBE1",
                             "DEW_PROBE2"], 1):
        to_label(j2.pin(i), net, 20)
    p.nc(j2.pin(7))

    # J3, the jacks: TRRS Tip/R1/R2 and the two Dew Probe tips, sleeve GND
    j3 = header("J3", 7, HDR7, "C492406", (20, 110), "JACKS")
    for i, net in enumerate(["AMB_VDD", "AMB_SDA", "AMB_SCL", "PROBE1", "PROBE2"], 1):
        to_label(j3.pin(i), net, 20)
    q = j3.pin(6)
    p.wire(q, (q[0] + 6, q[1]), (q[0] + 6, q[1] + 2))
    rail("GND", "GND", (q[0] + 6, q[1] + 2))
    p.nc(j3.pin(7))

    # sheets by label; the probe head sits on the cable nets
    to_label(a.pin("AMB_PWR_EN_N"), "AMB_PWR_EN_N", -10)
    for nm in ("AMB_VDD", "I2C_AMB_SDA", "I2C_AMB_SCL", "AMB_SDA", "AMB_SCL"):
        to_label(a.pin(nm), nm, 10)
    for nm, net in (("VDD", "AMB_VDD"), ("SCL", "AMB_SCL")):
        to_label(h.pin(nm), net, -10)
    to_label(h.pin("SDA"), "AMB_SDA", 10)
    for c, d in enumerate(dews, 1):
        to_label(d.pin("VREF_PROBE"), "VREF_PROBE", -10)
        to_label(d.pin("ADC"), f"DEW_PROBE{c}", 10)
        to_label(d.pin("PROBE"), f"PROBE{c}", 10)
    return p


def project():
    return Project("sensors_test", root(ambient_sensor.build(), probe_head.build(), dew_probe.build()))


if __name__ == "__main__":
    for f in HERE.glob("*.kicad_*"):
        f.unlink()
    project().write(HERE)
