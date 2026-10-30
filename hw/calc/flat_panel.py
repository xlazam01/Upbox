"""Flat Panel Port (REQ-FP): component values and checks for servo_rail.kicad_sch (TPS5430 buck with switched feedback,
TPS259470L eFuse with OVLO, Servo V+ divider to the MCU ADC, SERVO_OUT conditioning) and light_output.kicad_sch (TPS259470L eFuse,
LM3409 constant-current buck in parallel with an AO3401A PWM switch; no current monitor, #126). Both are on the Base Unit.

Run `python hw/calc/flat_panel.py` for the report that goes into the design note; the tests assert every check.
Application circuits: TPS5430 SLVS632L Figure 7-1 p12 and 7.2.1.2 p13-17; LM3409 SNVS602L 9.2.2 p28-32 (analog
dimming); TPS25947 SLVSFC9C 8.2.2 p44-45 and 8.3.1 p60-61 (output capacitor); Flat Panel Port ESD #81."""
import math

import input_protection as ip
import logic_power as lp
import esd
import fan_output as fn
import mcu
import power_output as po
import stepper as st
from calc import Param, assume, at_least, at_most, decided, ds, load_parts

FIRST = len(Param.registry)  # this module's own inputs start here (the report lists only these)

S_BUCK = "ti-tps5430-datasheet.pdf"
S_LED = "ti-lm3409-datasheet.pdf"
S_EF = st.S_EF
S_D = "mdd-ss34-datasheet.pdf"
S_L = "chilisin-mhcc10040-datasheet.pdf"
S_PFET = lp.S_PFET
S_MCU = mcu.S_MCU

# ---------------------------------------------------------------- Servo Rail buck: TPS5430DDAR
VIN_BUCK_ABS = ds(40, "V", S_BUCK, "SLVS632L p4 5.1 VIN to GND max")
VIN_BUCK_OP = (ds(5.5, "V", S_BUCK, "SLVS632L p4 5.3 input voltage min"), ds(36, "V", S_BUCK, "SLVS632L p4 5.3 input voltage max"))
VREF_BUCK = (ds(1.196, "V", S_BUCK, "SLVS632L p5 5.5 VFB min, TJ -40 to 125 °C"),
             ds(1.221, "V", S_BUCK, "SLVS632L p5 5.5 VFB typ"),
             ds(1.245, "V", S_BUCK, "SLVS632L p5 5.5 VFB max, TJ -40 to 125 °C"))
FSW_BUCK = (ds(400e3, "Hz", S_BUCK, "SLVS632L p5 5.5 fSW min"), ds(600e3, "Hz", S_BUCK, "SLVS632L p5 5.5 fSW max"))
D_MAX_K = ds(0.87, "", S_BUCK, "SLVS632L p16 Equation 13: maximum duty cycle 87 % (5.5 DMAX min)")
D_MIN_K = ds(0.12, "", S_BUCK, "SLVS632L p17 Equation 14: minimum controllable on-time factor")
RDS_BUCK = ds(0.230, "Ω", S_BUCK, "SLVS632L p5 5.5 RDSON(HS) max at VIN = 12 V (Equations 13 and 14 use it)")
RDS_BUCK_MIN_EQ = ds(0.110, "Ω", S_BUCK, "SLVS632L p17 Equation 14 on-resistance term")
K_IND_MAX = ds(0.3, "", S_BUCK, "SLVS632L p14 7.2.1.2.4.1 KIND 0.2 to 0.3 yields good results")
L_RANGE = (ds(10e-6, "H", S_BUCK, "SLVS632L p14 7.2.1.2.4.1 inductor values 10 µH to 100 µH"),
           ds(100e-6, "H", S_BUCK, "SLVS632L p14 7.2.1.2.4.1 inductor values 10 µH to 100 µH"))
K_FCO = ds(85, "", S_BUCK, "SLVS632L p15 Equation 7: fCO = fLC² / (85 x VOUT)")
FCO_RANGE = (ds(3e3, "Hz", S_BUCK, "SLVS632L p15 7.2.1.2.4.2 crossover 3 kHz to 30 kHz desirable"),
             ds(30e3, "Hz", S_BUCK, "SLVS632L p15 7.2.1.2.4.2 crossover 3 kHz to 30 kHz desirable"))
F_P2 = ds(54e3, "Hz", S_BUCK, "SLVS632L p17 7.2.1.2.8.2 internal compensation pole fp2 = 54 kHz")
C_BOOT = ds(0.01e-6, "F", S_BUCK, "SLVS632L p16 7.2.1.2.6 the BOOT capacitor must be 0.01 µF")
V_BOOT_CAP = ds(10, "V", S_BUCK, "SLVS632L p4 5.1 note 3: BOOT capacitors rated for at least 10 V")
C_IN_BUCK = ds(10e-6, "F", S_BUCK, "SLVS632L p13 7.2.1.2.3 recommended decoupling capacitor 10 µF X5R/X7R")
VD_MARGIN = ds(0.5, "V", S_BUCK, "SLVS632L p16 7.2.1.2.7 catch diode reverse voltage above VIN(MAX) + 0.5 V")
K_PSW = ds(0.01, "", S_BUCK, "SLVS632L p17 7.2.1.2.8.3 Psw = VIN x IOUT x 0.01")
K_PQ = ds(0.01, "A", S_BUCK, "SLVS632L p17 7.2.1.2.8.3 Pq = VIN x 0.01")
RTH_BUCK = ds(45, "K/W", S_BUCK, "SLVS632L p4 5.4 RθJA on the TPS5430EVM (the design figure; JESD 51-7 is comparison only)")
TJ_BUCK = ds(125, "°C", S_BUCK, "SLVS632L p4 5.3 operating TJ max")
TSD_BUCK = ds(135, "°C", S_BUCK, "SLVS632L p5 5.5 TJ(SD) min")

# ---------------------------------------------------------------- catch, re-circulating and clamp diodes: SS34
VR_D = ds(40, "V", S_D, "Rev 2024A5 p1 SS34 VRRM")
IF_D = ds(3.0, "A", S_D, "Rev 2024A5 p1 I(AV)")
IFSM_D = ds(80, "A", S_D, "Rev 2024A5 p1 IFSM 8.3 ms")
VF_D = ds(0.55, "V", S_D, "Rev 2024A5 p1 VF max at 3.0 A, SS32-SS34")
RTH_D = ds(70, "K/W", S_D, "Rev 2024A5 p1 typical thermal resistance, 5 x 5 mm pads (note 2)")
TJ_D = ds(125, "°C", S_D, "Rev 2024A5 p1 operating junction temperature max")

# ---------------------------------------------------------------- inductor: MHCC10040-150M (both bucks)
V_L_ABS = ds(30, "V", S_L, "MHCC/MHCI series p4 note: absolute maximum voltage 30 VDC")

# ---------------------------------------------------------------- Light Output driver: LM3409MY
VIN_LED_ABS = ds(45, "V", S_LED, "SNVS602L p4 7.1 VIN, EN, UVLO to GND max (LM3409)")
VIN_LED_OP = (ds(6, "V", S_LED, "SNVS602L p4 7.3 VIN min"), ds(42, "V", S_LED, "SNVS602L p4 7.3 VIN max (LM3409)"))
A_ADJ_TYP = ds(0.198, "", S_LED, "SNVS602L p6 7.5 VCST typ 198 mV at VADJ = 1 V")
I_ADJ_TYP = ds(5e-6, "A", S_LED, "SNVS602L p6 7.5 IADJ typ")
A_ADJ = (ds(0.188, "", S_LED, "SNVS602L p6 7.5 VCST min 188 mV at VADJ = 1 V"),
         ds(0.208, "", S_LED, "SNVS602L p6 7.5 VCST max 208 mV at VADJ = 1 V"))
