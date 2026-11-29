"""Logic Power sheet (REQ-LP): the 3.3 V supply and the USB-C interface protection of the Base Unit, one instance.

Parts and values are DESIGN in hw/calc/logic_power.py (CODES below must match it), part data from hw/parts.toml.
Topology: TPS560430 SLVSE22B Figure 18 and Table 1 p15; REQ-LP. Layout: the 12 V tap runs along the top into the
BUCK_IN bus, the USB VBUS path below it joins the same bus through the AO3401A, the buck and its output to the right;
USB data, CC and shield at the bottom left."""
import pathlib
import tomllib

from schgen import Page

with open(pathlib.Path(__file__).resolve().parent.parent / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]

R0402, C0402, C0805 = ("Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric",
                       "Capacitor_SMD:C_0805_2012Metric")
F1206 = "Fuse:Fuse_1206_3216Metric"

NOTE = """Logic Power
Purpose: 3.3 V logic rail for both boards from the 12 V tap (RTAP, FTAP, M7) or, with no 12 V, from USB VBUS (USBLC6-2SC6, 500 mA PTC, AO3401A switch held off by +12V_TAP, its VGS clamped by an 8.2 V zener); TPS560430X buck; VBUS sense; USB-C sink CC pull-downs and shield RC.
Requirements: LP-01, LP-02, LP-03, LP-05, LP-06, LP-07, LP-08, LP-09, LP-10, LP-11, LP-12, LP-13, LP-14, LP-15, LP-16 (docs/requirements/REQ-LP-logic-power.md)
Status: REVIEW
Interface: +12V_TAP, VBUS_CONN, SHIELD (in); VBUS_SENSE (out); CC1, CC2, DP_CONN, DM_CONN, USB_DP, USB_DM (bidir); +3V3, GND (system rails, +3V3 driven here)
Key refs: TPS560430 SLVSE22B Fig 18 and Table 1 p15; values and checks hw/calc/logic_power.py; deviations in REQ-LP (approved on PR #56)
Package exceptions: R1 (RTAP 1206, tap-short pulse), L1 (11.6 x 10 mm inductor, the Servo Rail and Light Output part, #152)
Bulk capacitors: C5 (COUT, buck output on +3V3)
Symbol: U2 uses the stock LMR50410 symbol renamed TPS560430X (SOT-23-6, same pins: CB 1, GND 2, FB 3, EN 4, VIN 5, SW 6); D1 uses the stock SS14 symbol renamed M7 (SMA, K 1, A 2).
Open: USB data pairs route as 90 Ω differential at layout; U1 sits next to the receptacle."""

# role -> LCSC, as in DESIGN of hw/calc/logic_power.py
CODES = {"RTAP": "C17928", "FTAP": "C45157", "DTAP": "C95872", "UESD": "C7519", "CVBUS": "C1525", "FUSB": "C75464", "QUSB": "C15127",
         "RQG": "C25744", "DQG": "C22395557", "RCC1": "C25905", "RCC2": "C25905", "RSH": "C26083", "CSH": "C1538", "RCS": "C26083", "CCS": "C307331", "CVB": "C1525",
         "RVB1": "C25779", "RVB2": "C25794", "UBUCK": "C524782", "CIN1": "C377773", "CIN2": "C307331", "CBOOT": "C1525",
         "LBUCK": "C285792", "COUT": "C45783", "RFBT": "C25794", "RFBB": "C25768"}

FUNCTION = """Makes the 3.3 V logic rail +3V3 for both boards, and takes the USB-C connection to the Host.

NORMAL OPERATION
- With 12 V present, a buck converter makes +3V3 (3.22–3.42 V) from +12V_TAP, through its own fuse.
- With 12 V absent but USB attached, the same buck runs from VBUS (down to 4.40 V), so the MCU, sensors and settings work over USB alone. A switch connects VBUS only when 12 V is absent.
- With 12 V present the box draws less than 0.1 mA from the Host's VBUS.
- VBUS_SENSE tells the MCU that a Host is attached.
- USB-C: a sink with Rd on both CC pins, ESD protection on the data lines, and a filtered shield.

FAULTS AND HOW THE BLOCK REACTS
- Short on the 12 V tap: the tap fuse opens.
- Overload from USB: a PTC limits the VBUS current.
- No Host attached: VBUS is held below 0.8 V, as USB Type-C requires.
- 12 V hot-plugged with USB attached: the VBUS switch stays within its gate rating."""


