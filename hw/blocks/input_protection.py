"""Input Protection sheet (REQ-IP): the Base Unit's 12 V input stage, one instance on the root.

Parts and values are DESIGN in hw/calc/input_protection.py (CODES below must match it), part data from hw/parts.toml. Topology: LM74800-Q1
SNOSD95C Figure 10-1 p19 (common drain), LM5069 SNVS452G Figure 27 p17 with the Option B UVLO/OVLO dividers p23. Layout:
the power path runs left to right on one line (VIN_RAW, input TVS, ideal-diode FET, OV cut-off FET, +12V_TAP, shunt,
hot-swap FET, +12V_IN), the controllers sit under their FETs, the INA226 above the shunt, the dividers and the latch
below the rail."""
import pathlib
import tomllib

from schgen import Page

with open(pathlib.Path(__file__).resolve().parent.parent / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]

R0402, C0402, C0805 = ("Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric",
                       "Capacitor_SMD:C_0805_2012Metric")
C0603 = "Capacitor_SMD:C_0603_1608Metric"
D2PAK7, MSOP10 = "Package_TO_SOT_SMD:TO-263-7_TabPin4", "Package_SO:MSOP-10_3x3mm_P0.5mm"

NOTE = """Input Protection
Purpose: 12 V input stage of the Base Unit: SMCJ20CA input TVS, LM74800-Q1 ideal diode (reverse polarity, reverse current) and OV cut-off on back-to-back FETs (#123), SMCJ16A TVS, LM5069-2 hot-swap with UVLO/OVLO window, power limit and fault timer, MCU-held UVLO latch, INA226 and LM5069 sensing R1, one of two 5 mΩ shunts in parallel (2.5 mΩ, R17 halves the current density; the INA226 is calibrated and temperature-corrected in firmware).
Requirements: IP-01, IP-02, IP-03, IP-04, IP-05, IP-06, IP-07, IP-08, IP-09, IP-10, IP-11, IP-12, IP-13, IP-15, IP-16, IP-17, IP-18, IP-19 (docs/requirements/REQ-IP-input-protection.md)
Status: REVIEW
Interface: VIN_RAW, HSWAP_UVLO_LATCH (in); +12V_TAP, HSWAP_PGD, INA_ALERT (out); I2C_INT_SDA, I2C_INT_SCL (bidir, INA226 at 0x40); +12V_IN, +3V3, GND (system rails, +12V_IN driven here)
Key refs: LM74800-Q1 SNOSD95C Fig 10-1 p19; LM5069 SNVS452G Fig 27 p17, Option B p23; values and checks hw/calc/input_protection.py; deviations in REQ-IP (approved on PR #55 and #123)
Package exceptions: Q1, Q2, Q4 (D2PAK-7 power FETs), R1, R17 (2512 shunts, 3 W), C7 (470 µF electrolytic, PB-09), C5 (CTIMER 470 nF 50 V 0805, the Basic part shared with CCAP, #151)
Bulk capacitors: C7 (CBULK, +12V_IN bulk for PB-09), C9, C10, C11 (CRET, +12V_IN plane to GND where signals change layer)
Project symbols: UpBox:Q_NMOS_D2PAK7 for Q1, Q2, Q4: no stock symbol has the Infineon D2PAK-7 pinout (G 1, D 4 and tab, S 2 3 5 6 7). UpBox:LM74800 for U1: no stock symbol. Project footprint: UpBox:Texas_DRR0012E_WSON-12-1EP_3x3mm_P0.5mm_EP1.3x2.5mm for U1 (#153).
Open: shunt Kelvin traces by pad layout (2-terminal part); QRP, QOV and QHS tabs need the thermal path; U1 exposed pad (RTN) stays unconnected; CBULK (10.2 mm) stays outside the Extension Module area."""

