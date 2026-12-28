"""Stepper Channels and motor supply (REQ-ST): component values and checks for stepper_channel.kicad_sch (one TMC2209,
instantiated per channel) and stepper_supply.kicad_sch (one TPS259470A eFuse per board).

Run `python hw/calc/stepper.py` for the report that goes into the design note; the tests assert every check.
Application circuits: TMC2209 Rev 1.03 Figure 3.1 p11 (standard application), chapter 8 p49 (sense resistors), 4.3 p17
(UART); TPS25947 SLVSFC9C 8.2.2 p44-45 (design procedure)."""
import input_protection as ip
import logic_power as lp
import mcu
import esd
import power_output as po
from calc import Param, assume, at_least, at_most, decided, ds, load_parts

FIRST = len(Param.registry)  # this module's own inputs start here (the report lists only these)

S_TMC = "trinamic-tmc2209-datasheet.pdf"
S_EF = "ti-tps25947-datasheet.pdf"
S_TVSH = "nexperia-pesd24vs1ul-datasheet.pdf"
S_CVS = "lelon-vzh-series-datasheet.pdf"

# ---------------------------------------------------------------- driver: TMC2209-LA-T (TMC2226-SA-T second source)
VS_ABS = ds(32, "V", S_TMC, "Rev 1.03 p72 19 VVS max")
VS_OP_MAX = ds(29, "V", S_TMC, "Rev 1.03 p72 20.1 VVS max (internal 5 V regulator)")
VS_OP_MIN = ds(5.5, "V", S_TMC, "Rev 1.03 p72 20.1 VVS min (internal 5 V regulator)")
VIO_RANGE = (ds(3.0, "V", S_TMC, "Rev 1.03 p72 20.1 VVIO min"), ds(5.25, "V", S_TMC, "Rev 1.03 p72 20.1 VVIO max"))
I_RMS_GUIDE = ds(1.4, "A", S_TMC, "Rev 1.03 p72 20.1 IRMS per coil, design guideline")
I_PEAK = ds(2.8, "A", S_TMC, "Rev 1.03 p72 20.1 IOx peak output current")
VFS = ds(0.325, "V", S_TMC, "Rev 1.03 p75 VSRTL sense threshold, vsense = 0")
VFS_FINE = ds(0.180, "V", S_TMC, "Rev 1.03 p75 VSRTH sense threshold, vsense = 1")
VFS_TOL = ds(0.05, "", S_TMC, "Rev 1.03 p75 ICOIL tolerance ±5 % with the internal reference")
R_BRXY = ds(0.020, "Ω", S_TMC, "Rev 1.03 p75 RBRxy internal resistance to the sense comparator")
RON = ds(0.21, "Ω", S_TMC, "Rev 1.03 p73 RDSon low side and high side max at 25 °C")
I_S_OP = ds(7.5e-3, "A", S_TMC, "Rev 1.03 p73 IS total supply current operating typ")
V5OUT_MAX = ds(5.25, "V", S_TMC, "Rev 1.03 p74 V5VOUT max")
VCP_REL = ds(5.25, "V", S_TMC, "Rev 1.03 p73 VVCP - VVS max (= VCC)")
RTH_TMC = ds(30, "K/W", S_TMC, "Rev 1.03 p77 Table 20.1 RTMJA, 2s2p board (#80: 4-layer, exposed-pad vias to the GND plane)")
K_RON_HOT = ds(1.5, "", S_TMC, "Rev 1.03 p13 3.5 High Motor Current: about 100 °C of temperature rise increases MOSFET resistance by roughly 50 %")
T_OTPW = ds(100, "°C", S_TMC, "Rev 1.03 p75 tOTPW overtemperature prewarning min")
TJ_OP = ds(125, "°C", S_TMC, "Rev 1.03 p72 20.1 TJ max operating")
C_VS_BULK = ds(100e-6, "F", S_TMC, "Rev 1.03 p11 3.1: minimum capacity of 100 µF near the driver")
VI_MAX_OVER = ds(0.5, "V", S_TMC, "Rev 1.03 p72 19 logic input voltage max VVIO + 0.5 V")
V_ESD_AP = ds(4e3, "V", S_TMC, "Rev 1.03 p72 19 VESDAP ESD protection for interface pins in application, HBM")
C_MOT_RANGE = (ds(100e-12, "F", S_TMC, "Rev 1.03 p14 3.7 / Figure 3.4: motor output capacitors 100 pF to 1 nF"),
               ds(1e-9, "F", S_TMC, "Rev 1.03 p14 3.7 / Figure 3.4: motor output capacitors 100 pF to 1 nF"))