def lcsc(code):
    return {"MPN": PARTS[code]["mpn"], "LCSC": code}


def build():
    p = Page("Logic Power", "logic_power", paper="A3")
    p.note(NOTE, (12, 10), (300, 18))
    pwr, flg = iter(range(1, 99)), iter(range(1, 99))

    def rail(lib, value, at):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, txt="lib")

    def gnd(at):
        rail("GND", "GND", at)

    def flag(at):
        p.part("power:PWR_FLAG", f"#FLG{next(flg)}", "PWR_FLAG", at, txt="hide")

    def part(lib, ref, role, val, at, rot=0, fp=None, **kw):
        return p.part(lib, ref, val, at, rot, fp, Role=role, **lcsc(CODES[role]), **kw)

    def res(ref, role, val, at, rot=0, fp=R0402, **kw):
        return part("Device:R", ref, role, val, at, rot, fp, **kw)

    def cap(ref, role, val, at, fp, **kw):
        return part("Device:C", ref, role, val, at, 0, fp, **kw)

    yt, yv, bus = 60, 100, 84  # 12 V tap line, VBUS line, BUCK_IN bus

    # ---------------------------------------------------------------- 12 V tap: RTAP, FTAP, M7 into BUCK_IN
    p.hlabel("+12V_TAP", (20, yt), "input", 180)
    rtap = res("R1", "RTAP", "1R", (32, yt), 90, "Resistor_SMD:R_1206_3216Metric")
    ftap = part("Device:Fuse", "F1", "FTAP", "1A 63V", (44, yt), 90, F1206,
                txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
    dtap = part("Diode:SS14", "D1", "DTAP", "M7", (56, yt), 180, "Diode_SMD:D_SMA",
                txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
    p.wire((20, yt), (24, yt), rtap.pin(1))
    p.junction((24, yt))
    p.wire(rtap.pin(2), ftap.pin(1))
    p.wire(ftap.pin(2), dtap.pin(2))                              # M7 anode on the fuse side
    p.wire(dtap.pin(1), (bus, yt), (bus, 70), (bus, yv))
    p.wire((bus, yt), (bus, yt - 4))
    p.junction((bus, yt))
    flag((bus, yt - 4))                                           # BUCK_IN is fed through passives only

    # ---------------------------------------------------------------- VBUS: ESD clamp, sense divider, PTC, P-FET switch
    p.hlabel("VBUS_CONN", (20, yv), "input", 180)
    fusb = part("Device:Polyfuse", "F2", "FUSB", "500mA", (56, yv), 90, F1206,
                txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
    qusb = part("Transistor_FET:AO3401A", "Q1", "QUSB", "AO3401A", (70, yv - 2), 90, "Package_TO_SOT_SMD:SOT-23",
                mirror="x", txt={"Reference": (3, -5, "left"), "Value": (3, -3.5, "left")})
    rqg = res("R2", "RQG", "10k", (70, 87), txt={"Reference": (-2, -1, "right"), "Value": (-2, 1, "right")})
    p.wire((20, yv), (34, yv), (40, yv), fusb.pin(1))
    p.wire(fusb.pin(2), qusb.pin(3))                              # drain to VBUS
    p.wire(qusb.pin(2), (bus, yv))                                # source to BUCK_IN
    p.wire(qusb.pin(1), rqg.pin(2))                               # gate to +12V_TAP: off while 12 V is present
    dqg = part("Device:D_Zener", "D2", "DQG", "8.2V", (77, rqg.pin(2)[1]), 180, "Diode_SMD:D_SOD-123",
               txt={"Reference": (0, -4.4, None), "Value": (0, -2.4, None)})
    p.wire(dqg.pin(2), rqg.pin(2))                                # anode on the gate, cathode on BUCK_IN (STRICT-12)
    p.junction(rqg.pin(2))
    p.wire(dqg.pin(1), (bus, rqg.pin(2)[1]))
    p.junction((bus, rqg.pin(2)[1]))
    p.wire(rqg.pin(1), (70, 84), (24, 84), (24, yt))

    rvb1 = res("R6", "RVB1", "33k", (40, yv + 3))
    rvb2 = res("R7", "RVB2", "51k", (40, yv + 9))
    p.junction((40, yv))
    cvb = cap("C7", "CVB", "100nF 16V X7R", (48, yv + 9), C0402,   # at the MCU pin (review 2026-11-29, 1.7)
              txt={"Reference": (2, -1, "left"), "Value": (2, 1, "left")})
    p.wire(rvb1.pin(2), cvb.pin(1), (56, rvb1.pin(2)[1]))
    p.junction(rvb1.pin(2))
    p.junction(cvb.pin(1))
    gnd(rvb2.pin(2))
    gnd(cvb.pin(2))
    p.hlabel("VBUS_SENSE", (56, rvb1.pin(2)[1]), "output", 0)

    uesd = part("Power_Protection:USBLC6-2SC6", "U1", "UESD", "USBLC6-2SC6", (34, 128), 0,
                "Package_TO_SOT_SMD:SOT-23-6", txt={"Reference": (5, 4, "left"), "Value": (5, 5.5, "left")})
    p.wire((34, yv), uesd.pin(5))
    p.junction((34, yv))
    gnd(uesd.pin(2))
    cvbus = cap("C6", "CVBUS", "100nF 16V X7R", (28, 106), C0402,
                txt={"Reference": (-2, -1, "right"), "Value": (-2, 1, "right")})  # #172: at the clamp's VBUS pin (ST Fig. 18)
    p.wire(cvbus.pin(1), (28, yv))
    p.junction((28, yv))
    gnd(cvbus.pin(2))
    for pin, name in ((1, "DP_CONN"), (3, "DM_CONN")):           # I/O1 = D+, I/O2 = D-, flow-through
        a = uesd.pin(pin)
        p.wire(a, (18, a[1]))
        p.hlabel(name, (18, a[1]), "bidirectional", 180)
    for pin, name in ((6, "USB_DP"), (4, "USB_DM")):
        a = uesd.pin(pin)
        p.wire(a, (52, a[1]))
        p.hlabel(name, (52, a[1]), "bidirectional", 0)

    # ---------------------------------------------------------------- USB-C sink: CC pull-downs, shield RC
    for ref, role, name, y in (("R3", "RCC1", "CC1", 122), ("R4", "RCC2", "CC2", 134)):
        r = res(ref, role, "5.1k", (72, y + 3))
        p.hlabel(name, (64, y), "bidirectional", 180)
        p.wire((64, y), r.pin(1))
        gnd(r.pin(2))
    rsh = res("R5", "RSH", "1M", (96, 125))
    csh = cap("C1", "CSH", "4.7nF 50V X7R", (106, 125), C0402)
    p.hlabel("SHIELD", (90, 122), "input", 180)
    p.wire((90, 122), rsh.pin(1), csh.pin(1))
    p.junction(rsh.pin(1))
    gnd(rsh.pin(2))
    gnd(csh.pin(2))
    # case bond (review 2026-11-29, 1.5): the extrusion to GND through 1 MΩ ‖ 100 nF, from a wire pad to an end-plate screw
    rcs = res("R10", "RCS", "1M", (96, 145), 0)
    ccs = cap("C8", "CCS", "100nF 50V X7R", (106, 145), C0402)
    tpc = p.part("Connector:TestPoint", "TP3", "CASE", (86, 142), 0, "TestPoint:TestPoint_THTPad_D2.0mm_Drill1.0mm",
                 Role="TPCASE", txt={"Reference": (-8, -3, "left"), "Value": (-8, -1.4, "left")})
    tpc.in_bom = False
    p.wire(tpc.pin(1), rcs.pin(1), ccs.pin(1))
    p.junction(rcs.pin(1))
    gnd(rcs.pin(2))
    gnd(ccs.pin(2))

    # ---------------------------------------------------------------- buck (Fig 18): CIN1 || CIN2, EN to VIN, CBOOT, L, COUT, FB
    ub = part("Regulator_Switching:LMR50410", "U2", "UBUCK", "TPS560430X", (134, 74), 0, "Package_TO_SOT_SMD:SOT-23-6",
              txt={"Reference": (3, 10, "left"), "Value": (3, 11.5, "left")})
    cin1 = cap("C2", "CIN1", "2.2uF 50V X5R", (88, 73), C0805)
    cin2 = cap("C3", "CIN2", "100nF 50V X7R", (106, 73), C0402)
    vin, en = ub.pin(5), ub.pin(4)
    p.wire((bus, 70), cin1.pin(1), cin2.pin(1), (122, 70), vin)
    for q in ((bus, 70), cin1.pin(1), cin2.pin(1)):
        p.junction(q)
    p.wire(en, (122, en[1]), (122, 70))
    p.junction((122, 70))
    for q in (cin1, cin2):
        gnd(q.pin(2))
    gnd(ub.pin(2))

    cb, sw, fb = ub.pin(1), ub.pin(6), ub.pin(3)
    cboot = cap("C4", "CBOOT", "100nF 16V X7R", (150, 67), C0402,
                txt={"Reference": (6, -0.8, "left"), "Value": (6, 0.8, "left")})
    p.wire(cb, cboot.pin(2))
    p.wire(cboot.pin(1), (154, 64), (154, sw[1]))
    lb = part("Device:L", "L1", "LBUCK", "15uH 6A", (164, sw[1]), 90, "Inductor_SMD:L_Chilisin_BMRF00101040",
              txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
    p.wire(sw, (154, sw[1]), lb.pin(1))
    p.junction((154, sw[1]))

    cout = cap("C5", "COUT", "22uF 25V X5R", (174, 77), C0805)
    rfbt = res("R8", "RFBT", "51k", (192, 77))
    rfbb = res("R9", "RFBB", "22k", (192, 83))
    p.wire(lb.pin(2), cout.pin(1), rfbt.pin(1), (202, 74), (206, 74))
    for q in (cout.pin(1), rfbt.pin(1)):
        p.junction(q)
    gnd(cout.pin(2))
    gnd(rfbb.pin(2))
    p.wire(rfbt.pin(2), (198, 80), (198, 90), (148, 90), (148, fb[1]), fb)
    p.junction(rfbt.pin(2))
    p.wire((202, 74), (202, 70))
    p.junction((202, 74))
    flag((202, 70))                                               # +3V3 is made here
    rail("+3V3", "+3V3", (206, 74))
    # bring-up test pads (#175): bare copper, no BOM line, placed by board.toml
    tp = p.part("Connector:TestPoint", "TP1", "+3V3", (40, 160), 0, "TestPoint:TestPoint_Pad_D1.5mm", Role="TP3V3",
                txt={"Reference": (2, -5, "left"), "Value": (2, -3.4, "left")})
    tp.in_bom = False
    p.wire(tp.pin(1), (tp.pin(1)[0], tp.pin(1)[1] + 4))
    p.part("power:+3V3", "#PWR99", "+3V3", (tp.pin(1)[0], tp.pin(1)[1] + 4), 180, txt="lib")
    tp = p.part("Connector:TestPoint", "TP2", "GND", (56, 160), 0, "TestPoint:TestPoint_Pad_D1.5mm", Role="TPGND",
                txt={"Reference": (2, -5, "left"), "Value": (2, -3.4, "left")})
    tp.in_bom = False
    gnd(tp.pin(1))
    p.sides(FUNCTION)
    return p
