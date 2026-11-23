"""Light Output sheet (REQ-FP, ADR 0013): the Flat Panel's LED current sink on pin 3, on the Base Unit.

Parts and values are LIGHT in hw/calc/flat_panel.py (CODES below must match it), part data from hw/parts.toml.
Topology: the op-amp / NPN / shunt current sink (TLV333 SBOS751, BCP56 BCP56T1/D); REQ-FP. The LED panel's anode sits on
pin 2 (Servo Rail sheet), its cathode comes back on pin 3 into Q4's collector. Layout: the setpoint from LIGHT_SET at
the left into the amplifier, the amplifier powered from LIGHT_EN, its output to Q4's base, the collector up to pin 3
(LIGHT_K) with the ESD clamp and the pin 3 sense divider to PA2, the emitter down to the shunt with the feedback."""
import pathlib
import tomllib

from schgen import Page

with open(pathlib.Path(__file__).resolve().parent.parent / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]

R0402, R1206 = "Resistor_SMD:R_0402_1005Metric", "Resistor_SMD:R_1206_3216Metric"
C0402, C0805 = "Capacitor_SMD:C_0402_1005Metric", "Capacitor_SMD:C_0805_2012Metric"

NOTE = """Light Output (LED sink, ADR 0013)
Purpose: low-side linear current sink for the Flat Panel's LED panel on pin 3, 0-150 mA: TLV333 zero-drift amplifier, BCP56-16 NPN, 1 Ω shunt. The setpoint comes from PA4 (DAC, or filtered PWM on a G0B0) through a 100 k / 4.7 k divider with 470 nF. LIGHT_EN from the expander powers the amplifier through 100 Ω and 100 nF, so the sink is off while the expander is in reset or the line is low. The pin 3 voltage goes to PA2 through 100 k / 15 k for the firmware power cap (0.6 W) and short detection. PESD24VS1UL on pin 3 at the connector. The panel's anode is on pin 2 (Servo Rail sheet); 5 V panels get a buck in the cover.
Requirements: FP-01, FP-07, FP-08, FP-10, FP-11, FP-14, FP-15, FP-16, FP-17 (docs/requirements/REQ-FP-flat-panel.md)
Status: REVIEW
Interface: LIGHT_EN, LIGHT_SET (in); LIGHT_VSENSE (out); LIGHT_K (bidir); GND (system rail)
Key refs: TLV333 SBOS751 7.7; BCP56 BCP56T1/D Rev 16; values and checks hw/calc/flat_panel.py; deviations in REQ-FP (ADR 0013)
Package exceptions: R16 (RS 1206 for the shunt power), R24 (RSUP 100 Ω, the Basic part is 1206), C11 (CSET 470 nF, the Basic part is 0805), Q4 (SOT-223 with collector copper for the heat)
Symbol stand-in: U3 is the stock MCP6001-OT symbol (same SOT-23-5 pins: 1 OUT, 2 V-, 3 +IN, 4 -IN, 5 V+) valued TLV333; D3 is the stock PESD5V0S1UL symbol valued PESD24VS1UL.
Open: Q4 needs about 300 mm² of collector copper on F.Cu and B.Cu (REQ-FP open point 1); D3 next to the Flat Panel connector at layout."""

# role -> LCSC, as in LIGHT of hw/calc/flat_panel.py
CODES = {"UA": "C473369", "CDEC": "C307331", "REN": "C25741", "RSUP": "C17901", "Q1": "C16602", "RS": "C17928", "RB": "C25117",
         "RF": "C11702", "CF": "C15195", "RSET1": "C25741", "RSET2": "C25900", "CSET": "C13967",
         "RVS1": "C25741", "RVS2": "C25756", "CVS": "C307331", "DSK": "C477994"}

