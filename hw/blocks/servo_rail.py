"""Servo Rail sheet (REQ-FP, ADR 0013): the Flat Panel's 12 V supply on pin 2 and the servo signal, on the Base Unit.

Parts and values are SERVO in hw/calc/flat_panel.py (CODES below must match it), part data from hw/parts.toml.
Topology: TPS25947 SLVSFC9C 8.2.2 p44-45; REQ-FP. One eFuse from +12V_IN feeds the STS3215 servo and the LED panel's
anode (ADR 0013); the sheet keeps its name so the board references stay. Layout: +12V_IN in at the top left, the eFuse
with its OVLO divider and EN on one line to SERVO_VP at the right, the output capacitor and clamp under it, the
SERVO_OUT conditioning with its ESD clamp at the bottom left."""
import pathlib
import tomllib

from schgen import Page

with open(pathlib.Path(__file__).resolve().parent.parent / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]

R0402, C0402, C0805, C1206 = ("Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric",
                              "Capacitor_SMD:C_0805_2012Metric", "Capacitor_SMD:C_1206_3216Metric")

NOTE = """Servo Rail (Flat Panel supply, ADR 0013)
Purpose: pin 2 of the Flat Panel Port: one TPS259470L eFuse from +12V_IN (4 A limit, OVLO 13.9-15.0 V above 13.8 V supplies, off at power-up) feeding the STS3215 12 V servo and the LED panel's anode; an SS34 clamp and 4.7 µF on pin 2. SERVO_OUT: series resistor, 3.3 V zener and pull-up, 2 x 2 kΩ 1206 to the connector pin, carrying the half-duplex Feetech bus. ESD (#81, IEC 61000-4-2 level 4): 4.7 µF on pin 2 (the eFuse blocks reverse current; SLVSFC9C 8.3.1), PESD24VS1UL on the servo signal pin. No current monitor and no voltage readback: the servo reports its own load and voltage over the bus.
Requirements: FP-01, FP-03, FP-05, FP-06, FP-10, FP-12, FP-13, FP-15, FP-16, FP-17 (docs/requirements/REQ-FP-flat-panel.md)
Status: REVIEW
Interface: SERVO_EN (in); SERVO_FLT, SERVO_VP (out); SERVO_TX, SERVO_SIG (bidir); +12V_IN, +3V3, GND (system rails)
Key refs: TPS25947 SLVSFC9C 8.2.2, Equation 5; Feetech ST-3215-C047 A/0; values and checks hw/calc/flat_panel.py; deviations in REQ-FP (ADR 0013)
Package exceptions: C10 (CEO 1206, 4.7 µF 50 V), R16, R18 (RSC1, RSC2 1206 for the fault power)
Project symbol: UpBox:TPS259470L for U2, as on the Stepper Supply.
Symbol stand-in: D4 is the stock PESD5V0S1UL symbol (same SOD-882 pins) valued PESD24VS1UL.
Open: the eFuse is shared with the LED anode, so a servo stall trip also puts the light out (ADR 0013); C10 next to the eFuse OUT and D4 next to the Flat Panel connector at layout."""

# role -> LCSC, as in SERVO of hw/calc/flat_panel.py
CODES = {"U2": "C3662793", "CEF": "C49678", "ROV1": "C25768", "ROV2": "C4109", "RILMA": "C25867", "RILMB": "C25867",
         "CDVDT": "C1538", "CTMR": "C1538", "REN": "C25741", "RFLT": "C25744", "DOUT": "C8678", "CEO": "C29823",
         "RSM": "C25117", "DZ": "C19077421", "RPU": "C25744", "RSC1": "C17944", "RSC2": "C17944", "DSE": "C477994"}

FUNCTION = """The Flat Panel supply on pin 2 and the servo signal: +12V_IN through an eFuse to the cover's STS3215 servo and the LED panel's anode, and the servo's bus line.

NORMAL OPERATION
- SERVO_EN switches +12V_IN onto pin 2 through the eFuse. At power-up and in reset pin 2 is off.
- The servo runs straight from +12V_IN and reports its own position, load, voltage and temperature over the bus.
- The LED panel's anode sits on the same pin; the LED current returns on pin 3 through the sink on the Light Output sheet.
- SERVO_OUT carries the half-duplex Feetech bus at 1 Mbit/s.

FAULTS AND HOW THE BLOCK REACTS
- Overload or short: the eFuse limits at about 4 A, latches off and reports on SERVO_FLT. The light goes out with it.
- Supply above 14 V: the servo turns itself off; above 13.9-15.0 V the eFuse OVLO cuts pin 2 until the input falls back.
- Servo stall: the servo ends it itself (2 A or 80 % of stall for 2 s); firmware reads the status.
- Pin 2 wired onto the signal pin: survived indefinitely, and the MCU pin stays protected.
- ESD of IEC 61000-4-2 level 4 on the servo signal and on pin 2.

NOT IN THIS BLOCK
- No current monitor and no pin 2 voltage readback (the servo reports both; the input INA226 reads +12V_IN)."""


def lcsc(code):
    return {"MPN": PARTS[code]["mpn"], "LCSC": code}


