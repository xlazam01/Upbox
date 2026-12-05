"""Stepper Supply sheet (REQ-ST): one TPS259470A eFuse per board that switches and protects the motor rail VMOT.

Parts and values are SUPPLY in hw/calc/stepper.py (CODES below must match it), part data from hw/parts.toml. The
board decides the current limit: Base Unit 2 x 1.5 kΩ (750 Ω, 4 A), Extension Module 2 x 3.3 kΩ (1.65 kΩ, 2 A), each
a separate sheet file. Topology: TPS25947 SLVSFC9C 8.2.2; REQ-ST. Layout: +12V_IN in at the top left, VMOT out at
the top right, EN with its pull-down left, FLT with its pull-up and the timing parts right."""
import pathlib
import tomllib

from schgen import Page

with open(pathlib.Path(__file__).resolve().parent.parent / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]

R0402, C0402, C0805 = ("Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric",
                       "Capacitor_SMD:C_0805_2012Metric")

# role -> LCSC, as in SUPPLY of hw/calc/stepper.py; RILM per board (ILIM_EXT_R for the Extension Module)
CODES = {"U1": "C3662799", "CIN": "C307331", "CEO": "C29823", "CDVDT": "C1538", "CTMR": "C1538", "REN": "C25741", "RFLT": "C25744"}
RILM = {"Base": ("C25867", "1.5k", "4 A"), "Ext": ("C25890", "3.3k", "2 A")}

FUNCTION = """The switched motor supply VMOT for this board's stepper drivers.

NORMAL OPERATION
- EN turns on VMOT from +12V_IN through an eFuse. It is off at power-up and while its driver (the expander or an MCU pin) is in reset.
- At turn-on it charges the drivers' bulk capacitors without current-limiting, and VMOT is up within 200 ms.
- The current limit rides through a motor start.

FAULTS AND HOW THE BLOCK REACTS
- Overload or jammed motor: the eFuse limits the current and reports on FLT (open drain); firmware latches it off through EN on FLT within 10 ms.
- Input overvoltage is handled by the Input Protection, not here."""


def lcsc(code):
    return {"MPN": PARTS[code]["mpn"], "LCSC": code}


def note(board):
    code, val, amps = RILM[board]
    return f"""Stepper Supply ({'Base Unit' if board == 'Base' else 'Extension Module'})
Purpose: TPS259470A eFuse for this board's motor rail VMOT: {amps} limit (R2 ‖ R3 = 2 × {val}), off at power-up (EN pull-down), firmware latches it off through EN on FLT (auto-retry part), FLT open drain with pull-up; OVLO to GND (input OV is REQ-IP's).
Requirements: ST-01, ST-08, ST-09, ST-10, ST-11 (docs/requirements/REQ-ST-stepper.md)
Status: REVIEW
Interface: EN (in); FLT, VMOT (out); +12V_IN, +3V3, GND (system rails)
Key refs: TPS25947 SLVSFC9C 8.2.2, Table 8-1 ILM rows; values and checks hw/calc/stepper.py; deviations in REQ-ST (approved on PR #58)
Package exceptions: C4 (CEO 1206, 4.7 µF 50 V, >= 1 µF at OUT under DC bias, #172)
Project symbol: UpBox:TPS259470L for U1: no stock symbol (TPS2596xx is another package and pinout).
Project footprint: UpBox:Texas_RPW0010A_VQFN-HR-10_2x2mm_P0.5mm, drawn from the SLVSFC9C p73 land pattern (no stock RPW footprint; RPU differs).
Open: check the RPW footprint against the drawing before fab; AUXOFF unused; JLCPCB assembly of the VQFN-HR to confirm."""