F_PWM_MIN = ds(23.4e3, "Hz", S_TMC, "Rev 1.03 p37 Table 6.1 fPWM = 2/1024 fCLK at the 12 MHz internal clock (lowest setting)")
F_PWM_MAX = ds(58.5e3, "Hz", S_TMC, "Rev 1.03 p37 Table 6.1 fPWM = 2/410 fCLK at the 12 MHz internal clock (highest setting)")

# ---------------------------------------------------------------- VS bulk capacitor: Lelon VZH101M1VTR-0607 (VZH series)
K_RIPPLE_10K = ds(1.0, "", S_CVS, "Cat. 2025E3 p115 ripple current frequency multiplier 1.0 at 10 kHz and up")
F_RIPPLE_FULL = ds(10e3, "Hz", S_CVS, "Cat. 2025E3 p115 ripple current multiplier table: 10k up")
DC_END = ds(0.30, "", S_CVS, "Cat. 2025E3 p115 Endurance: capacitance change within ±30 % after 2,000 h at 105 °C (φD ≤ 6.3 mm)")

# ---------------------------------------------------------------- home input ESD clamp: PESD24VS1UL
VRWM_H = ds(24, "V", S_TVSH, "2 May 2024 p4 Table 6 VRWM max")
VBR_H_MIN = ds(26.5, "V", S_TVSH, "2 May 2024 p4 Table 6 VBR min at 25 °C")
IRM_H = ds(50e-9, "A", S_TVSH, "2 May 2024 p4 Table 6 IRM max at VRWM")
VCL_H = ds(70, "V", S_TVSH, "2 May 2024 p4 Table 6 VCL max at IPPM = 3 A, 8/20 µs")
VESD_H = ds(23e3, "V", S_TVSH, "2 May 2024 p3 Table 5 VESD IEC 61000-4-2 contact discharge")

# ---------------------------------------------------------------- motor supply eFuse: TPS259470A
VIN_EF_ABS = ds(28, "V", S_EF, "SLVSFC9C p7 6.1 VIN max")
VIN_EF_OP = ds(23, "V", S_EF, "SLVSFC9C p8 6.3 VIN max")
EN_MAX = ds(5, "V", S_EF, "SLVSFC9C p8 6.3 VEN/UVLO max")
V_EN_R = (ds(1.183, "V", S_EF, "SLVSFC9C p9 6.5 VUVLO(R) min"), ds(1.223, "V", S_EF, "SLVSFC9C p9 6.5 VUVLO(R) max"))
V_SD_F_MIN = ds(0.45, "V", S_EF, "SLVSFC9C p9 6.5 VSD(F) min: below it the device shuts down")
I_EN_LKG = ds(0.1e-6, "A", S_EF, "SLVSFC9C p9 6.5 IENLKG max")
RON_EF = ds(0.045, "Ω", S_EF, "SLVSFC9C p9 6.5 RON max, -40 to 125 °C")
ILIM_750 = (ds(3.960, "A", S_EF, "SLVSFC9C p9 6.5 ILIM min at RILM = 750 Ω"), ds(4.840, "A", S_EF, "SLVSFC9C p9 6.5 ILIM max at RILM = 750 Ω"))
ILIM_1650 = (ds(1.800, "A", S_EF, "SLVSFC9C p9 6.5 ILIM min at RILM = 1.65 kΩ"), ds(2.200, "A", S_EF, "SLVSFC9C p9 6.5 ILIM max at RILM = 1.65 kΩ"))
I_DVDT = (ds(0.81e-6, "A", S_EF, "SLVSFC9C p11 6.5 IdVdt min"), ds(3.82e-6, "A", S_EF, "SLVSFC9C p11 6.5 IdVdt max"))
K_DVDT = ds(2000, "V·pF/ms", S_EF, "SLVSFC9C p44 Equation 13: CdVdt(pF) = 2000 / SR(V/ms), at IdVdt typ")
I_DVDT_TYP = ds(2.21e-6, "A", S_EF, "SLVSFC9C p11 6.5 IdVdt typ")
I_TMR = (ds(1.2e-6, "A", S_EF, "SLVSFC9C p10 6.5 ITIMER min"), ds(2.5e-6, "A", S_EF, "SLVSFC9C p10 6.5 ITIMER max"))
DV_TMR = (ds(1.286, "V", S_EF, "SLVSFC9C p10 6.5 ΔVITIMER min"), ds(1.741, "V", S_EF, "SLVSFC9C p10 6.5 ΔVITIMER max"))
P_TSD_100MS = ds(4.0, "W", S_EF, "SLVSFC9C p45 Figure 8-3: about 4 W gives 100 ms to thermal shutdown, read from graph")
RTH_EF = ds(41.7, "K/W", S_EF, "SLVSFC9C p8 6.4 RθJA, 4-layer board with 8 thermal vias under the device (#80 layout constraint)")
TJ_EF = ds(125, "°C", S_EF, "SLVSFC9C p8 6.3 TJ max")