VCST_OC_MAX = ds(0.261, "V", S_LED, "SNVS602L p6 7.5 VCST max at VADJ = VADJ-OC (IADJ clamped)")
VADJ_OC_MIN = ds(1.189, "V", S_LED, "SNVS602L p6 7.5 VADJ-OC min: the IADJ clamp")
I_ADJ = (ds(3.8e-6, "A", S_LED, "SNVS602L p6 7.5 IADJ min"), ds(6.4e-6, "A", S_LED, "SNVS602L p6 7.5 IADJ max"))
V_GATE_SWING = (ds(5.5, "V", S_LED, "SNVS602L p6 7.5 VIN - VCC min (PGATE low level)"),
                ds(6.5, "V", S_LED, "SNVS602L p6 7.5 VIN - VCC max"))
I_IN_LED = ds(2e-3, "A", S_LED, "SNVS602L p6 7.5 IIN operating, not switching, typ")
VOFT = (ds(1.122, "V", S_LED, "SNVS602L p6 7.5 VOFT min"), ds(1.243, "V", S_LED, "SNVS602L p6 7.5 VOFT typ"),
        ds(1.364, "V", S_LED, "SNVS602L p6 7.5 VOFT max"))
C_COFF_PAR = ds(20e-12, "F", S_LED, "SNVS602L p13 Equation 4: 20 pF parasitic at COFF")
T_ON_MIN = ds(211e-9, "s", S_LED, "SNVS602L p6 7.5 tON-MIN max")
V_RIPPLE_MIN = ds(24e-3, "V", S_LED, "SNVS602L p15 Equation 11: iL-PP-MIN > 24 mV / RSNS")
F_SW_PRACTICAL = ds(1e6, "Hz", S_LED, "SNVS602L p15 8.3.5 above 1 MHz may be difficult to obtain")
V_UVLO_LED = (ds(1.175, "V", S_LED, "SNVS602L p6 7.5 VUVLO-R min"), ds(1.311, "V", S_LED, "SNVS602L p6 7.5 VUVLO-R max"))
I_UVLO_HYS = ds(22e-6, "A", S_LED, "SNVS602L p6 7.5 IUVLO-HYS typ")
V_EN_LED = ds(1.74, "V", S_LED, "SNVS602L p6 7.5 VEN-TH rising max")
V_EN_LED_OFF = ds(0.5, "V", S_LED, "SNVS602L p16 8.3.6 logic low below 0.5 V")
I_EN_LED = ds(10e-9, "A", S_LED, "SNVS602L p6 7.5 IEN typ")
C_VCC_MIN = ds(1e-6, "F", S_LED, "SNVS602L p16 VCC bypassed to VIN with at least 1 µF ceramic")
QG_MAX_LED = ds(30e-9, "C", S_LED, "SNVS602L p22 9.1.8 rule of thumb Qg < 30 nC")
K_FET_V = ds(1.15, "", S_LED, "SNVS602L p21 9.1.8 / p22 9.1.9 PFET and diode rated 15 % above VIN max")
K_CIN = ds(1.75, "", S_LED, "SNVS602L p21 9.1.7 input capacitance 75 % above CIN-MIN")
RTH_LED = ds(54.4, "K/W", S_LED, "SNVS602L p5 7.4 RθJA HVSSOP-10")
TJ_LED = ds(125, "°C", S_LED, "SNVS602L p4 7.3 TJ max")

# ---------------------------------------------------------------- P-FET: AO3401A (LM3409 switch and PWM switch)
VDS_PFET = lp.VDS_PFET
VGS_PFET = lp.VGS_PFET
ID_PFET_70 = ds(3.2, "A", S_PFET, "Rev 3.1 p1 ID continuous at TA = 70 °C")
RDS_PFET_45 = ds(0.060, "Ω", S_PFET, "Rev 3.1 p2 RDS(ON) max at VGS = -4.5 V, 25 °C")
RDS_PFET_25 = ds(0.085, "Ω", S_PFET, "Rev 3.1 p2 RDS(ON) max at VGS = -2.5 V, 25 °C")
V_RDS_25 = ds(2.5, "V", S_PFET, "Rev 3.1 p2 RDS(ON) test point VGS = -2.5 V")
V_RDS_45 = ds(4.5, "V", S_PFET, "Rev 3.1 p2 RDS(ON) test point VGS = -4.5 V")
QG_PFET = ds(7e-9, "C", S_PFET, "Rev 3.1 p2 Qg(4.5 V) typ")
QGD_PFET = ds(2.5e-9, "C", S_PFET, "Rev 3.1 p2 Qgd typ")
RTH_PFET = ds(125, "K/W", S_PFET, "Rev 3.1 p1 RθJA steady state max, 1 in² 2 oz board")
TJ_PFET = ds(150, "°C", S_PFET, "Rev 3.1 p1 TJ max")
IDM_PFET = ds(27, "A", S_PFET, "Rev 3.1 p1 IDM pulsed drain current -27 A")

# ---------------------------------------------------------------- eFuses: TPS259470L (shared datasheet with REQ-ST)
VOV_R = (ds(1.183, "V", S_EF, "SLVSFC9C p9 6.5 VOV(R) min"), ds(1.223, "V", S_EF, "SLVSFC9C p9 6.5 VOV(R) max"))
VOV_F_TYP = ds(1.09, "V", S_EF, "SLVSFC9C p9 6.5 VOV(F) typ")
I_OV_LKG = ds(0.1e-6, "A", S_EF, "SLVSFC9C p9 6.5 IOVLKG max")
K_ILIM = ds(3334, "Ω·A", S_EF, "SLVSFC9C p30 Equation 5: RILM = 3334 / ILIM")
ILIM_3320 = (ds(0.850, "A", S_EF, "SLVSFC9C p9 6.5 ILIM min at RILM = 3.32 kΩ"), ds(1.150, "A", S_EF, "SLVSFC9C p9 6.5 ILIM max at RILM = 3.32 kΩ"))
RILM_RANGE = (ds(549, "Ω", S_EF, "SLVSFC9C p8 6.3 RILM min"), ds(6650, "Ω", S_EF, "SLVSFC9C p8 6.3 RILM max"))
VIN_EF_MIN = ds(2.7, "V", S_EF, "SLVSFC9C p8 6.3 VIN min")
VOUT_EF_ABS = ds(28, "V", S_EF, "SLVSFC9C p7 6.1 VOUT max: min(28, VIN + 21)")
VOUT_EF_PLS = ds(-0.8, "V", S_EF, "SLVSFC9C p7 6.1 VOUT,PLS minimum output voltage pulse (< 1 µs)")
C_OUT_EF = ds(1e-6, "F", S_EF, "SLVSFC9C p61 8.3.1 low-ESR capacitor larger than 1 µF at the OUT pin")

# ---------------------------------------------------------------- Servo V+ sense on PA2 (MCU ADC)
ET_ADC = ds(6.5, "LSB", S_MCU, "DS13560 Rev 2 p103 Table 63 ET max, 2 V < VDDA < 3.6 V, full temperature range")
C_ADC = ds(5e-12, "F", S_MCU, "DS13560 Rev 2 p102 Table 62 CADC internal sample and hold capacitor typ")

# ---------------------------------------------------------------- servo signal ESD clamp: PESD24VS1UL (ratings in REQ-ST)
CD_SE = ds(50e-12, "F", st.S_TVSH, "2 May 2024 p4 Table 6 Cd max at VR = 0 V")

# ---------------------------------------------------------------- MCU DAC (light setpoint on PA4)
DAC_HEADROOM = ds(0.2, "V", S_MCU, "DS13560 Rev 2 p107 Table 64 VDAC_OUT buffer on: 0.2 V to VREF+ - 0.2 V")
DAC_RL_MIN = ds(5e3, "Ω", S_MCU, "DS13560 Rev 2 p107 Table 64 RL min with the buffer on")

