"""Per-block code: one Power Output channel (BTS7008-1EPP). Placement is explicit, 50 mil grid units."""
from helpers import Page

R0402, C0805, C0402 = "Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0805_2012Metric", "Capacitor_SMD:C_0402_1005Metric"

NOTE = """Power Output (one channel)
Purpose: high-side switch, current sense and 12 V output for one channel (BTS7008-1EPP).
Requirements: REQ-TBD
Status: DRAFT
Interface: IN, DEN (in); SENSE, OUT (out); +12V_IN, GND (system rails)
Key refs: BTS7008-1EPP DS Rev 1.11, Fig 37 p50, Table 22 p51"""


def build(project):
    p = Page("Power Output", "power_output", project, offset=(0, -10))
    p.note(NOTE, (10, 20), (112, 12))

    def res(ref, role, val, lcsc, at, rot):
        return p.part("Device:R", ref, val, at, rot, R0402, MPN="TBD", LCSC=lcsc, Role=role)

    def cap(ref, role, val, lcsc, at, fp):
        return p.part("Device:C", ref, val, at, 0, fp, MPN="TBD", LCSC=lcsc, Role=role)

    gnd_n = [1]

    def gnd(at):
        gnd_n[0] += 1
        p.part("power:GND", f"#PWR{gnd_n[0]:02d}", "GND", at, txt=None)

    U = p.part("UpBox_Parts:BTS7008-1EPP", "U1", "BTS7008-1EPP", (100, 75), 0, "Package_SO:Infineon_PG-TSDSO-14-22",
               txt={"Reference": (-2.5, -5.5, "right"), "Value": (2, 5.5, "left")},
               MPN="BTS7008-1EPP", LCSC="C534828")
    # ---- inputs (left)
    rin = res("R1", "RIN", "4.7k", "C25900", (36, 66), 90)
    rden = res("R2", "RDEN", "4.7k", "C25900", (36, 75), 90)
    p.hlabel("IN", (26, 66), "input", 180)
    p.hlabel("DEN", (26, 75), "input", 180)
    p.wire((26, 66), rin.pin(1)); p.wire(rin.pin(2), (88, 66), (88, 73), U.pin(2))
    p.wire((26, 75), rden.pin(1)); p.wire(rden.pin(2), U.pin(3))
    # ---- supply (above)
    p.part("power:+12V", "#PWR01", "+12V_IN", (100, 60), txt=None)
    p.wire((100, 60), (100, 63), U.pin(15))
    cvs = cap("C1", "CVS", "100nF 50V X7R", "C49678", (110, 66), C0805)
    cvg = cap("C2", "CVSGND", "47nF 50V X7R", "TBD", (126, 66), C0805)
    p.wire((100, 63), cvs.pin(1), cvg.pin(1)); p.junction((100, 63)); p.junction(cvs.pin(1))
    gnd(cvs.pin(2)); gnd(cvg.pin(2))
    # ---- ground pin via RGND (PWR_FLAG: the GND pin is a power input behind a resistor)
    rg = res("R3", "RGND", "47R", "C25118", (100, 85), 0)
    p.wire(U.pin(1), rg.pin(1)); p.junction(rg.pin(1)); gnd(rg.pin(2))
    p.part("power:PWR_FLAG", "#FLG01", "PWR_FLAG", (96, 82), txt="flag")
    p.wire((100, 82), (96, 82))
    # ---- output (right)
    cout = cap("C3", "COUT", "10nF 50V X7R", "TBD", (116, 78), C0805)
    rpd = res("R4", "RPD", "47k", "C25792", (132, 78), 0)
    p.wire(U.pin(8), cout.pin(1), rpd.pin(1), (160, 75))
    p.junction(cout.pin(1)); p.junction(rpd.pin(1))
    gnd(cout.pin(2)); gnd(rpd.pin(2))
    p.hlabel("OUT", (160, 75), "output", 0)
    # ---- sense chain (below, IS leaves on the left and wraps under the IC)
    ris = res("R5", "RIS_PROT", "4.7k", "C25900", (92, 94), 90)
    rse = res("R6", "RSENSE", "1.2k", "C25862", (106, 97), 0)
    dz = p.part("Device:D_Zener", "D1", "3.6V", (116, 97), 270, "Diode_SMD:D_SOD-123", MPN="TBD", LCSC="TBD", Role="DZ1")
    cse = cap("C4", "CSENSE", "220pF 50V C0G", "TBD", (126, 97), C0402)
    rad = res("R7", "RADC", "4.7k", "C25900", (146, 94), 90)
    p.wire(U.pin(4), (84, 77), (84, 94), ris.pin(1))
    p.wire(ris.pin(2), rse.pin(1), dz.pin(1), cse.pin(1), rad.pin(1))
    p.label("IS_F", (119, 94))
    for q in (rse, dz, cse):
        p.junction(q.pin(1))
    for q in (rse, dz, cse):
        gnd(q.pin(2))
    p.wire(rad.pin(2), (162, 94))
    p.hlabel("SENSE", (162, 94), "output", 0)
    # ---- no-connect flags on the four n.c. pins
    for n in (5, 6, 7, 11):
        p.nc(U.pin(n))
    return p
