"""Input protection and monitoring (REQ-IP): component values and checks for the input stage of the Base Unit.

Run `python hw/calc/input_protection.py` for the report that goes into the design note; the tests assert every check.
Chain (#32, backstop fuse dropped 2026-10-25, OV cut-off #123): SMCJ20CA -> LM74800-Q1 back-to-back FETs (IRFS7430 ideal
diode, IRFS7430 OV cut-off, common drain) -> SMCJ16A -> two 5 mΩ shunts in parallel (R201 sensed alone, 2026-11-28)
-> LM5069-2 hot-swap (IPB017N10N5LF) -> +12V_IN with the rail bulk capacitor; INA226 on the same shunt as the LM5069.
Application circuits: LM74800-Q1 SNOSD95C Figure 10-1 p19; LM5069 SNVS452G Figure 27 p17 and design procedure p19-24."""
import math

import esd
import power_output as po
from calc import Param, assume, at_least, at_most, decided, ds, load_parts

FIRST = len(Param.registry)  # this module's own inputs start here (the report lists only these)

S_RP = "ti-lm7480-q1-datasheet.pdf"
S_HS = "ti-lm5069-datasheet.pdf"
S_MON = "ti-ina226-datasheet.pdf"
S_IRFS = "infineon-irfs7430-7p-datasheet-en.pdf"
S_IPB = "infineon-ipb017n10n5lf-datasheet-en.pdf"
S_TVS = "brightking-smcj-series-datasheet.pdf"

# ---------------------------------------------------------------- ideal diode + OV cut-off: LM74800-Q1 (#123)
ANODE_MIN = ds(-60, "V", S_RP, "SNOSD95C p4 7.3 A to GND min (recommended)")
VS_RP_MAX = ds(65, "V", S_RP, "SNOSD95C p4 7.3 VS to GND max (recommended); A, C, OUT share it")
VAK_REG_MAX = ds(0.0134, "V", S_RP, "SNOSD95C p6 7.5 V(AC_REG) regulated forward threshold max, LM74800-Q1")
T_REV_MAX = ds(0.875e-6, "s", S_RP, "SNOSD95C p6 7.6 tDGATE_OFF(dly) max, to V(DGATE-A) < 1 V with 10 nF on DGATE")
C_TREV_TEST = ds(10e-9, "F", S_RP, "SNOSD95C p6 7.6 tDGATE_OFF(dly) test load C(DGATE-A)")
I_DGATE_SINK = ds(2.67, "A", S_RP, "SNOSD95C p6 7.5 I(DGATE) peak gate sink current typ (no min given)")
VGS_DRIVE_MAX = ds(13, "V", S_RP, "SNOSD95C p6 7.5 V(DGATE)-V(A) gate drive max")
VGS_HGATE_MAX = ds(14.5, "V", S_RP, "SNOSD95C p6 7.5 V(HGATE)-V(OUT) gate drive max")
I_CAP_MIN = ds(1.3e-3, "A", S_RP, "SNOSD95C p6 7.5 I(CAP) charge pump source min")
V_CAP_UV_MAX = ds(7.9, "V", S_RP, "SNOSD95C p6 7.5 V(CAP UVLO) rising max")
V_CAP_OFF_MAX = ds(14.1, "V", S_RP, "SNOSD95C p6 7.5 VCAP-VS charge pump turn-off max")
CAP_PER_CISS = ds(10, "", S_RP, "SNOSD95C p23 10.2.3 VCAP >= 10 x (CISS(Q1) + CISS(Q2))")
IQ_RP_MAX = ds(495e-6, "A", S_RP, "SNOSD95C p5 7.5 I(Q) total system quiescent max at 24 V")
VOVR = (ds(1.195, "V", S_RP, "SNOSD95C p5 7.5 V(OVR) rising min"), ds(1.267, "V", S_RP, "SNOSD95C p5 7.5 V(OVR) rising max"))
VOVF_MIN = ds(1.091, "V", S_RP, "SNOSD95C p5 7.5 V(OVF) falling min")
R_SW = (ds(10, "Ω", S_RP, "SNOSD95C p5 7.5 R(SW) battery sensing disconnect switch min"),
        ds(46, "Ω", S_RP, "SNOSD95C p5 7.5 R(SW) max"))
I_OV_MAX = ds(200e-9, "A", S_RP, "SNOSD95C p6 7.5 I(OV) OV input leakage max (taken as 0 at the low corners)")
T_OV_OFF_MAX = ds(5.4e-6, "s", S_RP, "SNOSD95C p7 7.6 tOVP_OFF(deg)_HGATE max, LM74800-Q1")
I_HGATE_SINK_MIN = ds(0.168, "A", S_RP, "SNOSD95C p6 7.5 I(HGATE) sink current min, V(OV) > V(OVR)")

# ---------------------------------------------------------------- ideal-diode FET: IRFS7430-7PPbF
VDS_IRFS = ds(40, "V", S_IRFS, "2014-11-06 p2 Static V(BR)DSS min")
VGS_IRFS = ds(20, "V", S_IRFS, "2014-11-06 p2 Absolute Maximum VGS")
TJ_IRFS = ds(175, "°C", S_IRFS, "2014-11-06 p2 Absolute Maximum TJ")
RDS_IRFS = ds(0.75e-3, "Ω", S_IRFS, "2014-11-06 p2 Static RDS(on) max at VGS = 10 V")
QG_IRFS_MAX = ds(460e-9, "C", S_IRFS, "2014-11-06 p3 Dynamic Qg total gate charge max at VGS = 10 V")
K100_IRFS = ds(1.33, "", S_IRFS, "2014-11-06 p4 Fig 6 normalized RDS(on) at TJ = 100 °C, read from graph")
CISS_IRFS = ds(13975e-12, "F", S_IRFS, "2014-11-06 p3 Dynamic Ciss typ")
RG_IRFS = ds(2.2, "Ω", S_IRFS, "2014-11-06 p2 Static RG typ")
VTH_IRFS_MIN = ds(2.2, "V", S_IRFS, "2014-11-06 p2 Static VGS(th) min")
RTH_JA_IRFS = ds(40, "K/W", S_IRFS, "2014-11-06 p2 Thermal RθJA, 1 in² FR4 (note 10)")
SOA_IRFS_1MS = ds(40, "A", S_IRFS, "2014-11-06 p5 Fig 10 SOA 1 ms line at VDS = 16 V, TC = 25 °C, read from graph")
SOA_IRFS_10MS = ds(2.4, "A", S_IRFS, "2014-11-06 p5 Fig 10 SOA 10 ms line at VDS = 16 V, TC = 25 °C, read from graph")

