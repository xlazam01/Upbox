"""Logic power and USB interface protection (REQ-LP): component values and checks for the 3.3 V supply of the Base Unit.

Run `python hw/calc/logic_power.py` for the report that goes into the design note; the tests assert every check.
Chain (#37): +12V_TAP -> RTAP -> 1 A fuse -> M7 ───┐
             USB VBUS -> USBLC6 -> 500 mA PTC -> AO3401A (gate on +12V_TAP, 8.2 V zener G-S) ─┴─ TPS560430X -> +3V3
Application circuit: TPS560430 SLVSE22B Figure 18 p15, Table 1 p15 (3.3 V at 1.1 MHz), design procedure p16-19."""
import esd
import input_protection as ip
import power_output as po
from calc import Param, assume, at_least, at_most, decided, ds, load_parts

FIRST = len(Param.registry)  # this module's own inputs start here (the report lists only these)

S_BUCK = "ti-tps560430-datasheet.pdf"
S_D = "mdd-m1-m7-datasheet.pdf"
S_FUSE = "littelfuse-468-series-fuse-datasheet.pdf"
S_PTC = "bourns-mf-nsmf-datasheet.pdf"
S_ESD = "st-usblc6-2-datasheet.pdf"
S_PFET = "aos-ao3401a-datasheet.pdf"
S_MCU = "st-stm32g0b1-datasheet.pdf"
S_Z = "onsemi-mmsz5221bt1-series-datasheet.pdf"

# ---------------------------------------------------------------- buck: TPS560430X
VIN_ABS = ds(38, "V", S_BUCK, "SLVSE22B p4 7.1 VIN to GND max")
VIN_OP_MAX = ds(36, "V", S_BUCK, "SLVSE22B p4 7.3 VIN max")
UVLO_RISE_MAX = ds(4.0, "V", S_BUCK, "SLVSE22B p5 7.5 VIN_UVLO rising threshold max")
D_MAX = ds(0.95, "", S_BUCK, "SLVSE22B p4 7.3 VOUT max 95 % of VIN")
VREF = (ds(0.985, "V", S_BUCK, "SLVSE22B p5 7.5 VREF min, TJ -40 to 125 °C"),
        ds(1.015, "V", S_BUCK, "SLVSE22B p5 7.5 VREF max, TJ -40 to 125 °C"))
I_HS_LIM_MAX = ds(1.4, "A", S_BUCK, "SLVSE22B p5 7.5 IHS_LIMIT max")
I_OUT_MAX = ds(0.6, "A", S_BUCK, "SLVSE22B p4 7.3 IOUT max")
RDS_HS = ds(0.45, "Ω", S_BUCK, "SLVSE22B p5 7.5 RDS_ON_HS typ at 25 °C")
F_SW = ds(1.1e6, "Hz", S_BUCK, "SLVSE22B p15 Table 1, X version 1.1 MHz")
K_IND = (ds(0.2, "", S_BUCK, "SLVSE22B p17 9.2.2.4 KIND 20 % min"), ds(0.6, "", S_BUCK, "SLVSE22B p17 9.2.2.4 KIND 60 % max"))
C_IN_MIN = ds(2.2e-6, "F", S_BUCK, "SLVSE22B p19 9.2.2.6 input decoupling 2.2 µF or higher")
RTH_BUCK = ds(173, "K/W", S_BUCK, "SLVSE22B p4 7.4 RθJA (JEDEC board, upper bound)")
TJ_BUCK = ds(150, "°C", S_BUCK, "SLVSE22B p4 7.1 TJ max")
IQ_BUCK = ds(120e-6, "A", S_BUCK, "SLVSE22B p5 7.5 IQ max, PFM")

# ---------------------------------------------------------------- 12 V side diode: M7 (MDD), silicon for low leakage
# (review STRICT-04: an SS14 here leaks enough in USB-only mode to lift +12V_TAP and with it the QUSB gate)
VRRM_D = ds(1000, "V", S_D, "Rev 2025A5 p1 M7 VRRM")
VF_D = ds(1.1, "V", S_D, "Rev 2025A5 p1 M7 VF max at 1 A")
IF_D = ds(1.0, "A", S_D, "Rev 2025A5 p1 M7 I(AV)")
IR_D = ds(50e-6, "A", S_D, "Rev 2025A5 p1 M7 IR max at rated VDC, TA 125 °C (bounds 50 °C at 5 V)")

