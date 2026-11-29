"""Stepper Channel sheet (REQ-ST): one TMC2209-LA-T driver with its sense resistors, capacitors and protected home
input, instantiated per channel (Focusers 1-2 on the Base Unit, the Rotator on the Extension Module).

Parts and values are CHANNEL in hw/calc/stepper.py (CODES below must match it), part data from hw/parts.toml.
Topology: TMC2209 datasheet Figure 3.1 and chapter 8; REQ-ST. Layout: the driver in the middle, logic inputs left,
motor coils right, VMOT and the supply capacitors above, sense resistors bottom right, the motor output ESD
capacitors to their right (joined by local labels), the home input with its ESD clamp and the ENN pull-up at the bottom
left (ENN joins by a local label)."""
import pathlib
import tomllib

from schgen import Page

with open(pathlib.Path(__file__).resolve().parent.parent / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]

R0402, R0805, C0402, C0805 = ("Resistor_SMD:R_0402_1005Metric", "Resistor_SMD:R_0805_2012Metric",
                              "Capacitor_SMD:C_0402_1005Metric", "Capacitor_SMD:C_0805_2012Metric")

NOTE = """Stepper Channel (one channel)
Purpose: TMC2209-LA-T stepper driver (TMC2226-SA-T second source on another footprint): 100 mΩ sense resistors, VS bulk (2 x 100 µF, #127) and ceramics, 5VOUT, VCC_IO and charge-pump capacitors, VREF/SPREAD/STDBY/CLK to GND, single-wire UART, ENN pull-up, home input protected against the motor rail; ESD (#81, IEC 61000-4-2 level 4): 470 pF on each motor output (Figure 3.4), PESD24VS1UL on the home pin.
Requirements: ST-01, ST-02, ST-03, ST-04, ST-05, ST-06, ST-07, ST-10, ST-11, ST-12 (docs/requirements/REQ-ST-stepper.md)
Status: REVIEW
Interface: STEP, DIR, ENN, MS1, MS2, HOME_CONN, VMOT (in); DIAG, HOME, OA1, OA2, OB1, OB2 (out); TMC_UART (bidir); +3V3, GND (system rails)
Key refs: TMC2209 datasheet Fig 3.1, Fig 3.4, chapter 8; values and checks hw/calc/stepper.py; deviations in REQ-ST (approved on PR #58 and #81)
Package exceptions: R1, R2 (0.5 W 0805 sense), C1, C14 (100 µF electrolytic, 6.3 x 7.7 mm)
Pin-named labels: MS1, MS2, OA1, OA2, OB1, OB2 (TMC2209 pin names, not channel numbers)
Symbol stand-in: D2 is the stock PESD5V0S1UL symbol (same SOD-882 pins) valued PESD24VS1UL.
Open: R1/R2 Kelvin to the driver GND and the exposed pad copper at layout; C10-C13 and D2 next to the motor connector; VMOT is a sheet pin (per-board rail, SCH-HIE-07)."""

# role -> LCSC, as in CHANNEL of hw/calc/stepper.py
CODES = {"U1": "C2150710", "RSA": "C2929805", "RSB": "C2929805", "CVS1": "C176683", "CVS4": "C176683", "CVS2": "C307331",
         "CVS3": "C307331", "C5V1": "C377773", "C5V2": "C307331", "CIO": "C1525", "CCP": "C1532", "CVCP": "C307331",
         "RENN": "C25744", "RHPU": "C25744", "RHS": "C25744", "DH": "C19077442", "CH": "C15195",
         "CMA1": "C1537", "CMA2": "C1537", "CMB1": "C1537", "CMB2": "C1537", "DHE": "C477994"}

FUNCTION = """One stepper motor channel, such as a focuser or a filter wheel: a TMC2209 driver, its motor connector and a home switch input. The sheet is used once per motor.

NORMAL OPERATION
- The MCU drives STEP, DIR and ENN at 3.3 V logic, and configures the driver over the single-wire UART.
- Coil current up to 1.1 A RMS running (firmware cap), 0.8 A by default, and up to 1.0 A RMS holding.
- The driver stays cool enough to run continuously at the cap. Firmware moves one Base Unit motor at a time, for at most 3 minutes at the cap, then rests at holding.
- DIAG reports driver events. The home input reads an open or closed switch on the motor connector.

FAULTS AND HOW THE BLOCK REACTS
- The driver's own protection handles short and overtemperature. Firmware acts on its overtemperature prewarning.
- The motor rail wired onto the home pin is survived indefinitely.
- ESD of IEC 61000-4-2 level 4 on the motor outputs (capacitors) and on the home pin (clamp).

NOT IN THIS BLOCK
- The motor supply and its eFuse: Stepper Supply sheet."""