# ---------------------------------------------------------------- hot-swap controller: LM5069-2
VIN_HS_MAX = ds(100, "V", S_HS, "SNVS452G p4 7.1 VIN to GND max")
POR_EN_MAX = ds(9.0, "V", S_HS, "SNVS452G p5 7.5 POR(EN) max")
I_HS_EN_MAX = ds(1.6e-3, "A", S_HS, "SNVS452G p5 7.5 IIN-EN max")
VUV = (ds(2.45, "V", S_HS, "SNVS452G p5 7.5 UVLO(TH) min"), ds(2.55, "V", S_HS, "SNVS452G p5 7.5 UVLO(TH) max"))
VOV = (ds(2.4, "V", S_HS, "SNVS452G p5 7.5 OVLO(TH) min"), ds(2.6, "V", S_HS, "SNVS452G p5 7.5 OVLO(TH) max"))
I_HYS = (ds(12e-6, "A", S_HS, "SNVS452G p5 7.5 UVLO(HYS) / OVLO(HYS) current min"),
         ds(30e-6, "A", S_HS, "SNVS452G p5 7.5 UVLO(HYS) / OVLO(HYS) current max"))
VCL = (ds(48.5e-3, "V", S_HS, "SNVS452G p6 7.5 VCL min"), ds(61.5e-3, "V", S_HS, "SNVS452G p6 7.5 VCL max"))
VCB_MAX = ds(130e-3, "V", S_HS, "SNVS452G p6 7.5 VCB max")
PLIM_TOL = ds(6 / 25, "", S_HS, "SNVS452G p5 7.5 PWRLIM-1 19-25-31 mV: ±24 %")
K_PWR = ds(1.30e5, "", S_HS, "SNVS452G p20 Equation 9 RPWR = 1.30e5 x RSNS x (PLIM - 1.18 mV x VDS / RSNS)")
V_PWR_OFS = ds(1.18e-3, "V", S_HS, "SNVS452G p20 Equation 9 constant 1.18 mV")
VSNS_MIN = ds(5e-3, "V", S_HS, "SNVS452G p20 9.2.1.2.3 VSNS below 5 mV not recommended")
VTMRH = (ds(3.76, "V", S_HS, "SNVS452G p6 7.5 VTMRH min"), ds(4.16, "V", S_HS, "SNVS452G p6 7.5 VTMRH max"))
I_TMR_FAULT = (ds(51e-6, "A", S_HS, "SNVS452G p6 7.5 ITIMER fault detection min"),
               ds(120e-6, "A", S_HS, "SNVS452G p6 7.5 ITIMER fault detection max"))
I_TMR_INS_MAX = ds(8e-6, "A", S_HS, "SNVS452G p6 7.5 ITIMER insertion time current max")
START_MARGIN = ds(1.5, "", S_HS, "SNVS452G p21 Equation 13: fault time 50 % above the start time")
DC_FAULT = ds(0.005, "", S_HS, "SNVS452G p6 7.5 DC(FAULT) restart duty cycle typ (LM5069-2)")
VGATE_MAX = ds(12.6, "V", S_HS, "SNVS452G p5 7.5 VGATE gate-to-OUT max")
V_PGD_OL_MAX = ds(0.15, "V", S_HS, "SNVS452G p6 7.5 PGD(VOL) max at 2 mA")
V_PGD_DROP = ds(1.85, "V", S_HS, "SNVS452G p6 7.5 PGD(TH) decreasing max: PGD high once VDS is below it")

# ---------------------------------------------------------------- hot-swap FET: IPB017N10N5LF (Linear FET)
VDS_IPB = ds(100, "V", S_IPB, "Rev 2.3 p4 Table 4 V(BR)DSS min")
VGS_IPB = ds(20, "V", S_IPB, "Rev 2.3 p3 Table 2 VGS")
TJ_IPB = ds(150, "°C", S_IPB, "Rev 2.3 p3 Table 2 Tj max")
RDS_IPB = ds(1.7e-3, "Ω", S_IPB, "Rev 2.3 p4 Table 4 RDS(on) max at VGS = 10 V")
K100_IPB = ds(1.4, "", S_IPB, "Rev 2.3 p8 Diagram 9 normalized RDS(on) at Tj = 100 °C, read from graph")
RTH_JA_IPB = ds(40, "K/W", S_IPB, "Rev 2.3 p3 Table 3 RthJA, 6 cm² cooling area")
SOA_IPB_1MS = ds(79, "A", S_IPB, "Rev 2.3 p6 Diagram 3 SOA 1 ms line at VDS = 16 V, TC = 25 °C, read from graph")
SOA_IPB_10MS = ds(41, "A", S_IPB, "Rev 2.3 p6 Diagram 3 SOA 10 ms line at VDS = 16 V, TC = 25 °C, read from graph")

# ---------------------------------------------------------------- monitor: INA226
V_SH_FS = ds(81.92e-3, "V", S_MON, "SBOS547C p5 5.5 shunt voltage input range max")
VOS_SH = ds(10e-6, "V", S_MON, "SBOS547C p5 5.5 shunt offset voltage max")
VOS_SH_DRIFT = ds(0.1e-6, "V/K", S_MON, "SBOS547C p5 5.5 shunt offset drift max")
GAIN_ERR = ds(0.001, "", S_MON, "SBOS547C p5 5.5 shunt voltage gain error max")
GAIN_DRIFT = ds(50e-6, "1/K", S_MON, "SBOS547C p5 5.5 shunt gain error vs temperature max")
BUS_GAIN_ERR = ds(0.001, "", S_MON, "SBOS547C p5 5.5 bus voltage gain error max")
VOS_BUS = ds(7.5e-3, "V", S_MON, "SBOS547C p5 5.5 bus offset voltage max")
V_MON_ABS = ds(40, "V", S_MON, "SBOS547C p4 5.1 IN+, IN- common mode and VBUS max")

# ---------------------------------------------------------------- shunts: two Milliohm HoJLR2512 5 mΩ in parallel
# MartinLaza 2026-11-28: R217 beside R201 halves the current density at the shunt (copper loss, REQ-PB open point 11).
# Only R201 is sensed (Kelvin, as before); the INA226 is calibrated per board in firmware. No HoJLR2512 datasheet read
# yet: LCSC serves no body for C2903482 (open point in REQ-IP).
T_SH_FULL = assume(70, "°C", "HoJLR2512 power curve not read: the HoCG2512 curve (A2 2024-07-29 p3), 3 W up to 70 °C, taken")
T_SH_MAX = assume(170, "°C", "HoJLR2512 power curve not read: the HoCG2512 curve, zero power at 170 °C, taken")
TCR_SH = assume(100e-6, "1/K", "HoJLR2512 5 mΩ TCR not read; the ±100 ppm/K the LCSC listing of the HoGT2512 5 mΩ "
                "(C841779) states taken")