# ---------------------------------------------------------------- tap fuse: Littelfuse 0468001
I_FUSE = ds(1.0, "A", S_FUSE, "2015 p1 0468 001 ampere rating")
V_FUSE = ds(63, "V", S_FUSE, "2015 p1 0468 001 max voltage rating")
R_FUSE = ds(0.079, "Ω", S_FUSE, "2015 p1 0468 001 nominal cold resistance")
I2T_FUSE = ds(0.127, "A²s", S_FUSE, "2015 p1 0468 001 nominal melting I²t")
I_INT_FUSE = ds(50, "A", S_FUSE, "2015 p1 0468 001 interrupting rating 50 A at 63 V")
FUSE_CONT = ds(0.75, "", S_FUSE, "2015 p2 note 1: standard derating of 25 % for continuous operation")
FUSE_HOT = ds(0.90, "", S_FUSE, "2015 p2 Temperature Re-rating Curve at 50 °C, read from graph")

# ---------------------------------------------------------------- VBUS PTC: MF-NSMF050-2
I_HOLD_50 = ds(0.40, "A", S_PTC, "p2 Thermal Derating Chart MF-NSMF050 at 50 °C")
V_PTC = ds(13.2, "V", S_PTC, "p1 Electrical Characteristics MF-NSMF050 V max")
R_PTC_MAX = ds(0.70, "Ω", S_PTC, "p1 Electrical Characteristics MF-NSMF050 R1max")

# ---------------------------------------------------------------- USB ESD: USBLC6-2SC6
V_RM_ESD = ds(5.25, "V", S_ESD, "Doc ID 11265 Rev 5 p2 Table 2 VRM (leakage test point)")
I_RM_ESD = ds(150e-9, "A", S_ESD, "Doc ID 11265 Rev 5 p2 Table 2 IRM max at VRM")

# ---------------------------------------------------------------- VBUS switch: AO3401A
VDS_PFET = ds(30, "V", S_PFET, "Rev 3.1 p1 VDS -30 V")
VGS_PFET = ds(12, "V", S_PFET, "Rev 3.1 p1 VGS ±12 V")
VTH_PFET = (ds(0.5, "V", S_PFET, "Rev 3.1 p2 VGS(th) -0.5 V min magnitude"),
            ds(1.3, "V", S_PFET, "Rev 3.1 p2 VGS(th) -1.3 V max magnitude"))
IDSS_PFET = ds(5e-6, "A", S_PFET, "Rev 3.1 p2 IDSS max at TJ = 55 °C, VDS = -30 V")
RDS_PFET = ds(0.075, "Ω", S_PFET, "Rev 3.1 p2 RDS(ON) max at VGS = -10 V, TJ = 125 °C (worst listed)")
K_RDS_45 = ds(60 / 50, "", S_PFET, "Rev 3.1 p2 RDS(ON) max at VGS = -4.5 V (60 mΩ) over -10 V (50 mΩ)")
CISS_PFET = ds(645e-12, "F", S_PFET, "Rev 3.1 p2 Ciss typ at VDS = -15 V")

# ---------------------------------------------------------------- QUSB gate-source clamp: MMSZ5237B (review STRICT-12)
# The source (BUCK_IN, through RTAP into CIN) can rise faster than the gate (RQG into Ciss) on a fast tap edge, and the
# gate faster than the source if the RC values swap; the zener holds VGS between -VZ and +VF for any edge.
VZ_MAX = ds(8.61, "V", S_Z, "MMSZ5221BT1/D Rev 17 p3 MMSZ5237BT1G VZ max at IZT 20 mA")
VZ_MIN = ds(7.79, "V", S_Z, "MMSZ5221BT1/D Rev 17 p3 MMSZ5237BT1G VZ min at IZT 20 mA")
TC_Z = ds(6e-3, "V/K", S_Z, "MMSZ5221BT1/D Rev 17 p5 Fig 1 typical TC at VZ 8.2 V, read from graph (upper edge)")
IR_Z = ds(3e-6, "A", S_Z, "MMSZ5221BT1/D Rev 17 p3 MMSZ5237BT1G IR max at VR 6.5 V")
VR_Z = ds(6.5, "V", S_Z, "MMSZ5221BT1/D Rev 17 p3 MMSZ5237BT1G VR (leakage test point)")
VF_Z = ds(0.9, "V", S_Z, "MMSZ5221BT1/D Rev 17 p3 VF max at IF 10 mA")
IF_Z_TEST = ds(10e-3, "A", S_Z, "MMSZ5221BT1/D Rev 17 p3 VF test current")

