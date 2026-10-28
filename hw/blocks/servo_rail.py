"""Servo Rail sheet (REQ-FP): the Flat Panel's servo supply and servo signal, on the Base Unit.

Parts and values are SERVO in hw/calc/flat_panel.py (CODES below must match it), part data from hw/parts.toml.
Topology: TPS5430 SLVS632L Figure 7-1 p12 and 7.2.1.2; TPS25947 SLVSFC9C 8.2.2 p44-45; REQ-FP. Layout: +12V_IN in at
the top left, buck and eFuse along one line to SERVO_VP at the right; the switched feedback under the buck, the
OVLO divider and EN between buck and eFuse, the Servo V+ sense divider above the line, the output capacitor and clamp
under it, the SERVO_OUT conditioning with its ESD clamp at the bottom left."""
import pathlib
import tomllib

from schgen import Page

with open(pathlib.Path(__file__).resolve().parent.parent / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]

R0402, C0402, C0805, C1206 = ("Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric",
                              "Capacitor_SMD:C_0805_2012Metric", "Capacitor_SMD:C_1206_3216Metric")
SOT23 = "Package_TO_SOT_SMD:SOT-23"

NOTE = """Servo Rail
Purpose: Servo Rail for the Flat Panel servo: TPS5430 buck with FET-switched feedback (VSEL0, VSEL1 both low = 5 V, VSEL0 = 6 V, both = 7.4 V), then a TPS259470L eFuse (about 4 A limit, OVLO at 8.1-8.7 V as the backstop against a failed buck, off at power-up), an SS34 clamp on Servo V+, and a 100 k / 33 k divider with 100 nF from Servo V+ to PA2 (SERVO_VSENSE) for the setting readback and OVLO detection; no current monitor (#126 follow-up). SERVO_OUT: series resistor, 3.3 V zener and pull-up, 1 kΩ to the connector pin, carrying RC PWM or the half-duplex Feetech bus. ESD (#81, IEC 61000-4-2 level 4): 4.7 µF on Servo V+ (the eFuse blocks reverse current; SLVSFC9C 8.3.1), PESD24VS1UL on the servo signal pin.
Requirements: FP-01, FP-02, FP-03, FP-04, FP-05, FP-06, FP-07, FP-10, FP-11, FP-12, FP-13, FP-15, FP-16, FP-17 (docs/requirements/REQ-FP-flat-panel.md)
Status: DRAFT
Interface: VSEL0, VSEL1, SERVO_EN (in); SERVO_FLT, SERVO_VP, SERVO_VSENSE (out); SERVO_TX, SERVO_SIG (bidir); +12V_IN, +3V3, GND (system rails)
Key refs: TPS5430 SLVS632L Figure 7-1 p12, 7.2.1.2; TPS25947 SLVSFC9C 8.2.2, Equation 5; values and checks hw/calc/flat_panel.py; deviations in REQ-FP (approved on PR #63 and #81)
Package exceptions: C1, C2, C10 (CIN and CEO 1206, 4.7 µF 50 V), C4, C5 (COUT polymer), L1 (15 µH 6 A), R16 (RSC 0603 for the fault power)
Project symbol: UpBox:TPS259470L for U2, as on the Stepper Supply.
Symbol stand-in: D4 is the stock PESD5V0S1UL symbol (same SOD-882 pins) valued PESD24VS1UL.
Open: the contract's SEL_A / SEL_B are VSEL0 / VSEL1 here (a _B suffix reads as active-low, SCH-NAM-04); ENA open (internal pull-up, the buck always runs); the OVLO node is joined by its SERVO_OVLO label because EN sits between IN and OVLO; TPS5430 pad and SS34s need copper (REQ-FP open point 6); C10 next to the eFuse OUT and D4 next to the Flat Panel connector at layout."""

# role -> LCSC, as in SERVO of hw/calc/flat_panel.py
CODES = {"U1": "C9864", "CIN1": "C29823", "CIN2": "C29823", "CBOOT": "C15195", "D1": "C8678", "L1": "C285792",
         "COUT1": "C46550464", "COUT2": "C46550464", "RFB1": "C25744", "RFB2": "C25890", "RSELA": "C25744",
         "RSELB": "C25744", "QSELA": "C8545", "QSELB": "C8545", "RGSA": "C25741", "RGSB": "C25741",
         "U2": "C3662793", "CEF": "C49678", "ROV1": "C25752", "ROV2": "C4109", "RILMA": "C25867", "RILMB": "C25867",
         "CDVDT": "C1538", "CTMR": "C1538", "REN": "C25741", "RFLT": "C25744", "RVS1": "C25741", "RVS2": "C25779",
         "CVS": "C307331", "DOUT": "C8678", "RSM": "C25117", "DZ": "C353528", "RPU": "C25744", "RSC": "C21190",
         "CEO": "C29823", "DSE": "C477994"}