# hw/base_unit_hand copper around the pair (copper solve at 60 °C, 2026-11-28): R201's branch has 0.48 mΩ of copper,
# R217's 0.15 mΩ, so R201 carries 48.4 % and the sensed V(R201) / I is 2.42 mΩ, not R/2. The shunt tolerances move it
# by < 0.05 %. Warming the copper 35 K moves the share by -0.43 %.
K_SENSE = assume(0.9682, "", "V(R201) / I over R/2 with the hand board's copper (copper solve 2026-11-28)")
K_SENSE_DRIFT = assume(-1.22e-4, "1/K", "change of R201's share per kelvin of copper (copper solve, +35 K: -0.43 %)")

# ---------------------------------------------------------------- input TVS: SMCJ20CA (Brightking), ahead of the FETs (#123)
VR_IN = ds(20, "V", S_TVS, "Rev 21-Jul-14 p2 Electrical Characteristics SMCJ20CA VRWM (bidirectional)")
VC_IN = ds(32.4, "V", S_TVS, "Rev 21-Jul-14 p2 Electrical Characteristics SMCJ20CA VC at IPP")

# ---------------------------------------------------------------- TVS: SMCJ16A (Brightking), behind the OV cut-off
# #150 (STRICT2-04): SMCJ16A instead of SMCJ15A, so the LM74800 cut-off stays below its breakdown on a cold night
VBR_MIN = ds(17.8, "V", S_TVS, "Rev 21-Jul-14 p2 Electrical Characteristics SMCJ16A VBR min (at 25 °C)")
VC_TVS = ds(26.0, "V", S_TVS, "Rev 21-Jul-14 p2 Electrical Characteristics SMCJ16A VC at IPP")
VBR_TC = assume(0.089e-2, "1/K", "VBR temperature coefficient max of the SMCJ16A type (VC 26.0 V row), Vishay SMCJ5.0A thru "
                "SMCJ188CA doc 88394 Rev 09-Jan-2024 p2; the Brightking sheet states none")
VBR_IN_MIN = ds(22.2, "V", S_TVS, "Rev 21-Jul-14 p2 Electrical Characteristics SMCJ20CA VBR min (at 25 °C)")
VBR_IN_TC = assume(0.094e-2, "1/K", "VBR temperature coefficient max of the SMCJ20CA type (VC 32.4 V row), Vishay doc 88394 p2")
T_COLD = decided(-20, "°C", "REQ-MCU MC-04: coldest night the box is used in (mcu.T_BOX_MIN)")
VBR_COLD_MIN = VBR_MIN * (1 - VBR_TC * (25 - T_COLD))
P_TVS = ds(1500, "W", S_TVS, "Rev 21-Jul-14 p1 PPPM 10/1000 µs minimum")
T_TVS = ds(1e-3, "s", S_TVS, "Rev 21-Jul-14 p1 10/1000 µs waveform: 1 ms to half value")

# ---------------------------------------------------------------- project decisions
I_RATED = decided(15, "A", "#10 / #32: input rating 15 A")
I_LATCH = decided(11.5, "A", "#29 decision 2026-10-25: firmware latches off at > 11.5 A for 2 s")
R_SHUNT_NOM = decided(2.5e-3, "Ω", "#32 round 2-3: 2.5 mΩ shunt with Kelvin traces to the LM5069 and the INA226; "
                      "2026-11-28 two 5 mΩ in parallel, R201 sensed")
CAL_ERR = decided(0.003, "", "MartinLaza 2026-11-28: firmware calibrates the INA226 current per board at bring-up "
                  "against a reference meter (±0.3 % meter and reading); removes shunt tolerance, share and gain error")
T_CAL = decided(25, "°C", "board temperature at the bring-up calibration")
# MartinLaza 2026-11-28: firmware corrects the reading for the copper share drift (K_SENSE_DRIFT) at a modelled copper
# temperature: SHT40 inside air (REQ-SN SN-15) plus the shunts' self-heating, I² x a per-board coefficient. The shunt TCR
# is not known (no datasheet), so it is not corrected and stays in the budget.
K_COMP_RESID = assume(0.25, "", "share of the copper drift left after the firmware temperature correction: the SHT40 "
                      "reads inside air, not the copper at the shunts")
V_LIFEPO4_FULL = decided(14.6, "V", "#32 facts: OV cutoff must not trip at 14.6 V (full LiFePO4)")
V_FLOAT = decided(13.8, "V", "LiFePO4 float level: a box on a charger reconnects after an OV event")
I_DEFAULT = decided(po.I_OUT * 1.1, "A", "#33 / #125: the Host Output is on at power-up; 6.6 A as margin over its 5.5 A")
C_HOST = decided(2.2e-3, "F", "#124 decision 2026-10-28: the Host Output starts a Host with up to 2.2 mF input capacitance")
ACC_REL = decided(0.01, "", "#32 behaviour round 1: input current monitoring at ±1 %")
I_ACC_MIN = decided(3, "A", "REQ-IP IP-10: the ±1 % holds from 3 A; below it the offset sets an absolute limit")
ACC_ABS = decided(0.03, "A", "REQ-IP IP-10: absolute error below 3 A")
I_IDLE_MAX = decided(20e-3, "A", "#32 behaviour round 1: input stage idle draw < ~20 mA at 12 V")
V_OV_MARGIN = decided(0.1, "V", "REQ-IP IP-04: margin above 14.6 V for wiring and meter error")
T_REV_REQ = decided(1e-6, "s", "REQ-IP IP-02: reverse current blocked within 1 µs")
V_SURVIVE = decided(20, "V", "#123 decision 2026-10-27: the box survives a sustained 20 V input (19.5 V laptop bricks), outputs off")
K_TRANSIENT = decided(0.85, "", "#123 decision 2026-10-27: QRP / QOV VDS at the SMCJ20CA clamp, approved transient exception to SCH-ELE-01 0.8")
T_FAST_TRIP = decided(10e-3, "s", "#33: fast firmware trip window, 1.5x rating for 10 ms")

