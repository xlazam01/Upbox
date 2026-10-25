"""Test fixture: the two-instance Power Output from the tooling spike (#18), ported to schgen.
Not a design: part numbers are fixtures. The real channel sheet comes with #28 under hw/blocks/."""
from schgen import Page, Project

R0402, C0402, C0805 = "Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric", "Capacitor_SMD:C_0805_2012Metric"
FP_MF = "Connector_Molex:Molex_Micro-Fit_3.0_43650-0215_1x02_P3.00mm_Vertical"
FP_HDR = "Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical"
FIX = {"MPN": "fixture", "LCSC": "C0"}

NOTE = """Power Output (one channel), schgen test fixture
Purpose: high-side switch, current sense and 12 V output for one channel (BTS7008-1EPP).
Requirements: SCH-HIE-02
Status: DRAFT
Interface: IN, DEN (in); SENSE, OUT (out); +12V_IN, GND (system rails)
Key refs: BTS7008-1EPP DS Rev 1.11, Fig 37 p50, Table 22 p51"""

ROOT_NOTE = """Root, schgen test fixture
Purpose: connectors and two Power Output instances.
Requirements: SCH-HIE-03
Status: DRAFT
Interface: none (root)
Key refs: ADR 0008"""


def channel():
    p = Page("Power Output", "power_output")
    p.note(NOTE, (10, 8), (112, 12))
    n = {"gnd": 0}

    def res(ref, val, at, rot):
        return p.part("Device:R", ref, val, at, rot, R0402, **FIX)

    def cap(ref, val, at, fp):
        return p.part("Device:C", ref, val, at, 0, fp, **FIX)

    def gnd(at):
        n["gnd"] += 1
        p.part("power:GND", f"#PWR{n['gnd'] + 1}", "GND", at, txt="lib")

    u = p.part("Power_Management:BTS7004-1EPP", "U1", "BTS7008-1EPP", (100, 75), 0,
               "Package_SO:Infineon_PG-TSDSO-14-22",
               txt={"Reference": (-2.5, -5.5, "right"), "Value": (2, 5.5, "left")}, **FIX)
    # inputs (left)
    rin, rden = res("R1", "4.7k", (36, 66), 90), res("R2", "4.7k", (36, 75), 90)
    p.hlabel("IN", (26, 66), "input", 180)
    p.hlabel("DEN", (26, 75), "input", 180)
    p.wire((26, 66), rin.pin(1))
    p.wire(rin.pin(2), (88, 66), (88, 73), u.pin(2))
    p.wire((26, 75), rden.pin(1))
    p.wire(rden.pin(2), u.pin(3))
    # supply (above)
    p.part("power:+12V", "#PWR1", "+12V_IN", (100, 60), txt="lib")
    p.wire((100, 60), (100, 63), u.pin(15))
    cvs, cvg = cap("C1", "100nF 50V X7R", (110, 66), C0805), cap("C2", "47nF 50V X7R", (126, 66), C0805)
    p.wire((100, 63), cvs.pin(1), cvg.pin(1))
    p.junction((100, 63)); p.junction(cvs.pin(1))
    gnd(cvs.pin(2)); gnd(cvg.pin(2))
    # ground pin via RGND; PWR_FLAG because the GND pin is a power input behind a resistor
    rg = res("R3", "47R", (100, 85), 0)
    p.wire(u.pin(1), rg.pin(1)); p.junction(rg.pin(1)); gnd(rg.pin(2))
    p.part("power:PWR_FLAG", "#FLG1", "PWR_FLAG", (96, 82), txt="hide")
    p.wire((100, 82), (96, 82))
    # output (right)
    cout, rpd = cap("C3", "10nF 50V X7R", (116, 78), C0805), res("R4", "47k", (132, 78), 0)
    p.wire(u.pin(8), cout.pin(1), rpd.pin(1), (160, 75))
    p.junction(cout.pin(1)); p.junction(rpd.pin(1))
    gnd(cout.pin(2)); gnd(rpd.pin(2))
    p.hlabel("OUT", (160, 75), "output", 0)
    # sense chain (IS leaves on the left and wraps under the IC)
    ris, rse = res("R5", "4.7k", (92, 94), 90), res("R6", "1.2k", (106, 97), 0)
    dz = p.part("Device:D_Zener", "D1", "3.6V", (116, 97), 270, "Diode_SMD:D_SOD-123", **FIX)
    cse = cap("C4", "220pF 50V C0G", (126, 97), C0402)
    rad = res("R7", "4.7k", (146, 94), 90)
    p.wire(u.pin(4), (84, 77), (84, 94), ris.pin(1))
    p.wire(ris.pin(2), rse.pin(1), dz.pin(1), cse.pin(1), rad.pin(1))
    p.label("IS_F", (119, 94))
    for q in (rse, dz, cse):
        p.junction(q.pin(1))
        gnd(q.pin(2))
    p.wire(rad.pin(2), (162, 94))
    p.hlabel("SENSE", (162, 94), "output", 0)
    for pin in (5, 6, 7, 11):
        p.nc(u.pin(pin))
    return p


