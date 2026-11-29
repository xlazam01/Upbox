"""I/O Expander sheet (REQ-IO): the Base Unit's TCA6416A, its INT pull-up and the three panel LEDs.

Parts and values are EXPANDER in hw/calc/storage_io.py (CODES below must match it), part data from hw/parts.toml; the
line assignment is fw/pinmap/board_pins.toml [expander.base] (ADR 0009). Topology: TCA6416A SCPS194F Figure 9-1 p26;
REQ-IO. Layout: the MCU side (INT, I2C, RESET) left, the expander lines right, the status LEDs under the lines and
the hard-wired power LED beside them."""
import pathlib
import tomllib

from schgen import Page

HW = pathlib.Path(__file__).resolve().parent.parent
with open(HW / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]
with open(HW.parent / "fw" / "pinmap" / "board_pins.toml", "rb") as _f:
    LINES = {k: v for k, v in tomllib.load(_f)["expander"]["base"].items() if isinstance(v, dict)}

R0402, C0402 = "Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric"
LED0805, LED0603 = "LED_SMD:LED_0805_2012Metric", "LED_SMD:LED_0603_1608Metric"

# the lines this sheet exports: every used line except the two LEDs, which stay here
PORT = {k: v for k, v in LINES.items() if v["dir"] in ("in", "out") and not v["net"].startswith("LED_")}

NOTE = f"""I/O Expander
Purpose: TCA6416A at 0x20 on the internal I2C (ADDR to GND): eFuse EN/FLT for the stepper and Flat Panel supplies, the LED sink enable (LIGHT_EN) and the Ambient Sensor supply switch; RESET from NRST, so every MCU reset returns all lines to high-Z inputs. Each line's bias resistor is on the sheet of the part it drives. Status LEDs (green, red) sink into P12 and P13; the power LED is hard-wired on +3V3.
Requirements: IO-04, IO-05, IO-06, IO-07, IO-08, IO-12, IO-13, IO-14, IO-15 (docs/requirements/REQ-IO-storage-io.md)
Status: REVIEW
Interface: NRST, {", ".join(v["net"] for v in PORT.values() if v["dir"] == "in")} (in); EXP_INT, {", ".join(v["net"] for v in PORT.values() if v["dir"] == "out")} (out); I2C_INT_SDA, I2C_INT_SCL (bidir); +3V3, GND (system rails)
Key refs: TCA6416A SCPS194F Figure 9-1 p26, Table 5-1; values and checks hw/calc/storage_io.py; lines fw/pinmap/board_pins.toml [expander.base]; deviations in REQ-IO (approved on PR #64)
Project symbol: UpBox:TCA6416A for U1: no stock symbol (the TCA9555/PCA9555 symbols have A0-A2 where the TCA6416A has RESET, ADDR and VCCI). Pins from SCPS194F Table 5-1 (RTW column); the stock WQFN-24 4x4 mm footprint has the RTW0024B land (EP 2.45 mm, pad 25), tied to GND.
Spares: P04-P07 (freed by ADR 0013), P16, P17 pulled down by 100 kΩ (Figure 9-1 note E: P-port inputs that may float need resistors; they float while NRST holds the expander in reset).
Open: two LEDs under one light pipe (REQ-IO open point 3)."""

# role -> LCSC, as in EXPANDER of hw/calc/storage_io.py
CODES = {"U1": "C182336", "CVCCI": "C1525", "CVCCP": "C1525", "RINT": "C25744", "DSTG": "C2297", "RSTG": "C25117",
         "DSTR": "C2286", "RSTR": "C25867", "DPWR": "C2297", "RPWR": "C25117",
         "RSP1": "C25741", "RSP2": "C25741", "RSP3": "C25741", "RSP4": "C25741", "RSP5": "C25741", "RSP6": "C25741"}

# expander port -> TCA6416A RTW pin number (SCPS194F Table 5-1)
PIN = {**{f"P0{i}": str(1 + i) for i in range(8)}, **{f"P1{i}": str(10 + i) for i in range(8)}}

FUNCTION = """The TCA6416A I/O expander on the internal I²C bus. It switches the loads the MCU has no spare pins for, and lights the status LEDs.

NORMAL OPERATION
- Drives the eFuse enables of the stepper, servo, light and fan rails, the Servo Rail select lines, the LM3409 enable and the Ambient Sensor supply.
- Reads the eFuse fault lines and signals a change on EXP_INT.
- Drives the green and red status LEDs; the power LED is on +3V3 directly.
- Keeps at least 2 spare lines.

FAULTS AND HOW THE BLOCK REACTS
- Every MCU reset also resets the expander (from NRST). All its lines become inputs, and the bias resistor on each line holds every switched load off.
- Before jumping to the ROM bootloader without a reset, firmware returns the expander lines to inputs."""


def lcsc(code):
    return {"MPN": PARTS[code]["mpn"], "LCSC": code}


