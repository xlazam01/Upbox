"""Power Output channel sheet (REQ-PO): one BTS7008-1EPP channel, instantiated once per output.

Values come from hw/calc/power_output.py, parts from hw/parts.toml. Topology: BTS7008-1EPP datasheet Rev 1.11,
Figure 37 p50. Layout: inputs left, OUT right, +12V_IN above, sense chain wrapped under the switch (its IS pin
is on the left of the stock symbol)."""
import pathlib
import tomllib

from schgen import Page

with open(pathlib.Path(__file__).resolve().parent.parent / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]

R0402, C0402, C0805 = ("Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric",
                       "Capacitor_SMD:C_0805_2012Metric")

NOTE = """Power Output (one channel)
Purpose: switched, current-sensed 12 V output for one Power Output: BTS7008-1EPP high-side switch (BTS7004-1EPP fits unchanged), latch-off on overload, no retry.
Requirements: PO-01, PO-02, PO-03, PO-04, PO-05, PO-06, PO-07, PO-08, PO-09, PO-10, PO-11, PO-12, PO-13 (docs/requirements/REQ-PO-power-output.md)
Status: REVIEW
Interface: IN, DEN, IN_BIAS (in); SENSE, OUT (out); +12V_IN, GND (system rails)
Key refs: BTS7008-1EPP DS Rev 1.11 Fig 37 p50, Table 22 p51; values and checks hw/calc/power_output.py
Deviations from Table 22: RSENSE 1.5k (Basic, ADC resolution), RIS_PROT 470R (RSENSE power at fault), DZ1 3.3V (3.3 V ADC), RBIAS added (power-up default via IN_BIAS).
Open: exposed pad is VS (12 V), the thermal interface to the housing must insulate; MCU-side values are assumptions until #36/#37."""

FUNCTION = """One switched, current-sensed 12 V output. The same sheet serves every Power Output: the 6 A ones and the 3 A ones.

NORMAL OPERATION
- The MCU switches OUT through IN. With the MCU pin floating, IN_BIAS sets the state at power-up: GND keeps the channel off, +3V3 turns it on (the Host Output, so the Host boots with the box).
- SENSE gives a current proportional to the load, from 0 to 9 A, read by the MCU ADC. DEN enables the sense output; one MCU pin drives the DEN of every channel on a board.
- Carries 6 A continuously at 50 °C ambient, or 3 A of PWM at 100 Hz.

FAULTS AND HOW THE BLOCK REACTS
- Overload or short on OUT: the switch turns off and stays off until firmware resets it. No automatic retry.
- A latched fault drives SENSE above anything a real load can give, so firmware can tell a fault from a load.
- Firmware also trips the output on SENSE: fast at 1.5 × its rating for 10 ms, slow at 1.1 × for 2 s.
- Input transients up to the input TVS clamp, and an ESD strike of IEC 61000-4-2 level 4 on OUT.

SECOND SOURCE
- The BTS7004-1EPP fits the same footprint with the same parts; only a firmware constant changes."""


def lcsc(code):
    return {"MPN": PARTS[code]["mpn"], "LCSC": code}