def root(ch):
    p = Page("UpBox schgen fixture", "root")
    p.note(ROOT_NOTE, (10, 8), (60, 12))
    pins = [("IN", 2), ("DEN", 4), ("OUT", 2), ("SENSE", 8)]
    sheets = [p.sheet(f"Power_Output_{c}", ch, (80, y), (24, 14), pins, Channel=str(c))
              for c, y in ((1, 30), (2, 80))]

    def conn_text(part, n):
        ys = [part.pin(i)[1] for i in range(1, n + 1)]
        part.place_text("Reference", (part.at[0], min(ys) - 2.5))
        part.place_text("Value", (part.at[0], max(ys) + 2.5))

    gnd_n = iter(range(1, 20))

    def gnd(at):
        p.part("power:GND", f"#PWR{next(gnd_n)}", "GND", at, txt="lib")

    # J4, MCU stand-in: mirrored so the pins face right with pin 1 on top
    j4 = p.part("Connector_Generic:Conn_01x07", "J4", "MCU", (20, 55), 0, FP_HDR, mirror="y", **FIX)
    conn_text(j4, 7)
    for i, net in enumerate(["PO1_IN", "PO1_DEN", "PO1_SENSE", "PO2_IN", "PO2_DEN", "PO2_SENSE", "GND"], 1):
        a = j4.pin(i)
        if net == "GND":
            p.wire(a, (a[0] + 4, a[1]), (a[0] + 4, a[1] + 2))
            gnd((a[0] + 4, a[1] + 2))
        else:
            p.wire(a, (a[0] + 4, a[1]))
            p.label(net, (a[0] + 4, a[1]))
    # J3, input power: +12V_IN on pin 1 above, GND on pin 2 below, a PWR_FLAG on each
    j3 = p.part("Connector_Generic:Conn_01x02", "J3", "12V IN", (20, 110), 0, FP_MF, mirror="y", **FIX)
    conn_text(j3, 2)
    a1, a2 = j3.pin(1), j3.pin(2)
    p.part("power:+12V", f"#PWR{next(gnd_n)}", "+12V_IN", (a1[0] + 4, a1[1] - 3), txt="lib")
    p.wire(a1, (a1[0] + 4, a1[1]), (a1[0] + 4, a1[1] - 3))
    p.wire(a2, (a2[0] + 4, a2[1]), (a2[0] + 4, a2[1] + 2))
    gnd((a2[0] + 4, a2[1] + 2))
    for ref, a in (("#FLG1", a1), ("#FLG2", a2)):
        p.part("power:PWR_FLAG", ref, "PWR_FLAG", (a[0] + 10, a[1]), txt="hide")
        p.wire((a[0] + 4, a[1]), (a[0] + 10, a[1]))
        p.junction((a[0] + 4, a[1]))
    # sheet-pin stubs with local labels; load connectors on OUT
    for c, s in enumerate(sheets, 1):
        for nm in ("IN", "DEN"):
            a = s.pin(nm)
            p.wire(a, (a[0] - 8, a[1]))
            p.label(f"PO{c}_{nm}", (a[0] - 8, a[1]), 180)
        a = s.pin("SENSE")
        p.wire(a, (a[0] + 8, a[1]))
        p.label(f"PO{c}_SENSE", (a[0] + 8, a[1]))
        a = s.pin("OUT")
        j = p.part("Connector_Generic:Conn_01x02", f"J{c}", f"PO{c} load", (a[0] + 28, a[1]), 0, FP_MF, **FIX)
        j.place_text("Reference", (a[0] + 28, a[1] - 2.5))
        j.place_text("Value", (a[0] + 28, a[1] + 5))
        p.wire(a, j.pin(1))
        p.label(f"PO{c}_OUT", (a[0] + 8, a[1]))
        q = j.pin(2)
        p.wire(q, (q[0] - 4, q[1]), (q[0] - 4, q[1] + 2))
        gnd((q[0] - 4, q[1] + 2))
    return p


def project():
    return Project("schgen_fixture", root(channel()))


if __name__ == "__main__":
    import sys
    project().write(sys.argv[1])