# ---------------------------------------------------------------- no datasheet yet
C_RAIL_EXTRA = assume(20e-6, "F", "ceramics on +12V_IN besides the bulk capacitor (8 x 100 nF CVS, drivers, bucks)")
L_IN = assume(2e-6, "H", "2 m input cable loop, ~1 µH/m; energy into the TVS when the circuit breaker opens")
C_DERATE = assume(0.8, "", "X7R 0805 50 V capacitance left at 14 V DC bias; no capacitor datasheet")
V_ON_LOAD = assume(4.0, "V", "rail voltage at which the Host Output and the Host start to draw (BTS7008 turns on early); "
                   "accepted on #148 (STRICT2-01)")
CTIMER_BIAS = assume(0.9, "", "X7R 0805 50 V CTIMER capacitance left at the 3.76-4.16 V timer threshold; no capacitor "
                     "datasheet (#151, STRICT2-06)")

# ---------------------------------------------------------------- the design: reference -> (LCSC, value)
DESIGN = {
    "DTVSIN": ("C94463", None), "CIN": ("C49678", 100e-9),
    "URP": ("C3215600", None), "QRP": ("C500543", None), "QOV": ("C500543", None),
    "CVS": ("C307331", 100e-9), "CCAP": ("C13967", 470e-9),
    "RSVT1": ("C25794", 51e3), "RSVT2": ("C25867", 1.5e3), "RSVB1": ("C25879", 2.2e3), "RSVB2": ("C25879", 2.2e3),
    "CCATH": ("C307331", 100e-9), "DTVS": ("C310019", None),
    "RSHUNT": ("C2903482", 5e-3), "RSHUNT2": ("C2903482", 5e-3),
    "UHS": ("C2653582", None), "QHS": ("C3289286", None), "CHS": ("C307331", 100e-9),
    "RPWR": ("C25792", 47e3), "CTIMER": ("C13967", 470e-9),
    "RUV1": ("C25756", 15e3), "RUV2": ("C25905", 5.1e3),
    "ROV1": ("C25768", 22e3), "ROV2": ("C4109", 2.0e3), "ROV3": ("C25879", 2.2e3),
    "QLATCH": ("C8545", None), "RLATCH": ("C25900", 4.7e3), "RPGD": ("C25744", 10e3), "RALERT": ("C25744", 10e3),
    "UMON": ("C49851", None), "CMON": ("C1525", 100e-9),
    "CBULK": ("C976030", 470e-6), "CRET": ("C307331", 100e-9),
}
R_TOL, C_TOL = 0.01, 0.10  # thick film ±1 %, X7R ±10 % (part listings)
SV_TOL = {r: R_TOL for r in ("RSVT1", "RSVT2", "RSVB1", "RSVB2")}  # LM74800 OV ladder, all 1 % Basic (#150)
C_BULK_TOL = 0.20  # aluminium electrolytic ±20 % (part listing)

PARTS = load_parts()
# body rise at rated power on the recommended (S) large-electrode pads: the power curve reaches zero at T_SH_MAX
RTH_SHUNT = (T_SH_MAX - T_SH_FULL) / PARTS[DESIGN["RSHUNT"][0]]["power_w"]


def part(ref):
    return PARTS[DESIGN[ref][0]]


def val(ref):
    return DESIGN[ref][1]


def r_shunt(worst):
    """Sense resistance V(R201) / input current at a tolerance corner (-1 lowest, +1 highest): the two shunts in
    parallel, with the copper share K_SENSE."""
    return R_SENSE_NOM * (1 + worst * part("RSHUNT")["tolerance"])


R_SENSE_NOM = val("RSHUNT") * val("RSHUNT2") / (val("RSHUNT") + val("RSHUNT2")) * K_SENSE
SHARE_MAX = 0.5206  # the larger branch share (R217 at the R201 +1 %, R217 -1 % corner, copper solve 2026-11-28)


def p_one(i):
    """Heat in the hotter shunt at input current i, at its high corner."""
    return (i * SHARE_MAX) ** 2 * val("RSHUNT2") * (1 + part("RSHUNT2")["tolerance"])


def p_shunts(i):
    """Heat in both shunts at input current i, high corner (the parallel pair, without the copper)."""
    return i ** 2 * val("RSHUNT") * val("RSHUNT2") / (val("RSHUNT") + val("RSHUNT2")) * (1 + part("RSHUNT")["tolerance"])


# ---------------------------------------------------------------- UVLO / OVLO (Option B, SNVS452G p23 Equations 38-43)
def _corners(*refs):
    for signs in ((a, b, c) for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)):
        yield [val(r) * (1 + s * R_TOL) for r, s in zip(refs, signs)]


def uv_window():
    """(off min, off max, on min, on max) of the UVLO divider over threshold, hysteresis current and resistor tolerance."""
    off, on = [], []
    for r1, r2, _ in _corners("RUV1", "RUV2", "RUV2"):
        for vt in VUV:
            off.append(vt * (r1 + r2) / r2)
            on += [vt + r1 * (vt / r2 + ih) for ih in I_HYS]
    return min(off), max(off), min(on), max(on)


def ov_window():
    """(off min, off max, on min, on max) of the OVLO divider; the bottom leg is ROV2 + ROV3 in series."""
    off, on = [], []
    for r3, r4a, r4b in _corners("ROV1", "ROV2", "ROV3"):
        r4 = r4a + r4b
        for vt in VOV:
            off.append(vt * (r3 + r4) / r4)
            on += [vt + r3 * (vt / r4 - ih) for ih in I_HYS]
    return min(off), max(off), min(on), max(on)


def sv_window():
    """(off min, off max, on min) of the LM74800 OV ladder: SW → RSVT1 + RSVT2 → OV → RSVB1 + RSVB2 → GND (SNOSD95C
    p23 Equation 3). No hysteresis current: the falling threshold V(OVF) sets the reconnect. The internal switch
    R(SW) sits in series with the top leg, and the OV pin leakage I(OV) drops across the top leg (#150, STRICT2-04)."""
    refs = ("RSVT1", "RSVT2", "RSVB1", "RSVB2")
    lo, hi = float("inf"), 0.0
    for signs in ((a, b, c, d) for a in (-1, 1) for b in (-1, 1) for c in (-1, 1) for d in (-1, 1)):
        rt1, rt2, rb1, rb2 = (val(r) * (1 + s * SV_TOL[r]) for r, s in zip(refs, signs))
        lo = min(lo, (rt1 + rt2 + R_SW[0] + rb1 + rb2) / (rb1 + rb2))
        k_hi = (rt1 + rt2 + R_SW[1] + rb1 + rb2) / (rb1 + rb2)
        hi = max(hi, VOVR[1] * k_hi + I_OV_MAX * (rt1 + rt2 + R_SW[1]))
    return VOVR[0] * lo, hi, VOVF_MIN * lo