def build():
    p = Page("Power Output", "power_output")
    p.note(NOTE, (12, 10), (176, 12))
    pwr = iter(range(1, 99))

    def gnd(at):
        p.part("power:GND", f"#PWR{next(pwr)}", "GND", at, txt="lib")

    def v12(at):
        p.part("power:+12V", f"#PWR{next(pwr)}", "+12V_IN", at, txt="lib")

    def res(ref, role, val, code, at, rot):
        return p.part("Device:R", ref, val, at, rot, R0402, Role=role, **lcsc(code))

    def cap(ref, role, val, code, at, fp):
        return p.part("Device:C", ref, val, at, 0, fp, Role=role, **lcsc(code))

    # switch: stock BTS7004-1EPP symbol, same pins and package as the BTS7008-1EPP (SCH-PRT-01 option 2)
    u = p.part("Power_Management:BTS7004-1EPP", "U1", "BTS7008-1EPP", (110, 70), 0,
               "Package_SO:Infineon_PG-TSDSO-14-22",
               txt={"Reference": (-2.5, -5.5, "right"), "Value": (2, 5.5, "left")}, Role="U1", **lcsc("C534828"))

    # inputs: IN through RIN, power-up bias RBIAS to IN_BIAS on the MCU side, DEN through its own RDEN (PO-08)
    p.hlabel("IN_BIAS", (30, 54), "input", 180)
    p.hlabel("IN", (30, 60), "input", 180)
    p.hlabel("DEN", (30, 70), "input", 180)
    rbias = res("R3", "RBIAS", "4.7k", "C25900", (60, 57), 0)
    rin = res("R1", "RIN", "4.7k", "C25900", (90, 60), 90)
    rden = res("R2", "RDEN", "4.7k", "C25900", (90, 70), 90)
    p.wire((30, 54), rbias.pin(1))
    p.wire((30, 60), rbias.pin(2), rin.pin(1))
    p.junction(rbias.pin(2))
    p.wire(rin.pin(2), (100, 60), (100, 68), u.pin(2))
    p.wire((30, 70), rden.pin(1))
    p.wire(rden.pin(2), u.pin(3))

    # supply: +12V_IN to VS with CVS to GND (Fig 37)
    v12((110, 50))
    cvs = cap("C1", "CVS", "100nF 50V X7R", "C307331", (122, 57), C0402)
    p.wire((110, 50), (110, 54), u.pin(15))
    p.wire((110, 54), cvs.pin(1))
    p.junction((110, 54))
    gnd(cvs.pin(2))

    # device ground: GND pin through RGND; CVSGND from +12V_IN to the device ground (Fig 37);
    # PWR_FLAG because the GND pin is a power input fed only through RGND
    rgnd = res("R4", "RGND", "47R", "C25118", (110, 87), 0)
    cvsg = cap("C2", "CVSGND", "47nF 50V X7R", "C53134", (128, 81), C0805)
    p.wire(u.pin(1), rgnd.pin(1))
    p.wire(rgnd.pin(1), (128, 84), (144, 84))
    p.junction((110, 84))
    p.junction((128, 84))
    p.part("power:PWR_FLAG", "#FLG1", "PWR_FLAG", (144, 84), txt="hide")
    gnd(rgnd.pin(2))
    v12(cvsg.pin(1))

    # output: COUT and RPD on OUT (Fig 37)
    cout = cap("C3", "COUT", "10nF 50V X7R", "C15195", (146, 73), C0402)
    rpd = res("R5", "RPD", "47k", "C25792", (162, 73), 0)
    p.wire(u.pin(8), cout.pin(1), rpd.pin(1), (190, 70))
    p.junction(cout.pin(1))
    p.junction(rpd.pin(1))
    gnd(cout.pin(2))
    gnd(rpd.pin(2))
    p.hlabel("OUT", (190, 70), "output", 0)

    # sense chain (Fig 37): IS -> RSENSE to GND -> RIS_PROT -> DZ1 clamp -> RADC -> CSENSE at the ADC end
    rs = res("R6", "RSENSE", "1.5k", "C25867", (104, 103), 0)
    rp = res("R7", "RIS_PROT", "470R", "C25117", (114, 100), 90)
    dz = p.part("Device:D_Zener", "D1", "3.3V", (124, 103), 270, "Diode_SMD:D_SOD-323", Role="DZ1",
                **lcsc("C19077437"))
    rad = res("R8", "RADC", "4.7k", "C25900", (134, 100), 90)
    cse = cap("C4", "CSENSE", "220pF 50V X7R", "C1530", (144, 103), C0402)
    p.wire(u.pin(4), (98, 72), (98, 100), rs.pin(1), rp.pin(1))
    p.wire(rp.pin(2), dz.pin(1), rad.pin(1))
    p.wire(rad.pin(2), cse.pin(1), (170, 100))
    for q in (rs, dz, cse):
        p.junction(q.pin(1))
        gnd(q.pin(2))
    p.hlabel("SENSE", (170, 100), "output", 0)
    p.sides(FUNCTION)
    return p
