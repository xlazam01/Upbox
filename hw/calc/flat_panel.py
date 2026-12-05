"""Flat Panel Port (REQ-FP, ADR 0013): component values and checks for servo_rail.kicad_sch (the shared TPS259470A eFuse
that puts +12V_IN on pin 2 for the STS3215 servo and the LED anode, its OVLO backstop, and the SERVO_OUT conditioning)
and light_output.kicad_sch (the low-side linear LED current sink on pin 3: TLV333 + BCP56 + 1 Ω shunt, setpoint from
the DAC, and the pin 3 voltage to PA2 for the firmware power cap). Both are on the Base Unit.

Run `python hw/calc/flat_panel.py` for the report that goes into the design note; the tests assert every check.
Application circuits: TPS25947 SLVSFC9C 8.2.2 p44-45 and 8.3.1 p60-61 (output capacitor); the sink is the standard
op-amp / NPN / shunt current sink (no app note: TLV333 SBOS751 7.7 for the amplifier, BCP56 BCP56T1/D for the
transistor); Feetech ST-3215-C047 specification A/0 for the servo; Flat Panel Port ESD #81."""
import math

import input_protection as ip
import logic_power as lp
import esd
import mcu
import power_output as po
import stepper as st
from calc import Param, assume, at_least, at_most, decided, ds, load_parts

FIRST = len(Param.registry)  # this module's own inputs start here (the report lists only these)

S_EF = st.S_EF
S_D = "mdd-ss34-datasheet.pdf"
S_MCU = mcu.S_MCU
S_OA = "ti-tlv333-datasheet.pdf"
S_Q = "onsemi-bcp56-datasheet.pdf"
S_SERVO = "feetech-st3215-c047-datasheet.pdf"

# SS34 (DOUT, the pin 2 clamp)
VR_D = ds(40, "V", S_D, "Rev 2024A5 p1 SS34 VRRM")
IFSM_D = ds(80, "A", S_D, "Rev 2024A5 p1 IFSM 8.3 ms")

# TPS25947 (TPS259470A): OVLO, current limit, output
VOV_R = (ds(1.183, "V", S_EF, "SLVSFC9C p9 6.5 VOV(R) min"), ds(1.223, "V", S_EF, "SLVSFC9C p9 6.5 VOV(R) max"))
I_OV_LKG = ds(0.1e-6, "A", S_EF, "SLVSFC9C p9 6.5 IOVLKG max")
VOUT_EF_ABS = ds(28, "V", S_EF, "SLVSFC9C p7 6.1 VOUT max: min(28, VIN + 21)")
VOUT_EF_PLS = ds(-0.8, "V", S_EF, "SLVSFC9C p7 6.1 VOUT,PLS minimum output voltage pulse (< 1 µs)")
C_OUT_EF = ds(1e-6, "F", S_EF, "SLVSFC9C p61 8.3.1 low-ESR capacitor larger than 1 µF at the OUT pin")

# STM32G0B1 ADC and DAC
ET_ADC = ds(6.5, "LSB", S_MCU, "DS13560 Rev 2 p103 Table 63 ET max, 2 V < VDDA < 3.6 V, full temperature range")
C_ADC = ds(5e-12, "F", S_MCU, "DS13560 Rev 2 p102 Table 62 CADC internal sample and hold capacitor typ")
DAC_RO = (ds(9.6e3, "Ω", S_MCU, "DS13560 Rev 2 p107 Table 64 RO output impedance, DAC output buffer OFF, min"),
          ds(11.7e3, "Ω", S_MCU, "DS13560 Rev 2 p107 Table 64 RO output impedance, DAC output buffer OFF, typ"),
          ds(13.8e3, "Ω", S_MCU, "DS13560 Rev 2 p107 Table 64 RO output impedance, DAC output buffer OFF, max"))
DAC_RL_MIN = ds(5e3, "Ω", S_MCU, "DS13560 Rev 2 p107 Table 64 RL min with the buffer on")

# PESD24VS1UL on the servo signal (DSE) and on pin 3 (DSK)
CD_SE = ds(50e-12, "F", st.S_TVSH, "2 May 2024 p4 Table 6 Cd max at VR = 0 V")

# TLV333 (UA)
VS_OA_ABS = ds(7.0, "V", S_OA, "SBOS751 p6 7.1 supply voltage max")
VS_OA_OP = (ds(1.8, "V", S_OA, "SBOS751 p6 7.3 VS min"), ds(5.5, "V", S_OA, "SBOS751 p6 7.3 VS max"))
VOS_OA = ds(15e-6, "V", S_OA, "SBOS751 p8 7.7 VOS max at VS = 5 V (production screened at 25 °C)")
DVOS_OA = ds(0.02e-6, "V/K", S_OA, "SBOS751 p8 7.7 dVOS/dT typ, -40 to 125 °C")
PSRR_OA = ds(8e-6, "V/V", S_OA, "SBOS751 p8 7.7 PSRR max, VS 1.8 to 5.5 V")
IB_OA = ds(150e-12, "A", S_OA, "SBOS751 p8 7.7 IB over temperature")
SWING_OA = ds(0.07, "V", S_OA, "SBOS751 p8 7.7 output swing from rail max, RL = 10 kΩ, -40 to 125 °C")
ISC_OA = ds(5e-3, "A", S_OA, "SBOS751 p8 7.7 short-circuit current typ")
I_IN_OA = ds(10e-3, "A", S_OA, "SBOS751 p6 7.1 signal input pin current max (inputs diode-clamped to the rails)")
IQ_OA = ds(28e-6, "A", S_OA, "SBOS751 p8 7.7 IQ max, -40 to 125 °C")