def build(board="Base"):
    stem = "stepper_supply" if board == "Base" else "stepper_supply_ext"
    p = Page(f"Stepper Supply ({board})", stem, paper="A3")
    p.note(note(board), (12, 10), (300, 18))
    pwr = iter(range(1, 99))

    def rail(lib, value, at, rot=0):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, rot, txt="lib")

    def gnd(at, rot=0):
        rail("GND", "GND", at, rot)

    def part(lib, ref, role, val, at, rot=0, fp=None, code=None, **kw):
        return p.part(lib, ref, val, at, rot, fp, Role=role, **lcsc(code or CODES[role]), **kw)

    def res(ref, role, val, at, code=None, **kw):
        return part("Device:R", ref, role, val, at, 0, R0402, code, **kw)

    def cap(ref, role, val, at, fp=C0402, **kw):
        return part("Device:C", ref, role, val, at, 0, fp, **kw)

    u = part("UpBox:TPS259470L", "U1", "U1", "TPS259470A", (150, 100), 0,
             "UpBox:Texas_RPW0010A_VQFN-HR-10_2x2mm_P0.5mm",
             txt={"Reference": (-6, -7.5, "left"), "Value": (3, 12, "left")})
    vin, en, ovlo, out = u.pin(5), u.pin(1), u.pin(2), u.pin(6)
    flt, aux, dvdt, ilm, itmr = u.pin(4), u.pin(3), u.pin(7), u.pin(9), u.pin(10)

    # input: +12V_IN with CIN at the IN pin
    cin = cap("C1", "CIN", "100nF 50V X7R", (122, 83), C0402)
    p.wire(vin, (138, vin[1]), (138, 80), cin.pin(1), (110, 80))
    p.junction(cin.pin(1))
    rail("+12V", "+12V_IN", (110, 80))
    gnd(cin.pin(2))

    # EN with the 100 kΩ pull-down (off at power-up and while the driver is in reset); OVLO to GND
    ren = res("R4", "REN", "100k", (120, en[1] + 3))
    p.hlabel("EN", (110, en[1]), "input", 180)
    p.wire((110, en[1]), ren.pin(1), en)
    p.junction(ren.pin(1))
    gnd(ren.pin(2))
    p.wire(ovlo, (136, ovlo[1]))
    gnd((136, ovlo[1]))

    # output: VMOT to the channels
    ceo = cap("C4", "CEO", "4.7uF 50V X7R", (190, 83), "Capacitor_SMD:C_1206_3216Metric")  # #172: >= 1 uF (8.4.1)
    p.wire(out, (162, out[1]), (162, 80), ceo.pin(1), (230, 80))
    p.junction(ceo.pin(1))
    gnd(ceo.pin(2))
    p.hlabel("VMOT", (230, 80), "output", 0)

    # FLT open drain with its pull-up; AUXOFF unused
    rflt = res("R5", "RFLT", "10k", (214, flt[1] - 3))
    p.wire(flt, rflt.pin(2), (230, flt[1]))
    p.junction(rflt.pin(2))
    rail("+3V3", "+3V3", rflt.pin(1))
    p.hlabel("FLT", (230, flt[1]), "output", 0)
    p.nc(aux)

    # ITIMER, ILM (two resistors in parallel), DVDT: each taken right, then down to GND
    ctmr = cap("C3", "CTMR", "4.7nF 50V X7R", (164, itmr[1] + 3))
    p.wire(itmr, ctmr.pin(1))
    code, val, _ = RILM[board]
    ra = res("R2", "RILMA", val, (182, ilm[1] + 3), code)
    rb = res("R3", "RILMB", val, (194, ilm[1] + 3), code)
    p.wire(ilm, ra.pin(1), rb.pin(1))
    p.junction(ra.pin(1))
    cdv = cap("C2", "CDVDT", "4.7nF 50V X7R", (206, dvdt[1] + 3))
    p.wire(dvdt, cdv.pin(1))
    for q in (ctmr, ra, rb, cdv):
        gnd(q.pin(2))
    gnd(u.pin(8))
    # bring-up test pads (#175): bare copper, no BOM line, placed by board.toml
    tp = p.part("Connector:TestPoint", "TP1", "VMOT", (110, 140), 0, "TestPoint:TestPoint_Pad_D1.5mm", Role="TPVMOT",
                txt={"Reference": (2, -5, "left"), "Value": (2, -3.4, "left")})
    tp.in_bom = False
    p.wire(tp.pin(1), (110, 144))
    p.label("VMOT", (110, 144))
    tp = p.part("Connector:TestPoint", "TP2", "FLT", (126, 140), 0, "TestPoint:TestPoint_Pad_D1.0mm", Role="TPFLT",
                txt={"Reference": (2, -5, "left"), "Value": (2, -3.4, "left")})
    tp.in_bom = False
    p.wire(tp.pin(1), (126, 144))
    p.label("FLT", (126, 144))
    tp = p.part("Connector:TestPoint", "TP3", "GND", (142, 140), 0, "TestPoint:TestPoint_Pad_D1.5mm", Role="TPGND",
                txt={"Reference": (2, -5, "left"), "Value": (2, -3.4, "left")})
    tp.in_bom = False
    gnd(tp.pin(1))
    p.sides(FUNCTION)
    return p