# ---------------------------------------------------------------- project decisions
SETTINGS = {"5 V": (5.0, ()), "6 V": (6.0, ("RSELA",)), "7.4 V": (7.4, ("RSELA", "RSELB"))}  # select lines on
SETTING_TOL = decided(0.07, "", "REQ-FP FP-02: each Servo Rail setting within ±7 % over tolerance; PA2 reads the real value (FP-11)")
I_SERVO_PEAK = decided(3, "A", "#35: Servo Rail about 3 A peak")
I_SERVO_CONT = decided(1.5, "A", "PR #63 decision 2026-10-26: continuous Servo Rail rating; above it firmware limits to 10 s")
READBACK_TOL = decided(0.07, "", "Servo V+ readback without VREFINT correction, as wide as the FP-02 setting tolerance (#126 follow-up)")
V_OVLO_DET = decided(2.0, "V", "firmware: Servo eFuse EN high and Servo V+ below 2 V means OVLO (or a short); latch EN off (FP-03)")
I_LIGHT = decided(1.0, "A", "#35: Light Output rating 1 A, both modes")
I_LIGHT_FS_MAX = decided(1.1, "A", "review decision A5 (#126): DAC full scale gives at most 1.1 A at the worst corner")
I_LIGHT_FS_MIN = decided(0.59, "A", "#150 (MartinLaza 2026-10-28, STRICT2-05): 15 k / 4.7 k, 0.59 A accepted at the low corner "
                         "(0.65 A with 5.1 k on #126)")
VF_LED = (decided(3, "V", "REQ-FP FP-08: constant-current panels from one white LED (3 V)"),
          decided(10, "V", "#35: constant-current panels up to Vf about 10 V"))
F_PWM = fn.F_PWM  # one timer (TIM15) for FAN_PWM and LIGHT_PWM, #83 and review decision A6 (STRICT-09)
F_SET_PWM = decided(40e3, "Hz", "ADR 0010: on a G0B0 the light setpoint is TIM14 PWM; REQ-FP: firmware runs it at ≥ 40 kHz (1600 steps)")
BAUD_SERVO = decided(1e6, "bit/s", "#12: Feetech STS/SCS bus at 1 Mbaud (RC PWM is far slower)")
TRIP_MARGIN = st.TRIP_MARGIN
VS_MIN, TA_MAX = po.VS_MIN, po.TA_MAX
V_RAIL_MAX = ip.ov_window()[1]  # +12V_IN can sit just below the input OVLO backstop
V_RAIL_NOM = (po.VS_MIN + po.VS_MAX) / 2
V_TVS = ip.VC_TVS

ESR_MIN_K = decided(0.5, "", "STRICT-14 (MartinLaza, 2026-10-28): polymer COUT ESR taken as low as half the 100 kHz "
                             "maximum; jieerrui-ma-series-datasheet.pdf Rev 2.0 p3 lists the maximum only")

# ---------------------------------------------------------------- no source yet
V_SERVO_ABS = assume(9.0, "V", "highest Servo Rail voltage an HV (2S, 8.4 V) servo tolerates while the OVLO acts; to confirm")
V_OVERSHOOT = assume(0.2, "V", "TPS5430 overshoot on a 3 A load release with 2 x 220 µF (~ΔI / (2π fCO C)); bench")
K_RON_HOT = assume(1.25, "", "AO3401A RDS(on) at TJ ~100 °C over 25 °C (Figure 4 shape; 75 vs 50 mΩ at -10 V)")
V_PLATEAU = assume(2.0, "V", "AO3401A Miller plateau magnitude (no curve value read)")
C_SERVO = assume(470e-6, "F", "largest input capacitance of a supported digital servo")
C_LINE = assume(150e-12, "F", "servo signal cable (≤ 1 m) plus servo input capacitance")
ETA_LED = assume(0.9, "", "LM3409 efficiency for the duty-cycle estimate (datasheet suggests 85-100 %)")
C_BIAS = assume(0.7, "", "4.7 µF 50 V X7R 1206 capacitance left at 11-16 V DC bias; no capacitor datasheet")
K_BODY_PLS = assume(1.0, "", "AO3401A body diode takes the IDM pulse for an ESD strike (~50 ns); no diode pulse rating listed")

# ---------------------------------------------------------------- the design: reference -> (LCSC, value)
SERVO = {  # servo_rail.kicad_sch
    "U1": ("C9864", None), "CIN1": ("C29823", 4.7e-6), "CIN2": ("C29823", 4.7e-6), "CBOOT": ("C15195", 10e-9),
    "D1": ("C8678", None), "L1": ("C285792", 15e-6), "COUT1": ("C46550469", 220e-6), "COUT2": ("C46550469", 220e-6),
    "RFB1": ("C25744", 10e3), "RFB2": ("C25890", 3.3e3), "RSELA": ("C25744", 10e3), "RSELB": ("C25744", 10e3),
    "QSELA": ("C8545", None), "QSELB": ("C8545", None), "RGSA": ("C25741", 100e3), "RGSB": ("C25741", 100e3),
    "U2": ("C3662793", None), "CEF": ("C49678", 100e-9), "ROV1": ("C25752", 12e3), "ROV2": ("C4109", 2e3),
    "RILMA": ("C25867", 1.5e3), "RILMB": ("C25867", 1.5e3), "CDVDT": ("C1538", 4.7e-9), "CTMR": ("C1538", 4.7e-9),
    "REN": ("C25741", 100e3), "RFLT": ("C25744", 10e3), "DOUT": ("C8678", None),
    "RVS1": ("C25741", 100e3), "RVS2": ("C25779", 33e3), "CVS": ("C307331", 100e-9),  # Servo V+ to PA2, no INA226
    "RSM": ("C25117", 470), "DZ": ("C19077421", None), "RPU": ("C25744", 10e3), "RSC": ("C21190", 1e3),
    "CEO": ("C29823", 4.7e-6), "DSE": ("C477994", None),  # #81: eFuse OUT capacitor (8.3.1) and servo signal ESD clamp
}
LIGHT = {  # light_output.kicad_sch
    "U1": ("C3662793", None), "CEF": ("C49678", 100e-9), "RILM": ("C25879", 2.2e3), "CDVDT": ("C1538", 4.7e-9),
    "CTMR": ("C1538", 4.7e-9), "REN": ("C25741", 100e3), "RFLT": ("C25744", 10e3),
    "U2": ("C527401", None), "CIN1": ("C29823", 4.7e-6), "CIN2": ("C29823", 4.7e-6), "CVCC": ("C52923", 1e-6),
    "RSNS1": ("C2929805", 0.1), "RSNS2": ("C2929805", 0.1), "RSNS3": ("C2929805", 0.1),  # RSNS1 + (RSNS2 ‖ RSNS3)
    "Q1": ("C15127", None), "D1": ("C8678", None), "L1": ("C285792", 15e-6),
    "ROFF": ("C25756", 15e3), "COFF": ("C1530", 220e-12), "RUV1": ("C25744", 10e3), "RUV2": ("C25792", 47e3),
    "RADJ1": ("C25756", 15e3), "RADJ2": ("C25900", 4.7e3), "CADJ": ("C5378", 220e-9), "RENL": ("C25741", 100e3),  # #126
    "Q2": ("C15127", None), "RG1": ("C4410", 1e3), "RG2": ("C17944", 2e3), "Q3": ("C8545", None),
    "RPWM": ("C25741", 100e3), "DOUT": ("C8678", None),  # #126: no shunt or INA226 (review decision A5)
    "CEO": ("C29823", 4.7e-6),  # #172: eFuse OUT capacitor on LIGHT_VIN (8.3.1)
}
R_TOL, C_TOL = 0.01, 0.10

PARTS = load_parts()


def spart(ref):
    return PARTS[SERVO[ref][0]]


def sval(ref):
    return SERVO[ref][1]


def lpart(ref):
    return PARTS[LIGHT[ref][0]]


def lval(ref):
    return LIGHT[ref][1]


def par(*r):
    return 1 / sum(1 / x for x in r)