# TCA6416A line LIGHT_EN powers the amplifier
S_EXP = "ti-tca6416a-datasheet.pdf"
VOH_EXP = ds(2.6, "V", S_EXP, "SCPS194F p7 6.5 VOH min at IOH = -8 mA, VCCP = 3 V (the amplifier draws under 0.1 mA)")
I_LKG_EXP = ds(1e-6, "A", S_EXP, "SCPS194F p7 6.5 IIH / IIL P port max (input or high-Z)")

# BCP56-16 (Q1)
VCEO_Q = ds(80, "V", S_Q, "BCP56T1/D Rev 16 p1 VCEO")
IC_Q = ds(1.0, "A", S_Q, "BCP56T1/D Rev 16 p1 IC continuous")
HFE_Q = ds(100, "", S_Q, "BCP56T1/D Rev 16 p2 hFE min at IC = 150 mA, VCE = 2 V, BCP56-16")
VBE_Q = ds(1.0, "V", S_Q, "BCP56T1/D Rev 16 p2 VBE(on) max at IC = 500 mA, VCE = 2 V (above the 150 mA point)")
RTH_Q_DS = ds(83.3, "K/W", S_Q, "BCP56T1/D Rev 16 p1 RθJA, FR-4 40 x 40 mm, 0.93 in² collector pad")
TJ_Q = ds(150, "°C", S_Q, "BCP56T1/D Rev 16 p1 TJ max")

# STS3215 12 V (ST-3215-C047)
V_SERVO_OVP = ds(14.0, "V", S_SERVO, "A/0 p5 7-11 over-voltage protection: above 14 V the servo turns its output off")
I_SERVO_STALL = ds(2.7, "A", S_SERVO, "A/0 p3 5-5 stall current 2.7 A ±10 %")
K_SERVO_TOL = ds(0.10, "", S_SERVO, "A/0 p3 5-5 ±10 %")
V_SERVO_IH = ds(2.0, "V", S_SERVO, "A/0 p8 12 signal high level 2-5 V")
V_SERVO_IL = assume(0.45, "V", "STS3215 signal low level 0-0.45 V (ST-3215-C047 A/0 p8 as read in the 2026-11-29 review; "
                    "the page is an image, to confirm by eye)")
I_SERVO_PU = assume(1e-3, "A", "current the servo's own pull-up on the signal pin adds while the box sends a low; the servo "
                    "data sheet gives none, so FP-12 also reports how much the driver tolerates")
S_BUF = "ti-sn74lvc1g126-datasheet.pdf"
BUF_RON_MAX = ds(25.0, "Ω", S_BUF, "SCES224S p6 5.5 VOL max 0.4 V at IOL = 16 mA, VCC = 3 V")
BUF_IO_ABS = ds(50e-3, "A", S_BUF, "SCES224S p4 5.1 continuous output current ±50 mA")
BUF_VIH = ds(2.0, "V", S_BUF, "SCES224S p5 5.3 VIH min 2 V at VCC = 3-3.6 V")
BUF_VIL = ds(0.8, "V", S_BUF, "SCES224S p5 5.3 VIL max 0.8 V at VCC = 3-3.6 V")
PB8_VOH_DROP = ds(0.4, "V", S_MCU, "DS13560 Rev 2 p97 Table 57 CMOS VOH min VDDIO - 0.4 V at |IIO| = 8 mA, VDDIO ≥ 2.7 V")
PB8_IOH_TEST = ds(8e-3, "A", S_MCU, "DS13560 Rev 2 p97 Table 57 test current for that VOH")
RPU_MCU_MAX = ds(55e3, "Ω", S_MCU, "DS13560 Rev 2 p94 Table 55 weak pull-up 25-55 kΩ")
RPU_MCU_MIN = ds(25e3, "Ω", S_MCU, "DS13560 Rev 2 p94 Table 55 weak pull-up 25-55 kΩ")
I_AV_QSW = assume(0.5, "A", "avalanche current a SOT-23 small-signal FET takes for an ESD-length pulse (~50 ns, a few µJ); "
                  "the BSS138 data sheet gives no avalanche rating")
TX_LOW_DUTY = assume(0.05, "", "share of time the bus is driven low while firmware keeps sending into a fault: short "
                     "packets, a few hundred a second at most (QSW power only; the buffer is judged at its peak)")
TX_LOW_RUN_BITS = decided(9, "bit", "FP-14 (review 2026-12-01 S1): PB8 drives every bit push-pull, so the longest low is a "
                          "start bit plus a 0x00 byte at 8N1")
K_BUF_FAULT = decided(1.15, "", "review 2026-12-01 S3, approved by the user 2026-12-01: in the pin 2-on-pin 4 fault U903 may "
                      "sink up to 1.15 x its 50 mA continuous abs max per low bit, fault only, for at most three packets "
                      "(FP-14); REQ-FP deviation table")
V_SERVO_IH_MAX = ds(5.0, "V", S_SERVO, "A/0 p8 12 signal high level max 5 V")

# Decided (ADR 0013, MartinLaza 2026-11-23)
V_SUPPLY_TOP = decided(13.8, "V", "ADR 0013: 13.8 V supplies stay supported; the shared eFuse OVLO trips above them")
V_OVLO_CEIL = decided(15.0, "V", "ADR 0013: OVLO about 14.5 V; the servo's own OVP holds it off from 14 V to the trip")
I_LED_FS = (decided(0.140, "A", "ADR 0013: LED sink full scale 150 mA; low corner"),
            decided(0.160, "A", "ADR 0013: LED sink full scale 150 mA; high corner"))