# ---------------------------------------------------------------- project decisions
I_RUN_MAX = decided(1.1, "A", "#127 (review decision A7, STRICT-05, 2026-10-27): firmware caps the run current at 1.1 A RMS (was 1.3 A, PR #58), so the driver stays at 0.8 x TJ max running continuously")
I_RUN_DEFAULT = decided(0.3, "A", "#310 Q15 (MartinLaza, 2026-12-22): default run current 0.3 A RMS (was 0.8 A, #34)")
I_RUN_DESIGN = decided(0.8, "A", "#34: the hardware is judged at 0.8 A RMS, the default until #310")
HOLD_FRAC = decided(0.3, "", "#34: IHOLD about 30 % of run current, judged at the 1.1 A cap")
I_HOLD_CAP = decided(0.33, "A", "#149 (review B3, STRICT2-02, 2026-10-28): firmware caps the standstill (hold) current "
                                 "at 0.33 A RMS, 30 % of the 1.1 A run cap (was 1.0 A)")
I_DRAW_BASE = decided(2.8, "A", "#34: Base Unit motor branch worst-case draw (Focusers 1-2)")
I_DRAW_EXT = decided(1.4, "A", "#34: Extension Module motor branch worst-case draw (Rotator)")
I_RIPPLE_CVS = decided(0.28, "A", "#127 (MartinLaza, 2026-10-28): VZH table Cat. 2025E3 p116 lists no 35 V 100 µF in 6.3 x 7.7; "
                       "rating taken from the same case at 25 V 100 µF, 280 mA RMS at 100 kHz, 105 °C (50 V parts in this case: 185 mA)")
R_COIL_MAX = decided(4.0, "Ω", "#127 (MartinLaza, 2026-10-28): highest coil resistance the ripple check covers (astronomy steppers 1.5-4 Ω)")
TRIP_MARGIN = decided(1.1, "", "REQ-PB PB-06: branch minimum trip ≥ 1.1x its worst draw")
V_RAIL_MAX = ip.ov_window()[1]  # +12V_IN can sit just below the OVLO backstop
V_TVS = ip.VC_TVS

# ---------------------------------------------------------------- no datasheet yet
C_EXTRA_MOTOR = assume(10e-6, "F", "ceramics on the motor rail besides the bulk capacitors (driver and eFuse decoupling)")

# ---------------------------------------------------------------- the design: reference -> (LCSC, value)
CHANNEL = {  # stepper_channel.kicad_sch, one per Stepper Channel
    "U1": ("C2150710", None), "RSA": ("C2929805", 0.10), "RSB": ("C2929805", 0.10),
    "CVS1": ("C176683", 100e-6), "CVS4": ("C176683", 100e-6), "CVS2": ("C307331", 100e-9), "CVS3": ("C307331", 100e-9),
    "C5V1": ("C377773", 2.2e-6), "C5V2": ("C307331", 100e-9), "CIO": ("C1525", 100e-9),
    "CCP": ("C1532", 22e-9), "CVCP": ("C307331", 100e-9),
    "RENN": ("C25744", 10e3),
    "RHPU": ("C25744", 10e3), "RHS": ("C25744", 10e3), "DH": ("C19077442", 6.2), "CH": ("C15195", 10e-9),
    "CMA1": ("C1537", 470e-12), "CMA2": ("C1537", 470e-12), "CMB1": ("C1537", 470e-12), "CMB2": ("C1537", 470e-12),
    "DHE": ("C477994", None),  # #81: motor output capacitors (Figure 3.4) and the home input ESD clamp
}
SUPPLY = {  # stepper_supply.kicad_sch, one per board; RILM is two resistors in parallel, value per board
    "U1": ("C3662799", None), "CIN": ("C307331", 100e-9), "CEO": ("C29823", 4.7e-6),  # #172: >= 1 uF at OUT
    "RILMA": ("C25867", 1.5e3), "RILMB": ("C25867", 1.5e3),  # Base: 750 Ω; Extension: 2 x 3.3 kΩ (C25890) = 1.65 kΩ
    "CDVDT": ("C1538", 4.7e-9), "CTMR": ("C1538", 4.7e-9),
    "REN": ("C25741", 100e3), "RFLT": ("C25744", 10e3),
}
ILIM_EXT_R = ("C25890", 3.3e3)
CHANNELS = {"Base": 2, "Ext": 1}
R_TOL, C_TOL, C_EL_TOL = 0.01, 0.10, 0.20