# ---------------------------------------------------------------- how fast +12V_TAP can rise on a hot-plug
# +12V_TAP is the source of QOV, which the LM74800 HGATE turns on with a current source (REQ-IP)
I_HGATE_SRC_MAX = ds(75e-6, "A", ip.S_RP, "SNOSD95C p6 7.5 I(HGATE) source current max")
CRSS_QOV = ds(1438e-12, "F", ip.S_IRFS, "2014-11-06 p3 Dynamic Crss typ at VDS = 25 V (Fig 7: larger at lower VDS)")

# ---------------------------------------------------------------- project decisions
V_VBUS_MAX = decided(5.25, "V", "USB 2.0 VBUS maximum at the port")
V_VBUS_MIN = decided(4.40, "V", "USB 2.0 VBUS minimum at a device behind a bus-powered hub")
V_SAFE0 = decided(0.8, "V", "USB Type-C vSafe0V: VBUS must stay below it with no source attached")
RD_TOL = decided(0.20, "", "USB Type-C sink Rd 5.1 kΩ ±20 %")
I_3V3_DESIGN = decided(0.6, "A", "#37: TPS560430X 600 mA; the buck parts are sized for its full rating")
I_HOST_WITH_12V = decided(0.1e-3, "A", "#37: the box draws essentially nothing from the Host with 12 V present")
RIPPLE_MAX = decided(0.01, "", "REQ-LP LP-12: +3V3 ripple ≤ 1 % at full load")
VIN_TAP_MAX = ip.sv_window()[1]  # highest steady tap voltage: just below the LM74800 OV cut-off, which guards the tap (#151)
V_TVS = ip.VC_TVS

# ---------------------------------------------------------------- MCU inputs (REQ-MCU)
V_DD_MAX = ds(3.6, "V", S_MCU, "DS13560 Rev 2 p67 Table 24 VDD max")
VIH_K = ds(0.7, "", S_MCU, "DS13560 Rev 2 p94 Table 55 VIH min 0.7 x VDDIO")
VIL_K = ds(0.3, "", S_MCU, "DS13560 Rev 2 p94 Table 55 VIL max 0.3 x VDDIO")

# ---------------------------------------------------------------- no datasheet yet
ETA = assume(0.8, "", "TPS560430X efficiency at 50-150 mA (no 3.3 V curve in SLVSE22B); as REQ-PB")
R_PATH = assume(0.03, "Ω", "battery cable, connector, QRP and traces up to the tap in a tap short")
E_PULSE_RTAP = assume(0.5, "J", "1206 thick-film single-pulse energy at ~1 ms; no resistor datasheet")
K_RDS_HS_HOT = assume(1.5, "", "TPS560430 high-side RDS(on) at 125 °C over 25 °C (only typ at 25 °C given)")
C_BIAS_OUT = assume(0.5, "", "22 µF 25 V 0805 X5R capacitance left at 3.3 V DC bias; no capacitor datasheet")
I_3V3_TYP = assume(0.06, "A", "MCU ~20 mA + 1 INA226 + expander + EEPROM + TMC VIO + LEDs + dividers; until #36")
I_3V3_MAX = assume(0.15, "A", "both boards, all LEDs, Ambient Sensor heater pulse, 3.3 V leaving the box; until #36")
K_IR_Z_HOT = assume(2 ** 2.5, "", "MMSZ5237B leakage at 50 °C over 25 °C, doubling per 10 K (Fig 8 is typical only); "
                    "taken at VR 6.5 V although VGS on USB is at most 5.25 V")