FUNCTION = """The Servo Rail and servo signal for the Flat Panel: a selectable 5, 6 or 7.4 V supply for the cover servo, and its control line.

NORMAL OPERATION
- A buck converter makes the rail. VSEL0 and VSEL1 select 5 V (both low), 6 V or 7.4 V. No state of the select lines, a stuck line included, gives more than 7.4 V.
- SERVO_EN switches the rail onto Servo V+ through an eFuse. At power-up and in reset the rail is off and set to 5 V; firmware applies the saved voltage after the settings load.
- The rail carries 1.5 A continuously and up to 3 A peaks. Firmware ends anything above 1.5 A after 10 s as a stall.
- The MCU reads Servo V+ on PA2 (SERVO_VSENSE) within ±7 %, to confirm the setting.
- SERVO_OUT carries RC PWM or the half-duplex Feetech serial bus at up to 1 Mbaud.

FAULTS AND HOW THE BLOCK REACTS
- Overload or short: the eFuse limits at about 4 A, latches off and reports on SERVO_FLT.
- Failed (shorted) buck: the rail must never reach 12 V. The eFuse cuts off at 8.1–8.7 V, and firmware sees the voltage on PA2 and latches the rail off.
- Servo supply wired onto the signal pin: survived indefinitely, and the MCU pin stays protected.
- ESD of IEC 61000-4-2 level 4 on the servo signal and on Servo V+.

NOT IN THIS BLOCK
- No current monitor on the Servo Rail (#126 follow-up)."""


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

    def nfet(ref, role, at):
        return part("Transistor_FET:2N7002", ref, role, "2N7002", at, 0, SOT23,
                    txt={"Reference": (5, -1, "left"), "Value": (5, 1, "left")})

    # ---------------------------------------------------------------- buck: TPS5430 (Figure 7-1)
    u1 = part("Regulator_Switching:TPS5430DDA", "U1", "U1", "TPS5430", (60, 80), 0,
              "Package_SO:TI_SO-PowerPAD-8_ThermalVias", txt={"Reference": (-8, -8.5, "left"), "Value": (-8, -7, "left")})
    vin, boot, ph, vsense = u1.pin(7), u1.pin(1), u1.pin(8), u1.pin(4)
    rail("+12V", "+12V_IN", (20, vin[1]))
    cin = [cap(f"C{i}", f"CIN{i}", "4.7uF 50V X7R", (18 + 8 * i, vin[1] + 3), C1206) for i in (1, 2)]
    cin[0].place_text("Reference", (24, 78.2), "right")
    cin[0].place_text("Value", (24, 79.8), "right")
    p.wire((20, vin[1]), cin[0].pin(1), cin[1].pin(1), vin)
    for c in cin:
        p.junction(c.pin(1))
        gnd(c.pin(2))
    p.nc(u1.pin(5))                                               # ENA open: internal pull-up, always on
    p.nc(u1.pin(2))
    p.nc(u1.pin(3))
    g6, g9 = u1.pin(6), u1.pin(9)
    p.wire(g6, (g6[0], g6[1] + 2), (g9[0], g9[1] + 2))
    p.wire(g9, (g9[0], g9[1] + 2))
    p.junction((g9[0], g9[1] + 2))
    gnd((g9[0], g9[1] + 2))

    # BOOT capacitor to PH, catch diode, inductor
    cboot = cap("C3", "CBOOT", "10nF 50V X7R", (78, 73), txt={"Reference": (8, -0.8, "left"), "Value": (8, 0.8, "left")})
    p.wire(boot, cboot.pin(2))
    p.wire(cboot.pin(1), (84, 70), (84, ph[1]))
    d1 = part("Diode:SS34", "D1", "D1", "SS34", (88, ph[1] + 3), 270, "Diode_SMD:D_SMA")
    l1 = part("Device:L", "L1", "L1", "15uH 6A", (98, ph[1]), 90, "Inductor_SMD:L_Chilisin_BMRF00101040",
              txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
    p.wire(ph, (84, ph[1]), d1.pin(1), l1.pin(1))
    p.junction((84, ph[1]))
    p.junction(d1.pin(1))
    gnd(d1.pin(2))

    # buck output: COUT1/COUT2, the feedback divider tap, the OVLO divider tap, CEF, then the eFuse IN
    y = ph[1]
    cout = [part("Device:C_Polarized", f"C{3 + i}", f"COUT{i}", "220uF 25V", (94 + 12 * i, y + 3), 0,
                 "Capacitor_SMD:CP_Elec_6.3x7.7") for i in (1, 2)]
    rfb1 = res("R1", "RFB1", "10k", (132, y + 10))
    rov1 = res("R7", "ROV1", "12k", (150, y + 4))
    cef = cap("C6", "CEF", "100nF 50V X7R", (174, y + 3), C0805,
              txt={"Reference": (-2.5, -0.8, "right"), "Value": (-2.5, 0.8, "right")})
    u2 = part("UpBox:TPS259470L", "U2", "U2", "TPS259470L", (190, 100), 0,
              "UpBox:Texas_RPW0010A_VQFN-HR-10_2x2mm_P0.5mm",
              txt={"Reference": (-6, -7.5, "left"), "Value": (3, 12, "left")})
    ein, en, ovlo, out = u2.pin(5), u2.pin(1), u2.pin(2), u2.pin(6)
    flt, aux, dvdt, ilm, itmr = u2.pin(4), u2.pin(3), u2.pin(7), u2.pin(9), u2.pin(10)
    p.wire(l1.pin(2), cout[0].pin(1), cout[1].pin(1), (132, y), (140, y), (150, y), cef.pin(1), (177, y), (177, ein[1]), ein)
    for q in (cout[0].pin(1), cout[1].pin(1), (132, y), (140, y), (150, y), cef.pin(1)):
        p.junction(q)
    for c in (*cout, cef):
        gnd(c.pin(2))
    p.wire((132, y), rfb1.pin(1))
    p.wire((140, y), (140, y - 4))                               # the buck drives this rail
    p.part("power:PWR_FLAG", "#FLG1", "PWR_FLAG", (140, y - 4), txt="hide")
    p.wire((150, y), rov1.pin(1))

    # ---------------------------------------------------------------- switched feedback (FP-02)
    yfb = 100
    rfb2 = res("R2", "RFB2", "3.3k", (80, yfb + 3))
    p.wire(vsense, (74, vsense[1]), (74, yfb), (80, yfb), (92, yfb), (106, yfb), (132, yfb), rfb1.pin(2))
    for x in (80, 92, 106):
        p.junction((x, yfb))
    gnd(rfb2.pin(2))
    for sel, x, ysel, n in (("VSEL0", 92, 110, "A"), ("VSEL1", 106, 124, "B")):
        i = 1 if n == "A" else 2
        rs = res(f"R{2 + i}", f"RSEL{n}", "10k", (x, yfb + 3))
        q = nfet(f"Q{i}", f"QSEL{n}", (x - 2, ysel))
        rg = res(f"R{4 + i}", f"RGS{n}", "100k", (x - 10, ysel + 3))
        if rs.pin(2) != q.pin(3):                                  # QSELA's drain sits on its pin
            p.wire(rs.pin(2), q.pin(3))
        gnd(q.pin(2))
        p.hlabel(sel, (20, ysel), "input", 180)
        p.wire((20, ysel), rg.pin(1), q.pin(1))
        p.junction(rg.pin(1))
        gnd(rg.pin(2))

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

    # ---------------------------------------------------------------- Servo V+: clamp, CEO, sense divider to PA2
    dout = part("Diode:SS34", "D2", "DOUT", "SS34", (236, y + 3), 270, "Diode_SMD:D_SMA")
    ceo = cap("C10", "CEO", "4.7uF 50V X7R", (268, y + 3), C1206)    # SLVSFC9C 8.3.1; takes a positive ESD strike (#81)
    p.wire(out, (202, out[1]), (202, y), (214, y), dout.pin(1), ceo.pin(1), (290, y))
    for q in (dout, ceo):
        p.junction(q.pin(1))
        gnd(q.pin(2))
    p.hlabel("SERVO_VP", (290, y), "output", 0)
    yb = y - 16                                                   # no INA226 (#126 follow-up): PA2 reads Servo V+
    rvs1 = res("R13", "RVS1", "100k", (222, yb), 90, txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
    rvs2 = res("R17", "RVS2", "33k", (232, yb + 3))
    cvs = cap("C9", "CVS", "100nF 50V X7R", (240, yb + 3))
    p.wire((214, y), (214, yb), rvs1.pin(1))
    p.junction((214, y))
    p.wire(rvs1.pin(2), rvs2.pin(1), cvs.pin(1), (250, yb))
    p.junction(rvs2.pin(1))
    p.junction(cvs.pin(1))
    for q in (rvs2, cvs):
        gnd(q.pin(2))
    p.hlabel("SERVO_VSENSE", (250, yb), "output", 0)

    # ---------------------------------------------------------------- SERVO_OUT conditioning (FP-12)
    ys = 150
    rsm = res("R14", "RSM", "470R", (40, ys), 90, txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
    dz = part("Device:D_Zener", "D3", "DZ", "3.3V", (52, ys + 3), 270, "Diode_SMD:D_SOD-123")
    rpu = res("R15", "RPU", "10k", (60, ys - 3))
    rsc = res("R16", "RSC", "1k", (72, ys), 90, "Resistor_SMD:R_0603_1608Metric",
              txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
    p.hlabel("SERVO_TX", (20, ys), "bidirectional", 180)
    p.wire((20, ys), rsm.pin(1))
    p.wire(rsm.pin(2), dz.pin(1), rpu.pin(2), rsc.pin(1))
    p.junction(dz.pin(1))
    p.junction(rpu.pin(2))
    gnd(dz.pin(2))
    rail("+3V3", "+3V3", rpu.pin(1))
    dse = part("Diode:PESD5V0S1UL", "D4", "DSE", "PESD24VS1UL", (84, ys + 3), 270, "Diode_SMD:D_SOD-882")
    p.wire(rsc.pin(2), dse.pin(1), (90, ys))
    p.junction(dse.pin(1))
    gnd(dse.pin(2))
    p.hlabel("SERVO_SIG", (90, ys), "bidirectional", 0)
    p.sides(FUNCTION)
    return p