PARTS = load_parts()


def cpart(ref):
    return PARTS[CHANNEL[ref][0]]


def logic_zener(z):
    """Clamp on a 3.3 V logic input that has a pull-up (home, tach, servo bus): (VZ min, VZ max, leakage, lowest
    rated power) over the part and its alternative. The leakage is only taken where the datasheet tests it at or
    above the +3V3 maximum; a 3.3 V zener is far into its knee there and pulls the high level under VIH
    (review 2026-11-29, 2.2)."""
    alt = PARTS[z["alternative"]]
    assert min(z["ir_vr_v"], alt["ir_vr_v"]) >= lp.V3V3_MAX, "zener leakage is not specified at the +3V3 maximum"
    return (min(z["vz_min_v"], alt["vz_min_v"]), max(z["vz_max_v"], alt["vz_max_v"]), max(z["ir_a"], alt["ir_a"]),
            min(z["power_w"], alt["power_w"]))


def cval(ref):
    return CHANNEL[ref][1]


def spart(ref):
    return PARTS[SUPPLY[ref][0]]


def sval(ref):
    return SUPPLY[ref][1]


def i_rms_fs(corner):
    """Full-scale RMS coil current (CS = 31): corner -1 lowest, +1 highest (VFS and sense resistor tolerance).
    TMC2209 p50: IRMS = (CS+1)/32 x VFS / (RSENSE + 20 mΩ) / √2."""
    vfs = VFS * (1 + corner * VFS_TOL)
    rs = cval("RSA") * (1 - corner * cpart("RSA")["tolerance"])
    return vfs / (rs + R_BRXY) / 2 ** 0.5


def cs_for(i_rms):
    """Current-scale setting firmware uses for a requested RMS current (nominal), clamped to 0-31."""
    nominal = VFS / (cval("RSA") + R_BRXY) / 2 ** 0.5
    return max(0, min(31, int(i_rms / nominal * 32) - 1))


def tmc_loss(i_rms):
    """Driver loss for both coils at an RMS current: each coil current flows through one high-side and one low-side
    FET (RDSon hot), plus the quiescent supply at the rail."""
    return 2 * i_rms ** 2 * 2 * RON * K_RON_HOT + I_S_OP * po.VS_MAX


def cvs_ripple(i_rms, in_phase):
    """RMS chopper ripple in each VS electrolytic (CVS1, CVS4 share it; the 100 nF ceramics are ~40 Ω at the chopper
    frequency and carry almost none). Each bridge draws its coil current from VS during the on-time D = |i| R / VS, so
    its ripple is |i| sqrt(D (1 - D)); no back-EMF (holding or slow), highest coil resistance, lowest rail.
    Uncorrelated bridges add in power; averaging i = Ipk sin over the electrical cycle gives
    Ipk² (a 4/(3π) - a² 3/8) per bridge with a = Ipk R / VS. In phase, the bound is |ia| + |ib| ≤ √2 Ipk at D(Ipk)."""
    ipk = i_rms * 2 ** 0.5
    a = ipk * R_COIL_MAX / (po.VS_MIN - 2 * RON_EF * I_DRAW_BASE)
    if in_phase:
        i_drv = 2 ** 0.5 * ipk * (min(a, 0.5) * (1 - min(a, 0.5))) ** 0.5  # D (1 - D) peaks at D = 0.5
    else:
        i_drv = (2 * ipk ** 2 * (a * 4 / (3 * 3.141592653589793) - a ** 2 * 3 / 8)) ** 0.5
    return i_drv / 2


def ilim(board):
    """(min, max) eFuse current limit: the RILM resistor pair hits the datasheet table rows exactly."""
    return ILIM_750 if board == "Base" else ILIM_1650