def build():
    p = Page("I/O Expander", "io_expander", paper="A3")
    p.note(NOTE, (12, 10), (300, 20))
    pwr = iter(range(1, 99))

    def rail(lib, value, at, rot=0):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, rot, txt="lib")

    def gnd(at, rot=0):
        rail("GND", "GND", at, rot)

    def part(lib, ref, role, val, at, rot=0, fp=None, **kw):
        return p.part(lib, ref, val, at, rot, fp, Role=role, **lcsc(CODES[role]), **kw)

    def res(ref, role, val, at, rot=0, **kw):
        return part("Device:R", ref, role, val, at, rot, R0402, **kw)

    def cap(ref, role, at):
        return part("Device:C", ref, role, "100nF 16V X7R", at, 0, C0402)

    u = part("UpBox:TCA6416A", "U1", "U1", "TCA6416A", (150, 110), 0,
             "Package_DFN_QFN:WQFN-24-1EP_4x4mm_P0.5mm_EP2.45x2.45mm",
             txt={"Reference": (-6, -21, "right"), "Value": (-6, -19.5, "right")})

    # supplies: VCCI and VCCP both on +3V3, each with its own capacitor straight at the pin
    vcci, vccp = u.pin(23), u.pin(21)
    p.wire(vcci, (vcci[0], 84), (vcci[0], 80), (150, 80), (vccp[0], 80), (vccp[0], 84), vccp)
    p.wire((150, 80), (150, 78))
    p.junction((150, 80))
    rail("+3V3", "+3V3", (150, 78))
    c1, c2 = cap("C1", "CVCCI", (136, 87)), cap("C2", "CVCCP", (164, 87))
    c1.place_text("Reference", (134, 86.2), "right")
    c1.place_text("Value", (134, 87.8), "right")
    p.wire((vcci[0], 84), c1.pin(1))
    p.wire((vccp[0], 84), c2.pin(1))
    for q in ((vcci[0], 84), (vccp[0], 84)):
        p.junction(q)
    for c in (c1, c2):
        gnd(c.pin(2))
    gnd(u.pin(9))
    gnd(u.pin(25))

    # MCU side: INT with its pull-up, the bus, RESET from NRST, ADDR to GND (0x20)
    rint = res("R1", "RINT", "10k", (118, 93), txt={"Reference": (-2, -0.8, "right"), "Value": (-2, 0.8, "right")})
    nint = u.pin(22)
    p.wire(nint, rint.pin(2), (110, nint[1]))
    p.junction(rint.pin(2))
    rail("+3V3", "+3V3", rint.pin(1))
    p.hlabel("EXP_INT", (110, nint[1]), "output", 180)
    for pin, name in ((20, "I2C_INT_SDA"), (19, "I2C_INT_SCL")):
        a = u.pin(pin)
        p.wire(a, (110, a[1]))
        p.hlabel(name, (110, a[1]), "bidirectional", 180)
    rst = u.pin(24)
    p.wire(rst, (110, rst[1]))
    p.hlabel("NRST", (110, rst[1]), "input", 180)
    addr = u.pin(18)
    p.wire(addr, (136, addr[1]), (136, addr[1] + 4))
    gnd((136, addr[1] + 4))

    # expander lines: each to its hierarchical label; spares pulled down (they float while NRST holds the reset)
    # (hanging down from the line, the lower spare's resistor nearer the pin so the two wires never cross)
    # (P16, P17 hang down as before; the lines freed by ADR 0013, P04-P07, run right into a resistor and GND)
    spare_at = {"P16": ("R5", "RSP1", 14), "P17": ("R6", "RSP2", 6),
                "P04": ("R7", "RSP3", None), "P05": ("R8", "RSP4", None), "P06": ("R9", "RSP5", None),
                "P07": ("R10", "RSP6", None)}
    for port, line in LINES.items():
        a = u.pin(PIN[port])
        if line["dir"] == "spare":
            ref, role, dx = spare_at[port]
            if dx is None:                                             # by label to a row under the LEDs
                i = list(spare_at).index(port) - 2
                p.wire(a, (a[0] + 6, a[1]))
                p.label(line["net"], (a[0] + 6, a[1]))
                b = u.pin(PIN["P17"])
                x, y0 = b[0] + 20, b[1] + 26 + 6 * i
                r = res(ref, role, "100k", (x, y0), 90, txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
                p.wire((x - 10, y0), r.pin(1))
                p.label(line["net"], (x - 10, y0), 180)
                gnd(r.pin(2), 90)
                continue
            r = res(ref, role, "100k", (a[0] + dx, a[1] + 3))
            p.wire(a, r.pin(1))
            gnd(r.pin(2))
        elif port in PORT:
            p.wire(a, (172, a[1]))
            p.hlabel(line["net"], (172, a[1]), "input" if line["dir"] == "in" else "output", 0)

    # status LEDs: +3V3 -> LED -> resistor -> expander pin (sinks; off while the pins are high-Z)
    for port, (dref, drole, dval, dfp), (rref, rrole, rval), x, xd, y in (
            ("P12", ("D1", "DSTG", "KT-0805G", LED0805), ("R2", "RSTG", "470R"), 200, 204, 133),
            ("P13", ("D2", "DSTR", "KT-0603R", LED0603), ("R3", "RSTR", "1.5k"), 196, 216, 141)):
        # the LED wires run right of the line labels (x 172 on) so the lines below P13 stay free
        a = u.pin(PIN[port])
        d = part("Device:LED", dref, drole, dval, (xd, y - 9), 90, dfp)
        r = res(rref, rrole, rval, (xd, y - 3))                    # pin to pin under the LED's cathode
        p.wire(a, (x, a[1]), (x, y), r.pin(2))
        rail("+3V3", "+3V3", d.pin(2))

    # power LED, hard-wired: +3V3 -> LED -> resistor -> GND
    dp = part("Device:LED", "D3", "DPWR", "KT-0805G", (228, 133), 90, LED0805)
    rp = res("R4", "RPWR", "470R", (228, 139))
    rail("+3V3", "+3V3", dp.pin(2))
    gnd(rp.pin(2))
    p.sides(FUNCTION)
    return p