# ---------------------------------------------------------------- the design: reference -> (LCSC, value)
DESIGN = {
    "RTAP": ("C17928", 1.0), "FTAP": ("C45157", None), "DTAP": ("C95872", None),
    "UESD": ("C7519", None), "CVBUS": ("C1525", 100e-9), "FUSB": ("C75464", None), "QUSB": ("C15127", None), "RQG": ("C25744", 10e3),
    "DQG": ("C22395557", None),
    "RCC1": ("C25905", 5.1e3), "RCC2": ("C25905", 5.1e3), "RSH": ("C26083", 1e6), "CSH": ("C1538", 4.7e-9),
    "RCS": ("C26083", 1e6), "CCS": ("C307331", 100e-9), "CVB": ("C1525", 100e-9),  # case bond, VBUS_SENSE filter (review 2026-11-29)
    "RVB1": ("C25779", 33e3), "RVB2": ("C25794", 51e3),
    "UBUCK": ("C524782", None), "CIN1": ("C377773", 2.2e-6), "CIN2": ("C307331", 100e-9), "CBOOT": ("C1525", 100e-9),
    "LBUCK": ("C285792", 15e-6), "COUT": ("C45783", 22e-6), "RFBT": ("C25794", 51e3), "RFBB": ("C25768", 22e3),
}
R_TOL = 0.01

PARTS = load_parts()


def part(ref):
    return PARTS[DESIGN[ref][0]]


def val(ref):
    return DESIGN[ref][1]


def v3v3_range():
    """(+3V3 min, max): VREF over temperature and the 1 % feedback divider (SLVSE22B Equation 7)."""
    lo = VREF[0] * (1 + val("RFBT") * (1 - R_TOL) / (val("RFBB") * (1 + R_TOL)))
    hi = VREF[1] * (1 + val("RFBT") * (1 + R_TOL) / (val("RFBB") * (1 - R_TOL)))
    return lo, hi


V3V3_MIN, V3V3_MAX = v3v3_range()


def usb_path_r():
    """Worst series resistance from the USB connector to the buck input: tripped-level PTC and the hot P-FET at -4.5 V."""
    return R_PTC_MAX + RDS_PFET * K_RDS_45


def vbus_current(i_3v3, vbus=V_VBUS_MIN):
    """VBUS current for a 3.3 V load in USB-only operation (iterates the path drop). REQ-PB PB-07 uses it."""
    i = 0.0
    for _ in range(20):
        v_in = vbus - i * usb_path_r()
        i = V3V3_MAX * i_3v3 / (ETA * v_in)
    return i


def tap_current(i_3v3, vs):
    """Tap current for a 3.3 V load from 12 V (diode drop before the buck)."""
    return V3V3_MAX * i_3v3 / (ETA * (vs - VF_D))


