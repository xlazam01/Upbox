"""Block-test project for the Stepper sheets: the Base Unit's Stepper Supply and two Stepper Channels (UART addresses
0 and 1), stand-in headers for 12 V, the MCU / I/O expander lines, the per-channel signals and each channel's motor
and home lines (J5, J6), so the board test routes every pin of both drivers (#114).
Regenerate: python hw/blocktest/stepper/build.py"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
HW = HERE.parent.parent
sys.path[:0] = [str(HW / "tools" / "schgen"), str(HW / "blocks")]

import stepper_channel  # noqa: E402
import stepper_supply  # noqa: E402
from schgen import Page, Project  # noqa: E402

HDR7, HDR2 = ("Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical",
              "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")

NOTE = """Stepper block test
Purpose: root for testing the Stepper sheets: the Base Unit Stepper Supply feeding two Stepper Channels; MS1/MS2 strap addresses 0 and 1; stand-in headers for 12 V, the shared control lines, the per-channel step lines and the motor and home lines.
Requirements: ST-06, ST-09
Status: DRAFT
Interface: none (root)
Key refs: REQ-ST; #114 fan-out spike; J5/J6 motor and home stand-ins, J7 channel 2's DIAG and HOME"""


def root(sup, ch):
    p = Page("Stepper block test", "root", paper="A3")
    p.note(NOTE, (12, 10), (160, 10))
    pwr, flg = iter(range(1, 99)), iter(range(1, 99))
    s = p.sheet("Stepper_Supply_1", sup, (60, 40), (26, 10), [("EN", 4), ("FLT", 4), ("VMOT", 2)])
    cpins = [("STEP", 2), ("DIR", 4), ("ENN", 6), ("MS1", 8), ("MS2", 10), ("HOME_CONN", 12), ("VMOT", 14),
             ("DIAG", 2), ("HOME", 4), ("OA1", 6), ("OA2", 8), ("OB1", 10), ("OB2", 12), ("TMC_UART", 14)]
    chans = [p.sheet(f"Stepper_Channel_{c}", ch, (170, y), (28, 16), cpins, Channel=str(c))
             for c, y in ((1, 40), (2, 90))]

    def rail(lib, value, at, rot=0):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, rot, txt="lib")

    def flag(at):
        p.part("power:PWR_FLAG", f"#FLG{next(flg)}", "PWR_FLAG", at, txt="hide")

    def header(ref, n, fp, code, at, value):
        j = p.part(f"Connector_Generic:Conn_01x{n:02d}", ref, value, at, 0, fp, mirror="y",
                   **stepper_channel.lcsc(code))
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

    # J2, shared control: +3V3 (flagged), eFuse EN/FLT from the expander, ENN and the UART from the MCU, GND
    j2 = header("J2", 7, HDR7, "C492406", (20, 90), "CTRL")
    for i, net in enumerate(["+3V3", "STEP_EFUSE_EN", "STEP_EFUSE_FLT", "ENN_BASE", "TMC_UART", "GND"], 1):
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

    # J3, per-channel lines: channel 1 STEP/DIR/DIAG/HOME, channel 2 STEP/DIR; pin 7 unused
    j3 = header("J3", 7, HDR7, "C492406", (20, 130), "STEP/DIR")
    for i, net in enumerate(["STEP1", "DIR1", "DIAG1", "HOME1", "STEP2", "DIR2"], 1):
        to_label(j3.pin(i), net, 20)
    p.nc(j3.pin(7))

    # J4, VMOT test point: the motor rail on a header pin
    j4 = header("J4", 2, HDR2, "C492401", (20, 170), "VMOT")
    to_label(j4.pin(1), "VMOT", 20)
    q = j4.pin(2)
    p.wire(q, (q[0] + 6, q[1]), (q[0] + 6, q[1] + 2))
    rail("GND", "GND", (q[0] + 6, q[1] + 2))

    # J5, J6, motor and home stand-ins: the coils, the home switch line and GND of each channel; pin 7 unused
    for c, y in ((1, 130), (2, 170)):
        j = header(f"J{4 + c}", 7, HDR7, "C492406", (80, y), f"MOTOR{c}")
        for i, net in enumerate(["OB2", "OB1", "OA1", "OA2", "HOME_CONN"], 1):   # the driver's pin order, left to right
            to_label(j.pin(i), f"M{c}_{net}", 20)
        q = j.pin(6)
        p.wire(q, (q[0] + 6, q[1]), (q[0] + 6, q[1] + 2))
        rail("GND", "GND", (q[0] + 6, q[1] + 2))
        p.nc(j.pin(7))

    # J7, channel 2's DIAG and HOME
    j7 = header("J7", 2, HDR2, "C492401", (80, 100), "CH2")
    to_label(j7.pin(1), "DIAG2", 20)
    to_label(j7.pin(2), "HOME2", 20)

    # supply sheet
    to_label(s.pin("EN"), "STEP_EFUSE_EN", -10)
    to_label(s.pin("FLT"), "STEP_EFUSE_FLT", 10)
    to_label(s.pin("VMOT"), "VMOT", 10)

    # channels: shared nets by label, MS1/MS2 straps, per-channel nets by label
    for c, sh in enumerate(chans, 1):
        for nm, net in (("STEP", f"STEP{c}"), ("DIR", f"DIR{c}"), ("ENN", "ENN_BASE"), ("VMOT", "VMOT"),
                        ("HOME_CONN", f"M{c}_HOME_CONN")):
            to_label(sh.pin(nm), net, -12)
        for nm, val in (("MS1", "GND" if c == 1 else "+3V3"), ("MS2", "GND")):
            a = sh.pin(nm)                                       # symbols turned to point away from the sheet
            p.wire(a, (a[0] - 4, a[1]))
            rail(val, val, (a[0] - 4, a[1]), 270 if val == "GND" else 90)
        to_label(sh.pin("TMC_UART"), "TMC_UART", 10)
        for nm in ("DIAG", "HOME"):
            to_label(sh.pin(nm), f"{nm}{c}", 10)
        for nm in ("OA1", "OA2", "OB1", "OB2"):
            to_label(sh.pin(nm), f"M{c}_{nm}", 10)
    return p


def project():
    return Project("stepper_test", root(stepper_supply.build("Base"), stepper_channel.build()))


if __name__ == "__main__":
    for f in HERE.glob("*.kicad_sch"):   # the board and KiCad's board setup in the project file are kept (pcbgen)
        f.unlink()
    project().write(HERE)