# ---------------------------------------------------------------- Servo Rail
def v_setting(name, corner=0):
    """Servo Rail voltage for a setting (SLVS632L Equation 12): corner -1 lowest, 0 nominal, +1 highest."""
    sel = SETTINGS[name][1]
    vref = VREF_BUCK[corner + 1]
    r1 = sval("RFB1") * (1 + corner * R_TOL)
    legs = [sval("RFB2") * (1 - corner * R_TOL)]
    rds = fn.rds_q(lp.V3V3_MIN)  # select FET gate driven from +3V3, source at ground
    legs += [sval(r) * (1 - corner * R_TOL) + (rds if corner < 0 else 0) for r in sel]
    return vref * (1 + r1 / par(*legs))


def v_any_lines(corner=+1):
    """Highest voltage over every combination of the two select lines (a stuck line included)."""
    vref = VREF_BUCK[corner + 1]
    r1 = sval("RFB1") * (1 + corner * R_TOL)
    out = []
    for sel in ((), ("RSELA",), ("RSELB",), ("RSELA", "RSELB")):
        legs = [sval("RFB2") * (1 - corner * R_TOL)] + [sval(r) * (1 - corner * R_TOL) for r in sel]
        out.append(vref * (1 + r1 / par(*legs)))
    return max(out)


def ovlo_window():
    """(min, max) rising OVLO trip on the Servo Rail eFuse input (SLVSFC9C Equation 2)."""
    lo = VOV_R[0] * (1 + sval("ROV1") * (1 - R_TOL) / (sval("ROV2") * (1 + R_TOL)))
    hi = VOV_R[1] * (1 + sval("ROV1") * (1 + R_TOL) / (sval("ROV2") * (1 - R_TOL))) + I_OV_LKG * sval("ROV1")
    return lo, hi


def f_co(vout, k_lc=1.0):
    """Loop crossover from the output filter (SLVS632L Equation 7); k_lc scales L x C for tolerance."""
    lc = sval("L1") * (sval("COUT1") + sval("COUT2")) * k_lc
    return 1 / (4 * math.pi ** 2 * lc * K_FCO * vout)


def f_esr(esr, c):
    return 1 / (2 * math.pi * esr * c)


def k_ind(vout, vin, l, fsw, iout):
    return vout * (vin - vout) / (vin * l * fsw * iout)


def buck_loss(vout, vin, iout):
    """TPS5430 loss (SLVS632L 7.2.1.2.8.3)."""
    return iout ** 2 * RDS_BUCK * vout / vin + vin * iout * K_PSW + vin * K_PQ


def diode_loss(vout, vin, iout):
    return (1 - vout / vin) * iout * VF_D


def vs_ratio(corner=0):
    """Servo V+ divider ratio RVS2 / (RVS1 + RVS2); corner +1 highest."""
    r1 = sval("RVS1") * (1 - corner * R_TOL)
    r2 = sval("RVS2") * (1 + corner * R_TOL)
    return r2 / (r1 + r2)


def readback_err(v):
    """Worst relative Servo V+ readback error: divider tolerance, VDDA anywhere in its range against the nominal
    3.3 V the firmware assumes, and the ADC total error."""
    out = 0.0
    for c in (-1, 1):
        for vref in (lp.V3V3_MIN, lp.V3V3_MAX):
            for et in (-ET_ADC, ET_ADC):
                code = v * vs_ratio(c) / vref * 2 ** po.ADC_BITS + et
                out = max(out, abs(code * po.VDDA / 2 ** po.ADC_BITS / vs_ratio() / v - 1))
    return out


def servo_ilim():
    return st.ILIM_750  # RILM 2 x 1.5 kΩ = 750 Ω, the datasheet row (as the Base Unit motor supply)


# ---------------------------------------------------------------- Light Output
def light_ilim():
    """(min, max) Light eFuse current limit: Equation 5 at 2.2 kΩ, with the ±15 % spread of the 3.32 kΩ table row
    (no row between 1.65 kΩ and 3.32 kΩ; the 3.32 kΩ row is the wider of the two neighbours)."""
    typ = K_ILIM / lval("RILM")
    i_3320 = K_ILIM / 3320
    return typ * ILIM_3320[0] / i_3320 * (1 - R_TOL), typ * ILIM_3320[1] / i_3320 * (1 + R_TOL)


def r_sns(corner=0):
    r = lval("RSNS1") + par(lval("RSNS2"), lval("RSNS3"))
    return r * (1 + corner * lpart("RSNS1")["tolerance"])


def t_off(vo, corner=0):
    """LM3409 off-time (SNVS602L Equation 4); corner +1 longest."""
    voft = VOFT[corner + 1]
    r = lval("ROFF") * (1 + corner * R_TOL)
    c = lval("COFF") * (1 + corner * C_TOL) + C_COFF_PAR
    return -r * c * math.log(1 - voft / vo)


def ripple(vo, corner=0):
    """Inductor ripple ΔiL = VO x tOFF / L (SNVS602L p14); corner +1 largest."""
    l = lval("L1") * (1 - corner * lpart("L1")["tolerance"])
    return vo * t_off(vo, corner) / l


def ripple_range():
    vos = [VF_LED[0] + i * (VF_LED[1] - VF_LED[0]) / 10 for i in range(11)]
    return min(ripple(v, -1) for v in vos), max(ripple(v, +1) for v in vos)


def adj_divider(v_dac, corner=0):
    """IADJ voltage from the DAC through RADJ1 / RADJ2, plus the pin's own 5 µA source; corner +1 highest."""
    r1 = lval("RADJ1") * (1 - corner * R_TOL)
    r2 = lval("RADJ2") * (1 + corner * R_TOL)
    i_adj = I_ADJ[0] if corner < 0 else I_ADJ[1]
    return v_dac * r2 / (r1 + r2) + i_adj * par(r1, r2)


def dac_full_scale(corner):
    """DAC (or G0B0 PWM) full scale. The 0.2 V headroom is only the buffer's guaranteed linear range, not a ceiling,
    so the high corner takes the full VREF+ (#150, STRICT2-05); the low corner keeps the headroom."""
    if corner > 0:
        return lp.V3V3_MAX
    return lp.V3V3_MIN - DAC_HEADROOM


def i_led(vadj, corner):
    """Average LED current (SNVS602L Equation 10) at an IADJ voltage; corner -1 lowest."""
    vcst = vadj * A_ADJ[0 if corner < 0 else 1]
    _, rip_max = ripple_range()
    rip_min, _ = ripple_range()
    il_max = vcst / r_sns(-corner)
    return max(0.0, il_max - (rip_max if corner < 0 else rip_min) / 2)


def i_led_typ():
    """LED current at DAC full scale on a typical part: nominal 3.3 V, resistors and VCST, the largest nominal ripple."""
    v_dac = (lp.V3V3_MIN + lp.V3V3_MAX) / 2 - DAC_HEADROOM
    r1, r2 = lval("RADJ1"), lval("RADJ2")
    vadj = v_dac * r2 / (r1 + r2) + I_ADJ_TYP * par(r1, r2)
    vos = [VF_LED[0] + i * (VF_LED[1] - VF_LED[0]) / 10 for i in range(11)]
    return vadj * A_ADJ_TYP / r_sns() - max(ripple(v) for v in vos) / 2


def led_point(vo, vin):
    """(duty, fsw, tON) of the LM3409 at an LED voltage and input voltage (SNVS602L Equation 12), nominal tOFF."""
    d = min(1.0, vo / (ETA_LED * vin))
    toff = t_off(vo)
    fsw = (1 - d) / toff
    return d, fsw, (d / fsw if fsw > 0 else float("inf"))


def pwm_vgs(vin):
    return vin * lval("RG1") / (lval("RG1") + lval("RG2"))


def pwm_switch_loss(vin):
    """Switching loss of the PWM P-FET at 1 A and F_PWM: Miller charge through the divider (on) or RG1 (off)."""
    r_on = par(lval("RG1"), lval("RG2"))
    t_on = QGD_PFET * r_on / (pwm_vgs(vin) - V_PLATEAU)
    t_off = QGD_PFET * lval("RG1") / V_PLATEAU
    return 0.5 * vin * I_LIGHT * (t_on + t_off) * F_PWM, t_on, t_off