VF_PANEL = (decided(2.6, "V", "ADR 0013: lowest panel voltage, a 5 V USB panel's parallel LEDs at a few mA"),
            decided(9.5, "V", "ADR 0013: highest panel voltage, three white LEDs in series at 150 mA"))
P_SINK_MAX = decided(0.6, "W", "REQ-FP FP-14: firmware caps the sink at I = P_SINK_MAX / V(pin 3)")
T_FW_CUT = decided(10e-3, "s", "REQ-FP FP-14: firmware reads pin 3 at least every 1 ms and cuts a short within 10 ms")
I_LED_SET = decided(0.150, "A", "ADR 0013: LED sink full scale 150 mA; MartinLaza 2026-11-29 (review 2.4): firmware runs the "
                    "DAC with its buffer off (the buffer stops 0.2 V from each rail, so no 1 mA), calibrates the "
                    "gain per board and clamps the setpoint at this current")
CAL_ERR = assume(0.01, "", "per-board gain calibration of the LED sink against a reference meter, residual error")
I_LED_ACC = decided(1e-3, "A", "ADR 0013: the current is still accurate near 1 mA (flats at 1-10 % of full output)")
F_SET_PWM = decided(40e3, "Hz", "ADR 0010: on a G0B0 the light setpoint is TIM14 PWM; REQ-FP: firmware runs it at ≥ 40 kHz")
BAUD_SERVO = decided(1e6, "bit/s", "#12 and ST-3215-C047 A/0 p4 7-4: Feetech bus at 1 Mbit/s (factory default)")
READBACK_TOL = decided(0.10, "", "pin 3 readback without VREFINT correction: the power cap may sit 10 % high (FP-08 checks Q1 at it)")
TRIP_MARGIN = st.TRIP_MARGIN

VS_MIN, TA_MAX = po.VS_MIN, po.TA_MAX
V_TVS = ip.VC_TVS

# Assumptions
RTH_Q = assume(100, "K/W", "BCP56 RθJA with ≥ 300 mm² of collector copper on F.Cu and B.Cu (the datasheet's 83.3 K/W "
               "is 600 mm² on a 2-layer board); bench check")
ZTH_Q_10MS = assume(10, "K/W", "BCP56 transient thermal resistance for a 10 ms single pulse (Figure 10, read as below "
                    "10 °C/W)")
V_CE_MIN = assume(0.5, "V", "BCP56 VCE needed to stay out of saturation at 150 mA (Figure 7: saturation knee below 0.3 V at "
                  "IC/IB = 10; 0.5 V with margin)")
V_DROP_FP = assume(0.15, "V", "drop from +12V_IN to the LED anode with the servo idle: eFuse RON at 0.2 A plus the "
                   "pin 2 wire (flats are taken with the cover closed)")
C_SERVO = assume(470e-6, "F", "input capacitance on pin 2: servo plus a 5 V buck module in the cover")
C_LINE = assume(150e-12, "F", "servo signal cable (≤ 1 m) plus servo input capacitance")
C_BIAS = assume(0.7, "", "4.7 µF 50 V X7R 1206 capacitance left at 11-16 V DC bias; no capacitor datasheet")
C_LOOP_MAX = assume(2e-9, "F", "capacitance the sink loop may see at the BCP56 base (Cibo + layout); the 10 nF integrator "
                    "dominates")

