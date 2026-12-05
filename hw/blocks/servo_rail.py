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

R0805 = "Resistor_SMD:R_0805_2012Metric"
R0402, C0402, C0805, C1206 = ("Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric",
                              "Capacitor_SMD:C_0805_2012Metric", "Capacitor_SMD:C_1206_3216Metric")

NOTE = """Servo Rail (Flat Panel supply, ADR 0013)
Purpose: pin 2 of the Flat Panel Port: one TPS259470A eFuse from +12V_IN (4 A limit, OVLO 13.9-15.0 V above 13.8 V supplies, off at power-up) feeding the STS3215 12 V servo and the LED panel's anode; an SS34 clamp and 4.7 µF on pin 2. SERVO_OUT: a 3-state buffer (enabled by SERVO_DE while sending) through 47 Ω into a BSS138 pass FET with its gate on +3V3, 1.2 kΩ 1206 pull-up at the connector pin, carrying the half-duplex Feetech bus; the FET blocks anything above +3V3 on the pin. ESD (#81, IEC 61000-4-2 level 4): 4.7 µF on pin 2 (the eFuse blocks reverse current; SLVSFC9C 8.3.1), PESD24VS1UL on the servo signal pin. No current monitor and no voltage readback: the servo reports its own load and voltage over the bus.
Requirements: FP-01, FP-03, FP-05, FP-06, FP-10, FP-12, FP-13, FP-15, FP-16, FP-17 (docs/requirements/REQ-FP-flat-panel.md)
Status: REVIEW
Interface: SERVO_EN, SERVO_DE (in); SERVO_FLT, SERVO_VP (out); SERVO_TX, SERVO_SIG (bidir); +12V_IN, +3V3, GND (system rails)
Key refs: TPS25947 SLVSFC9C 8.2.2, Equation 5; Feetech ST-3215-C047 A/0; values and checks hw/calc/flat_panel.py; deviations in REQ-FP (ADR 0013)
Package exceptions: C10 (CEO 1206, 4.7 µF 50 V), R16, R20 (RPBA, RPBB 0805: two in parallel for the fault power)
Project symbol: UpBox:TPS259470L for U2, as on the Stepper Supply.
Symbol stand-in: D4 is the stock PESD5V0S1UL symbol (same SOD-882 pins) valued PESD24VS1UL.
Open: the eFuse is shared with the LED anode, so a servo stall trip also puts the light out (ADR 0013); C10 next to the eFuse OUT and D4 next to the Flat Panel connector at layout."""

# role -> LCSC, as in SERVO of hw/calc/flat_panel.py
CODES = {"U2": "C3662799", "CEF": "C307331", "ROV1": "C25768", "ROV2": "C4109", "RILMA": "C25867", "RILMB": "C25867",
         "CDVDT": "C1538", "CTMR": "C1538", "REN": "C25741", "RFLT": "C25744", "DOUT": "C8678", "CEO": "C29823",
         "RSM": "C25118", "RPU": "C25900", "RPBA": "C17526", "RPBB": "C17526", "DSE": "C477994", "UB": "C7834", "CBUF": "C1525",
         "RDE": "C25744", "RRX": "C25879", "QSW": "C82045", "RD": "C25118"}