def checks():
    out = []
    lo, hi = V3V3_MIN, V3V3_MAX

    # LP-01: rail accuracy and what the rest of the design was derated against
    out.append(at_most("LP-01", "+3V3 max / MCU VDD max", hi, V_DD_MAX, "V"))
    out.append(at_least("LP-01", "+3V3 min vs the value REQ-PO derated against", lo, po.V3V3_MIN, "V"))
    out.append(at_most("LP-01", "+3V3 max vs the value REQ-PO derated against", hi, po.V3V3_MAX, "V"))

    # LP-02: input range from the 12 V tap
    out.append(at_most("LP-02", "tap voltage (LM74800 OV cut-off max) / buck VIN max", VIN_TAP_MAX / VIN_OP_MAX, 0.8, ""))
    out.append(at_most("LP-02", "TVS clamp vs buck VIN abs max", V_TVS, VIN_ABS, "V", "transient"))
    out.append(at_most("LP-02", "+3V3 max / (VS min - DTAP - RTAP drop) duty", hi / (po.VS_MIN - VF_D - val("RTAP")
                       * tap_current(I_3V3_DESIGN, po.VS_MIN)), D_MAX, ""))

    # LP-03: starts and regulates from USB alone
    i_usb = vbus_current(I_3V3_MAX)
    v_in_usb = V_VBUS_MIN - i_usb * usb_path_r()
    out.append(at_least("LP-03", "buck input from VBUS min / UVLO rising max", v_in_usb / UVLO_RISE_MAX, 1.0, "",
                        f"{v_in_usb:.2f} V at {1e3 * i_usb:.0f} mA"))
    i_out = I_3V3_MAX
    v_need = (hi + i_out * (RDS_HS * K_RDS_HS_HOT + part("LBUCK")["dcr_ohm"])) / D_MAX
    out.append(at_least("LP-03", "buck input from VBUS min / dropout limit", v_in_usb / v_need, 1.0, "",
                        f"needs {v_need:.2f} V at {1e3 * i_out:.0f} mA"))

    # LP-05: 12 V priority, nothing taken from the Host with 12 V present
    # gate on the tap, source one diode drop below it: VGS ≥ 0 V, so the margin to turn-on is at least VGS(th) min
    out.append(at_least("LP-05", "QUSB turn-on margin with 12 V present", VTH_PFET[0], 0.5, "V", "P-FET stays off"))
    i_host = V_VBUS_MAX / (val("RVB1") + val("RVB2")) + I_RM_ESD
    out.append(at_most("LP-05", "Host current with 12 V present", i_host, I_HOST_WITH_12V, "A", "VBUS sense divider + ESD"))
    out.append(at_most("LP-05", "QUSB VDS with 12 V present / rating", (VIN_TAP_MAX - 0) / VDS_PFET, 0.8, "",
                       "VBUS absent, tap at the LM74800 OV cut-off"))
    out.append(at_most("LP-05", "TVS clamp vs QUSB VDS rating", V_TVS, VDS_PFET, "V", "transient"))
    out.append(at_most("LP-05", "QUSB VGS on USB / rating", V_VBUS_MAX / VGS_PFET, 0.8, ""))
    # on USB alone the gate sits on the undriven +12V_TAP, lifted by DTAP's and DQG's reverse leakage into the tap's
    # dividers; DQG's leakage also drops across RQG
    i_z = IR_Z * K_IR_Z_HOT
    v_gate = (IR_D + i_z) * tap_load_r() + i_z * val("RQG") * (1 + R_TOL)
    out.append(at_least("LP-05", "QUSB VGS on USB minus VGS(th) max", V_VBUS_MIN - usb_path_r() * i_usb - v_gate
                        - VTH_PFET[1], 2.0, "V", f"fully on; gate at {1e3 * v_gate:.0f} mV from DTAP and DQG leakage"))
    out.append(at_most("LP-05", "QUSB VGS on USB vs DQG leakage test point", V_VBUS_MAX, VR_Z, "V",
                       "DQG stays below its knee"))
    # STRICT-12, hot-plug with USB attached: the tap rises no faster than HGATE can slew QOV's source (I / Crss); the
    # gate then lags the tap by at most slew x RQG x Ciss on top of the USB-on VGS
    slew = I_HGATE_SRC_MAX / CRSS_QOV
    v_hp = V_VBUS_MAX + slew * val("RQG") * (1 + R_TOL) * CISS_PFET
    out.append(at_most("LP-05", "QUSB |VGS| on a 12 V hot-plug / DQG VZ min", v_hp / VZ_MIN, 1.0, "",
                       f"tap slew {1e-6 * slew:.3f} V/µs; DQG does not conduct"))
    # any faster tap edge (a surge up to the TVS clamp): DQG holds VGS between +VF and -VZ
    v_z = VZ_MAX + TC_Z * (po.TA_MAX - 25)
    out.append(at_most("LP-05", "QUSB VGS clamped by DQG (VZ max at TA max) / rating", v_z / VGS_PFET, 0.8, "",
                       "source faster than gate, any tap edge"))
    i_clamp = V_TVS / (val("RQG") * (1 - R_TOL))
    out.append(at_most("LP-05", "DQG current at the TVS clamp through RQG / VF test current", i_clamp / IF_Z_TEST, 1.0,
                       "", f"{1e3 * i_clamp:.1f} mA, so VZ and VF stay inside their datasheet limits"))
    out.append(at_most("LP-05", "QUSB VGS clamped by DQG forward / rating", VF_Z / VGS_PFET, 0.8, "",
                       "gate faster than source"))

    # LP-06: no backfeed onto VBUS with no Host attached
    v_back = IDSS_PFET * (val("RVB1") + val("RVB2"))
    out.append(at_most("LP-06", "VBUS with no Host (P-FET leakage into the sense divider)", v_back, V_SAFE0, "V"))

    # LP-07: VBUS sense levels at the MCU pin
    k_hi = val("RVB2") * (1 + R_TOL) / (val("RVB1") * (1 - R_TOL) + val("RVB2") * (1 + R_TOL))
    k_lo = val("RVB2") * (1 - R_TOL) / (val("RVB1") * (1 + R_TOL) + val("RVB2") * (1 - R_TOL))
    out.append(at_least("LP-07", "VBUS sense high at VBUS min / VIH", V_VBUS_MIN * k_lo / (VIH_K * hi), 1.1, ""))
    out.append(at_most("LP-07", "VBUS sense at VBUS max / +3V3 min", V_VBUS_MAX * k_hi / lo, 1.0, "",
                       "no reliance on a 5 V tolerant pin"))
    out.append(at_most("LP-07", "VBUS sense with no Host / VIL", v_back * k_hi / (VIL_K * lo), 0.5, ""))

    # LP-08: tap fuse and its series resistor
    i_tap = tap_current(I_3V3_DESIGN, po.VS_MIN)
    out.append(at_most("LP-08", "tap current at the full buck rating / fuse continuous rating at 50 °C", i_tap
                       / (I_FUSE * FUSE_CONT * FUSE_HOT), 1.0, ""))
    i2t_plug = (val("CIN1") + val("CIN2")) * VIN_TAP_MAX ** 2 / (2 * (val("RTAP") + R_FUSE))
    out.append(at_most("LP-08", "plug-in charge of CIN / fuse melting I²t", i2t_plug / I2T_FUSE, 0.2, ""))
    i_sc = V_TVS / (val("RTAP") * (1 - R_TOL) + R_FUSE + R_PATH)
    out.append(at_most("LP-08", "tap short current / fuse interrupting rating", i_sc / I_INT_FUSE, 0.8, "",
                       f"{i_sc:.0f} A at the TVS clamp"))
    out.append(at_most("LP-08", "RTAP energy while the fuse melts / pulse rating", I2T_FUSE * val("RTAP") / E_PULSE_RTAP,
                       0.8, ""))
    out.append(at_most("LP-08", "RTAP power at the full buck rating / rating", i_tap ** 2 * val("RTAP")
                       / part("RTAP")["power_w"], 0.5, ""))
    out.append(at_most("LP-08", "TVS clamp / fuse voltage rating", V_TVS / V_FUSE, 0.8, ""))

    # LP-09: USB-C sink and ESD
    out.append(at_most("LP-09", "VBUS max vs USBLC6 VRM", V_VBUS_MAX, V_RM_ESD, "V"))
    out.append(at_most("LP-09", "CC pull-down tolerance vs Rd ±20 %", R_TOL, RD_TOL, ""))

    # LP-10: VBUS PTC
    out.append(at_most("LP-10", "worst USB-only current / PTC hold at 50 °C", i_usb / I_HOLD_50, 0.8, ""))
    out.append(at_most("LP-10", "VBUS max / PTC voltage rating", V_VBUS_MAX / V_PTC, 0.8, ""))

    # LP-11: inductor (SLVSE22B Equations 8, 9)
    l_min = val("LBUCK") * (1 - part("LBUCK")["tolerance"])
    di = hi * (VIN_TAP_MAX - hi) / (VIN_TAP_MAX * l_min * F_SW)
    out.append(at_least("LP-11", "ripple ratio at the highest tap voltage, min", di / I_3V3_DESIGN, K_IND[0], ""))
    out.append(at_most("LP-11", "ripple ratio at the highest tap voltage, max", di / I_3V3_DESIGN, K_IND[1], ""))
    out.append(at_least("LP-11", "LBUCK saturation / buck peak current limit max", part("LBUCK")["isat_a"] / I_HS_LIM_MAX,
                        1.0, "", "an output short does not saturate it"))
    out.append(at_least("LP-11", "LBUCK RMS rating / full load", part("LBUCK")["irms_a"] / I_3V3_DESIGN, 1.25, ""))

    # LP-12: output capacitor (Equations 10, 11) and rating
    c_eff = val("COUT") * (1 - 0.2) * C_BIAS_OUT  # ±20 % tolerance and DC bias
    dv = di / (8 * F_SW * c_eff)
    out.append(at_most("LP-12", "+3V3 ripple / rail", dv / lo, RIPPLE_MAX, "", f"{1e3 * dv:.1f} mV"))
    out.append(at_least("LP-12", "COUT rating / working voltage", part("COUT")["voltage_v"] / hi, 2.0, ""))

    # LP-13: input capacitors
    out.append(at_least("LP-13", "CIN1 nominal / datasheet minimum", val("CIN1") / C_IN_MIN, 1.0, ""))
    for ref in ("CIN1", "CIN2"):
        out.append(at_least("LP-13", f"{ref} rating / tap voltage", part(ref)["voltage_v"] / VIN_TAP_MAX, 2.0, ""))
    out.append(at_least("LP-13", "CBOOT rating", part("CBOOT")["voltage_v"], 16, "V", "SLVSE22B 9.2.2.7"))
    out.append(at_least("LP-13", "CSH rating / VBUS max", part("CSH")["voltage_v"] / V_VBUS_MAX, 2.0, ""))
    # case bond (review 2026-11-29, 1.5): a level 4 air discharge on the extrusion lands on CCS (and RCS across it)
    v_case = esd.step_on(val("CCS") * 0.9)
    out.append(at_least("LP-13", "CCS rating / voltage a level 4 contact strike on the case leaves on it", part("CCS")["voltage_v"] / v_case, 2.0, "",
                        f"{v_case:.0f} V on {val('CCS') * 1e9:.0f} nF; RCS bleeds it off in {val('RCS') * val('CCS') * 1e3:.0f} ms"))
    out.append(at_least("LP-13", "RCS voltage rating / that voltage", part("RCS")["voltage_v"] / v_case, 1.0, "", "a pulse of a few hundred ms"))
    out.append(at_least("LP-13", "CVB rating / +3V3 max", part("CVB")["voltage_v"] / V3V3_MAX, 2.0, ""))

    # LP-14: heat at the REQ-PB worst 3.3 V load
    p_buck = V3V3_MAX * I_3V3_MAX * (1 / ETA - 1)
    out.append(at_most("LP-14", f"buck TJ at {1e3 * I_3V3_MAX:.0f} mA", po.TA_MAX + p_buck * RTH_BUCK, 0.8 * TJ_BUCK, "°C",
                       f"P = {p_buck:.3f} W"))
    out.append(at_most("LP-14", "DTAP current at the full buck rating / IF", i_tap / IF_D, 0.8, ""))
    out.append(at_most("LP-14", "DTAP reverse voltage on USB / VRRM", V_VBUS_MAX / VRRM_D, 0.8, ""))
    out.append(at_most("LP-14", "VBUS divider resistor power / rating", V_VBUS_MAX ** 2 / val("RVB1")
                       / part("RVB1")["power_w"], 0.5, "", "whole VBUS across the top resistor, upper bound"))
    return out


