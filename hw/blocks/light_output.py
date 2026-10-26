"""Light Output sheet (REQ-FP): the Flat Panel's light supply, constant-current or PWM, on the Base Unit.

Parts and values are LIGHT in hw/calc/flat_panel.py (CODES below must match it), part data from hw/parts.toml.
Topology: TPS25947 SLVSFC9C 8.2.2 p44-45; LM3409 SNVS602L 9.2.2 p28-32 (analog dimming); REQ-FP. Layout: +12V_IN and
the eFuse at the top left, the eFuse output (LIGHT_VIN) along the top; under it the LM3409 with its inputs on the
left and its P-FET stage on the right, then the PWM switch, the join at Light+, the shunt with the INA226 and the
clamp at the right."""
import pathlib
import tomllib

from schgen import Page

with open(pathlib.Path(__file__).resolve().parent.parent / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]

R0402, R0805, R1206 = ("Resistor_SMD:R_0402_1005Metric", "Resistor_SMD:R_0805_2012Metric",
                       "Resistor_SMD:R_1206_3216Metric")
C0402, C0805, C1206 = ("Capacitor_SMD:C_0402_1005Metric", "Capacitor_SMD:C_0805_2012Metric",
                       "Capacitor_SMD:C_1206_3216Metric")
SOT23 = "Package_TO_SOT_SMD:SOT-23"

NOTE = """Light Output
Purpose: Light Output for the Flat Panel, 1 A: TPS259470L eFuse (1.27-1.75 A limit, off at power-up) feeding two paths that join at Light+. Constant current: LM3409 P-FET buck (AO3401A, SS34, 15 µH, 150 mΩ sense), current set from PA4 (DAC or filtered PWM) through a 22 k / 12 k divider, enabled by CC_EN. PWM: AO3401A switch with a 1 k / 2 k gate divider and 2N7002 level shifter from LIGHT_PWM at ≥ 20 kHz. Firmware enables one path at a time. Then a 25 mΩ shunt with INA226 at 0x44 and an SS34 clamp on Light+.
Requirements: FP-01, FP-07, FP-08, FP-09, FP-10, FP-11, FP-13, FP-14, FP-15, FP-16 (docs/requirements/REQ-FP-flat-panel.md)
Status: DRAFT
Interface: LIGHT_EN, CC_EN, LIGHT_SET, LIGHT_PWM (in); LIGHT_FLT, LIGHT_P (out); I2C_INT_SDA, I2C_INT_SCL (bidir); +12V_IN, +3V3, GND (system rails)
Key refs: TPS25947 SLVSFC9C 8.2.2, Equation 5; LM3409 SNVS602L 9.2.2, Pin Functions p3; values and checks hw/calc/flat_panel.py; deviations in REQ-FP (approved on PR #63)
Package exceptions: C4, C5 (CIN 1206, 4.7 µF 50 V), L1 (15 µH 6 A), R4, R5, R6 (RSNS 0805, 0.5 W), R13, R14 (RG1/RG2 1206 for the gate-divider power), R16 (RSH 2512 shunt)
Project symbol: UpBox:TPS259470L for U1, as on the Stepper Supply; UpBox:LM3409 for U2: no stock symbol. Pins from SNVS602L Pin Functions (HVSSOP column); the stock HVSSOP-10 footprint is TI DGQ, EP pad 11 tied to GND.
Open: no LM3409 output capacitor (REQ-FP deviation); INA226 VBUS on the eFuse side of the shunt; the DGQ0010A land shows a 1.88 x 2.05 mm EP against the footprint's 1.83 x 1.89 mm, check before fab; Q2 drain is the Light+ node and needs copper (REQ-FP open point 6)."""

# role -> LCSC, as in LIGHT of hw/calc/flat_panel.py
CODES = {"U1": "C3662793", "CEF": "C49678", "RILM": "C25879", "CDVDT": "C1538", "CTMR": "C1538", "REN": "C25741",
         "RFLT": "C25744", "U2": "C527401", "CIN1": "C29823", "CIN2": "C29823", "CVCC": "C52923",
         "RSNS1": "C2929805", "RSNS2": "C2929805", "RSNS3": "C2929805", "Q1": "C15127", "D1": "C8678",
         "L1": "C285792", "ROFF": "C25756", "COFF": "C1530", "RUV1": "C25744", "RUV2": "C25792", "RADJ1": "C25768",
         "RADJ2": "C25752", "CADJ": "C307331", "RENL": "C25741", "Q2": "C15127", "RG1": "C4410", "RG2": "C17944",
         "Q3": "C8545", "RPWM": "C25741", "RSH": "C393084", "U3": "C49851", "CMON": "C307331", "DOUT": "C8678"}

