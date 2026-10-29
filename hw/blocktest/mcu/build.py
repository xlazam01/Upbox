"""Block-test project for the MCU sheet: one instance on a root, every sheet pin on a net label, stand-in headers for
the supply, for SWD and for the signal pins (J3-J12, one row of headers per package side, in pin order, so the board
test routes every pin's escape, #114). Regenerate: python hw/blocktest/mcu/build.py"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
HW = HERE.parent.parent
sys.path[:0] = [str(HW / "tools" / "schgen"), str(HW / "blocks")]

import mcu  # noqa: E402
from schgen import Page, Project  # noqa: E402

HDR7, HDR2 = ("Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical",
              "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")

NOTE = """MCU block test
Purpose: root for testing the MCU sheet: one instance, every sheet pin on a net label, stand-in headers for +3V3/GND, for SWD and for the signal pins (J3-J12 by package side).
Requirements: MC-06, MC-12
Status: DRAFT
Interface: none (root)
Key refs: REQ-MCU; #114 fan-out spike; the other blocks' sheets connect to these nets on the Base Unit root"""


def root(m):
    p = Page("MCU block test", "root", paper="A3")
    p.note(NOTE, (12, 10), (160, 10))
    pwr, flg = iter(range(1, 99)), iter(range(1, 99))
    names = m.hlabels_by_name()
    left = [n for n, s in names if s == "input"]
    right = [n for n, s in names if s != "input"]
    rows = max(len(left), len(right))
    top = 34
    pins = [(n, 2 + 2 * i) for i, n in enumerate(left)] + [(n, 2 + 2 * i) for i, n in enumerate(right)]
    s = p.sheet("MCU_1", m, (140, top), (40, 2 * rows + 4), pins)

    def rail(lib, value, at):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, txt="lib")

    def header(ref, n, fp, code, at, value):
        j = p.part(f"Connector_Generic:Conn_01x{n:02d}", ref, value, at, 0, fp, mirror="y", **mcu.lcsc(code))
        ys = [j.pin(i)[1] for i in range(1, n + 1)]
        j.place_text("Reference", (at[0], min(ys) - 2.5))
        j.place_text("Value", (at[0], max(ys) + 2.5))
        return j

    # sheet pins: the SWD nets go to J2, every other one to a signal header by label
    j2_nets = ("SWDIO", "SWCLK", "NRST")
    for n in left + right:
        a = s.pin(n)
        dx = -12 if n in left else 12
        p.wire(a, (a[0] + dx, a[1]))
        p.label(n, (a[0] + dx, a[1]), 180 if dx < 0 else 0)

    # J3-J12, signal stand-ins: the nets of each package side (LQFP64: 1-16 left, 17-32 bottom, 33-48 right,
    # 49-64 top) in pin order, seven to a header, so each header row sits on the side its pins leave from
    number = {q["net"]: int(q["number"]) for q in mcu.PINS if q["net"]}
    number.update(NRST=12, VREF_PROBE=7, TMC_UART=55)    # NRST is a pin's alternate name; VREF+ and PD5 via RUART
    signals = sorted((number[n], n) for n in left + right if n not in j2_nets)
    groups = []
    for side in range(4):
        nets = [n for k, n in signals if (k - 1) // 16 == side]
        groups += [nets[i:i + 7] for i in range(0, len(nets), 7)]
    for i, nets in enumerate(groups):
        j = header(f"J{3 + i}", 7, HDR7, "C492406", (225 + 50 * (i // 5), 50 + 34 * (i % 5)), f"SIG{i + 1}")
        for k in range(7):
            a = j.pin(k + 1)
            if k < len(nets):
                p.wire(a, (a[0] + 16, a[1]))
                p.label(nets[k], (a[0] + 16, a[1]))
            else:
                p.nc(a)

    # J1, supply: +3V3 and GND, both flagged as driven
    j1 = header("J1", 2, HDR2, "C492401", (20, 50), "3V3 IN")
    for i, (lib, val, dy) in enumerate((("+3V3", "+3V3", -3), ("GND", "GND", 3)), 1):
        a = j1.pin(i)
        p.wire(a, (a[0] + 6, a[1]), (a[0] + 6, a[1] + dy))
        rail(lib, val, (a[0] + 6, a[1] + dy))
        p.wire((a[0] + 6, a[1]), (a[0] + 12 + 4 * i, a[1]))
        p.junction((a[0] + 6, a[1]))
        p.part("power:PWR_FLAG", f"#FLG{next(flg)}", "PWR_FLAG", (a[0] + 12 + 4 * i, a[1]), txt="hide")

    # J2, SWD stand-in: +3V3, SWDIO, SWCLK, NRST, GND on pin 6; pins 5 and 7 unused (no DFU plunger, #102)
    j2 = header("J2", 7, HDR7, "C492406", (20, 80), "SWD")
    for i, net in enumerate(["+3V3", "SWDIO", "SWCLK", "NRST", None, "GND"], 1):
        a = j2.pin(i)
        if net is None:
            p.nc(a)
        elif net == "+3V3":
            p.wire(a, (a[0] + 6, a[1]), (a[0] + 6, a[1] - 2))
            rail("+3V3", "+3V3", (a[0] + 6, a[1] - 2))
        elif net == "GND":
            p.wire(a, (a[0] + 6, a[1]), (a[0] + 6, a[1] + 2))
            rail("GND", "GND", (a[0] + 6, a[1] + 2))
        else:
            p.wire(a, (a[0] + 16, a[1]))
            p.label(net, (a[0] + 16, a[1]))
    p.nc(j2.pin(7))
    return p


def project():
    return Project("mcu_test", root(mcu.build()))


if __name__ == "__main__":
    for f in HERE.glob("*.kicad_sch"):   # the board and KiCad's board setup in the project file are kept (pcbgen)
        f.unlink()
    project().write(HERE)