# ---------------------------------------------------------------- power limit, start-up, fault timer, SOA
def plim(vds, k=1.0):
    """Power limit at a FET VDS (SNVS452G Equation 9 solved for PLIM), k scales it to a tolerance corner."""
    rs = R_SENSE_NOM
    return k * (val("RPWR") / (K_PWR * rs) + V_PWR_OFS * vds / rs)


def start_time(vin, k_plim, i_lim, c_rail, i_load, c_load=0.0, dt=1e-6):
    """Charge the rail from 0 V until PGD (VDS < PGD threshold) under power and current limit, with a constant-current
    load that starts at V_ON_LOAD. When the power-up-on output turns on at V_ON_LOAD, its load capacitance c_load is
    still at 0 V and shares the rail's charge; from there both charge together, and the load draws again once the rail
    is back at V_ON_LOAD (#124; #151, STRICT2-06). Returns the
    time in s, or None if the rail stalls (load takes all the FET current)."""
    v, t, on = 0.0, 0.0, False
    while vin - v > V_PGD_DROP:
        vds = vin - v
        i_fet = min(i_lim, plim(vds, k_plim) / vds)
        if not on and v >= V_ON_LOAD:
            on = True
            v *= c_rail / (c_rail + c_load)
        i_c = i_fet - (i_load if on and v >= V_ON_LOAD else 0.0)  # the load draws only above V_ON_LOAD
        if i_c <= 0 or t > 1.0:
            return None
        v += i_c / (c_rail + (c_load if on else 0.0)) * dt
        t += dt
    return t


def fault_time(worst):
    """Fault timer period: worst = -1 shortest, +1 longest (TIMER capacitor, threshold and current tolerance)."""
    c = val("CTIMER") * (1 + worst * C_TOL) * (CTIMER_BIAS if worst < 0 else 1.0)  # DC bias only shortens it
    return c * (VTMRH[1] if worst > 0 else VTMRH[0]) / (I_TMR_FAULT[0] if worst > 0 else I_TMR_FAULT[1])


def soa_ipb(t, tc):
    """IPB017N10N5LF SOA current at 16 V for a pulse of t seconds, extrapolated as a power law between the 1 ms and 10 ms
    lines (SNVS452G p21 Equations 15-18) and derated to the case temperature (Equation 19)."""
    m = math.log(SOA_IPB_1MS / SOA_IPB_10MS) / math.log(1e-3 / 10e-3)
    i25 = SOA_IPB_1MS * (t / 1e-3) ** m
    return i25 * (TJ_IPB - tc) / (TJ_IPB - 25)


def soa_irfs(t, tc):
    """IRFS7430 SOA current at 16 V, the same power law between its 1 ms and 10 ms lines (DIY-02, #124)."""
    m = math.log(SOA_IRFS_1MS / SOA_IRFS_10MS) / math.log(1e-3 / 10e-3)
    return SOA_IRFS_1MS * (t / 1e-3) ** m * (TJ_IRFS - tc) / (TJ_IRFS - 25)


def diy02():
    """DIY-02 (rejected 2026-10-28, #124): the IRFS7430 as the hot-swap FET, at the best case for it. The power-up-on output gated by PGD
    takes the load out of the start; for each power limit, CTIMER is the smallest E6 value that keeps the start margin.
    Returns (RPWR, CTIMER, short current A, fault time max s, SOA A, ratio) of the lowest SOA ratio."""
    saved = dict(DESIGN)
    vin = ov_window()[1]
    i_lim_min, i_lim_max = VCL[0] / r_shunt(+1), VCL[1] / r_shunt(-1)
    c_rail = val("CBULK") * (1 + C_BULK_TOL) + C_RAIL_EXTRA
    tc = po.TA_MAX + I_RATED ** 2 * RDS_IRFS * K100_IRFS * RTH_JA_IRFS
    best = None
    try:
        for rpwr in (10e3, 15e3, 22e3, 33e3, 47e3, 68e3, 100e3):
            DESIGN["RPWR"] = (DESIGN["RPWR"][0], rpwr)
            t_start = start_time(vin, 1 - PLIM_TOL, i_lim_min, c_rail, 0.0, dt=2e-6)
            for ct in (10e-9, 15e-9, 22e-9, 33e-9, 47e-9, 68e-9, 100e-9, 150e-9, 220e-9, 330e-9, 470e-9):
                DESIGN["CTIMER"] = (DESIGN["CTIMER"][0], ct)
                if fault_time(-1) / t_start >= START_MARGIN:
                    break
            i_short = min(plim(vin, 1 + PLIM_TOL) / vin, i_lim_max)
            t_f = fault_time(+1)
            row = (rpwr, ct, i_short, t_f, soa_irfs(t_f, tc), i_short / soa_irfs(t_f, tc))
            best = row if best is None or row[-1] < best[-1] else best
    finally:
        DESIGN.clear()
        DESIGN.update(saved)
    return best


# ---------------------------------------------------------------- conduction losses
def rp_loss(i, rds=RDS_IRFS * K100_IRFS, vreg=VAK_REG_MAX):
    """Ideal-diode loss: the LM74800 holds V(AC_REG) across the FET until I x RDS(on) exceeds it (SNOSD95C p6)."""
    return max(vreg * i, i ** 2 * rds)


def ov_loss(i):
    """OV cut-off FET loss: HGATE drives it fully on, RDS(on) at 100 °C."""
    return i ** 2 * RDS_IRFS * K100_IRFS


def input_path_loss(i):
    """Heat of the input path at a sustained input current: ideal-diode FET, OV cut-off FET, shunt (high corner),
    hot-swap FET. The power budget (REQ-PB) uses this for the box heat."""
    return rp_loss(i) + ov_loss(i) + p_shunts(i) + i ** 2 * RDS_IPB * K100_IPB