FUNCTION = """The Light Output for the Flat Panel: a constant current of 0-150 mA through the LED panel, sunk on pin 3.

NORMAL OPERATION
- The panel's anode is on pin 2 (+12 V, Servo Rail sheet); its cathode returns on pin 3 into this sink.
- LIGHT_SET from PA4 (DAC, or filtered PWM on a G0B0) sets the current: full scale 140-160 mA, accurate to 5 % at 1 mA.
- LIGHT_EN powers the amplifier. While the expander is in reset or LIGHT_EN is low the sink is off.
- The MCU reads the pin 3 voltage on PA2 (LIGHT_VSENSE) and limits the current to 0.6 W in the sink.

FAULTS AND HOW THE BLOCK REACTS
- Panel or cable shorted (pin 3 at the rail): firmware sees it on PA2 and turns LIGHT_EN off within 10 ms.
- A 3 V panel wired to 12 V without its cover buck: the power cap lowers the current (about 55 mA at 13.8 V).
- Firmware hang: the watchdog resets the MCU and the expander, LIGHT_EN drops and the DAC goes high-Z.
- ESD of IEC 61000-4-2 level 4 on pin 3: the clamp at the connector, below the transistor's VCEO.

NOT IN THIS BLOCK
- The LED supply: pin 2 from the shared eFuse on the Servo Rail sheet. No PWM dimming (ADR 0013)."""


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

    side = {"Reference": (0, -2.4, None), "Value": (0, 2.4, None)}

    # ---------------------------------------------------------------- amplifier (stand-in symbol, SOT-23-5 DBV pins)
    ua = part("Amplifier_Operational:MCP6001-OT", "U3", "UA", "TLV333", (110, 110), 0, "Package_TO_SOT_SMD:SOT-23-5",
              txt={"Reference": (4, -6, "left"), "Value": (4, -4.5, "left")})
    out, vin_p, vin_n, vp, vn = ua.pin(1), ua.pin(3), ua.pin(4), ua.pin(5), ua.pin(2)

    # setpoint: LIGHT_SET -> RSET1 -> node with RSET2 and CSET to GND -> +IN
    ys = vin_p[1]
    rset1 = res("R19", "RSET1", "100k", (60, ys), 90, txt=side)
    p.hlabel("LIGHT_SET", (40, ys), "input", 180)
    p.wire((40, ys), rset1.pin(1))
    rset2 = res("R20", "RSET2", "4.7k", (72, ys + 6))
    cset = cap("C11", "CSET", "470nF 50V X7R", (82, ys + 6), fp=C0805)
    p.wire(rset1.pin(2), (72, ys), (82, ys), vin_p)
    for q in (rset2, cset):
        p.junction((q.pin(1)[0], ys))
        p.wire((q.pin(1)[0], ys), q.pin(1))
        gnd(q.pin(2))

    # supply: LIGHT_EN (expander line) powers the amplifier; REN holds it off in reset; CDEC at the pin
    yv = vp[1] - 16
    p.hlabel("LIGHT_EN", (40, yv), "input", 180)
    ren = res("R23", "REN", "100k", (56, yv + 6))
    cdec = cap("C13", "CDEC", "100nF 50V X7R", (92, yv + 6), txt={"Reference": (-2, -0.8, "right"), "Value": (-2, 0.8, "right")})
    rsup = res("R24", "RSUP", "100R", (74, yv), 90, fp=R1206, txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
    p.wire((40, yv), (56, yv), rsup.pin(1))
    p.wire(rsup.pin(2), (92, yv), (vp[0], yv), vp)                 # RSUP + CDEC filter the expander line into V+
    for q in (ren, cdec):
        p.junction((q.pin(1)[0], yv))
        p.wire((q.pin(1)[0], yv), q.pin(1))
        gnd(q.pin(2))
    gnd(vn)
    p.wire((84, yv), (84, yv - 4))                                 # UA's supply node, fed through RSUP
    p.part("power:PWR_FLAG", "#FLG1", "PWR_FLAG", (84, yv - 4), txt="hide")
    p.junction((84, yv))

    # output -> RB -> Q4 base; CF from the output back to -IN
    rb = res("R17", "RB", "470R", (out[0] + 12, out[1]), 90, txt=side)
    p.wire(out, (out[0] + 4, out[1]), rb.pin(1))
    q = part("Transistor_BJT:BCP56", "Q4", "Q1", "BCP56-16", (rb.pin(2)[0] + 10, out[1]), 0,
             "Package_TO_SOT_SMD:SOT-223-3_TabPin2", txt={"Reference": (5, -1, "left"), "Value": (5, 1, "left")})
    base, coll, emit = q.pin(1), q.pin(2), q.pin(3)
    p.wire(q.pin(4), (q.pin(4)[0], coll[1]), coll)                 # the tab is the collector
    p.junction(coll)
    p.wire(rb.pin(2), (base[0], rb.pin(2)[1]), base)

    # feedback: -IN -> node A; A -> CF -> output; A -> RF -> emitter; emitter -> RS -> GND
    a = (vin_n[0] - 4, vin_n[1])
    p.wire(vin_n, a)
    y1, y2 = vin_n[1] + 10, vin_n[1] + 20
    cf = cap("C10", "CF", "10nF 50V X7R", (a[0] + 14, y1), 90, txt=side)
    p.wire(a, (a[0], y1), cf.pin(1))
    p.wire(cf.pin(2), (out[0] + 4, y1), (out[0] + 4, out[1]))
    p.junction((out[0] + 4, out[1]))
    p.junction((a[0], y1))
    rf = res("R18", "RF", "1k", (a[0] + 30, y2), 90, txt=side)
    p.wire((a[0], y1), (a[0], y2), rf.pin(1))
    rs = res("R16", "RS", "1R 1%", (emit[0], y2 + 6), fp=R1206, txt={"Reference": (2, -0.8, "left"), "Value": (2, 0.8, "left")})
    p.wire(rf.pin(2), (emit[0], y2))
    p.wire(emit, (emit[0], y2), rs.pin(1))
    p.junction((emit[0], y2))
    gnd(rs.pin(2))

    # collector: up to pin 3 (LIGHT_K), the ESD clamp at the connector, the pin 3 sense divider to PA2
    yk = 80
    dsk = part("Diode:PESD5V0S1UL", "D3", "DSK", "PESD24VS1UL", (220, yk + 3), 270, "Diode_SMD:D_SOD-882")
    p.wire(coll, (coll[0], yk), (170, yk), dsk.pin(1), (240, yk))
    p.junction(dsk.pin(1))
    gnd(dsk.pin(2))
    p.hlabel("LIGHT_K", (240, yk), "bidirectional", 0)
    yb = yk - 16
    rvs1 = res("R21", "RVS1", "100k", (180, yb), 90, txt=side)
    rvs2 = res("R22", "RVS2", "15k", (190, yb + 6))
    cvs = cap("C12", "CVS", "100nF 50V X7R", (200, yb + 6))
    p.wire((170, yk), (170, yb), rvs1.pin(1))
    p.junction((170, yk))
    p.wire(rvs1.pin(2), (190, yb), (200, yb), (214, yb))
    for c in (rvs2, cvs):
        p.junction((c.pin(1)[0], yb))
        p.wire((c.pin(1)[0], yb), c.pin(1))
        gnd(c.pin(2))
    p.hlabel("LIGHT_VSENSE", (214, yb), "output", 0)
    p.sides(FUNCTION)
    return p