def r_ilm(board):
    r = sval("RILMA") if board == "Base" else ILIM_EXT_R[1]
    return r / 2


def c_bulk():
    """Nominal VS bulk per channel: the electrolytics (#127: two per driver)."""
    return cval("CVS1") + cval("CVS4")


def c_motor(board):
    """Highest capacitance the eFuse charges: bulk per channel at +20 % plus ceramics."""
    return CHANNELS[board] * (c_bulk() * (1 + C_EL_TOL) + cval("CVS2") + cval("CVS3")) + C_EXTRA_MOTOR


def checks():
    out = []
    v_lo, v_hi = lp.V3V3_MIN, lp.V3V3_MAX

    # ST-01: supply ranges
    out.append(at_most("ST-01", "motor rail (OVLO backstop max) / TMC2209 VS max", V_RAIL_MAX / VS_OP_MAX, 0.8, ""))
    out.append(at_most("ST-01", "TVS clamp vs TMC2209 VS abs max", V_TVS, VS_ABS, "V", "transient"))
    out.append(at_least("ST-01", "lowest rail vs TMC2209 VS min", po.VS_MIN - 2 * RON_EF * I_DRAW_BASE, VS_OP_MIN, "V"))
    out.append(at_least("ST-01", "+3V3 min vs VCC_IO min", v_lo, VIO_RANGE[0], "V"))
    out.append(at_most("ST-01", "motor rail (OVLO backstop max) / eFuse VIN max", V_RAIL_MAX / VIN_EF_OP, 0.8, ""))
    out.append(at_most("ST-01", "TVS clamp vs eFuse VIN abs max", V_TVS, VIN_EF_ABS, "V", "transient"))

    # ST-02: current setting covers the user range and stays within the guideline
    out.append(at_least("ST-02", f"full-scale current, low corner / {I_RUN_MAX:g} A user maximum", i_rms_fs(-1) / I_RUN_MAX, 1.0, ""))
    cs = cs_for(I_RUN_MAX)
    i_hi = (cs + 1) / 32 * i_rms_fs(+1)
    out.append(at_most("ST-02", f"{I_RUN_MAX:g} A setting at the high corner / IRMS guideline", i_hi / I_RMS_GUIDE, 1.0, "",
                       f"CS = {cs}"))
    out.append(at_most("ST-02", "peak coil current at that setting / IOx peak", i_hi * 2 ** 0.5 / I_PEAK, 0.8, ""))

    # ST-03: driver heat. #127: continuous running at the run current cap stays at 0.8 x TJ max; 0.8 A and
    # holding stay under the overtemperature prewarning (thermal design case of #34: holding plus short moves)
    p = tmc_loss(I_RUN_MAX)
    out.append(at_most("ST-03", f"TMC2209 TJ, run current cap {I_RUN_MAX:g} A, continuous", po.TA_MAX + p * RTH_TMC,
                       0.8 * TJ_OP, "°C", f"P = {p:.2f} W"))
    for name, i in ((f"run current {I_RUN_DESIGN:g} A, continuous", I_RUN_DESIGN),
                    (f"holding at 30 % of {I_RUN_MAX:g} A", HOLD_FRAC * I_RUN_MAX)):
        p = tmc_loss(i)
        out.append(at_most("ST-03", f"TMC2209 TJ, {name}", po.TA_MAX + p * RTH_TMC, T_OTPW, "°C",
                           f"P = {p:.2f} W; below the overtemperature prewarning"))

    # ST-13: the firmware uses vsense = 1 for all currents (#346). The datasheet gives the ±5 % for vsense = 0 only
    step = VFS_FINE / (cval("RSA") + R_BRXY) / 2 ** 0.5 / 32
    worst = (1 + VFS_TOL) * (cval("RSA") + R_BRXY) / (cval("RSA") * (1 - cpart("RSA")["tolerance"]) + R_BRXY)
    ihold = int(I_HOLD_CAP / step) - 1
    out.append(at_most("ST-13", "highest run current, vsense = 1", 32 * step, I_RUN_MAX, "A",
                       f"CS = 31, steps of {1e3 * step:.1f} mA; {32 * step * worst:.2f} A at the high corner"))
    out.append(at_most("ST-13", "highest hold current, vsense = 1, high corner", (ihold + 1) * step * worst, I_HOLD_CAP, "A",
                       f"IHOLD = {ihold}, {(ihold + 1) * step:.3f} A nominal; ±5 % assumed for vsense = 1 too"))

    # ST-04: sense resistors
    out.append(at_most("ST-04", f"RSENSE power at {I_RUN_MAX:g} A RMS run / rating", I_RUN_MAX ** 2 * cval("RSA")
                       / cpart("RSA")["power_w"], 0.5, ""))
    out.append(at_most("ST-04", "RSENSE power at standstill (hold cap, coil peak) / rating",
                       (I_HOLD_CAP * 2 ** 0.5) ** 2 * cval("RSA") / cpart("RSA")["power_w"], 0.5, ""))

    # ST-05: driver capacitors (Figure 3.1)
    c_eol = c_bulk() * (1 - C_EL_TOL) * (1 - DC_END)
    out.append(at_least("ST-05", "VS bulk (CVS1 + CVS4, low tolerance, end of life) / 100 µF minimum", c_eol / C_VS_BULK,
                        1.0, "", f"2 x 100 µF, {1e6 * c_eol:.0f} µF after -20 % and the -30 % endurance drift"))
    for ref in ("CVS1", "CVS4"):
        out.append(at_most("ST-05", f"{ref} working voltage / rating", V_RAIL_MAX / cpart(ref)["voltage_v"], 0.8, ""))
        out.append(at_most("ST-05", f"TVS clamp / {ref} rating", V_TVS / cpart(ref)["voltage_v"], 0.8, ""))
    # #127: chopper ripple in the electrolytics; running at the 1.1 A cap (and moving) is a bring-up measurement
    out.append(at_least("ST-05", "lowest chopper frequency / full ripple rating frequency", F_PWM_MIN / F_RIPPLE_FULL, 1.0,
                        "", f"multiplier {K_RIPPLE_10K:g}"))
    for name, i, ph in ((f"holding at 30 % of {I_RUN_MAX:g} A, bridges in phase", HOLD_FRAC * I_RUN_MAX, True),
                        (f"slow at {I_RUN_DESIGN:g} A, bridges uncorrelated", I_RUN_DESIGN, False)):
        r = cvs_ripple(i, ph)
        out.append(at_most("ST-05", f"CVS1/CVS4 ripple, {name} / rating", r / (I_RIPPLE_CVS * K_RIPPLE_10K), 1.0, "",
                           f"{1e3 * r:.0f} mA each, coil {R_COIL_MAX:g} Ω"))
    for ref, v in (("CVS2", V_RAIL_MAX), ("CVS3", V_RAIL_MAX), ("C5V1", V5OUT_MAX), ("C5V2", V5OUT_MAX),
                   ("CIO", v_hi), ("CCP", V_RAIL_MAX + VCP_REL), ("CVCP", VCP_REL)):
        out.append(at_least("ST-05", f"{ref} rating / working voltage", cpart(ref)["voltage_v"] / v, 2.0, ""))

    # ST-06: logic interface (STEP, DIR, ENN, DIAG at 3.3 V; ENN pulled up per channel)
    out.append(at_most("ST-06", "MCU output high vs TMC2209 logic input max", v_hi, v_hi + VI_MAX_OVER, "V",
                       "VCC_IO = +3V3, so the levels match"))
    i_enn = v_hi / (cval("RENN") * (1 - R_TOL) / CHANNELS["Base"])
    out.append(at_most("ST-06", "MCU sink current on ENN (Base: two pull-ups in parallel) / 2 mA", i_enn / 2e-3, 1.0, ""))

    # ST-07: home input, survives the motor rail on the pin
    # pull-up on the connector side; the zener holds the pin at VZ min at most
    vz_lo, vz_hi, i_zl, p_z = logic_zener(cpart("DH"))
    v_open = v_lo - i_zl * (cval("RHPU") + cval("RHS")) * (1 + R_TOL)
    out.append(at_least("ST-07", "home input open (pull-up less the zener leakage) / MCU VIH", v_open / (mcu.VIH_K * v_hi), 1.1, "",
                        f"{v_open:.2f} V"))
    out.append(at_most("ST-07", "home input closed / MCU VIL", 0.0, mcu.VIL_K * v_lo, "V"))
    i_fault = (V_RAIL_MAX - vz_lo) / (cval("RHS") * (1 - R_TOL))
    out.append(at_most("ST-07", "DH power with the motor rail on the home pin / rating", i_fault * vz_hi / p_z, 0.8, ""))
    out.append(at_most("ST-07", "RHS power with the motor rail on the home pin / rating",
                       i_fault ** 2 * cval("RHS") / cpart("RHS")["power_w"], 0.5, ""))
    out.append(at_most("ST-07", "RHPU power with the motor rail on the home pin / rating",
                       (V_RAIL_MAX - v_lo) ** 2 / cval("RHPU") / cpart("RHPU")["power_w"], 0.5, ""))
    out.append(at_most("ST-07", "home input on the zener vs the FT pin abs max", vz_hi, v_lo + po.V_PIN_OVER,
                       "V"))

    # ST-12: ESD at the motor connector (#81, IEC 61000-4-2 level 4)
    c_m = cval("CMA1")
    out.append(at_least("ST-12", "motor output capacitor vs TMC2209 3.7 minimum", c_m, C_MOT_RANGE[0], "F",
                        f"strike {esd.V_CONTACT / 1e3:g} kV against {V_ESD_AP / 1e3:g} kV HBM on the pins"))
    out.append(at_most("ST-12", "motor output capacitor vs TMC2209 3.7 maximum", c_m, C_MOT_RANGE[1], "F"))
    p_cm = 4 * c_m * (1 + C_TOL) * V_RAIL_MAX ** 2 * F_PWM_MAX
    out.append(at_most("ST-12", "chopper loss of the 4 output capacitors / driver loss at 0.8 A", p_cm / tmc_loss(I_RUN_DESIGN),
                       0.05, "", f"{1e3 * p_cm:.1f} mW at the highest PWM_FREQ"))
    # the 2x ceramic rule covers the working voltage; the TVS clamp is a transient, judged at 100 % (#150, REQ-ST)
    for v, name, k in ((V_RAIL_MAX, "working voltage", 2.0), (V_TVS, "TVS clamp", 1.0)):
        out.append(at_least("ST-12", f"motor output capacitor rating / {name}", cpart("CMA1")["voltage_v"] / v, k, "",
                            "body diodes hold the pin within VS + 1 V" + (", transient at 100 %" if k == 1.0 else "")))
    out.append(at_least("ST-12", "DHE standoff / motor rail (OVLO backstop max)", VRWM_H / V_RAIL_MAX, 1.0, ""))
    out.append(at_least("ST-12", "DHE breakdown min / TVS clamp", VBR_H_MIN / V_TVS, 1.0, "",
                        "off with the motor rail on the home pin, even at the input TVS clamp"))
    out.append(at_least("ST-12", "DHE ESD rating / level 4 contact", VESD_H / esd.V_CONTACT, 1.0, ""))
    i_cl = (VCL_H - vz_lo) / (cval("RHS") * (1 - R_TOL))
    out.append(at_most("ST-12", "current into DH behind RHS at the DHE clamp", i_cl, 10e-3, "A",
                       f"VCL {VCL_H:g} V; the pin stays on the zener"))
    out.append(at_most("ST-12", "DHE leakage x RHPU / home input high margin", IRM_H * cval("RHPU"),
                       0.1 * (v_open - mcu.VIH_K * v_hi), "V"))

    # ST-08: motor supply eFuse per board
    for board, draw in (("Base", I_DRAW_BASE), ("Ext", I_DRAW_EXT)):
        lo, hi = ilim(board)
        out.append(at_least("ST-08", f"{board} eFuse minimum trip / worst draw", lo / draw, TRIP_MARGIN, "",
                            f"RILM {r_ilm(board):.0f} Ω, {lo:.2f}-{hi:.2f} A"))
        p_on = draw ** 2 * RON_EF
        out.append(at_most("ST-08", f"{board} eFuse TJ at its worst draw", po.TA_MAX + p_on * RTH_EF, 0.8 * TJ_EF, "°C",
                           f"P = {p_on:.2f} W"))
        # inrush (Equations 13-15), fastest slew = highest IdVdt, smallest CdVdt
        sr = K_DVDT / (sval("CDVDT") * 1e12 * (1 - C_TOL)) * I_DVDT[1] / I_DVDT_TYP  # V/ms
        i_inrush = sr * 1e3 * c_motor(board)
        p_inrush = i_inrush * V_RAIL_MAX / 2
        t_rise = V_RAIL_MAX / sr * 1e-3
        out.append(at_most("ST-08", f"{board} inrush current / minimum trip", i_inrush / lo, 0.5, "",
                           f"{1e3 * i_inrush:.0f} mA at {sr:.2f} V/ms"))
        out.append(at_most("ST-08", f"{board} inrush power vs 100 ms-to-shutdown power", p_inrush, P_TSD_100MS, "W",
                           f"rise {1e3 * t_rise:.0f} ms"))
        sr_slow = K_DVDT / (sval("CDVDT") * 1e12 * (1 + C_TOL)) * I_DVDT[0] / I_DVDT_TYP
        out.append(at_most("ST-08", f"{board} slowest rise time", V_RAIL_MAX / sr_slow * 1e-3, 0.2, "s",
                           "motors ready within 200 ms of enable"))
    t_tmr_min = sval("CTMR") * (1 - C_TOL) * DV_TMR[0] / I_TMR[1]
    t_tmr_max = sval("CTMR") * (1 + C_TOL) * DV_TMR[1] / I_TMR[0]
    out.append(at_least("ST-08", "current-limit blanking, min", t_tmr_min, 1e-3, "s", "rides through a motor start"))
    out.append(at_most("ST-08", "current-limit blanking, max", t_tmr_max, 10e-3, "s", "a jammed output is cut within 10 ms"))
    out.append(at_least("ST-08", "CDVDT rating / (VIN + 5 V)", spart("CDVDT")["voltage_v"] / (V_RAIL_MAX + 5), 2.0, ""))
    out.append(at_least("ST-08", "CIN rating / rail", spart("CIN")["voltage_v"] / V_RAIL_MAX, 2.0, ""))
    out.append(at_least("ST-08", "CEO rating / rail", spart("CEO")["voltage_v"] / V_RAIL_MAX, 2.0, "",
                        "#172: 4.7 uF X7R 1206 keeps >= 1 uF (SLVSFC9C 8.4.1) at 15 V even at -60 % DC bias"))

    # ST-09: enable and fault lines (off at power-up)
    v_en_reset = I_EN_LKG * sval("REN") * (1 + R_TOL)
    out.append(at_most("ST-09", "EN with its driver in reset / shutdown threshold", v_en_reset / V_SD_F_MIN, 0.5, "",
                       "off at power-up"))
    out.append(at_least("ST-09", "EN driven high / UVLO rising max", v_lo / V_EN_R[1], 1.5, "", "the pull-down only loads the driver"))
    out.append(at_most("ST-09", "EN driven high / EN max", v_hi / EN_MAX, 1.0, ""))
    out.append(at_most("ST-09", "FLT pull-up current / 2 mA", v_hi / (sval("RFLT") * (1 - R_TOL)) / 2e-3, 1.0, ""))
    return out