def build():
    p = Page("Servo Rail", "servo_rail", paper="A3")
    p.note(NOTE, (12, 10), (300, 22))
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

    # ---------------------------------------------------------------- +12V_IN to the eFuse IN: CEF, the OVLO divider tap
    y = 80
    rov1 = res("R7", "ROV1", "22k", (150, y + 4))
    cef = cap("C6", "CEF", "100nF 50V X7R", (174, y + 3), C0805,
              txt={"Reference": (-2.5, -0.8, "right"), "Value": (-2.5, 0.8, "right")})
    u2 = part("UpBox:TPS259470L", "U2", "U2", "TPS259470L", (190, 100), 0,
              "UpBox:Texas_RPW0010A_VQFN-HR-10_2x2mm_P0.5mm",
              txt={"Reference": (-6, -7.5, "left"), "Value": (3, 12, "left")})
    ein, en, ovlo, out = u2.pin(5), u2.pin(1), u2.pin(2), u2.pin(6)
    flt, aux, dvdt, ilm, itmr = u2.pin(4), u2.pin(3), u2.pin(7), u2.pin(9), u2.pin(10)
    rail("+12V", "+12V_IN", (130, y))
    p.wire((130, y), (150, y), cef.pin(1), (177, y), (177, ein[1]), ein)
    for q in ((150, y), cef.pin(1)):
        p.junction(q)
    gnd(cef.pin(2))
    p.wire((150, y), rov1.pin(1))

    # ---------------------------------------------------------------- eFuse: OVLO divider, EN pull-down
    rov2 = res("R8", "ROV2", "2k", (150, y + 10))
    p.wire(rov1.pin(2), (144, rov1.pin(2)[1]))
    p.junction(rov1.pin(2))
    p.label("SERVO_OVLO", (144, rov1.pin(2)[1]), 180)
    gnd(rov2.pin(2))
    p.wire(ovlo, (176, ovlo[1]))
    p.label("SERVO_OVLO", (176, ovlo[1]), 180)
    ren = res("R11", "REN", "100k", (156, en[1] + 3))
    p.hlabel("SERVO_EN", (146, en[1]), "input", 180)
    p.wire((146, en[1]), ren.pin(1), en)
    p.junction(ren.pin(1))
    gnd(ren.pin(2))

    # FLT pull-up; AUXOFF unused; ITIMER, ILM (2 x 1.5 kΩ), DVDT to GND (as on the Stepper Supply)
    rflt = res("R12", "RFLT", "10k", (254, flt[1] - 3))
    p.wire(flt, rflt.pin(2), (290, flt[1]))
    p.junction(rflt.pin(2))
    rail("+3V3", "+3V3", rflt.pin(1))
    p.hlabel("SERVO_FLT", (290, flt[1]), "output", 0)
    p.nc(aux)
    ctmr = cap("C8", "CTMR", "4.7nF 50V X7R", (204, itmr[1] + 3))
    p.wire(itmr, ctmr.pin(1))
    ra = res("R9", "RILMA", "1.5k", (222, ilm[1] + 3))
    rb = res("R10", "RILMB", "1.5k", (234, ilm[1] + 3))
    p.wire(ilm, ra.pin(1), rb.pin(1))
    p.junction(ra.pin(1))
    cdv = cap("C7", "CDVDT", "4.7nF 50V X7R", (246, dvdt[1] + 3))
    p.wire(dvdt, cdv.pin(1))
    for q in (ctmr, ra, rb, cdv):
        gnd(q.pin(2))
    gnd(u2.pin(8))

    # ---------------------------------------------------------------- pin 2: clamp, CEO (no readback: the servo reports it)
    dout = part("Diode:SS34", "D2", "DOUT", "SS34", (236, y + 3), 270, "Diode_SMD:D_SMA")
    ceo = cap("C10", "CEO", "4.7uF 50V X7R", (268, y + 3), C1206)    # SLVSFC9C 8.3.1; takes a positive ESD strike (#81)
    p.wire(out, (202, out[1]), (202, y), dout.pin(1), ceo.pin(1), (290, y))
    for q in (dout, ceo):
        p.junction(q.pin(1))
        gnd(q.pin(2))
    p.hlabel("SERVO_VP", (290, y), "output", 0)

    # ---------------------------------------------------------------- SERVO_OUT conditioning (FP-12)
    ys = 150
    rsm = res("R14", "RSM", "470R", (40, ys), 90, txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
    dz = part("Device:D_Zener", "D3", "DZ", "3.3V", (52, ys + 3), 270, "Diode_SMD:D_SOD-123")
    rpu = res("R15", "RPU", "10k", (60, ys - 3))
    rsc = res("R16", "RSC1", "2k", (72, ys), 90, "Resistor_SMD:R_1206_3216Metric",
              txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
    rsc2 = res("R18", "RSC2", "2k", (72, ys + 8), 90, "Resistor_SMD:R_1206_3216Metric",
               txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})   # RSC1 ‖ RSC2 = 1 kΩ (FP-12)
    p.hlabel("SERVO_TX", (20, ys), "bidirectional", 180)
    p.wire((20, ys), rsm.pin(1))
    p.wire(rsm.pin(2), dz.pin(1), rpu.pin(2), rsc.pin(1))
    p.junction(dz.pin(1))
    p.junction(rpu.pin(2))
    gnd(dz.pin(2))
    rail("+3V3", "+3V3", rpu.pin(1))
    dse = part("Diode:PESD5V0S1UL", "D4", "DSE", "PESD24VS1UL", (84, ys + 3), 270, "Diode_SMD:D_SOD-882")
    p.wire(rsc.pin(1), rsc2.pin(1))
    p.junction(rsc.pin(1))
    p.wire(rsc.pin(2), dse.pin(1), (90, ys))
    p.wire(rsc2.pin(2), rsc.pin(2))
    p.junction(rsc.pin(2))
    p.junction(dse.pin(1))
    gnd(dse.pin(2))
    p.hlabel("SERVO_SIG", (90, ys), "bidirectional", 0)
    p.sides(FUNCTION)
    return p