FUNCTION = """Takes the 12 V supply from the XT60 and gives the box its protected rail +12V_IN, which feeds every 12 V block, and +12V_TAP for the logic power block (a tap ahead of the current limit).

NORMAL OPERATION
- Accepts 11–15 V at up to 15 A.
- On plug-in the hot-swap brings the rail up with limited inrush. The Host Output is already on and starts with the rail, including a Host with up to 2.2 mF of input capacitance.
- HSWAP_PGD goes high once the rail is up.
- The INA226 measures the input current (±1 % from 3 to 15 A, ±30 mA below 3 A, no calibration) and the input voltage ahead of the hot-swap, so the input can be read while the stage is off.
- With every output off the stage draws less than 20 mA.

FAULTS AND HOW THE BLOCK REACTS
- Reversed input: no current flows, nothing is damaged.
- Input collapses or is shorted: reverse current is blocked within 1 µs.
- Undervoltage: the hardware disconnects at 9.5–10.2 V and reconnects at or below 11.0 V. Firmware applies the exact levels through the latch.
- Overvoltage: never trips at or below 14.7 V (a full LiFePO4 is fine), cuts off above about 15.2–16.7 V and reconnects at or above 13.8 V.
- Sustained 20 V: survived indefinitely with the outputs off. Above 20 V the input TVS fails short and the fuse in the supply cable clears it.
- Overcurrent: firmware warns at 11 A and above 11.5 A for 2 s latches the stage off through HSWAP_UVLO_LATCH until the Host clears it. The hardware current limit above 15 A is the backstop.
- Short on the rail: the power limit and the fault timer keep the hot-swap FET inside its safe operating area, also in endless retry with the MCU down.
- MCU unpowered: the stage still runs and retries on its own.
- ESD: IEC 61000-4-2 level 4 on the input connector.

NOT IN THIS BLOCK
- No fuse in the box: the supply cable must be fused (20 A at the battery)."""


def lcsc(code):
    return {"MPN": PARTS[code]["mpn"], "LCSC": code}


# role -> LCSC, as in DESIGN of hw/calc/input_protection.py
CODES = {"DTVSIN": "C94463", "URP": "C3215600", "QRP": "C500543", "QOV": "C500543", "CIN": "C49678", "CVS": "C307331",
         "CCAP": "C13967", "RSVT1": "C25794", "RSVT2": "C25867", "RSVB1": "C25879", "RSVB2": "C25879", "CCATH": "C307331",
         "DTVS": "C310019", "RSHUNT": "C2903482", "RSHUNT2": "C2903482", "UHS": "C2653582", "QHS": "C3289286", "CHS": "C307331",
         "RPWR": "C25792", "CTIMER": "C13967", "RUV1": "C25756", "RUV2": "C25905", "ROV1": "C25768",
         "ROV2": "C4109", "ROV3": "C25879", "QLATCH": "C8545", "RLATCH": "C25900", "RPGD": "C25744",
         "RALERT": "C25744", "UMON": "C49851", "CMON": "C1525", "CBULK": "C976030", "CRET": "C307331"}


def code(role):
    return CODES[role]


