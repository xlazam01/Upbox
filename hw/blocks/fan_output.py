"""Fan Output sheet (REQ-FN): the optional 4-wire fan on the Base Unit. A TPS259470A eFuse switches and protects the
fan's 12 V, a 2N7002 current-limited sink drives the fan PWM pin, and the tach input copies the stepper home input.

Parts and values are DESIGN in hw/calc/fan_output.py (CODES below must match it), part data from hw/parts.toml.
Topology: TPS25947 SLVSFC9C 8.2.2; REQ-FN. Layout: the eFuse on top (+12V_IN in at the left, FAN_VP out at the right),
the PWM sink below it, the tach input at the bottom."""
import pathlib
import tomllib

from schgen import Page

with open(pathlib.Path(__file__).resolve().parent.parent / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]

R0402, C0402, C0805 = ("Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric",
                       "Capacitor_SMD:C_0805_2012Metric")
C1206 = "Capacitor_SMD:C_1206_3216Metric"

# role -> LCSC, as in DESIGN of hw/calc/fan_output.py
CODES = {"U1": "C3662799", "CIN": "C307331", "RILMA": "C25900", "RILMB": "C25867", "CDVDT": "C1538", "CTMR": "C1538",
         "REN": "C25741", "RFLT": "C25744", "COUT": "C29823", "DOUT": "C8598",
         "RPU": "C25744", "Q1": "C8545", "RS": "C25104",
         "RTPU": "C25744", "RTS": "C25744", "DT": "C19077442", "CT": "C15195"}

NOTE = """Fan Output
Purpose: optional 4-wire fan (#83): TPS259470A eFuse on the fan's 12 V (0.45-0.62 A, RILM R2 + R3 = 6.2k, firmware latches it off through EN on FLT, off at power-up), 2N7002 open-drain PWM sink current-limited by R7 330R (survives 12 V on the pin), tach input with pull-up, series resistor, 6.2 V zener and filter.
Requirements: FN-01, FN-02, FN-03, FN-04, FN-05, FN-06, FN-07, FN-09, FN-10 (docs/requirements/REQ-FN-fan-output.md)
Status: REVIEW
Interface: FAN_EN, FAN_PWM, FAN_TACH_CONN (in); FAN_FLT, FAN_TACH, FAN_VP, FAN_PWM_CONN (out); +12V_IN, +3V3, GND (system rails)
Key refs: TPS25947 SLVSFC9C 8.2.2, 6.5 ILIM row 6.65 kΩ; Intel 4-wire PWM fan spec rev 1.3; values and checks hw/calc/fan_output.py; deviations in REQ-FN
Package exceptions: C4 (COUT 1206, 4.7 µF 50 V: keeps ≥ 1 µF at the rail's DC bias, #172)
Symbol stand-in: D1 is the stock SS14 symbol (same pins: K 1, A 2) valued B5819W.
Project symbol: UpBox:TPS259470L for U1 (as Stepper Supply). Project footprint: UpBox:Texas_RPW0010A_VQFN-HR-10_2x2mm_P0.5mm.
Open: PWM duty is inverted (FAN_PWM high = fan PWM pin low); 2N7002 ratings from the listing (REQ-FN open point 1); ESD on the fan cable to align with #81."""

FUNCTION = """An optional 4-wire PC fan for cooling the box (#83): switched 12 V, PWM speed control and tach readback.

NORMAL OPERATION
- FAN_EN turns on the fan's 12 V through an eFuse. The fan is off at power-up, and while the expander is in reset.
- FAN_PWM runs at 21–28 kHz into the fan's PWM pin through an open-drain sink. The duty is inverted: FAN_PWM high pulls the fan's PWM pin low.
- The tach input reads the fan's open-collector pulses, for fans up to 12 000 rpm.
- Firmware keeps the fan off unless "fan fitted" is set. By default it ramps the duty from 40 °C to 100 % at 48 °C, and runs at full speed on a stepper driver overtemperature prewarning.

FAULTS AND HOW THE BLOCK REACTS
- Overload or short: the eFuse limits at 0.45–0.62 A and reports on FAN_FLT; firmware latches it off through EN on FLT. Firmware restarts it at most three times, then reports the fan failed.
- Stalled fan: tach below 10 % of nominal for 2 s raises an alarm.
- A miswired cable with 12 V on any fan pin is survived indefinitely, and the MCU pins stay protected."""


def lcsc(code):
    return {"MPN": PARTS[code]["mpn"], "LCSC": code}