LEFT = {"Reference": (-2, -0.8, "right"), "Value": (-2, 0.8, "right")}


def lcsc(code):
    return {"MPN": PARTS[code]["mpn"], "LCSC": code}


def build():
    p = Page("Light Output", "light_output", paper="A3")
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

    def cap(ref, role, val, at, rot=0, fp=C0402, **kw):
        return part("Device:C", ref, role, val, at, rot, fp, **kw)

    y = 80  # LIGHT_VIN, the eFuse output

    # ---------------------------------------------------------------- eFuse (as on the Stepper Supply), OVLO to GND
    u1 = part("UpBox:TPS259470L", "U1", "U1", "TPS259470L", (60, 100), 0,
              "UpBox:Texas_RPW0010A_VQFN-HR-10_2x2mm_P0.5mm",
              txt={"Reference": (-6, -7.5, "left"), "Value": (3, 12, "left")})
    vin, en, ovlo, out = u1.pin(5), u1.pin(1), u1.pin(2), u1.pin(6)
    flt, aux, dvdt, ilm, itmr = u1.pin(4), u1.pin(3), u1.pin(7), u1.pin(9), u1.pin(10)
    cef = cap("C1", "CEF", "100nF 50V X7R", (32, y + 3), fp=C0805)
    p.wire(vin, (48, vin[1]), (48, y), cef.pin(1), (20, y))
    p.junction(cef.pin(1))
    rail("+12V", "+12V_IN", (20, y))
    gnd(cef.pin(2))
    ren = res("R2", "REN", "100k", (30, en[1] + 3))
    p.hlabel("LIGHT_EN", (20, en[1]), "input", 180)
    p.wire((20, en[1]), ren.pin(1), en)
    p.junction(ren.pin(1))
    gnd(ren.pin(2))
    p.wire(ovlo, (46, ovlo[1]))
    gnd((46, ovlo[1]))
    rflt = res("R3", "RFLT", "10k", (112, flt[1] - 3))
    p.wire(flt, rflt.pin(2), (126, flt[1]))
    p.junction(rflt.pin(2))
    rail("+3V3", "+3V3", rflt.pin(1))
    p.hlabel("LIGHT_FLT", (126, flt[1]), "output", 0)
    p.nc(aux)
    ctmr = cap("C3", "CTMR", "4.7nF 50V X7R", (74, itmr[1] + 3))
    p.wire(itmr, ctmr.pin(1))
    rilm = res("R1", "RILM", "2.2k", (92, ilm[1] + 3))
    p.wire(ilm, rilm.pin(1))
    cdv = cap("C2", "CDVDT", "4.7nF 50V X7R", (104, dvdt[1] + 3))
    p.wire(dvdt, cdv.pin(1))
    for q in (ctmr, rilm, cdv):
        gnd(q.pin(2))
    gnd(u1.pin(8))

    # ---------------------------------------------------------------- LM3409 (9.2.2): supply, UVLO, EN, IADJ
    u2 = part("UpBox:LM3409", "U2", "U2", "LM3409", (200, 104), 0,
              "Package_SO:HVSSOP-10-1EP_3x3mm_P0.5mm_EP1.83x1.89mm",
              txt={"Reference": (5, 10.5, "left"), "Value": (5, 12, "left")})
    lvin, lvcc, uvlo, len_, iadj = u2.pin(10), u2.pin(9), u2.pin(1), u2.pin(3), u2.pin(2)
    csp, csn, pgate, coff = u2.pin(8), u2.pin(7), u2.pin(6), u2.pin(4)
    cin = [cap(f"C{3 + i}", f"CIN{i}", "4.7uF 50V X7R", (174 - 6 * i, y + 3), fp=C1206) for i in (1, 2)]
    cin[1].place_text("Reference", (160, 82.2), "right")
    cin[1].place_text("Value", (160, 83.8), "right")
    cvcc = cap("C6", "CVCC", "1uF 25V X5R", (lvin[0] + 3, lvin[1] - 2), 90,
               txt={"Reference": (5, -0.8, "left"), "Value": (5, 0.8, "left")})
    ruv2 = res("R9", "RUV2", "47k", (186, uvlo[1] - 7))
    ruv1 = res("R8", "RUV1", "10k", (183, uvlo[1]), 90)
    p.wire(lvin, cvcc.pin(1), (lvin[0], y))
    p.junction(cvcc.pin(1))
    p.wire(lvcc, cvcc.pin(2))
    p.wire((186, y), ruv2.pin(1))
    p.wire(ruv2.pin(2), ruv1.pin(2), uvlo)
    p.junction(ruv1.pin(2))
    gnd(ruv1.pin(1), 270)
    for c in cin:
        gnd(c.pin(2))
    renl = res("R12", "RENL", "100k", (134, len_[1] + 3), txt=LEFT)
    p.hlabel("CC_EN", (126, len_[1]), "input", 180)
    p.wire((126, len_[1]), renl.pin(1), len_)
    p.junction(renl.pin(1))
    gnd(renl.pin(2))
    radj1 = res("R10", "RADJ1", "22k", (158, iadj[1]), 90)
    radj2 = res("R11", "RADJ2", "12k", (168, iadj[1] + 3))
    cadj = cap("C8", "CADJ", "100nF 50V X7R", (176, iadj[1] + 3))
    p.hlabel("LIGHT_SET", (146, iadj[1]), "input", 180)
    p.wire((146, iadj[1]), radj1.pin(1))
    p.wire(radj1.pin(2), radj2.pin(1), cadj.pin(1), iadj)
    p.junction(radj2.pin(1))
    p.junction(cadj.pin(1))
    for q in (radj2, cadj):
        gnd(q.pin(2))
    gnd(u2.pin(5))
    gnd(u2.pin(11))

    # P-FET stage: CSP at LIGHT_VIN, RSNS1 + (RSNS2 ‖ RSNS3) to CSN and Q1's source, catch diode, inductor
    q1 = part("Transistor_FET:AO3401A", "Q1", "Q1", "AO3401A", (220, pgate[1]), 0, SOT23, mirror="x",
              txt={"Reference": (5, -1, "left"), "Value": (5, 1, "left")})
    rs1 = res("R4", "RSNS1", "100mR 1%", (222, y + 4), fp=R0805)
    rs2 = res("R5", "RSNS2", "100mR 1%", (222, y + 12), fp=R0805)
    rs3 = res("R6", "RSNS3", "100mR 1%", (234, y + 12), fp=R0805)
    p.wire(csp, (216, csp[1]), (216, y))
    p.wire((222, y), rs1.pin(1))
    p.wire(rs1.pin(2), rs2.pin(1), rs3.pin(1))
    p.junction(rs2.pin(1))
    p.wire(rs2.pin(2), rs3.pin(2))
    p.wire(rs2.pin(2), q1.pin(2))
    p.junction(rs2.pin(2))
    p.wire(csn, q1.pin(2))
    p.junction(q1.pin(2))
    p.wire(pgate, q1.pin(1))
    sw = (222, 112)
    d1 = part("Diode:SS34", "D1", "D1", "SS34", (222, sw[1] + 3), 270, "Diode_SMD:D_SMA")
    l1 = part("Device:L", "L1", "L1", "15uH 6A", (230, sw[1]), 90, "Inductor_SMD:L_Chilisin_BMRF00101040",
              txt={"Reference": (0, -3.6, None), "Value": (0, -2.2, None)})
    p.wire(q1.pin(3), sw, l1.pin(1))
    p.junction(sw)
    gnd(d1.pin(2))

    # off-time: ROFF from Light+ to COFF, COFF to GND
    coff_c = cap("C7", "COFF", "220pF 50V X7R", (212, 125), txt=LEFT)
    roff = res("R7", "ROFF", "15k", (230, 122), 90)
    p.wire(coff, (212, coff[1]), coff_c.pin(1), roff.pin(1))
    p.junction(coff_c.pin(1))
    gnd(coff_c.pin(2))
    lp = (240, sw[1])                                             # Light+
    p.wire(roff.pin(2), (lp[0], 122), lp)
    p.wire(l1.pin(2), lp)

    # ---------------------------------------------------------------- PWM path: Q2 on LIGHT_VIN, gate divider, Q3
    q2 = part("Transistor_FET:AO3401A", "Q2", "Q2", "AO3401A", (250, 92), 180, SOT23,
              txt={"Reference": (-4, -8, "left"), "Value": (-4, -6.5, "left")})   # justify flips at 180°
    rg1 = res("R13", "RG1", "1k", (256, 89), fp=R1206)
    rg2 = res("R14", "RG2", "2k", (256, 95), fp=R1206)
    q3 = part("Transistor_FET:2N7002", "Q3", "Q3", "2N7002", (258, 102), 0, SOT23, mirror="y",
              txt={"Reference": (2, 6, "right"), "Value": (2, 7.5, "right")})   # flips when mirrored
    rpwm = res("R15", "RPWM", "100k", (268, 105))
    q2s = q2.pin(2)                                               # LIGHT_VIN along the top, to Q2's source and RG1
    p.wire(out, (72, out[1]), (72, y), (80, y))                  # LIGHT_VIN on to the two paths
    p.label("LIGHT_VIN", (80, y))
    p.label("LIGHT_VIN", (150, y), 180)
    p.wire((150, y), cin[1].pin(1), cin[0].pin(1), (186, y), (lvin[0], y), (216, y), (222, y),
           (q2s[0], y), (rg1.pin(1)[0], y), rg1.pin(1))
    for q in (cin[1].pin(1), cin[0].pin(1), (186, y), (lvin[0], y), (216, y), (222, y), (q2s[0], y)):
        p.junction(q)
    p.wire((q2s[0], y), q2s)
    p.wire(q2.pin(1), rg1.pin(2))
    p.junction(rg1.pin(2))
    gnd(q3.pin(2))
    p.wire(q3.pin(1), rpwm.pin(1), (278, q3.pin(1)[1]))
    p.junction(rpwm.pin(1))
    gnd(rpwm.pin(2))
    p.hlabel("LIGHT_PWM", (278, q3.pin(1)[1]), "input", 0)

    # ---------------------------------------------------------------- join at Light+, shunt, INA226 at 0x44, clamp
    rsh = res("R16", "RSH", "25mR 1%", (270, 133), fp="Resistor_SMD:R_2512_6332Metric", txt=LEFT)
    mon = part("Sensor_Energy:INA226", "U3", "U3", "INA226", (284, 128), 0, "Package_SO:MSOP-10_3x3mm_P0.5mm",
               txt={"Reference": (-1, -11, "right"), "Value": (-1, -9.5, "right")})
    inp, inn, vbus, vs = mon.pin(10), mon.pin(9), mon.pin(8), mon.pin(6)
    p.wire(lp, (q2.pin(3)[0], lp[1]), (270, lp[1]), (270, vbus[1]), rsh.pin(1))
    p.wire(q2.pin(3), (q2.pin(3)[0], lp[1]))
    p.junction(lp)
    p.junction((q2.pin(3)[0], lp[1]))
    p.wire(vbus, (270, vbus[1]))
    p.junction((270, vbus[1]))
    p.wire(rsh.pin(1), inp)                                       # IN+ at the eFuse end
    p.junction(rsh.pin(1))
    s2 = rsh.pin(2)
    p.wire(s2, (272, s2[1]), (272, inn[1]), inn)                  # IN- at the load end
    dout = part("Diode:SS34", "D2", "DOUT", "SS34", (290, 145), 270, "Diode_SMD:D_SMA")
    p.wire(s2, (270, 142), dout.pin(1), (304, 142))
    p.junction(s2)
    p.junction(dout.pin(1))
    gnd(dout.pin(2))
    p.hlabel("LIGHT_P", (304, 142), "output", 0)
    cmon = cap("C9", "CMON", "100nF 50V X7R", (vs[0] + 3, 115), 90,
               txt={"Reference": (6, -3.2, "left"), "Value": (6, -1.8, "left")})
    p.wire(vs, (vs[0], 115), (vs[0], 112))
    p.junction((vs[0], 115))
    rail("+3V3", "+3V3", (vs[0], 112))
    gnd(cmon.pin(2), 90)
    gnd(mon.pin(7))
    a1, a0 = mon.pin(1), mon.pin(2)
    p.wire(a1, (308, a1[1]), (308, a1[1] - 2))
    rail("+3V3", "+3V3", (308, a1[1] - 2))
    p.wire(a0, (a0[0] + 2, a0[1]))
    gnd((a0[0] + 2, a0[1]), 90)
    for pin, name in ((4, "I2C_INT_SDA"), (5, "I2C_INT_SCL")):
        a = mon.pin(pin)
        p.wire(a, (304, a[1]))
        p.hlabel(name, (304, a[1]), "bidirectional", 0)
    p.nc(mon.pin(3))
    return p