def checks():
    out = []
    uv_off_min, uv_off_max, uv_on_min, uv_on_max = uv_window()
    ov_off_min, ov_off_max, ov_on_min, ov_on_max = ov_window()
    vin_max = ov_off_max  # the hot-swap FET can only carry current below the OVLO trip
    i_lim_min, i_lim_max = VCL[0] / r_shunt(+1), VCL[1] / r_shunt(-1)
    c_rail_max = val("CBULK") * (1 + C_BULK_TOL) + C_RAIL_EXTRA

    # IP-01: reverse polarity
    out.append(at_most("IP-01", "reversed input / LM74800 A min", po.VS_MAX / -ANODE_MIN, 0.8, ""))
    out.append(at_most("IP-01", "QRP VDS reversed / rating", po.VS_MAX / VDS_IRFS, 0.8, ""))
    out.append(at_least("IP-01", "input TVS reverse standoff / reversed input", VR_IN / po.VS_MAX, 1.0, "",
                        "bidirectional SMCJ20CA ahead of the FETs does not conduct"))

    # IP-02: reverse current blocked within 1 µs. The delay is specified into 10 nF; the rest of Ciss discharges at
    # the peak sink current
    t_off = T_REV_MAX + max(CISS_IRFS - C_TREV_TEST, 0) * VGS_DRIVE_MAX / I_DGATE_SINK
    out.append(at_most("IP-02", "reverse turn-off: detection + gate discharge", t_off, T_REV_REQ, "s",
                       f"tDGATE_OFF into 10 nF, then {1e9 * (CISS_IRFS - C_TREV_TEST):.0f} nF more at "
                       f"{I_DGATE_SINK:g} A typ"))

    # IP-03: under-voltage window
    out.append(at_most("IP-03", "UVLO turn-on, max", uv_on_max, po.VS_MIN, "V", "box starts at the 11 V low end"))
    out.append(at_least("IP-03", "UVLO turn-off, min", uv_off_min, POR_EN_MAX + 0.3, "V",
                        "UVLO, not the LM5069 power-on reset, turns it off"))
    out.append(at_least("IP-03", "UVLO hysteresis, min", val("RUV1") * (1 - R_TOL) * I_HYS[0], 0.15, "V",
                        "SNVS452G Equation 40"))

    # IP-04: over-voltage backstop
    out.append(at_least("IP-04", "OVLO turn-off, min", ov_off_min, V_LIFEPO4_FULL + V_OV_MARGIN, "V"))
    out.append(at_most("IP-04", "OVLO turn-off, max", ov_off_max, VBR_COLD_MIN, "V",
                       f"TVS still below its breakdown at {T_COLD:g} °C"))
    out.append(at_least("IP-04", "OVLO reconnect, min", ov_on_min, V_FLOAT, "V"))
    sv_off_min, sv_off_max, sv_on_min = sv_window()
    out.append(at_least("IP-04", "LM74800 OV cut-off, min", sv_off_min, V_LIFEPO4_FULL + V_OV_MARGIN, "V"))
    out.append(at_most("IP-04", "LM74800 OV cut-off, max", sv_off_max, VBR_COLD_MIN, "V",
                       f"the SMCJ16A behind it never conducts steadily, VBR {VBR_COLD_MIN:.2f} V at {T_COLD:g} °C (#150)"))
    out.append(at_least("IP-04", "LM74800 OV reconnect, min", sv_on_min, V_FLOAT, "V"))

    # IP-05: current limit above the firmware latch and the rating
    out.append(at_least("IP-05", "LM5069 current limit min / input rating", i_lim_min / I_RATED, 1.2, "",
                        f"{i_lim_min:.1f}-{i_lim_max:.1f} A"))
    out.append(at_least("IP-05", "LM5069 current limit min / firmware latch", i_lim_min / I_LATCH, 1.5, ""))
    out.append(at_least("IP-05", "INA226 full scale / LM5069 current limit max", V_SH_FS / (i_lim_max * r_shunt(+1)),
                        1.0, "", "the monitor reads the whole limited range"))

    # IP-06: start-up into the power-up-on output with the Host's input capacitance (#124, STRICT-02), worst case
    # (low power and current limit, high capacitance)
    t_start = start_time(vin_max, 1 - PLIM_TOL, i_lim_min, c_rail_max, I_DEFAULT, C_HOST)
    out.append(at_least("IP-06", "power limit sense voltage at the highest VIN", plim(vin_max) * R_SENSE_NOM / vin_max,
                        VSNS_MIN, "V"))
    out.append(at_least("IP-06", "fault time min / start time with the power-up load",
                        fault_time(-1) / (t_start or float("inf")), START_MARGIN, "",
                        f"start {1e3 * (t_start or float('nan')):.2f} ms with {I_DEFAULT:g} A and "
                        f"{1e6 * C_HOST:.0f} µF from {V_ON_LOAD:g} V"))
    out.append(at_most("IP-06", "start time with the power-up load / firmware fast-trip window", (t_start or float("inf"))
                       / T_FAST_TRIP, 1.0, "", "the Host Output carries the start current for less than the 10 ms fast trip"))
    t_ins_min = val("CTIMER") * (1 - C_TOL) * VTMRH[0] / I_TMR_INS_MAX
    t_vcap = val("CCAP") * (1 + C_TOL) * V_CAP_UV_MAX / I_CAP_MIN
    out.append(at_least("IP-17", "LM5069 insertion delay min / LM74800 CAP charge max", t_ins_min / t_vcap, 1.5, "",
                        "no load current through the body diodes at plug-in"))

    # IP-07: hot-swap FET SOA, restart into a short at the highest VIN for the longest fault time
    p_max = plim(vin_max, 1 + PLIM_TOL)
    i_short = min(p_max / vin_max, i_lim_max)
    tj_rated = TJ_steady(I_RATED)[1]
    out.append(at_most("IP-07", "QHS current in power limit / SOA at the longest fault time",
                       i_short / soa_ipb(fault_time(+1), tj_rated), 0.8, "",
                       f"{i_short:.1f} A at {vin_max:.1f} V for {1e3 * fault_time(+1):.1f} ms, TC {tj_rated:.0f} °C"))
    tj_retry = po.TA_MAX + p_max * DC_FAULT * RTH_JA_IPB
    out.append(at_most("IP-07", "QHS TJ in endless retry into a short (MCU down)", tj_retry, 0.8 * TJ_IPB, "°C",
                       f"{p_max:.0f} W at {DC_FAULT:.1%} duty"))

    # IP-08: firmware latch through UVLO
    q = part("QLATCH")
    out.append(at_least("IP-08", "QLATCH gate drive minus VGS(th) max", po.V3V3_MIN - q["vgs_th_max_v"], 0.5, "V"))
    v_uvlo = ov_off_max * val("RUV2") / (val("RUV1") + val("RUV2"))
    out.append(at_most("IP-08", "QLATCH VDS / rating", v_uvlo / q["voltage_v"], 0.8, "",
                       "the UVLO node, not the input, sits on the drain"))
    out.append(at_most("IP-08", "QLATCH gate with the ROM bootloader's pull-up on the MCU pin (PD0, FDCAN1_Rx)",
                       po.V3V3_MAX * val("RLATCH") * (1 + R_TOL) / (val("RLATCH") * (1 + R_TOL) + po.RPU_MCU_MIN),
                       0.8 * q["vgs_th_min_v"], "V", "the latch must stay off during a firmware update (AN2606)"))
    out.append(at_most("IP-08", "RLATCH power / rating", po.V3V3_MAX ** 2 / val("RLATCH") / part("RLATCH")["power_w"],
                       0.5, ""))

    # IP-09: PGD to the MCU
    i_pgd = po.V3V3_MAX / val("RPGD")
    out.append(at_most("IP-09", "PGD sink current / 2 mA test point", i_pgd / 2e-3, 1.0, "", "VOL ≤ 150 mV"))

    # IP-10: monitoring accuracy
    worst_rel, worst_abs = 0.0, 0.0
    for i10 in range(1, 151):
        i = i10 / 10
        t_sh = po.TA_MAX + p_one(i) * RTH_SHUNT  # copper beside the shunts taken at the shunt body temperature
        err = (i * (CAL_ERR + (TCR_SH + K_COMP_RESID * abs(K_SENSE_DRIFT)) * (t_sh - T_CAL))
               + i * GAIN_DRIFT * (po.TA_MAX - T_CAL)
               + (VOS_SH + VOS_SH_DRIFT * (po.TA_MAX - T_CAL)) / R_SENSE_NOM)
        if i >= I_ACC_MIN:
            worst_rel = max(worst_rel, err / i)
        else:
            worst_abs = max(worst_abs, err)
    out.append(at_most("IP-10", f"current error from {I_ACC_MIN:g} A to {I_RATED:g} A", worst_rel, ACC_REL, "",
                       "after calibration and temperature correction: shunt TCR, rest of the copper drift, INA226 drift and offset"))
    out.append(at_most("IP-10", f"current error below {I_ACC_MIN:g} A", worst_abs, ACC_ABS, "A"))
    out.append(at_most("IP-10", "bus voltage error at the 15.5 V cutoff", po.VS_MAX * BUS_GAIN_ERR + VOS_BUS, 0.05, "V",
                       "firmware thresholds"))
    out.append(at_most("IP-11", "TVS clamp / INA226 input abs max", VC_TVS / V_MON_ABS, 0.8, ""))

    # IP-11: the TVS and what sits behind it
    out.append(at_most("IP-11", "TVS clamp vs the clamp REQ-PO derated against", VC_TVS, po.V_TVS, "V",
                       "closes REQ-PO open point 4"))
    for name, rating in (("QHS VDS", VDS_IPB), ("LM74800 OUT", VS_RP_MAX), ("LM5069 VIN", VIN_HS_MAX),
                         ("CBULK", part("CBULK")["voltage_v"]), ("CCATH / CHS", part("CCATH")["voltage_v"])):
        out.append(at_most("IP-11", f"TVS clamp / {name} rating", VC_TVS / rating, 0.8, ""))
    # ahead of the OV cut-off only the input TVS clamps
    for name, rating in (("LM74800 A / VS / C", VS_RP_MAX), ("CIN / CVS", part("CIN")["voltage_v"])):
        out.append(at_most("IP-11", f"input TVS clamp / {name} rating", VC_IN / rating, 0.8, ""))
    for name in ("QRP", "QOV"):
        out.append(at_most("IP-11", f"input TVS clamp / {name} VDS rating", VC_IN / VDS_IRFS, K_TRANSIENT, "",
                           "approved transient exception (#123): 0.8 in SCH-ELE-01"))
    i_cb = VCB_MAX / r_shunt(-1)
    e_cb = 0.5 * L_IN * i_cb ** 2
    out.append(at_most("IP-11", "cable energy at a circuit-breaker trip / TVS pulse energy", e_cb / (P_TVS * T_TVS), 0.8,
                       "", f"{1e3 * e_cb:.1f} mJ at {i_cb:.0f} A"))

    # IP-12: idle draw at 12 V with the outputs off
    vs = po.VS_MAX
    i_idle = (I_HS_EN_MAX + IQ_RP_MAX + vs / (val("RUV1") + val("RUV2"))
              + vs / (val("ROV1") + val("ROV2") + val("ROV3"))
              + vs / sum(val(r) for r in ("RSVT1", "RSVT2", "RSVB1", "RSVB2")))
    out.append(at_most("IP-12", "input stage idle draw at 15.5 V", i_idle, I_IDLE_MAX, "A",
                       "LM5069, LM74800, three dividers"))

    # IP-13: derating at the maximum ambient (SCH-ELE-01)
    for name, (p, tj), tj_max in (("QRP", TJ_steady(I_RATED, which="rp"), TJ_IRFS),
                                  ("QOV", TJ_steady(I_RATED, which="ov"), TJ_IRFS),
                                  ("QHS", TJ_steady(I_RATED), TJ_IPB)):
        out.append(at_most("IP-13", f"{name} TJ at {I_RATED:g} A", tj, 100, "°C",
                           f"P = {p:.2f} W; 100 °C is where RDS(on) was read"))
        out.append(at_most("IP-13", f"{name} TJ / TJ max", tj / tj_max, 0.8, ""))
    out.append(at_most("IP-13", "QRP VGS drive / rating", VGS_DRIVE_MAX / VGS_IRFS, 0.8, ""))
    out.append(at_most("IP-13", "QOV VGS drive / rating", VGS_HGATE_MAX / VGS_IRFS, 0.8, ""))
    out.append(at_most("IP-13", "QHS VGS drive / rating", VGATE_MAX / VGS_IPB, 0.8, ""))
    out.append(at_most("IP-13", f"hotter shunt power at {I_RATED:g} A / rating", p_one(I_RATED)
                       / part("RSHUNT2")["power_w"], 0.5, "", f"{100 * SHARE_MAX:.1f} % of the current"))
    out.append(at_most("IP-13", "TA max within the RSHUNT full-power range", po.TA_MAX, T_SH_FULL, "°C",
                       "power curve: no derating up to 70 °C"))
    p_sh = p_one(I_RATED)
    out.append(at_most("IP-13", f"hotter shunt body temperature at {I_RATED:g} A", po.TA_MAX + p_sh * RTH_SHUNT,
                       0.8 * T_SH_MAX, "°C", f"P = {p_sh:.2f} W, {RTH_SHUNT:.1f} K/W from the power curve"))
    out.append(at_most("IP-13", "CBULK working voltage / rating", vin_max / part("CBULK")["voltage_v"], 0.8, ""))
    for ref, v_work in (("CIN", vs), ("CVS", vs), ("CCATH", vs), ("CHS", vs), ("CRET", vs), ("CCAP", V_CAP_OFF_MAX),
                        ("CTIMER", VTMRH[1]), ("CMON", po.V3V3_MAX)):
        out.append(at_least("IP-13", f"{ref} rating / working voltage", part(ref)["voltage_v"] / v_work, 2.0, ""))
    for ref, v in (("RUV1", vin_max), ("ROV1", vin_max), ("RSVT1", V_SURVIVE), ("RPGD", po.V3V3_MAX),
                   ("RALERT", po.V3V3_MAX)):
        out.append(at_most("IP-13", f"{ref} power / rating", v ** 2 / val(ref) / part(ref)["power_w"], 0.5, "",
                           "whole voltage across it, upper bound"))

    # IP-17: LM74800 charge pump capacitor, for both FETs
    out.append(at_least("IP-17", "CCAP (tolerance, DC bias) / 10 x (Ciss QRP + QOV)", val("CCAP") * (1 - C_TOL) * C_DERATE
                        / (CAP_PER_CISS * 2 * CISS_IRFS), 1.0, ""))

    # IP-18: ESD on the input connector (#81, IEC 61000-4-2 level 4). A positive strike goes through the RP FET's body
    # diode into the bulk capacitor and the TVS; a negative one lands on CIN (the FET blocks). The SMCJ20CA ahead of the
    # FETs now clamps both polarities, but the check still takes CIN alone
    v_neg = esd.step_on(val("CIN") * (1 - C_TOL) * C_DERATE)
    out.append(at_most("IP-18", "negative strike on VIN_RAW (into CIN) / LM74800 A min", v_neg / -ANODE_MIN, 0.8, "",
                       f"{v_neg:.1f} V"))
    out.append(at_least("IP-18", "CIN rating / negative strike", part("CIN")["voltage_v"] / v_neg, 2.0, ""))

    # IP-19: sustained overvoltage up to V_SURVIVE with the outputs off (#123)
    vbr_in_cold = VBR_IN_MIN * (1 - VBR_IN_TC * (25 - T_COLD))
    out.append(at_least("IP-19", f"input TVS breakdown min at {T_COLD:g} °C / {V_SURVIVE:g} V", vbr_in_cold / V_SURVIVE, 1.0, "",
                        f"SMCJ20CA VBR {vbr_in_cold:.2f} V cold; its 20 V standoff sits exactly at the level (#151, STRICT2-14)"))
    out.append(at_most("IP-19", f"QOV VDS at {V_SURVIVE:g} V, cut off / rating", V_SURVIVE / VDS_IRFS, 0.8, ""))
    out.append(at_most("IP-19", f"LM74800 A / VS at {V_SURVIVE:g} V / rating", V_SURVIVE / VS_RP_MAX, 0.8, ""))
    out.append(at_least("IP-19", f"CIN / CVS rating / {V_SURVIVE:g} V", part("CIN")["voltage_v"] / V_SURVIVE, 2.0, ""))
    t_cut = T_OV_OFF_MAX + QG_IRFS_MAX / I_HGATE_SINK_MIN
    out.append(at_most("IP-19", "SMCJ16A clamping until the OV cut-off opens / its pulse rating", t_cut / T_TVS, 0.8, "",
                       f"cut-off in {1e6 * t_cut:.1f} µs (deglitch + Qg at the HGATE sink min), TVS at its 10/1000 µs power"))
    return out