FUNCTION = """The Flat Panel supply on pin 2 and the servo signal: +12V_IN through an eFuse to the cover's STS3215 servo and the LED panel's anode, and the servo's bus line.

NORMAL OPERATION
- SERVO_EN switches +12V_IN onto pin 2 through the eFuse. At power-up and in reset pin 2 is off.
- The servo runs straight from +12V_IN and reports its own position, load, voltage and temperature over the bus.
- The LED panel's anode sits on the same pin; the LED current returns on pin 3 through the sink on the Light Output sheet.
- SERVO_OUT carries the half-duplex Feetech bus at 1 Mbit/s.

FAULTS AND HOW THE BLOCK REACTS
- Overload or short: the eFuse limits at about 4 A and reports on SERVO_FLT; firmware latches it off through EN on FLT. The light goes out with it.
- Supply above 14 V: the servo turns itself off; above 13.9-15.0 V the eFuse OVLO cuts pin 2 until the input falls back.
- Servo stall: the servo ends it itself (2 A or 80 % of stall for 2 s); firmware reads the status.
- Pin 2 wired onto the signal pin: the pass FET turns off, so the MCU and the buffer never see more than +3V3; while a low is being sent into that fault the buffer sinks up to about 55 mA, so firmware stops sending when the servo does not answer.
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
    cef = cap("C6", "CEF", "100nF 50V X7R", (174, y + 3), C0402,
              txt={"Reference": (-2.5, -0.8, "right"), "Value": (-2.5, 0.8, "right")})
    u2 = part("UpBox:TPS259470L", "U2", "U2", "TPS259470A", (190, 100), 0,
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

    # ---------------------------------------------------------------- servo bus driver (FP-12, review 2026-11-29 1.6)
    # SERVO_TX (PB8, half-duplex) -> UB (enabled by SERVO_DE while sending) -> RSM -> node N -> QSW -> pin 4.
    # QSW with its gate on +3V3 passes a low either way and blocks anything above +3V3 on the pin; RRX lets PB8 read N.
    # RRX also closes a loop N -> UB input while SERVO_DE is high, so PB8 is push-pull while sending (an open-drain 1
    # cannot lift it after a 0) and open-drain while receiving (REQ-FP FP-14, review 2026-12-01 S1).
    ys = 170
    ub = part("74xGxx:74LVC1G126", "U3", "UB", "SN74LVC1G126", (46, ys), 0, "Package_TO_SOT_SMD:SOT-23-5",
              txt={"Reference": (4, -11, "left"), "Value": (4, -9.5, "left")})
    cbuf = cap("C11", "CBUF", "100nF 16V X7R", (36, ys - 11), C0402,
               txt={"Reference": (-2, -1, "right"), "Value": (-2, 1, "right")})
    rde = res("R18", "RDE", "10k", (28, ys - 17))
    rsm = res("R14", "RSM", "47R", (64, ys), 90, txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
    rpu = res("R15", "RPU", "4.7k", (74, ys - 3))
    rrx = res("R17", "RRX", "2.2k", (54, ys + 14), 90, txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
    qsw = part("Transistor_FET:BSS138", "Q1", "QSW", "BSS138", (90, ys - 2), 270, "Package_TO_SOT_SMD:SOT-23",
               txt={"Reference": (5, -5, "left"), "Value": (5, -3.5, "left")})
    rpb = res("R16", "RPBA", "2.4k", (102, ys - 3), 0, R0805)    # two 0805 in parallel (1.2 kΩ) for the fault power
    rpbb = res("R20", "RPBB", "2.4k", (112, ys - 3), 0, R0805)
    rd = res("R19", "RD", "47R", (124, ys), 90, txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
    dse = part("Diode:PESD5V0S1UL", "D4", "DSE", "PESD24VS1UL", (136, ys + 3), 270, "Diode_SMD:D_SOD-882")
    p.hlabel("SERVO_TX", (20, ys), "bidirectional", 180)
    p.wire((20, ys), (24, ys), ub.pin(2))
    p.junction((24, ys))
    p.wire((24, ys), (24, ys + 14), rrx.pin(1))
    p.wire(rrx.pin(2), (80, ys + 14), (80, ys))
    p.hlabel("SERVO_DE", (20, ys - 20), "input", 180)
    p.wire((20, ys - 20), rde.pin(1), (46, ys - 20), ub.pin(1))
    p.junction(rde.pin(1))
    gnd(rde.pin(2))
    p.wire(ub.pin(5), (42, ys - 14), cbuf.pin(1))
    p.junction((42, ys - 14))
    rail("+3V3", "+3V3", (42, ys - 14))
    gnd(cbuf.pin(2))
    gnd(ub.pin(3))
    p.wire(ub.pin(4), rsm.pin(1))
    p.wire(rsm.pin(2), rpu.pin(2), (80, ys), qsw.pin(2))
    p.junction(rpu.pin(2))
    p.junction((80, ys))
    rail("+3V3", "+3V3", rpu.pin(1))
    rail("+3V3", "+3V3", qsw.pin(1))
    p.wire(qsw.pin(3), rpb.pin(2), rpbb.pin(2), rd.pin(1))                    # RD keeps the DSE clamp voltage off the 50 V FET
    p.junction(rpb.pin(2))
    p.junction(rpbb.pin(2))
    p.wire(rd.pin(2), dse.pin(1), (144, ys))
    p.junction(dse.pin(1))
    rail("+3V3", "+3V3", rpb.pin(1))
    rail("+3V3", "+3V3", rpbb.pin(1))
    gnd(dse.pin(2))
    p.hlabel("SERVO_SIG", (144, ys), "bidirectional", 0)
    p.sides(FUNCTION)
    return p