def build():
    p = Page("Fan Output", "fan_output", paper="A3")
    p.note(NOTE, (12, 10), (300, 18))
    pwr = iter(range(1, 99))

    def rail(lib, value, at, rot=0):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, rot, txt="lib")

    def gnd(at, rot=0):
        rail("GND", "GND", at, rot)

    def part(lib, ref, role, val, at, rot=0, fp=None, **kw):
        return p.part(lib, ref, val, at, rot, fp, Role=role, **lcsc(CODES[role]), **kw)

    def res(ref, role, val, at, rot=0, **kw):
        return part("Device:R", ref, role, val, at, rot, R0402, **kw)

    def cap(ref, role, val, at, fp=C0402, **kw):
        return part("Device:C", ref, role, val, at, 0, fp, **kw)

    # ---------------------------------------------------------------- eFuse
    u = part("UpBox:TPS259470L", "U1", "U1", "TPS259470A", (150, 100), 0,
             "UpBox:Texas_RPW0010A_VQFN-HR-10_2x2mm_P0.5mm",
             txt={"Reference": (-6, -7.5, "left"), "Value": (3, 12, "left")})
    vin, en, ovlo, out = u.pin(5), u.pin(1), u.pin(2), u.pin(6)
    flt, aux, dvdt, ilm, itmr = u.pin(4), u.pin(3), u.pin(7), u.pin(9), u.pin(10)

    cin = cap("C1", "CIN", "100nF 50V X7R", (122, 83), C0402)
    p.wire(vin, (138, vin[1]), (138, 80), cin.pin(1), (110, 80))
    p.junction(cin.pin(1))
    rail("+12V", "+12V_IN", (110, 80))
    gnd(cin.pin(2))

    # EN with the 100 kΩ pull-down (off while the expander is in reset); OVLO to GND
    ren = res("R4", "REN", "100k", (120, en[1] + 3))
    p.hlabel("FAN_EN", (110, en[1]), "input", 180)
    p.wire((110, en[1]), ren.pin(1), en)
    p.junction(ren.pin(1))
    gnd(ren.pin(2))
    p.wire(ovlo, (136, ovlo[1]))
    gnd((136, ovlo[1]))

    # output: FAN_VP to connector pin 2, with COUT and the B5819W clamp
    cout = cap("C4", "COUT", "4.7uF 50V X7R", (190, 83), C1206)  # SLVSFC9C 8.3.1: > 1 µF at OUT (#172)
    dout = part("Diode:SS14", "D1", "DOUT", "B5819W", (212, 83), 270, "Diode_SMD:D_SOD-123",
                txt={"Reference": (2, -1, "left"), "Value": (2, 1, "left")})
    p.wire(out, (162, out[1]), (162, 80), cout.pin(1), dout.pin(1), (230, 80))
    for q in (cout, dout):
        p.junction(q.pin(1))
        gnd(q.pin(2))
    p.hlabel("FAN_VP", (230, 80), "output", 0)

    # FLT open drain with its pull-up; AUXOFF unused
    rflt = res("R5", "RFLT", "10k", (222, flt[1] - 3))
    p.wire(flt, rflt.pin(2), (230, flt[1]))
    p.junction(rflt.pin(2))
    rail("+3V3", "+3V3", rflt.pin(1))
    p.hlabel("FAN_FLT", (230, flt[1]), "output", 0)
    p.nc(aux)

    # ITIMER, ILM (two resistors in series), DVDT: each taken right, then down to GND
    ctmr = cap("C3", "CTMR", "4.7nF 50V X7R", (164, itmr[1] + 3))
    p.wire(itmr, ctmr.pin(1))
    ra = res("R2", "RILMA", "4.7k", (182, ilm[1] + 3))
    rb = res("R3", "RILMB", "1.5k", (182, ilm[1] + 9))
    p.wire(ilm, ra.pin(1))
    p.wire(ra.pin(2), rb.pin(1))
    cdv = cap("C2", "CDVDT", "4.7nF 50V X7R", (206, dvdt[1] + 3))
    p.wire(dvdt, cdv.pin(1))
    for q in (ctmr, rb, cdv):
        gnd(q.pin(2))
    gnd(u.pin(8))

    # ---------------------------------------------------------------- PWM sink: 2N7002, current set by RS
    yp = 140
    rpu = res("R6", "RPU", "10k", (122, yp - 3))
    q1 = part("Transistor_FET:2N7002", "Q1", "Q1", "2N7002", (134, yp), 0, "Package_TO_SOT_SMD:SOT-23",
              txt={"Reference": (5, -1, "left"), "Value": (5, 1, "left")})
    rs = res("R7", "RS", "330R", (136, yp + 7))
    p.hlabel("FAN_PWM", (110, yp), "input", 180)
    p.wire((110, yp), rpu.pin(2), q1.pin(1))
    p.junction(rpu.pin(2))
    rail("+3V3", "+3V3", rpu.pin(1))
    p.wire(q1.pin(3), (136, yp - 8), (160, yp - 8))
    p.hlabel("FAN_PWM_CONN", (160, yp - 8), "output", 0)
    p.wire(q1.pin(2), rs.pin(1))
    gnd(rs.pin(2))

    # ---------------------------------------------------------------- tach input (connector side left)
    yt = 170
    rtpu = res("R8", "RTPU", "10k", (130, yt - 3))
    rts = res("R9", "RTS", "10k", (140, yt), 90, txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
    dt = part("Device:D_Zener", "D2", "DT", "6.2V", (150, yt + 3), 270, "Diode_SMD:D_SOD-323")
    ct = cap("C5", "CT", "10nF 50V X7R", (162, yt + 3))
    p.hlabel("FAN_TACH_CONN", (110, yt), "input", 180)
    p.wire((110, yt), rtpu.pin(2), rts.pin(1))
    p.junction(rtpu.pin(2))
    rail("+3V3", "+3V3", rtpu.pin(1))
    p.wire(rts.pin(2), dt.pin(1), ct.pin(1), (180, yt))
    for q in (dt, ct):
        p.junction(q.pin(1))
        gnd(q.pin(2))
    p.hlabel("FAN_TACH", (180, yt), "output", 0)
    p.sides(FUNCTION)
    return p