def lcsc(code):
    return {"MPN": PARTS[code]["mpn"], "LCSC": code}


def build():
    p = Page("Stepper Channel", "stepper_channel", paper="A3")
    p.note(NOTE, (12, 10), (300, 18))
    pwr = iter(range(1, 99))

    def rail(lib, value, at, rot=0):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, rot, txt="lib")

    def gnd(at, rot=0):
        rail("GND", "GND", at, rot)

    def part(lib, ref, role, val, at, rot=0, fp=None, **kw):
        return p.part(lib, ref, val, at, rot, fp, Role=role, **lcsc(CODES[role]), **kw)

    def res(ref, role, val, at, rot=0, fp=R0402, **kw):
        return part("Device:R", ref, role, val, at, rot, fp, **kw)

    def cap(ref, role, val, at, fp=C0402, **kw):
        return part("Device:C", ref, role, val, at, 0, fp, **kw)

    u = part("Driver_Motor:TMC2209-LA", "U1", "U1", "TMC2209-LA-T", (150, 110), 0,
             "Package_DFN_QFN:VQFN-28-1EP_5x5mm_P0.5mm_EP3.7x3.7mm_ThermalVias",
             txt={"Reference": (3, 22, "left"), "Value": (3, 23.5, "left")})

    # ---------------------------------------------------------------- logic side (left)
    for pin, name, shape in ((16, "STEP", "input"), (19, "DIR", "input"), (14, "TMC_UART", "bidirectional"),
                             (9, "MS1", "input"), (10, "MS2", "input"), (2, "ENN", "input"), (11, "DIAG", "output")):
        a = u.pin(pin)
        p.wire(a, (118, a[1]))
        p.hlabel(name, (118, a[1]), shape, 180)
    for pin in (13, 7, 20):                                       # CLK, SPREAD, STDBY to GND
        a = u.pin(pin)
        p.wire(a, (134, a[1]))
        gnd((134, a[1]), 270)
    p.nc(u.pin(12))                                               # INDEX
    p.nc(u.pin(25))                                               # NC

    # ---------------------------------------------------------------- supplies (top): VMOT on VS, VCP, VCC_IO
    vs, vcp, vio = u.pin(22), u.pin(6), u.pin(15)
    cvs1 = part("Device:C_Polarized", "C1", "CVS1", "100uF 35V", (170, 73), 0, "Capacitor_SMD:CP_Elec_6.3x7.7")
    cvs4 = part("Device:C_Polarized", "C14", "CVS4", "100uF 35V", (186, 73), 0, "Capacitor_SMD:CP_Elec_6.3x7.7")
    cvs2 = cap("C2", "CVS2", "100nF 50V X7R", (202, 73), C0402)
    cvs3 = cap("C3", "CVS3", "100nF 50V X7R", (218, 73), C0402)
    p.hlabel("VMOT", (118, 70), "input", 180)
    p.wire((118, 70), (vs[0], 70), (vcp[0], 70), cvs1.pin(1), cvs4.pin(1), cvs2.pin(1), cvs3.pin(1))
    p.wire((vs[0], 70), vs)
    for q in ((vs[0], 70), (vcp[0], 70), cvs1.pin(1), cvs4.pin(1), cvs2.pin(1)):
        p.junction(q)
    for q in (cvs1, cvs4, cvs2, cvs3):
        gnd(q.pin(2))
    cvcp = cap("C8", "CVCP", "100nF 50V X7R", (vcp[0], 77))       # VCP to VS
    p.wire((vcp[0], 70), cvcp.pin(1))
    p.wire(cvcp.pin(2), vcp)

    cio = cap("C6", "CIO", "100nF 16V X7R", (132, 85),
              txt={"Reference": (-2.5, -0.8, "right"), "Value": (-2.5, 0.8, "right")})
    p.wire(vio, (vio[0], 82), (vio[0], 78))
    rail("+3V3", "+3V3", (vio[0], 78))
    p.wire((vio[0], 82), cio.pin(1))
    p.junction((vio[0], 82))
    gnd(cio.pin(2))
    gnd(u.pin(3))

    # ---------------------------------------------------------------- right: 5VOUT, VREF, charge pump, coils, sense
    v5 = u.pin(8)
    c5v1 = cap("C4", "C5V1", "2.2uF 50V X5R", (184, v5[1] + 3), C0805)
    c5v2 = cap("C5", "C5V2", "100nF 50V X7R", (200, v5[1] + 3))
    p.wire(v5, c5v1.pin(1), c5v2.pin(1))
    p.junction(c5v1.pin(1))
    for q in (c5v1, c5v2):
        gnd(q.pin(2))
    a = u.pin(17)                                                 # VREF to GND (i_scale_analog = 0)
    p.wire(a, (166, a[1]))
    gnd((166, a[1]), 90)
    cpo, cpi = u.pin(4), u.pin(5)
    ccp = cap("C7", "CCP", "22nF 50V X7R", (172, cpo[1] + 3))
    p.wire(cpo, ccp.pin(1))
    p.wire(cpi, (166, cpi[1]), (166, ccp.pin(2)[1]), ccp.pin(2))

    for pin, name in ((24, "OA1"), (21, "OA2"), (26, "OB1"), (1, "OB2")):
        a = u.pin(pin)
        p.wire(a, (214, a[1]))
        p.hlabel(name, (214, a[1]), "output", 0)

    bra, brb = u.pin(23), u.pin(27)
    rsb = res("R2", "RSB", "0.1R 1%", (170, brb[1] + 3), fp=R0805)
    rsa = res("R1", "RSA", "0.1R 1%", (182, bra[1] + 3), fp=R0805)
    p.wire(bra, rsa.pin(1))
    p.wire(brb, rsb.pin(1))
    for q in (rsa, rsb):
        gnd(q.pin(2))

    # motor output ESD capacitors (Figure 3.4), joined to OA1..OB2 by local labels
    for i, (ref, role, name) in enumerate((("C10", "CMA1", "OA1"), ("C11", "CMA2", "OA2"), ("C12", "CMB1", "OB1"),
                                           ("C13", "CMB2", "OB2"))):
        c = cap(ref, role, "470pF 50V X7R", (196 + 22 * i, 140))
        x = c.pin(1)[0]
        p.wire(c.pin(1), (x, 134), (x + 6, 134))
        p.label(name, (x + 6, 134))
        gnd(c.pin(2))

    # ---------------------------------------------------------------- home input (connector side left) and ENN pull-up
    yh = 160
    rhpu = res("R4", "RHPU", "10k", (60, yh - 3))
    rhs = res("R5", "RHS", "10k", (70, yh), 90, txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
    dh = part("Device:D_Zener", "D1", "DH", "6.2V", (80, yh + 3), 270, "Diode_SMD:D_SOD-323")
    ch = cap("C9", "CH", "10nF 50V X7R", (92, yh + 3))
    dhe = part("Diode:PESD5V0S1UL", "D2", "DHE", "PESD24VS1UL", (50, yh + 3), 270, "Diode_SMD:D_SOD-882")
    p.hlabel("HOME_CONN", (40, yh), "input", 180)
    p.wire((40, yh), dhe.pin(1), rhpu.pin(2), rhs.pin(1))
    p.junction(dhe.pin(1))
    gnd(dhe.pin(2))
    p.junction(rhpu.pin(2))
    rail("+3V3", "+3V3", rhpu.pin(1))
    p.wire(rhs.pin(2), dh.pin(1), ch.pin(1), (110, yh))
    for q in (dh, ch):
        p.junction(q.pin(1))
        gnd(q.pin(2))
    p.hlabel("HOME", (110, yh), "output", 0)

    renn = res("R3", "RENN", "10k", (140, yh - 3))
    rail("+3V3", "+3V3", renn.pin(1))
    p.wire(renn.pin(2), (132, renn.pin(2)[1]))
    p.label("ENN", (132, renn.pin(2)[1]), 180)
    p.sides(FUNCTION)
    return p