def checks():
    out = []
    v_lo, v_hi = lp.V3V3_MIN, lp.V3V3_MAX
    ov_lo, ov_hi = ovlo_window()

    # FP-01: supply ranges
    out.append(at_most("FP-01", "rail max / TPS5430 VIN max", V_RAIL_MAX / VIN_BUCK_OP[1], 0.8, ""))
    out.append(at_most("FP-01", "TVS clamp vs TPS5430 VIN abs max", V_TVS, VIN_BUCK_ABS, "V", "transient"))
    out.append(at_least("FP-01", "lowest rail vs TPS5430 VIN min", VS_MIN, VIN_BUCK_OP[0], "V"))
    out.append(at_most("FP-01", "rail max / LM3409 VIN max", V_RAIL_MAX / VIN_LED_OP[1], 0.8, ""))
    out.append(at_most("FP-01", "TVS clamp vs LM3409 VIN abs max", V_TVS, VIN_LED_ABS, "V", "transient"))
    out.append(at_most("FP-01", "rail max / eFuse VIN max (Light, and Servo with a failed buck)", V_RAIL_MAX / st.VIN_EF_OP, 0.8, ""))
    out.append(at_most("FP-01", "TVS clamp vs eFuse VIN abs max", V_TVS, st.VIN_EF_ABS, "V", "transient"))
    out.append(at_least("FP-01", "lowest Servo Rail setting vs eFuse VIN min", v_setting("5 V", -1), VIN_EF_MIN, "V"))

    # FP-02: Servo Rail settings
    for name, (nom, _) in SETTINGS.items():
        lo, hi = v_setting(name, -1), v_setting(name, +1)
        out.append(at_least("FP-02", f"{name} setting, low corner / nominal", lo / nom, 1 - SETTING_TOL, "", f"{lo:.2f} V"))
        out.append(at_most("FP-02", f"{name} setting, high corner / nominal", hi / nom, 1 + SETTING_TOL, "", f"{hi:.2f} V"))
    out.append(at_most("FP-02", "highest voltage over any select-line combination / 7.4 V setting high corner",
                       v_any_lines(+1) / v_setting("7.4 V", +1), 1.0, "", "a stuck line never raises the rail"))

    # FP-03: never 12 V on the Servo Rail
    out.append(at_least("FP-03", "OVLO trip min vs 7.4 V setting high corner + overshoot", ov_lo,
                        v_setting("7.4 V", +1) + V_OVERSHOOT, "V"))
    out.append(at_most("FP-03", "OVLO trip max vs servo limit", ov_hi, V_SERVO_ABS, "V"))
    out.append(at_least("FP-03", "lowest Servo V+ reading (5 V setting, low corner) / OVLO detect threshold",
                        v_setting("5 V", -1) * (1 - READBACK_TOL) / V_OVLO_DET, 1.5, "", "EN high and below 2 V: OVLO, latch off"))
    out.append(at_most("FP-03", "OVLO max on PA2 / ADC full scale (VDDA min)", ov_hi * vs_ratio(+1) / v_lo, 0.8, "",
                       f"reads up to {v_lo / vs_ratio(+1):.1f} V"))
    out.append(at_most("FP-03", "OVLO divider current at the trip / eFuse leakage x 100", I_OV_LKG * 100,
                       ov_lo / (sval("ROV1") + sval("ROV2")), "A", "leakage does not move the trip"))

    # FP-04: TPS5430 power stage
    l_lo = sval("L1") * (1 - spart("L1")["tolerance"])
    out.append(at_least("FP-04", "L1 within the datasheet's 10-100 µH range", l_lo, L_RANGE[0], "H"))
    for name in SETTINGS:
        v = v_setting(name)
        out.append(at_most("FP-04", f"KIND at {name}, lowest L and fSW, rail max", k_ind(v, V_RAIL_MAX, l_lo, FSW_BUCK[0], I_SERVO_PEAK),
                           K_IND_MAX, ""))
    i_pk = servo_ilim()[1] + v_setting("7.4 V") * (V_RAIL_MAX - v_setting("7.4 V")) / (1.6 * V_RAIL_MAX * l_lo * FSW_BUCK[0])
    out.append(at_most("FP-04", "L1 peak current at the eFuse limit max / Isat", i_pk / spart("L1")["isat_a"], 1.0, "",
                       "Equation 6 with the output held at the eFuse limit"))
    out.append(at_most("FP-04", "L1 RMS at 3 A / Irms", I_SERVO_PEAK / spart("L1")["irms_a"], 0.8, ""))
    out.append(at_most("FP-04", "TVS clamp vs L1 voltage max", V_TVS, V_L_ABS, "V"))
    v_max = D_MAX_K * (VS_MIN - I_SERVO_PEAK * RDS_BUCK + VF_D) - I_SERVO_PEAK * spart("L1")["dcr_ohm"] - VF_D
    out.append(at_least("FP-04", "highest reachable output at VS min and 3 A / 7.4 V setting high corner", v_max,
                        v_setting("7.4 V", +1), "V", "Equation 13"))
    v_min = D_MIN_K * (V_RAIL_MAX + VF_D) - VF_D
    out.append(at_most("FP-04", "lowest controllable output at rail max, no load / 5 V setting low corner", v_min,
                       v_setting("5 V", -1), "V", "Equation 14"))
    for name in SETTINGS:
        v = v_setting(name)
        lo, hi = f_co(v, (1 + spart("L1")["tolerance"]) * (1 + 0.2)), f_co(v, (1 - spart("L1")["tolerance"]) * (1 - 0.2))
        out.append(at_least("FP-04", f"crossover at {name}, highest L x C", lo, FCO_RANGE[0], "Hz"))
        out.append(at_most("FP-04", f"crossover at {name}, lowest L x C", hi, FCO_RANGE[1], "Hz"))
    fco_max = f_co(v_setting("5 V"), (1 - spart("L1")["tolerance"]) * (1 - 0.2))
    for ref, p in (("COUT1", spart("COUT1")), ("COUT1 alternative", PARTS[spart("COUT1")["alternative"]])):
        out.append(at_least("FP-04", f"{ref} ESR zero (max ESR, +20 % C) / highest crossover",
                            f_esr(p["esr_ohm"], sval("COUT1") * 1.2) / fco_max, 1.0, ""))
    out.append(at_most("FP-04", "COUT ESR zero at minimum ESR vs compensation pole fp2",
                       f_esr(spart("COUT1")["esr_ohm"] * ESR_MIN_K, sval("COUT1")), F_P2, "Hz"))
    out.append(at_most("FP-04", "COUT voltage with a failed (shorted) buck / rating", V_RAIL_MAX / spart("COUT1")["voltage_v"], 0.8, ""))
    out.append(at_most("FP-04", "TVS clamp / COUT rating", V_TVS / spart("COUT1")["voltage_v"], 1.0, "", "transient, failed buck only"))
    i_cout = v_setting("5 V") * (V_RAIL_MAX - v_setting("5 V")) / (V_RAIL_MAX * l_lo * FSW_BUCK[0] * 12 ** 0.5)
    out.append(at_most("FP-04", "COUT ripple current / rating (one capacitor carries all)", i_cout / spart("COUT1")["ripple_a"], 0.8, "",
                       "Equation 11"))
    out.append(at_least("FP-04", "CIN (2 x 4.7 µF at DC bias) / recommended 10 µF",
                        (sval("CIN1") + sval("CIN2")) * C_BIAS / C_IN_BUCK, 0.6, "", "the 470 µF rail bulk sits on the same rail"))
    out.append(at_least("FP-04", "CIN rating / rail max", spart("CIN1")["voltage_v"] / V_RAIL_MAX, 2.0, ""))
    out.append(at_least("FP-04", "CBOOT value / required 10 nF", sval("CBOOT") / C_BOOT, 1.0, ""))
    out.append(at_least("FP-04", "CBOOT rating / 10 V", spart("CBOOT")["voltage_v"] / V_BOOT_CAP, 1.0, ""))
    out.append(at_least("FP-04", "D1 VRRM vs rail max + 0.5 V", VR_D, V_RAIL_MAX + VD_MARGIN, "V"))
    out.append(at_most("FP-04", "TVS clamp vs D1 VRRM", V_TVS, VR_D, "V"))
    i_d = (1 - v_setting("5 V", -1) / V_RAIL_MAX) * I_SERVO_PEAK
    out.append(at_most("FP-04", "D1 average current at 3 A, 5 V, rail max / IF(AV)", i_d / IF_D, 0.8, ""))

    # FP-05: Servo Rail heat
    for name in SETTINGS:
        v = v_setting(name)
        p_b = max(buck_loss(v, vin, I_SERVO_CONT) for vin in (VS_MIN, V_RAIL_MAX))
        out.append(at_most("FP-05", f"TPS5430 TJ at {I_SERVO_CONT:g} A continuous, {name}", TA_MAX + p_b * RTH_BUCK,
                           0.8 * TJ_BUCK, "°C", f"P = {p_b:.2f} W"))
        p_d = diode_loss(v, V_RAIL_MAX, I_SERVO_CONT)
        out.append(at_most("FP-05", f"D1 TJ at {I_SERVO_CONT:g} A continuous, {name}", TA_MAX + p_d * RTH_D, 0.8 * TJ_D, "°C",
                           f"P = {p_d:.2f} W"))
    p_pk = max(buck_loss(v_setting(n), vin, I_SERVO_PEAK) for n in SETTINGS for vin in (VS_MIN, V_RAIL_MAX))
    out.append(at_most("FP-05", "TPS5430 TJ at 3 A sustained vs thermal shutdown min", TA_MAX + p_pk * RTH_BUCK, TSD_BUCK, "°C",
                       f"P = {p_pk:.2f} W; firmware ends a 3 A stall, not the buck"))

    # FP-06: Servo Rail eFuse
    lo, hi = servo_ilim()
    out.append(at_least("FP-06", "Servo eFuse minimum trip / 3 A peak", lo / I_SERVO_PEAK, TRIP_MARGIN, "", f"{lo:.2f}-{hi:.2f} A"))
    p_on = I_SERVO_PEAK ** 2 * st.RON_EF
    out.append(at_most("FP-06", "Servo eFuse TJ at 3 A", TA_MAX + p_on * st.RTH_EF, 0.8 * st.TJ_EF, "°C", f"P = {p_on:.2f} W"))
    v_in = v_setting("7.4 V", +1)
    sr = st.K_DVDT / (sval("CDVDT") * 1e12 * (1 - C_TOL)) * st.I_DVDT[1] / st.I_DVDT_TYP
    i_inrush = sr * 1e3 * C_SERVO
    out.append(at_most("FP-06", "Servo inrush current into the servo capacitance / minimum trip", i_inrush / lo, 0.5, "",
                       f"{1e3 * i_inrush:.0f} mA"))
    out.append(at_most("FP-06", "Servo inrush power vs 100 ms-to-shutdown power", i_inrush * v_in / 2, st.P_TSD_100MS, "W"))
    sr_slow = st.K_DVDT / (sval("CDVDT") * 1e12 * (1 + C_TOL)) * st.I_DVDT[0] / st.I_DVDT_TYP
    out.append(at_most("FP-06", "Servo Rail slowest rise time", v_in / sr_slow * 1e-3, 0.2, "s"))

    # FP-07: Light eFuse
    lo, hi = light_ilim()
    out.append(at_least("FP-07", "Light eFuse minimum trip / 1 A rating", lo / I_LIGHT, TRIP_MARGIN, "", f"{lo:.2f}-{hi:.2f} A"))
    out.append(at_least("FP-07", "RILM within the datasheet range", lval("RILM"), RILM_RANGE[0], "Ω"))
    out.append(at_most("FP-07", "Light eFuse limit max / P-FET ID at 70 °C", hi / ID_PFET_70, 0.8, ""))
    out.append(at_most("FP-07", "Light eFuse limit max / SS34 IF(AV)", hi / IF_D, 0.8, ""))
    p_on = I_LIGHT ** 2 * st.RON_EF
    out.append(at_most("FP-07", "Light eFuse TJ at 1 A", TA_MAX + p_on * st.RTH_EF, 0.8 * st.TJ_EF, "°C"))
    c_light = (lval("CIN1") + lval("CIN2") + lval("CEO")) * (1 + C_TOL) + lval("CVCC")
    i_inrush = st.K_DVDT / (lval("CDVDT") * 1e12 * (1 - C_TOL)) * st.I_DVDT[1] / st.I_DVDT_TYP * 1e3 * c_light
    out.append(at_most("FP-07", "Light inrush current / minimum trip", i_inrush / lo, 0.5, ""))
    out.append(at_least("FP-07", "Light CEO after tolerance and bias / SLVSFC9C 8.3.1 minimum",
                        lval("CEO") * (1 - C_TOL) * C_BIAS, C_OUT_EF, "F", "#172"))
    out.append(at_least("FP-07", "Light CEO rating / rail", lpart("CEO")["voltage_v"] / V_RAIL_MAX, 2.0, ""))
    t_tmr_min = lval("CTMR") * (1 - C_TOL) * st.DV_TMR[0] / st.I_TMR[1]
    t_tmr_max = lval("CTMR") * (1 + C_TOL) * st.DV_TMR[1] / st.I_TMR[0]
    out.append(at_least("FP-07", "current-limit blanking min (both eFuses)", t_tmr_min, 1e-3, "s"))
    out.append(at_most("FP-07", "current-limit blanking max (both eFuses)", t_tmr_max, 10e-3, "s"))

    # FP-08: constant-current mode (LM3409)
    rip_min, rip_max = ripple_range()
    out.append(at_least("FP-08", "smallest ripple vs 24 mV / RSNS", rip_min, V_RIPPLE_MIN / r_sns(-1), "A", "Equation 11"))
    vadj_lo = adj_divider(dac_full_scale(-1), -1)
    vadj_hi = adj_divider(dac_full_scale(+1), +1)
    out.append(at_most("FP-08", "IADJ at DAC full scale, high corner / IADJ clamp min", vadj_hi / VADJ_OC_MIN, 1.0, "",
                       f"DAC full scale gives {vadj_lo:.2f}-{vadj_hi:.2f} V; the current follows the DAC up to full scale"))
    i_fs_lo, i_fs_hi = i_led(vadj_lo, -1), i_led(vadj_hi, +1)
    out.append(at_most("FP-08", "LED current at DAC full scale, worst corner / 1.1 A", i_fs_hi / I_LIGHT_FS_MAX, 1.0, "",
                       f"{i_fs_hi:.2f} A (STRICT-13)"))
    out.append(at_least("FP-08", "LED current at DAC full scale, low corner", i_fs_lo, I_LIGHT_FS_MIN, "A",
                        f"typical part {i_led_typ():.2f} A (3 V panel); 1 A is not reached on every part (#126 option 1)"))
    out.append(at_most("FP-08", "LED current with the DAC floating / rating", i_led(I_ADJ[1] * lval("RADJ2") * (1 + R_TOL), +1)
                       / I_LIGHT, 0.05, "", "and EN is pulled low anyway"))
    il_fault = VCST_OC_MAX / r_sns(-1)
    out.append(at_most("FP-08", "peak current with IADJ clamped (fault) / L1 Isat", il_fault / lpart("L1")["isat_a"], 0.8, ""))
    out.append(at_least("FP-08", "DAC load (RADJ1 + RADJ2) vs RL min", lval("RADJ1") + lval("RADJ2"), DAC_RL_MIN, "Ω"))
    tau = par(lval("RADJ1"), lval("RADJ2")) * lval("CADJ")
    out.append(at_most("FP-08", f"IADJ ripple with {F_SET_PWM / 1e3:g} kHz setpoint PWM (G0B0) / full scale",
                       1 / (4 * F_SET_PWM * tau), 0.01, "", f"τ = {1e3 * tau:.2f} ms"))
    fsw_max, ton_min = 0.0, 1.0
    for vo in VF_LED:
        for vin in (VS_MIN, V_RAIL_MAX):
            d, fsw, ton = led_point(vo, vin)
            if d < 1:
                fsw_max, ton_min = max(fsw_max, fsw), min(ton_min, ton)
    out.append(at_most("FP-08", "highest switching frequency", fsw_max, F_SW_PRACTICAL, "Hz"))
    out.append(at_least("FP-08", "shortest on-time vs tON-MIN", ton_min, 1.5 * T_ON_MIN, "s", "50 % margin"))
    _, _, ton_n = led_point(9, V_RAIL_NOM)
    c_min = I_LIGHT * ton_n / (0.05 * V_RAIL_NOM) * K_CIN
    out.append(at_least("FP-08", "CIN at DC bias / 1.75 x CIN-MIN (9 V panel, nominal rail, 5 % ripple)",
                        (lval("CIN1") + lval("CIN2")) * C_BIAS / c_min, 1.0, "", "Equation 21"))
    out.append(at_least("FP-08", "CVCC / 1 µF", lval("CVCC"), C_VCC_MIN, "F"))
    out.append(at_least("FP-08", "CVCC rating / VIN - VCC max", lpart("CVCC")["voltage_v"] / V_GATE_SWING[1], 2.0, ""))
    out.append(at_least("FP-08", "Q1 VDS vs 1.15 x rail max", VDS_PFET, K_FET_V * V_RAIL_MAX, "V"))
    out.append(at_most("FP-08", "TVS clamp vs Q1 VDS", V_TVS, VDS_PFET, "V"))
    out.append(at_most("FP-08", "Q1 gate swing / VGS max", V_GATE_SWING[1] / VGS_PFET, 0.8, ""))
    out.append(at_least("FP-08", "Q1 gate drive vs the 4.5 V RDS(on) point", V_GATE_SWING[0], V_RDS_45, "V"))
    out.append(at_most("FP-08", "Q1 Qg vs 30 nC rule of thumb", QG_PFET, QG_MAX_LED, "C"))
    p_q1 = (I_LIGHT * (1 + (rip_max / I_LIGHT) ** 2 / 12) ** 0.5) ** 2 * RDS_PFET_45 * K_RON_HOT \
        + 0.5 * V_RAIL_MAX * I_LIGHT * 2 * QGD_PFET * 7.8 / (V_GATE_SWING[0] - V_PLATEAU) * fsw_max
    out.append(at_most("FP-08", "Q1 TJ (D = 1 conduction plus switching)", TA_MAX + p_q1 * RTH_PFET, 0.8 * TJ_PFET, "°C",
                       f"P = {p_q1:.2f} W"))
    p_d1 = (1 - VF_LED[0] / (ETA_LED * V_RAIL_MAX)) * I_LIGHT * VF_D
    out.append(at_most("FP-08", "D1 TJ (3 V panel, rail max)", TA_MAX + p_d1 * RTH_D, 0.8 * TJ_D, "°C", f"P = {p_d1:.2f} W"))
    out.append(at_least("FP-08", "D1 VRRM vs 1.15 x rail max", VR_D, K_FET_V * V_RAIL_MAX, "V"))
    out.append(at_most("FP-08", "RSNS1 power at 1 A (D = 1) / rating", I_LIGHT ** 2 * lval("RSNS1") / lpart("RSNS1")["power_w"], 0.5, ""))
    p_led = V_RAIL_MAX * (I_IN_LED + QG_PFET * fsw_max)
    out.append(at_most("FP-08", "LM3409 TJ (bias and gate drive)", TA_MAX + p_led * RTH_LED, 0.8 * TJ_LED, "°C"))
    uv = lambda v, c: v * (1 + lval("RUV2") * (1 + c * R_TOL) / (lval("RUV1") * (1 - c * R_TOL)))  # noqa: E731
    out.append(at_most("FP-08", "UVLO turn-on max vs VS min", uv(V_UVLO_LED[1], +1), VS_MIN, "V"))
    out.append(at_least("FP-08", "UVLO turn-on min vs LM3409 VIN min", uv(V_UVLO_LED[0], -1), VIN_LED_OP[0], "V",
                        f"hysteresis {I_UVLO_HYS * lval('RUV2'):.2f} V typ"))

    # FP-09: PWM mode (AO3401A + 2N7002)
    out.append(at_most("FP-09", "PWM gate at rail max / VGS max", pwm_vgs(V_RAIL_MAX) / VGS_PFET, 0.8, ""))
    out.append(at_most("FP-09", "PWM gate at the TVS clamp vs VGS max", pwm_vgs(V_TVS), VGS_PFET, "V", "transient"))
    out.append(at_least("FP-09", "PWM gate at VS min vs the 2.5 V RDS(on) point", pwm_vgs(VS_MIN), V_RDS_25, "V"))
    p_sw, t_on, t_off_ = pwm_switch_loss(V_RAIL_MAX)
    p_q2 = I_LIGHT ** 2 * RDS_PFET_25 * K_RON_HOT + p_sw
    out.append(at_most("FP-09", f"Q2 TJ at 1 A, {F_PWM / 1e3:g} kHz, rail max", TA_MAX + p_q2 * RTH_PFET, 0.8 * TJ_PFET, "°C",
                       f"P = {p_q2:.2f} W (switching {p_sw:.2f} W)"))
    out.append(at_most("FP-09", f"Q2 edges / {F_PWM / 1e3:g} kHz PWM period", (t_on + t_off_) * F_PWM, 0.1, "",
                       f"on {1e6 * t_on:.2f} µs, off {1e6 * t_off_:.2f} µs"))
    i_div = V_RAIL_MAX / (lval("RG1") + lval("RG2"))
    out.append(at_most("FP-09", "RG2 power at rail max (100 % duty) / rating", i_div ** 2 * lval("RG2") / lpart("RG2")["power_w"], 0.5, ""))
    out.append(at_most("FP-09", "RG1 power at rail max / rating", i_div ** 2 * lval("RG1") / lpart("RG1")["power_w"], 0.5, ""))
    out.append(at_most("FP-09", "TVS clamp / Q3 VDS", V_TVS / lpart("Q3")["voltage_v"], 0.8, ""))
    out.append(at_least("FP-09", "MCU high vs Q3 VGS(th) max", v_lo, lpart("Q3")["vgs_th_max_v"], "V"))

    # FP-10: everything off (and 5 V) while the expander and the MCU are in reset
    for sheet, ref in (("Servo", "REN"), ("Light", "REN")):
        r = (SERVO if sheet == "Servo" else LIGHT)[ref][1]
        out.append(at_most("FP-10", f"{sheet} eFuse EN in reset / shutdown threshold", st.I_EN_LKG * r * (1 + R_TOL) / st.V_SD_F_MIN,
                           0.5, ""))
    out.append(at_least("FP-10", "eFuse EN driven high / UVLO rising max", v_lo / st.V_EN_R[1], 1.5, ""))
    out.append(at_most("FP-10", "LM3409 EN in reset / logic low", I_EN_LED * lval("RENL") * (1 + R_TOL), V_EN_LED_OFF, "V"))
    out.append(at_least("FP-10", "LM3409 EN driven high / threshold", v_lo / V_EN_LED, 1.5, ""))
    out.append(at_most("FP-10", "select FET gate in reset / VGS(th) min", 0.0, 0.5, "V", "100 kΩ pull-down: rail at 5 V"))
    out.append(at_least("FP-10", "select FET gate driven high vs VGS(th) max", v_lo, spart("QSELA")["vgs_th_max_v"], "V"))
    out.append(at_most("FP-10", "FLT pull-up current / 2 mA", v_hi / (sval("RFLT") * (1 - R_TOL)) / 2e-3, 1.0, ""))

    # FP-11: Servo V+ readback on PA2 (no current monitor: bus servos report their own load)
    out.append(at_most("FP-11", "Servo V+ readback error at 5 V", readback_err(v_setting("5 V")), READBACK_TOL, "",
                       "divider, VDDA range, ADC total error; VREFINT tightens it"))
    out.append(at_least("FP-11", "CVS / ADC sample capacitor", sval("CVS") / C_ADC, 1000, "",
                        f"source {par(sval('RVS1'), sval('RVS2')) / 1e3:.1f} kΩ is above RAIN max; CVS supplies the sample"))
    i_inj = (V_TVS * vs_ratio(+1) - v_lo) / par(sval("RVS1"), sval("RVS2")) / (1 - R_TOL)
    out.append(at_most("FP-11", "PA2 injected current with the TVS clamp on Servo V+ / FT max", i_inj / mcu.I_INJ_FTE, 0.8, "",
                       "failed buck and eFuse together; diode drop ignored"))
    out.append(at_most("FP-11", "PA2 at the TVS clamp, unclamped, vs FT pin abs max", V_TVS * vs_ratio(+1), v_lo + po.V_PIN_OVER, "V"))
    out.append(at_most("FP-11", "RVS1 power at the TVS clamp / rating", V_TVS ** 2 / sval("RVS1") / spart("RVS1")["power_w"], 0.5, ""))

    # FP-12: SERVO_OUT survives the Servo Rail on its pin
    vz_lo, vz_hi = po.zener_range()
    i_f = (ov_hi - vz_lo) / (sval("RSC") * (1 - R_TOL))
    out.append(at_most("FP-12", "RSC power with the Servo Rail (OVLO max) on pin 4 / rating", i_f ** 2 * sval("RSC") / spart("RSC")["power_w"],
                       0.5, ""))
    out.append(at_most("FP-12", "DZ power in that fault / rating", i_f * vz_hi / spart("DZ")["power_w"], 0.8, ""))
    out.append(at_most("FP-12", "MCU pin in that fault vs FT pin abs max", vz_hi, v_lo + po.V_PIN_OVER, "V"))
    out.append(at_most("FP-12", "MCU drive current into DZ when high", (v_hi - vz_lo) / (sval("RSM") * (1 - R_TOL)), 1e-3, "A"))
    t_50 = math.log(2) * (sval("RSM") + sval("RSC")) * (C_LINE + CD_SE)
    out.append(at_most("FP-12", "edge to the 50 % point / 1 Mbaud bit", t_50 * BAUD_SERVO, 0.25, "",
                       f"{1e9 * t_50:.0f} ns with the DSE capacitance; the UART samples mid-bit"))

    # FP-13: output clamp diodes (cable inductance on Light+ and Servo V+)
    out.append(at_most("FP-13", "TVS clamp vs DOUT VRRM", V_TVS, VR_D, "V"))
    out.append(at_most("FP-13", "highest eFuse limit / DOUT IFSM", max(servo_ilim()[1], light_ilim()[1]) / IFSM_D, 0.8, ""))

    # FP-17: ESD at the Flat Panel Port (#81, IEC 61000-4-2 level 4). Servo signal: DSE at the connector, RSC behind it
    out.append(at_least("FP-17", "DSE standoff / Servo Rail OVLO max on pin 4", st.VRWM_H / ov_hi, 1.0, ""))
    out.append(at_least("FP-17", "DSE breakdown min / TVS clamp", st.VBR_H_MIN / V_TVS, 1.0, "",
                        "off even with +12V_IN at the TVS clamp on pin 4"))
    out.append(at_least("FP-17", "DSE ESD rating / level 4 contact", st.VESD_H / esd.V_CONTACT, 1.0, ""))
    out.append(at_most("FP-17", "DSE clamp / RSC voltage rating", st.VCL_H / spart("RSC")["voltage_v"], 1.0, "",
                       f"VCL {st.VCL_H:g} V at 3 A across the 0603"))
    out.append(at_most("FP-17", "current into DZ behind RSC at the DSE clamp", (st.VCL_H - vz_lo) / (sval("RSC") * (1 - R_TOL)),
                       0.1, "A", f"for ~{1e9 * esd.TAU:.0f} ns; DZ holds the MCU side"))
    # Servo V+: the eFuse blocks reverse current (SLVSFC9C 7.3.7), so a positive strike lands on CEO; DOUT takes negative ones
    c_eo = sval("CEO") * (1 - C_TOL) * C_BIAS
    out.append(at_least("FP-17", "CEO after tolerance and bias / SLVSFC9C 8.3.1 minimum", c_eo, C_OUT_EF, "F"))
    v_eo = esd.step_on(c_eo)
    out.append(at_most("FP-17", "Servo Rail OVLO max + positive strike on CEO / eFuse OUT abs max", (ov_hi + v_eo) / VOUT_EF_ABS,
                       0.8, "", f"step {v_eo:.2f} V"))
    out.append(at_most("FP-17", "negative strike step on CEO vs eFuse VOUT,PLS", v_eo, -VOUT_EF_PLS, "V", "DOUT conducts as well"))
    out.append(at_least("FP-17", "CEO rating / TVS clamp", spart("CEO")["voltage_v"] / V_TVS, 1.0, "",
                        "a failed buck and eFuse; transient at 100 % (#150)"))
    # Light+: a positive strike goes through the Q2 body diode into CIN1 + CIN2 on the eFuse output; DOUT takes negative ones
    c_li = (lval("CIN1") + lval("CIN2")) * (1 - C_TOL) * C_BIAS
    v_li = esd.step_on(c_li)
    out.append(at_most("FP-17", "rail max + strike on CIN1 + CIN2 (Q2 body diode) / eFuse OUT abs max", (V_RAIL_MAX + v_li) / VOUT_EF_ABS,
                       0.8, "", f"step {v_li:.2f} V"))
    out.append(at_most("FP-17", "strike peak / Q2 body diode pulse (IDM)", esd.I_PEAK / (IDM_PFET * K_BODY_PLS), 1.0, "",
                       f"{esd.I_PEAK:.1f} A for ~{1e9 * esd.TAU:.0f} ns"))
    out.append(at_most("FP-17", "strike peak / DOUT IFSM (negative strikes, both outputs)", esd.I_PEAK / IFSM_D, 0.8, ""))
    return out