# role -> (LCSC, value)
SERVO = {  # servo_rail.kicad_sch
    "U2": ("C3662799", None), "CEF": ("C307331", 100e-9), "ROV1": ("C25768", 22e3), "ROV2": ("C4109", 2e3),
    "RILMA": ("C25867", 1.5e3), "RILMB": ("C25867", 1.5e3), "CDVDT": ("C1538", 4.7e-9), "CTMR": ("C1538", 4.7e-9),
    "REN": ("C25741", 100e3), "RFLT": ("C25744", 10e3), "DOUT": ("C8678", None), "CEO": ("C29823", 4.7e-6),
    "UB": ("C7834", None), "CBUF": ("C1525", 100e-9), "RDE": ("C25744", 10e3), "RSM": ("C25118", 47),
    "RPU": ("C25900", 4.7e3), "RRX": ("C25879", 2.2e3), "QSW": ("C82045", None), "RD": ("C25118", 47),
    "RPBA": ("C17526", 2.4e3), "RPBB": ("C17526", 2.4e3),  # RPB = two 0805 in parallel, for the fault power with pin 2 on pin 4
    "DSE": ("C477994", None),
}
LIGHT = {  # light_output.kicad_sch
    "UA": ("C473369", None), "CDEC": ("C307331", 100e-9), "REN": ("C25741", 100e3), "RSUP": ("C25076", 100), "Q1": ("C16602", None), "RS": ("C17928", 1.0),
    "RB": ("C25117", 470), "RF": ("C11702", 1e3), "CF": ("C15195", 10e-9),
    "RSET1": ("C25741", 100e3), "RSET2": ("C25908", 5.6e3), "CSET": ("C1623", 470e-9),
    "RVS1": ("C25741", 100e3), "RVS2": ("C25756", 15e3), "CVS": ("C307331", 100e-9), "DSK": ("C477994", None),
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


# ---------------------------------------------------------------- shared eFuse (pin 2)
def ovlo_window():
    """(min, max) rising OVLO trip on the shared eFuse input, +12V_IN (SLVSFC9C Equation 2)."""
    lo = VOV_R[0] * (1 + sval("ROV1") * (1 - R_TOL) / (sval("ROV2") * (1 + R_TOL)))
    hi = VOV_R[1] * (1 + sval("ROV1") * (1 + R_TOL) / (sval("ROV2") * (1 - R_TOL))) + I_OV_LKG * sval("ROV1")
    return lo, hi


def efuse_ilim():
    return st.ILIM_750  # RILM 2 x 1.5 kΩ = 750 Ω, the datasheet row (as the Base Unit motor supply)


def i_pin2_max():
    """Worst draw on pin 2: servo stall at +10 % plus the LED sink at its full-scale high corner."""
    return I_SERVO_STALL * (1 + K_SERVO_TOL) + I_LED_FS[1]


def v_pin2_max():
    """Highest voltage on pin 2 while the eFuse conducts: up to the OVLO maximum."""
    return ovlo_window()[1]


# ---------------------------------------------------------------- LED sink (pin 3)
def set_ratio(corner=0):
    """Setpoint divider RSET2 / (RO + RSET1 + RSET2), with the DAC's output resistance RO in series (buffer off);
    corner +1 highest."""
    r1 = lval("RSET1") * (1 - corner * R_TOL) + DAC_RO[1 - corner]
    r2 = lval("RSET2") * (1 + corner * R_TOL)
    return r2 / (r1 + r2)


def i_led(v_dac, corner=0):
    """Sink current for a DAC voltage: setpoint over the shunt, plus the op-amp offset; corner +1 highest."""
    rs = lval("RS") * (1 - corner * lpart("RS").get("tolerance", R_TOL))
    vos = corner * (VOS_OA + DVOS_OA * (TA_MAX - 25) + PSRR_OA * (lp.V3V3_MAX - lp.V3V3_MIN))
    return max(0.0, (v_dac * set_ratio(corner) + vos) / rs)


def i_fs(corner):
    """Hardware full scale, before the firmware's calibrated clamp: the DAC with its buffer off (or the G0B0 PWM)
    reaches VREF+ = VDDA, which is +3V3."""
    return i_led(lp.V3V3_MAX if corner > 0 else lp.V3V3_MIN, corner)


def vs_ratio(corner=0):
    """Pin 3 sense divider RVS2 / (RVS1 + RVS2); corner +1 highest."""
    r1 = lval("RVS1") * (1 - corner * R_TOL)
    r2 = lval("RVS2") * (1 + corner * R_TOL)
    return r2 / (r1 + r2)


def readback_err(v):
    """Worst relative pin 3 readback error: divider tolerance, VDDA anywhere in its range against the nominal 3.3 V the
    firmware assumes, and the ADC total error."""
    out = 0.0
    for c in (-1, 1):
        for vref in (lp.V3V3_MIN, lp.V3V3_MAX):
            for et in (-ET_ADC, ET_ADC):
                code = v * vs_ratio(c) / vref * 2 ** po.ADC_BITS + et
                out = max(out, abs(code * po.VDDA / 2 ** po.ADC_BITS / vs_ratio() / v - 1))
    return out


def v_ua_min():
    """Lowest amplifier supply: the expander's VOH less the drop of the amplifier and its base drive across RSUP."""
    return VOH_EXP - (IQ_OA + I_LED_FS[1] / HFE_Q) * lval("RSUP") * (1 + R_TOL)


def headroom(vrail, vf):
    """Voltage left across the BCP56 at full scale: rail minus the drop to the anode, the panel and the shunt."""
    return vrail - V_DROP_FP - vf - I_LED_FS[1] * lval("RS") * (1 + R_TOL)


def sink_power(vrail, vf, i):
    return max(0.0, vrail - vf - i * lval("RS")) * i


def tx_loop_a(push_pull):
    """UB input A while PB8 sends a 1 and Y (so node N) is still low from the previous 0 bit, SERVO_DE high.

    UB copies A to N and RRX feeds N back to A: a loop that holds its last level. Push-pull, PB8 drives A to its VOH
    and sources the RRX current. Open-drain, PB8 lets go and only its weak pull-up (strongest case: 25 kΩ, PUPDR
    pull-up on) fights RRX, so A stays under VIL and the rest of the packet goes out low (review 2026-12-01 S1).
    Returns (A, current PB8 sources into RRX).
    """
    v_lo, v_hi = lp.V3V3_MIN, lp.V3V3_MAX
    r_low = BUF_RON_MAX + sval("RSM") * (1 + R_TOL)
    r_pb = par(sval("RPBA"), sval("RPBB"))
    v_n = r_low * (v_hi / (sval("RPU") * (1 - R_TOL)) + v_hi / (r_pb * (1 - R_TOL)))    # N held low by Y
    if push_pull:
        i_src = (v_lo - v_n) / (sval("RRX") * (1 - R_TOL))
        return v_lo - PB8_VOH_DROP, i_src
    r_rx = sval("RRX") * (1 + R_TOL)
    return v_n + (v_hi - v_n) * r_rx / (r_rx + RPU_MCU_MIN), 0.0


def checks():
    out = []
    v_lo, v_hi = lp.V3V3_MIN, lp.V3V3_MAX
    ov_lo, ov_hi = ovlo_window()

    # FP-01: supply ranges
    out.append(at_most("FP-01", "rail max / eFuse VIN max", ip.ov_window()[1] / st.VIN_EF_OP, 0.8, ""))
    out.append(at_most("FP-01", "TVS clamp vs eFuse VIN abs max", V_TVS, st.VIN_EF_ABS, "V", "transient"))
    out.append(at_least("FP-01", "UA supply (LIGHT_EN high, VOH min, less RSUP) vs TLV333 VS min", v_ua_min(), VS_OA_OP[0], "V"))
    out.append(at_most("FP-01", "UA supply (+3V3 max) / TLV333 VS max", v_hi / VS_OA_OP[1], 0.8, ""))
    out.append(at_most("FP-01", "UA supply current + REN / TCA6416A VOH test current", (IQ_OA + v_hi / lval("REN")) / 8e-3, 0.1, ""))
    out.append(at_most("FP-01", "TVS clamp on pin 3 / Q1 VCEO", V_TVS / VCEO_Q, 0.8, "", "LED shorted, rail at the clamp"))

    # FP-03: pin 2 voltage: the OVLO backstop above 13.8 V supplies, the servo's own OVP between 14 V and the trip
    out.append(at_least("FP-03", "OVLO trip min vs 13.8 V supply", ov_lo, V_SUPPLY_TOP, "V", f"{ov_lo:.2f}-{ov_hi:.2f} V"))
    out.append(at_most("FP-03", "OVLO trip max vs the decided ceiling", ov_hi, V_OVLO_CEIL, "V",
                       f"the servo turns itself off above {V_SERVO_OVP:g} V"))
    out.append(at_least("FP-03", "OVLO trip min vs servo OVP", ov_lo, V_SERVO_OVP * 0.99, "V",
                        "the backstop never trips below where the servo would protect itself (1 % band)"))
    out.append(at_most("FP-03", "OVLO divider current at the trip / eFuse leakage x 100", I_OV_LKG * 100,
                       ov_lo / (sval("ROV1") + sval("ROV2")), "A", "leakage does not move the trip"))

    # FP-05: servo current straight from +12V_IN
    out.append(at_least("FP-05", "eFuse minimum trip / (servo stall +10 % + LED full scale)", efuse_ilim()[0] / i_pin2_max(),
                        TRIP_MARGIN, "", f"{i_pin2_max():.2f} A worst draw"))

    # FP-06: shared eFuse
    lo, hi = efuse_ilim()
    p_on = i_pin2_max() ** 2 * st.RON_EF
    out.append(at_most("FP-06", "eFuse TJ at the worst draw", TA_MAX + p_on * st.RTH_EF, 0.8 * st.TJ_EF, "°C", f"P = {p_on:.2f} W"))
    sr = st.K_DVDT / (sval("CDVDT") * 1e12 * (1 - C_TOL)) * st.I_DVDT[1] / st.I_DVDT_TYP
    i_inrush = sr * 1e3 * C_SERVO
    out.append(at_most("FP-06", "inrush into the servo and cover capacitance / minimum trip", i_inrush / lo, 0.5, "",
                       f"{1e3 * i_inrush:.0f} mA"))
    out.append(at_most("FP-06", "inrush power vs 100 ms-to-shutdown power", i_inrush * ov_hi / 2, st.P_TSD_100MS, "W"))
    sr_slow = st.K_DVDT / (sval("CDVDT") * 1e12 * (1 + C_TOL)) * st.I_DVDT[0] / st.I_DVDT_TYP
    out.append(at_most("FP-06", "pin 2 slowest rise time", ov_hi / sr_slow * 1e-3, 0.2, "s"))
    t_tmr_min = sval("CTMR") * (1 - C_TOL) * st.DV_TMR[0] / st.I_TMR[1]
    t_tmr_max = sval("CTMR") * (1 + C_TOL) * st.DV_TMR[1] / st.I_TMR[0]
    out.append(at_least("FP-06", "current-limit blanking min", t_tmr_min, 1e-3, "s"))
    out.append(at_most("FP-06", "current-limit blanking max", t_tmr_max, 10e-3, "s"))

    # FP-07: LED sink current
    out.append(at_least("FP-07", "full scale, low corner", i_fs(-1), I_LED_FS[0], "A", f"{i_fs(-1) * 1e3:.1f}-{i_fs(+1) * 1e3:.1f} mA"))
    out.append(at_most("FP-07", "full scale after the per-board calibration, high corner",
                       min(i_fs(+1), I_LED_SET * (1 + CAL_ERR)), I_LED_FS[1], "A",
                       f"hardware reaches {i_fs(+1) * 1e3:.1f} mA; firmware clamps at {I_LED_SET * 1e3:g} mA"))
    vos = VOS_OA + DVOS_OA * (TA_MAX - 25) + PSRR_OA * (lp.V3V3_MAX - lp.V3V3_MIN)
    err = vos / (lval("RS") * (1 - lpart("RS").get("tolerance", R_TOL))) / I_LED_ACC + CAL_ERR
    out.append(at_most("FP-07", "error at 1 mA (offset, drift, PSRR; gain calibrated)", err, 0.05, "", "zero-drift amplifier"))
    i_float = (IB_OA * lval("RSET2") + VOS_OA) / lval("RS")
    out.append(at_most("FP-07", "current with the DAC floating", i_float, 0.1e-3, "A", "RSET2 pulls the setpoint to GND"))
    out.append(at_least("FP-07", "DAC load (RSET1 + RSET2) vs RL min", lval("RSET1") + lval("RSET2"), DAC_RL_MIN, "Ω"))
    tau = par(lval("RSET1"), lval("RSET2")) * lval("CSET")
    out.append(at_most("FP-07", f"setpoint ripple with {F_SET_PWM / 1e3:g} kHz PWM (G0B0) / full scale",
                       1 / (4 * F_SET_PWM * tau), 0.01, "", f"τ = {1e3 * tau:.2f} ms"))
    out.append(at_most("FP-07", "RS power at the uncalibrated hardware full scale / rating", i_fs(+1) ** 2 * lval("RS") / lpart("RS")["power_w"], 0.5, ""))

    # FP-08: sink drive, headroom and heat
    i_b = I_LED_FS[1] / HFE_Q
    v_out = I_LED_FS[1] * lval("RS") * (1 + R_TOL) + VBE_Q + i_b * lval("RB") * (1 + R_TOL)
    out.append(at_most("FP-08", "UA output needed at full scale / swing at the lowest UA supply", v_out / (v_ua_min() - SWING_OA), 0.9, "",
                       f"{v_out:.2f} V; base current {i_b * 1e3:.2f} mA"))
    out.append(at_most("FP-08", "base current / TLV333 short-circuit current", i_b / ISC_OA, 0.5, ""))
    out.append(at_least("FP-08", "headroom for a 9.5 V panel at VS min / VCE needed", headroom(VS_MIN, VF_PANEL[1]), V_CE_MIN, "V"))
    out.append(at_most("FP-08", "Q1 IC at full scale / IC max", I_LED_FS[1] / IC_Q, 0.5, ""))
    t_cap = TA_MAX + P_SINK_MAX * RTH_Q
    out.append(at_most("FP-08", "Q1 TJ at the firmware power cap", t_cap, 0.8 * TJ_Q, "°C",
                       f"{P_SINK_MAX:g} W; datasheet board {RTH_Q_DS:g} K/W"))
    out.append(at_most("FP-08", "Q1 TJ at the cap read 10 % low (pin 3 readback error)",
                       TA_MAX + P_SINK_MAX * (1 + READBACK_TOL) * RTH_Q, 0.8 * TJ_Q, "°C"))
    p_short = ip.ov_window()[1] * I_LED_FS[1]
    out.append(at_most("FP-08", "Q1 TJ, panel shorted at rail max, until firmware cuts it", t_cap + p_short * ZTH_Q_10MS,
                       TJ_Q, "°C", f"{p_short:.2f} W for {T_FW_CUT * 1e3:g} ms on top of the cap; transient at 100 %"))
    for vf, vr in ((VF_PANEL[0], V_SUPPLY_TOP), (VF_PANEL[1], ip.ov_window()[1])):
        i_cap = min(I_LED_FS[1], P_SINK_MAX / max(1e-3, vr - vf))
        out.append(at_most("FP-08", f"sink power, {vf:g} V panel at {vr:.1f} V with the cap", sink_power(vr, vf, i_cap),
                           P_SINK_MAX, "W", f"{i_cap * 1e3:.0f} mA allowed"))
    f_cf = 1 / (2 * math.pi * lval("RF") * lval("CF"))
    out.append(at_least("FP-08", "integrator capacitor CF / loop load at the base", lval("CF") / C_LOOP_MAX, 4.0, "",
                        f"RF-CF corner {f_cf / 1e3:.1f} kHz below the 350 kHz GBW"))

    # FP-10: everything off while the expander and the MCU are in reset
    out.append(at_most("FP-10", "eFuse EN in reset / shutdown threshold", st.I_EN_LKG * sval("REN") * (1 + R_TOL) / st.V_SD_F_MIN,
                       0.5, ""))
    out.append(at_least("FP-10", "eFuse EN driven high / UVLO rising max", v_lo / st.V_EN_R[1], 1.5, ""))
    out.append(at_most("FP-10", "LED current in reset (DAC high-Z) / 1 mA", i_float / 1e-3, 0.1, ""))
    out.append(at_most("FP-10", "LIGHT_EN in reset (expander high-Z, REN) / TLV333 VS min", I_LKG_EXP * lval("REN") * (1 + R_TOL) / VS_OA_OP[0],
                       0.5, "", "the amplifier is unpowered, so its output and the sink are off"))
    out.append(at_most("FP-10", "FLT pull-up current / 2 mA", v_hi / (sval("RFLT") * (1 - R_TOL)) / 2e-3, 1.0, ""))

    # FP-11: pin 3 voltage on PA2 (the firmware power cap and short detection)
    out.append(at_most("FP-11", "pin 3 readback error at 2 V headroom", readback_err(2.0), READBACK_TOL, "",
                       "divider, VDDA range, ADC total error; VREFINT tightens it"))
    out.append(at_most("FP-11", "OVLO max on PA2 / ADC full scale (VDDA min)", ov_hi * vs_ratio(+1) / v_lo, 0.8, "",
                       f"reads up to {v_lo / vs_ratio(+1):.1f} V"))
    out.append(at_least("FP-11", "CVS / ADC sample capacitor", lval("CVS") / C_ADC, 1000, "",
                        f"source {par(lval('RVS1'), lval('RVS2')) / 1e3:.1f} kΩ; CVS supplies the sample"))
    i_inj = (V_TVS * vs_ratio(+1) - v_lo) / par(lval("RVS1"), lval("RVS2")) / (1 - R_TOL)
    out.append(at_most("FP-11", "PA2 injected current with the TVS clamp on pin 3 / FT max", max(0.0, i_inj) / mcu.I_INJ_FTE, 0.8, ""))
    out.append(at_most("FP-11", "PA2 at the TVS clamp, unclamped, vs FT pin abs max", V_TVS * vs_ratio(+1), v_lo + po.V_PIN_OVER, "V"))
    out.append(at_most("FP-11", "RVS1 power at the TVS clamp / rating", V_TVS ** 2 / lval("RVS1") / lpart("RVS1")["power_w"], 0.5, ""))

    # FP-12: servo bus driver (review 2026-11-29, 1.6): UB -> RSM -> node N -> QSW (gate on +3V3) -> RD -> pin 4,
    # RPB pulls the FET's drain to +3V3, RPU pulls N up, RRX lets PB8 read N. QSW blocks anything above +3V3.
    r_pb = par(sval("RPBA"), sval("RPBB"))                         # RPB: the two pull-ups together
    q = dict(spart("QSW"))
    q["vgs_th_min_v"] = min(q["vgs_th_min_v"], PARTS[q["alternative"]]["vgs_th_min_v"])   # either FET may be fitted
    r_low = BUF_RON_MAX + sval("RSM") * (1 + R_TOL)                 # buffer and RSM, carrying both pull-up currents
    i_n, i_b = v_hi / (sval("RPU") * (1 - R_TOL)), v_hi / (r_pb * (1 - R_TOL))

    def v_bus_low(i_servo):
        """Level at pin 4 while the box sends a low, with the servo's own pull-up current flowing in."""
        return r_low * (i_n + i_b + i_servo) + q["rds_on_ohm"] * (i_b + i_servo) + sval("RD") * (1 + R_TOL) * i_servo

    out.append(at_most("FP-12", f"bus low at the servo with {I_SERVO_PU * 1e3:g} mA from the servo's pull-up", v_bus_low(I_SERVO_PU),
                       V_SERVO_IL, "V", f"{v_bus_low(0):.2f} V with no servo pull-up"))
    i_margin = (V_SERVO_IL - v_bus_low(0)) / (r_low + q["rds_on_ohm"] + sval("RD") * (1 + R_TOL))
    out.append(at_least("FP-12", "servo pull-up current the low level tolerates / assumed", i_margin / I_SERVO_PU, 1.0, "",
                        f"{i_margin * 1e3:.2f} mA, a {5.0 / i_margin / 1e3:.1f} kΩ pull-up to 5 V in the servo"))
    out.append(at_most("FP-12", "low read by the MCU while the servo sends (servo low + drop to N) / VIL",
                       (V_SERVO_IL + (q["rds_on_ohm"] + sval("RD") * (1 + R_TOL)) * i_n) / (mcu.VIL_K * v_lo), 1.0, ""))
    # transmit loop (review 2026-12-01 S1): with SERVO_DE high, RRX feeds N back to UB's input, so PB8 must drive a 1
    v_a, i_a = tx_loop_a(push_pull=True)
    v_a_od, _ = tx_loop_a(push_pull=False)
    out.append(at_least("FP-12", "UB input A while PB8 sends a 1 with Y low (PB8 push-pull, FP-14) vs VIH", v_a, BUF_VIH, "V",
                        f"open-drain would leave A at {v_a_od:.2f} V (VIL {BUF_VIL:g} V): the loop latches low"))
    out.append(at_most("FP-12", "PB8 source current into RRX then / VOH test current", i_a / PB8_IOH_TEST, 1.0, "",
                       f"{i_a * 1e3:.2f} mA"))
    out.append(at_least("FP-12", "QSW gate drive minus VGS(th) max", v_lo - q["vgs_th_max_v"], 1.2, "V",
                        "RDS(on) is specified at 2.75 V"))
    c_bus = C_LINE + CD_SE + q["coss_f"]
    v_act = v_lo - q["vgs_th_max_v"] - 0.3                           # the FET drives the pin up to here, then RPB alone
    t_rise = 3 * (r_low + q["rds_on_ohm"] + sval("RD")) * c_bus \
        + (r_pb + sval("RD")) * (1 + R_TOL) * c_bus * math.log((v_lo - v_act) / (v_lo - V_SERVO_IH))
    out.append(at_most("FP-12", "rising edge to the servo's high level / 1 Mbit/s bit", t_rise * BAUD_SERVO, 0.25, "",
                       f"{1e9 * t_rise:.0f} ns: driven to {v_act:.2f} V through QSW, then RPB"))
    out.append(at_least("FP-12", "servo signal high (RPB to +3V3 min) vs STS3215 VIH min", v_lo, V_SERVO_IH, "V"))
    out.append(at_most("FP-12", "highest level the box drives (+3V3 max) vs STS3215 signal high max", v_hi, V_SERVO_IH_MAX, "V",
                       "RPB and the buffer both end at +3V3"))
    # pin 2 (OVLO max) on pin 4: QSW is off, its body diode blocks; only RPB feeds back into +3V3
    out.append(at_most("FP-12", "pin 2 on pin 4 / QSW VDS", ov_hi / q["voltage_v"], 0.8, "",
                       "N, the buffer and PB8 stay at or under +3V3"))
    p_pb = (ov_hi - v_lo) ** 2 / (sval("RPBA") * (1 - R_TOL))        # in each of the two
    out.append(at_most("FP-12", "RPBA, RPBB power each with pin 2 (OVLO max) on pin 4 / rating", p_pb / spart("RPBA")["power_w"], 0.5, "",
                       f"{(ov_hi - v_lo) / r_pb * 1e3:.1f} mA back into +3V3, under the rail's own load"))
    # the same fault while a low is being sent: QSW works as a follower, N rises to +3V3 - VGS(th) and RSM sets the current
    i_txf = (v_hi - q["vgs_th_min_v"]) / (sval("RSM") * (1 - R_TOL))
    # peak, not averaged: an absolute maximum holds at every instant (review 2026-12-01 S3, approved deviation)
    out.append(at_most("FP-12", "buffer sink current per low bit in that fault / abs max (approved deviation)",
                       i_txf / BUF_IO_ABS, K_BUF_FAULT, "",
                       f"{i_txf * 1e3:.1f} mA against {BUF_IO_ABS * 1e3:g} mA, fault only, for at most "
                       f"{TX_LOW_RUN_BITS / BAUD_SERVO * 1e6:.0f} µs per low run, at most three packets (FP-14); "
                       "REQ-FP deviation table"))
    out.append(at_most("FP-12", "QSW power in it, averaged / rating", (ov_hi - (v_hi - q["vgs_th_min_v"])) * i_txf * TX_LOW_DUTY
                       / q["power_w"], 0.5, ""))
    out.append(at_most("FP-12", "PB8 sink current through RRX in it / 2 mA", (v_hi - q["vgs_th_min_v"]) / (sval("RRX") * (1 - R_TOL))
                       / 2e-3, 1.0, "", "PB8 pulls low against N"))

    # FP-13: pin 2 clamp diode (cable inductance at an eFuse trip)
    out.append(at_most("FP-13", "TVS clamp vs DOUT VRRM", V_TVS, VR_D, "V"))
    out.append(at_most("FP-13", "eFuse limit max / DOUT IFSM", efuse_ilim()[1] / IFSM_D, 0.8, ""))

    # FP-17: ESD (#81, IEC 61000-4-2 level 4). Servo signal: DSE, RSC behind it
    for ref, v_work in (("DSE", ov_hi), ("DSK", ov_hi)):
        out.append(at_least("FP-17", f"{ref} standoff / pin 2 at OVLO max on its pin", st.VRWM_H / v_work, 1.0, ""))
        out.append(at_least("FP-17", f"{ref} breakdown min / TVS clamp", st.VBR_H_MIN / V_TVS, 1.0, "",
                            "off even with +12V_IN at the TVS clamp on the pin"))
        out.append(at_least("FP-17", f"{ref} ESD rating / level 4 contact", st.VESD_H / esd.V_CONTACT, 1.0, ""))
    out.append(at_most("FP-17", "DSE clamp / RPB voltage rating", st.VCL_H / spart("RPBA")["voltage_v"], 1.0, "",
                       f"VCL {st.VCL_H:g} V at 3 A across the 0805"))
    out.append(at_most("FP-17", "current RD lets into QSW at the DSE clamp", (st.VCL_H - spart("QSW")["voltage_v"])
                       / (sval("RD") * (1 - R_TOL)), I_AV_QSW, "A", f"for ~{1e9 * esd.TAU:.0f} ns, QSW in avalanche at its VDS"))
    out.append(at_most("FP-17", "DSK clamp / Q1 VCEO", st.VCL_H / VCEO_Q, 1.0, "", "pin 3 strike on the collector"))
    i_in = st.VCL_H * vs_ratio(+1) / par(lval("RVS1"), lval("RVS2"))
    out.append(at_most("FP-17", "PA2 current at the DSK clamp / FT max", i_in / mcu.I_INJ_FTE, 1.0, "", "for ~50 ns"))
    # pin 2: the eFuse blocks reverse current (SLVSFC9C 7.3.7), so a positive strike lands on CEO; DOUT takes negative ones
    c_eo = sval("CEO") * (1 - C_TOL) * C_BIAS
    out.append(at_least("FP-17", "CEO after tolerance and bias / SLVSFC9C 8.3.1 minimum", c_eo, C_OUT_EF, "F"))
    v_eo = esd.step_on(c_eo)
    out.append(at_most("FP-17", "pin 2 at OVLO max + positive strike on CEO / eFuse OUT abs max", (ov_hi + v_eo) / VOUT_EF_ABS,
                       0.8, "", f"step {v_eo:.2f} V"))
    out.append(at_most("FP-17", "negative strike step on CEO vs eFuse VOUT,PLS", v_eo, -VOUT_EF_PLS, "V", "DOUT conducts as well"))
    out.append(at_least("FP-17", "CEO rating / TVS clamp", spart("CEO")["voltage_v"] / V_TVS, 1.0, "", "transient at 100 % (#150)"))
    out.append(at_most("FP-17", "strike peak / DOUT IFSM (negative strikes on pin 2)", esd.I_PEAK / IFSM_D, 0.8, ""))
    return out


def report():
    lines = []
    for title, design in (("Servo Rail: shared Flat Panel eFuse and servo signal (servo_rail.kicad_sch)", SERVO),
                          ("Light Output: LED sink (light_output.kicad_sch)", LIGHT)):
        lines += [f"{title}:", "", "| Ref | Part | Value |", "|---|---|---|"]
        lines += [f"| {r} | {PARTS[c]['mpn']} ({c}) | {v if v is not None else ''} |" for r, (c, v) in design.items()]
        lines += [""]
    ov_lo, ov_hi = ovlo_window()
    lo, hi = efuse_ilim()
    lines += [f"Pin 2: +12V_IN through the eFuse, OVLO {ov_lo:.2f}-{ov_hi:.2f} V, limit {lo:.2f}-{hi:.2f} A, worst draw "
              f"{i_pin2_max():.2f} A.",
              f"LED sink: full scale {i_fs(-1) * 1e3:.1f}-{i_fs(+1) * 1e3:.1f} mA, firmware cap {P_SINK_MAX:g} W, "
              f"headroom for a 9.5 V panel at VS min {headroom(VS_MIN, VF_PANEL[1]):.2f} V.",
              f"Pin 3 sense: {vs_ratio(-1):.4f}-{vs_ratio(+1):.4f} of pin 3 on PA2.", ""]
    lines += ["| Req | Check | Value | Limit | Result | Note |", "|---|---|---|---|---|---|"]
    lines += [c.line() for c in checks()]
    lines += ["", "Assumptions still open:"]
    lines += [f"- {p:g} {p.unit}: {p.src[len('ASSUMPTION '):]}" for p in Param.registry[FIRST:]
              if p.src.startswith("ASSUMPTION")]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