def tap_load_r():
    """DC load on +12V_TAP with no 12 V: the LM5069 UVLO and OVLO dividers in parallel (upper bound, Ω)."""
    r_uv = ip.val("RUV1") + ip.val("RUV2")
    r_ov = ip.val("ROV1") + ip.val("ROV2") + ip.val("ROV3")
    return r_uv * r_ov / (r_uv + r_ov)


def report():
    lo, hi = v3v3_range()
    lines = ["| Ref | Part | Value |", "|---|---|---|"]
    lines += [f"| {r} | {PARTS[c]['mpn']} ({c}) | {v if v is not None else ''} |" for r, (c, v) in DESIGN.items()]
    lines += ["", f"+3V3: {lo:.3f}-{hi:.3f} V. USB-only current at {1e3 * I_3V3_MAX:.0f} mA on +3V3: {1e3 * vbus_current(I_3V3_MAX):.0f} mA. "
                  f"Tap current at 600 mA: {1e3 * tap_current(I_3V3_DESIGN, po.VS_MIN):.0f} mA.",
              f"Rejected for the USB side: an SS14 leaks about 1 mA backwards at 50 °C (0.3 mA at 25 °C, 10 mA at 100 °C, "
              f"SS14 p1); with no Host that lifts VBUS far above 0.8 V unless a ~800 Ω bleeder draws 6 mA from the Host.",
              ""]
    lines += ["| Req | Check | Value | Limit | Result | Note |", "|---|---|---|---|---|---|"]
    lines += [c.line() for c in checks()]
    lines += ["", "Assumptions still open:"]
    lines += [f"- {p:g} {p.unit}: {p.src[len('ASSUMPTION '):]}" for p in Param.registry[FIRST:]
              if p.src.startswith("ASSUMPTION")]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