def build():
    p = Page("Input Protection", "input_protection", paper="A3")
    p.note(NOTE, (12, 10), (300, 18))
    pwr, flg = iter(range(1, 99)), iter(range(1, 99))

    def rail(lib, value, at):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, txt="lib")

    def gnd(at):
        rail("GND", "GND", at)

    def flag(at):
        p.part("power:PWR_FLAG", f"#FLG{next(flg)}", "PWR_FLAG", at, txt="hide")

    def res(ref, role, val, at, rot=0, fp=R0402, **kw):
        return p.part("Device:R", ref, val, at, rot, fp, Role=role, **lcsc(code(role)), **kw)

    def cap(ref, role, val, at, fp, **kw):
        return p.part("Device:C", ref, val, at, 0, fp, Role=role, **lcsc(code(role)), **kw)

    y = 100  # the power path

    # ---------------------------------------------------------------- input TVS, ideal diode and OV cut-off (Fig 10-1)
    p.hlabel("VIN_RAW", (16, y), "input", 180)
    dtvsin = p.part("Diode:1.5SMCxxCA", "D2", "SMCJ20CA", (26, y + 3), 270, "Diode_SMD:D_SMC", Role="DTVSIN",
                    **lcsc(code("DTVSIN")))
    cin = cap("C1", "CIN", "100nF 50V X7R", (39, y + 3), C0805,
              txt={"Reference": (2, 0, "left"), "Value": (0, 8, None)})
    qrp = p.part("UpBox:Q_NMOS_D2PAK7", "Q1", PARTS[code("QRP")]["mpn"], (52, y + 2), 90, D2PAK7, mirror="y",
                 txt={"Reference": (-1, -5, "left"), "Value": (1, -5, "right")}, Role="QRP", **lcsc(code("QRP")))
    qov = p.part("UpBox:Q_NMOS_D2PAK7", "Q4", PARTS[code("QOV")]["mpn"], (78, y + 2), 90, D2PAK7,
                 txt={"Reference": (-1, -5, "right"), "Value": (1, -5, "left")}, Role="QOV", **lcsc(code("QOV")))
    urp = p.part("UpBox:LM74800", "U1", "LM74800-Q1", (75, y + 32), 0,
                 "UpBox:Texas_DRR0012E_WSON-12-1EP_3x3mm_P0.5mm_EP1.3x2.5mm",  # #153: TI land pattern, EP floating
                 txt={"Reference": (12, 8, "left"), "Value": (12, 9.5, "left")}, Role="URP", **lcsc(code("URP")))
    dgate, anode, vsns, en, sw, ovp = (urp.pin(n) for n in (1, 2, 3, 6, 4, 5))
    cath, vs, cp, hgate, out = (urp.pin(n) for n in (12, 10, 11, 8, 9))
    p.wire((16, y), (20, y), dtvsin.pin(1), cin.pin(1), qrp.pin(2))
    for q in ((20, y), dtvsin.pin(1), cin.pin(1)):
        p.junction(q)
    for q in (dtvsin, cin):
        gnd(q.pin(2))
    # A, VSNS and EN/UVLO on the input side: A senses the anode, VSNS feeds the OV ladder, EN/UVLO keeps it always on
    p.wire(anode, (20, anode[1]), (20, y))
    p.wire(vsns, (61, vsns[1]))
    p.wire(en, (61, en[1]), (61, anode[1]))
    p.junction((61, anode[1]))
    p.junction((61, vsns[1]))
    p.wire(dgate, (63, dgate[1]), (63, y + 8), (52, y + 8), qrp.pin(1))
    # common drain: QRP and QOV drains, C and VS, CVS to GND, CCAP from CAP to VS
    cvs = cap("C8", "CVS", "100nF 50V X7R", (70, y + 17), C0402)
    ccap = p.part("Device:C", "C2", "470nF 50V X7R", (90, cp[1]), 90, C0805, Role="CCAP",
                  txt={"Reference": (0, 2.4, None), "Value": (0, 4, None)}, **lcsc(code("CCAP")))
    p.wire(qrp.pin(4), (66, y), qov.pin(4))
    p.junction((66, y))
    p.wire((66, y), (66, y + 14), cvs.pin(1), (88, y + 14), (88, vs[1]))
    p.junction(cvs.pin(1))
    gnd(cvs.pin(2))
    p.wire(cath, (88, cath[1]))
    p.junction((88, cath[1]))
    p.wire(vs, (88, vs[1]), (ccap.pin(2)[0], vs[1]), ccap.pin(2))
    p.junction((88, vs[1]))
    p.wire(cp, ccap.pin(1))
    p.wire(hgate, (96, hgate[1]), (96, y + 10), (78, y + 10), qov.pin(1))
    p.wire(out, (100, out[1]), (100, y))
    gnd(urp.pin(7))
    p.nc(urp.pin(13))                                             # exposed pad RTN: floating (SNOSD95C p3)
    # OV ladder from SW: RSVT1 + RSVT2 over RSVB1 + RSVB2, the OV pin at the middle
    rsvt1 = res("R13", "RSVT1", "51k", (50, sw[1] + 3))
    rsvt2 = res("R14", "RSVT2", "1.5k", (50, sw[1] + 9))
    res("R15", "RSVB1", "2.2k", (50, sw[1] + 15))                # pins meet RSVT2 and RSVB2 end to end
    rsvb2 = res("R16", "RSVB2", "2.2k", (50, sw[1] + 21))
    p.wire(sw, rsvt1.pin(1))
    p.wire(ovp, (58, ovp[1]), (58, rsvt2.pin(2)[1]), rsvt2.pin(2))
    p.junction(rsvt2.pin(2))
    gnd(rsvb2.pin(2))

    # ---------------------------------------------------------------- +12V_TAP: TVS, cathode cap, tap label
    dtvs = p.part("Diode:1.5SMCxxA", "D1", "SMCJ16A", (104, y + 3), 270, "Diode_SMD:D_SMC", Role="DTVS",
                  **lcsc(code("DTVS")))
    ccath = cap("C3", "CCATH", "100nF 50V X7R", (114, y + 3), C0402,
                txt={"Reference": (2, 0, "left"), "Value": (0, 8, None)})
    for q in (dtvs, ccath):
        gnd(q.pin(2))
    p.wire((120, y), (120, y - 8), (126, y - 8))
    p.wire((120, y - 8), (120, y - 12))
    p.junction((120, y - 8))
    flag((120, y - 12))                                           # rail switched here by the OV cut-off FET
    p.hlabel("+12V_TAP", (126, y - 8), "output", 0)

    # ---------------------------------------------------------------- shunt and INA226 (Kelvin to its pins)
    rsh = res("R1", "RSHUNT", "5mR 1%", (168, y), 90, "Resistor_SMD:R_2512_6332Metric",
              txt={"Reference": (0, 2.4, None), "Value": (0, 4, None)})
    # R17 in parallel with R1 (2026-11-28): only R1 is sensed (Kelvin), R17 carries its share of the current
    rsh2 = res("R17", "RSHUNT2", "5mR 1%", (168, y + 8), 90, "Resistor_SMD:R_2512_6332Metric",
               txt={"Reference": (0, 2.4, None), "Value": (0, 4, None)})
    mon = p.part("Sensor_Energy:INA226", "U3", "INA226", (190, 70), 0, MSOP10,
                 txt={"Reference": (3, -12, "left"), "Value": (3, -10.5, "left")}, Role="UMON", **lcsc(code("UMON")))
    cmon = cap("C6", "CMON", "100nF 16V X7R", (200, 57), C0402)
    s1, s2 = rsh.pin(1), rsh.pin(2)
    p.wire(s1, (s1[0], 72), mon.pin(10))                          # IN+ at the input end
    p.wire(s2, (s2[0], 74), mon.pin(9))                           # IN- at the load end
    vbus = mon.pin(8)
    p.wire(vbus, (158, vbus[1]), (158, y))                        # VBUS before the hot-swap (IP-10)
    p.junction((158, y))
    vs = mon.pin(6)
    p.wire(vs, (vs[0], 54), (vs[0], 52))
    rail("+3V3", "+3V3", (vs[0], 52))
    p.wire((vs[0], 54), cmon.pin(1))
    p.junction((vs[0], 54))
    gnd(cmon.pin(2))
    gnd(mon.pin(7))
    a1, a0 = mon.pin(1), mon.pin(2)                               # address 0x40: A0 = A1 = GND
    p.wire(a1, (206, a1[1]))
    p.wire(a0, (202, a0[1]), (202, a1[1]))
    p.junction((202, a1[1]))
    gnd((206, a1[1]))
    for pin, name in ((4, "I2C_INT_SDA"), (5, "I2C_INT_SCL")):
        a = mon.pin(pin)
        p.wire(a, (222, a[1]))
        p.hlabel(name, (222, a[1]), "bidirectional", 0)
    ralert = res("R12", "RALERT", "10k", (212, 83))
    al = mon.pin(3)
    p.wire(al, (204, al[1]), (204, 86), ralert.pin(2), (222, 86))
    p.junction(ralert.pin(2))
    rail("+3V3", "+3V3", ralert.pin(1))
    p.hlabel("INA_ALERT", (222, 86), "output", 0)

    # ---------------------------------------------------------------- hot-swap FET and LM5069 (Fig 27)
    qhs = p.part("UpBox:Q_NMOS_D2PAK7", "Q2", PARTS[code("QHS")]["mpn"], (180, y + 2), 90, D2PAK7,
                 txt={"Reference": (-1, -5, "right"), "Value": (1, -5, "left")}, Role="QHS", **lcsc(code("QHS")))
    uhs = p.part("Power_Management:LM5069MM-2", "U2", "LM5069-2", (178, y + 25), 0, MSOP10,
                 txt={"Reference": (3, 11, "left"), "Value": (3, 12.5, "left")}, Role="UHS", **lcsc(code("UHS")))
    chs = cap("C4", "CHS", "100nF 50V X7R", (156, y + 13), C0402)
    p.wire(qov.pin(2), (100, y), (104, y), (114, y), (120, y), (125, y), (145, y), (158, y), (160, y), s1)
    for x in (100, 104, 114, 120, 125, 145, 160):
        p.junction((x, y))
    p.junction(s1)
    p.wire(s2, qhs.pin(4))
    p.junction(s2)
    a1, a2 = rsh2.pin(1), rsh2.pin(2)                             # tap the line two grid steps outside R1's pins
    p.wire(a1, (a1[0] - 2, a1[1]), (s1[0] - 2, s1[1]))
    p.junction((s1[0] - 2, s1[1]))
    p.wire(a2, (a2[0] + 2, a2[1]), (s2[0] + 2, s2[1]))
    p.junction((s2[0] + 2, s2[1]))
    vin, sense, hgate, out = uhs.pin(2), uhs.pin(1), uhs.pin(10), uhs.pin(9)
    p.wire(vin, (vin[0], y + 10), (160, y + 10), (160, y))
    p.wire((160, y + 10), chs.pin(1))
    p.junction((160, y + 10))
    gnd(chs.pin(2))
    p.wire(sense, qhs.pin(4))
    p.junction(qhs.pin(4))
    p.wire(hgate, qhs.pin(1))
    p.wire(out, qhs.pin(2))
    gnd(uhs.pin(5))

    # +12V_IN: bulk capacitor, PWR_FLAG (rail switched here), system rail
    cbulk = p.part("Device:C_Polarized", "C7", "470uF 35V", (200, y + 3), 0, "Capacitor_SMD:CP_Elec_10x10",
                   Role="CBULK", **lcsc(code("CBULK")))
    p.wire(qhs.pin(2), cbulk.pin(1), (207, y), (214, y))
    p.junction(qhs.pin(2))
    p.junction(cbulk.pin(1))
    p.wire((207, y), (207, y - 4))
    p.junction((207, y))
    flag((207, y - 4))
    gnd(cbulk.pin(2))
    rail("+12V", "+12V_IN", (214, y))
    # return-path capacitors between the +12V_IN plane (L3) and GND, placed at the MCU and the USB corner where
    # B.Cu signals change layer (review 2026-11-29, 1.7)
    for i in range(3):
        cr = cap(f"C{9 + i}", "CRET", "100nF 50V X7R", (250 + 18 * i, y + 3), C0402)
        rail("+12V", "+12V_IN", cr.pin(1))
        gnd(cr.pin(2))

    # PGD pull-up, power limit, fault timer
    pgd, pw, tmr = uhs.pin(8), uhs.pin(7), uhs.pin(6)
    ctimer = cap("C5", "CTIMER", "470nF 50V X7R", (192, tmr[1] + 3), C0805)
    rpwr = res("R10", "RPWR", "47k", (210, pw[1] + 3))
    rpgd = res("R11", "RPGD", "10k", (222, pgd[1] - 3))
    p.wire(tmr, ctimer.pin(1))
    p.wire(pw, rpwr.pin(1))
    p.wire(pgd, rpgd.pin(2), (236, pgd[1]))
    p.junction(rpgd.pin(2))
    rail("+3V3", "+3V3", rpgd.pin(1))
    for q in (ctimer, rpwr):
        gnd(q.pin(2))
    p.hlabel("HSWAP_PGD", (236, pgd[1]), "output", 0)

    # ---------------------------------------------------------------- OVLO divider (Option B): ROV1 over ROV2 + ROV3
    ov = uhs.pin(4)
    rov1 = res("R6", "ROV1", "22k", (145, y + 7))
    rov2 = res("R7", "ROV2", "2k", (145, ov[1] + 3))
    rov3 = res("R8", "ROV3", "2.2k", (145, ov[1] + 9))
    p.wire((145, y), rov1.pin(1))
    p.wire(rov1.pin(2), (145, ov[1]), ov)
    p.junction((145, ov[1]))
    gnd(rov3.pin(2))

    # ---------------------------------------------------------------- UVLO divider and the MCU-held latch
    uv = uhs.pin(3)
    ruv1 = res("R2", "RUV1", "15k", (125, y + 7))
    ruv2 = res("R3", "RUV2", "5.1k", (115, y + 23))
    ly = y + 16  # the latch sits below the LM74800 (#123)
    qlat = p.part("Transistor_FET:2N7002", "Q3", "2N7002", (106, ly + 36), 0, "Package_TO_SOT_SMD:SOT-23",
                  txt={"Reference": (5, -1, "left"), "Value": (5, 1, "left")}, Role="QLATCH", **lcsc(code("QLATCH")))
    rlat = res("R4", "RLATCH", "4.7k", (96, ly + 39))
    p.wire((125, y), ruv1.pin(1))
    p.wire(ruv1.pin(2), (125, y + 20), (125, ly + 32), (125, ly + 45), (165, ly + 45), (165, uv[1]), uv)
    p.wire((125, y + 20), ruv2.pin(1))
    p.wire((125, ly + 32), qlat.pin(3))
    for q in ((125, y + 20), (125, ly + 32)):
        p.junction(q)
    gnd(ruv2.pin(2))
    gnd(qlat.pin(2))
    p.hlabel("HSWAP_UVLO_LATCH", (86, ly + 36), "input", 180)
    p.wire((86, ly + 36), rlat.pin(1), qlat.pin(1))
    p.junction(rlat.pin(1))
    gnd(rlat.pin(2))
    # bring-up test pads (#175): bare copper, no BOM line, placed by board.toml
    tp = p.part("Connector:TestPoint", "TP1", "VIN_RAW", (40, 185), 0, "TestPoint:TestPoint_Pad_D1.5mm", Role="TPVIN",
                txt={"Reference": (2, -5, "left"), "Value": (2, -3.4, "left")})
    tp.in_bom = False
    p.wire(tp.pin(1), (40, 189))
    p.label("VIN_RAW", (40, 189))
    tp = p.part("Connector:TestPoint", "TP2", "+12V_TAP", (56, 185), 0, "TestPoint:TestPoint_Pad_D1.5mm", Role="TPTAP",
                txt={"Reference": (2, -5, "left"), "Value": (2, -3.4, "left")})
    tp.in_bom = False
    p.wire(tp.pin(1), (56, 189))
    p.label("+12V_TAP", (56, 189))
    tp = p.part("Connector:TestPoint", "TP3", "+12V_IN", (72, 185), 0, "TestPoint:TestPoint_Pad_D1.5mm", Role="TPIN",
                txt={"Reference": (2, -5, "left"), "Value": (2, -3.4, "left")})
    tp.in_bom = False
    p.wire(tp.pin(1), (tp.pin(1)[0], tp.pin(1)[1] + 4))
    p.part("power:+12V", "#PWR98", "+12V_IN", (tp.pin(1)[0], tp.pin(1)[1] + 4), 180, txt="lib")
    tp = p.part("Connector:TestPoint", "TP4", "GND", (88, 185), 0, "TestPoint:TestPoint_Pad_D1.5mm", Role="TPGND",
                txt={"Reference": (2, -5, "left"), "Value": (2, -3.4, "left")})
    tp.in_bom = False
    gnd(tp.pin(1))
    tp = p.part("Connector:TestPoint", "TP5", "HSWAP_PGD", (104, 185), 0, "TestPoint:TestPoint_Pad_D1.0mm", Role="TPPGD",
                txt={"Reference": (2, -5, "left"), "Value": (2, -3.4, "left")})
    tp.in_bom = False
    p.wire(tp.pin(1), (104, 189))
    p.label("HSWAP_PGD", (104, 189))
    tp = p.part("Connector:TestPoint", "TP6", "INA_ALERT", (120, 185), 0, "TestPoint:TestPoint_Pad_D1.0mm", Role="TPALERT",
                txt={"Reference": (2, -5, "left"), "Value": (2, -3.4, "left")})
    tp.in_bom = False
    p.wire(tp.pin(1), (120, 189))
    p.label("INA_ALERT", (120, 189))
    p.sides(FUNCTION)
    return p