def TJ_steady(i, which="hs"):
    """(loss W, junction °C) of the ideal-diode (rp), OV cut-off (ov) or hot-swap (hs) FET at a sustained current,
    RDS(on) at 100 °C."""
    p = {"rp": rp_loss, "ov": ov_loss}.get(which, lambda c: c ** 2 * RDS_IPB * K100_IPB)(i)
    rth = RTH_JA_IPB if which == "hs" else RTH_JA_IRFS
    return p, po.TA_MAX + p * rth


def report():
    lines = ["| Ref | Part | Value |", "|---|---|---|"]
    lines += [f"| {r} | {PARTS[c]['mpn']} ({c}) | {v if v is not None else ''} |" for r, (c, v) in DESIGN.items()]
    uv, ov, sv, d = uv_window(), ov_window(), sv_window(), diy02()
    lines += ["", f"UVLO: off {uv[0]:.2f}-{uv[1]:.2f} V, on {uv[2]:.2f}-{uv[3]:.2f} V. "
                  f"OVLO: off {ov[0]:.2f}-{ov[1]:.2f} V, on {ov[2]:.2f}-{ov[3]:.2f} V. "
                  f"LM74800 OV cut-off: off {sv[0]:.2f}-{sv[1]:.2f} V, on from {sv[2]:.2f} V.",
              f"Power limit at {ov[1]:.1f} V: {plim(ov[1], 1 - PLIM_TOL):.0f}-{plim(ov[1], 1 + PLIM_TOL):.0f} W. "
              f"Fault time {1e3 * fault_time(-1):.1f}-{1e3 * fault_time(+1):.1f} ms. "
              f"Input path heat at {I_LATCH:g} A: {input_path_loss(I_LATCH):.2f} W.",
              f"Rejected for QHS: the IRFS7430 SOA at 16 V / 10 ms is {SOA_IRFS_10MS:g} A at 25 °C before derating; "
              f"even the lowest usable power limit (5 mV sense, +24 %) puts "
              f"{VSNS_MIN / R_SENSE_NOM * (1 + PLIM_TOL):.1f} A on it.",
              "DIY-02 (rejected 2026-10-28, #124): IRFS7430 as QHS with the start gated by PGD, best case RPWR {:.0f}k, CTIMER {:.0f} nF: "
              "{:.1f} A for {:.1f} ms against {:.2f} A SOA, ratio {:.2f} (limit 0.8).".format(
                  d[0] / 1e3, d[1] * 1e9, d[2], 1e3 * d[3], d[4], d[5]), ""]
    lines += ["| Req | Check | Value | Limit | Result | Note |", "|---|---|---|---|---|---|"]
    lines += [c.line() for c in checks()]
    lines += ["", "Assumptions still open:"]
    lines += [f"- {p:g} {p.unit}: {p.src[len('ASSUMPTION '):]}" for p in Param.registry[FIRST:]
              if p.src.startswith("ASSUMPTION")]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