def report():
    lines = []
    for title, design in (("Servo Rail (servo_rail.kicad_sch)", SERVO), ("Light Output (light_output.kicad_sch)", LIGHT)):
        lines += [f"{title}:", "", "| Ref | Part | Value |", "|---|---|---|"]
        lines += [f"| {r} | {PARTS[c]['mpn']} ({c}) | {v if v is not None else ''} |" for r, (c, v) in design.items()]
        lines += [""]
    ov_lo, ov_hi = ovlo_window()
    lines += ["Servo Rail settings: " + ", ".join(f"{n} = {v_setting(n, -1):.2f}-{v_setting(n, +1):.2f} V" for n in SETTINGS)
              + f"; OVLO {ov_lo:.2f}-{ov_hi:.2f} V.",
              f"Light eFuse {light_ilim()[0]:.2f}-{light_ilim()[1]:.2f} A; LM3409 RSNS {r_sns():.3f} Ω, ripple "
              f"{ripple_range()[0]:.2f}-{ripple_range()[1]:.2f} A; full-scale LED current "
              f"{i_led(adj_divider(dac_full_scale(-1), -1), -1):.2f}-{i_led(adj_divider(dac_full_scale(+1), +1), +1):.2f} A.",
              f"Servo V+ sense: {vs_ratio(-1):.4f}-{vs_ratio(+1):.4f} of Servo V+ on PA2; no INA226 on this sheet.", ""]
    lines += ["| Req | Check | Value | Limit | Result | Note |", "|---|---|---|---|---|---|"]
    lines += [c.line() for c in checks()]
    lines += ["", "Assumptions still open:"]
    lines += [f"- {p:g} {p.unit}: {p.src[len('ASSUMPTION '):]}" for p in Param.registry[FIRST:]
              if p.src.startswith("ASSUMPTION")]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