def report():
    lines = ["Stepper channel (per channel):", "", "| Ref | Part | Value |", "|---|---|---|"]
    lines += [f"| {r} | {PARTS[c]['mpn']} ({c}) | {v if v is not None else ''} |" for r, (c, v) in CHANNEL.items()]
    lines += ["", "Motor supply (per board; RILM pair: Base 2 x 1.5 kΩ, Extension 2 x 3.3 kΩ):", "",
              "| Ref | Part | Value |", "|---|---|---|"]
    lines += [f"| {r} | {PARTS[c]['mpn']} ({c}) | {v if v is not None else ''} |" for r, (c, v) in SUPPLY.items()]
    lines += ["", f"Full-scale coil current {i_rms_fs(-1):.2f}-{i_rms_fs(+1):.2f} A RMS; {I_RUN_MAX:g} A is CS = {cs_for(I_RUN_MAX)}. "
                  f"Driver loss at {I_RUN_MAX:g} A continuous: {tmc_loss(I_RUN_MAX):.2f} W "
                  f"(TJ {po.TA_MAX + tmc_loss(I_RUN_MAX) * RTH_TMC:.0f} °C: firmware acts on the prewarning). "
                  f"VS electrolytic ripple at {I_RUN_MAX:g} A slow: {1e3 * cvs_ripple(I_RUN_MAX, False):.0f}-"
                  f"{1e3 * cvs_ripple(I_RUN_MAX, True):.0f} mA each (bring-up measurement).", ""]
    lines += ["| Req | Check | Value | Limit | Result | Note |", "|---|---|---|---|---|---|"]
    lines += [c.line() for c in checks()]
    lines += ["", "Assumptions still open:"]
    lines += [f"- {p:g} {p.unit}: {p.src[len('ASSUMPTION '):]}" for p in Param.registry[FIRST:]
              if p.src.startswith("ASSUMPTION")]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
