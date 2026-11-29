"""Fan Output (REQ-FN): component values and checks for fan_output.kicad_sch, the optional 4-wire fan on the Base Unit.

Run `python hw/calc/fan_output.py` for the report that goes into the design note; the tests assert every check.
Topology: TPS259470L eFuse (TPS25947 SLVSFC9C 8.2.2) on the fan's 12 V; a 2N7002 current-limited open-drain sink on
the fan PWM pin; the tach input as the stepper home input (REQ-ST ST-07). Choices approved on #83, 2026-10-26."""
import input_protection as ip
import logic_power as lp
import mcu
import power_output as po
import stepper as st
from calc import Param, assume, at_least, at_most, decided, ds, load_parts

FIRST = len(Param.registry)  # this module's own inputs start here (the report lists only these)

S_EF = st.S_EF
S_D = "cj-b5817w-5819w-datasheet.pdf"
S_Q = "jcet-2n7002-datasheet.pdf"

# ---------------------------------------------------------------- eFuse: TPS259470L (ratings shared with REQ-ST)
ILIM_6650 = (ds(0.425, "A", S_EF, "SLVSFC9C p9 6.5 ILIM min at RILM = 6.65 kΩ"),
             ds(0.575, "A", S_EF, "SLVSFC9C p9 6.5 ILIM max at RILM = 6.65 kΩ"))
K_ILIM = ds(3334, "Ω·A", S_EF, "SLVSFC9C p30 Equation 5: RILM = 3334 / ILIM")
RILM_MAX = ds(6650, "Ω", S_EF, "SLVSFC9C p8 6.3 RILM max")

C_OUT_EF = ds(1e-6, "F", S_EF, "SLVSFC9C p61 8.3.1 low-ESR capacitor larger than 1 µF at the OUT pin")
C_BIAS_EO = assume(0.7, "", "4.7 µF 50 V X7R 1206 capacitance left at 11-16 V DC bias; no capacitor datasheet")

# ---------------------------------------------------------------- output clamp: B5819W (CJ), SOD-123
VRRM_D = ds(40, "V", S_D, "D, Mar 2015 p1 B5819W VRRM")
IF_D = ds(1.0, "A", S_D, "D, Mar 2015 p1 IO, average rectified output current")

# ---------------------------------------------------------------- PWM sink: 2N7002 (JCET)
VTH_MIN = ds(1.0, "V", S_Q, "Rev J Sep 2016 p2 Vth(GS) min")
VTH_MAX = ds(2.5, "V", S_Q, "Rev J Sep 2016 p2 Vth(GS) max")
RDS_Q_5V = ds(7.5, "Ω", S_Q, "Rev J Sep 2016 p2 VDS(on) max 0.375 V at VGS = 5 V, ID = 50 mA (RDS(on) max row says 7 Ω)")
VGS_RDS = ds(5.0, "V", S_Q, "Rev J Sep 2016 p2 RDS(on) / VDS(on) test condition VGS = 5 V (no limit below 5 V)")
RTH_Q = ds(556, "K/W", S_Q, "Rev J Sep 2016 p1 RθJA")
TJ_Q = ds(150, "°C", S_Q, "Rev J Sep 2016 p1 TJ")

# ---------------------------------------------------------------- project decisions (#83, 2026-10-26)
I_FAN = decided(0.3, "A", "#83 decision 2026-10-26: fan output rated 0.3 A run current (40-80 mm 12 V fans draw 0.05-0.2 A)")
I_FAN_TYP = decided(0.1, "A", "#83 decision 2026-10-26: typical 40 mm 12 V PWM fan")
START_K = decided(1.5, "", "#83: a fan's start current is taken as up to 1.5x its run current; it must not trip the eFuse")
F_PWM = decided(25e3, "Hz", "#83 decision 2026-10-26: TIM15 at 25 kHz, shared with the Light PWM (REQ-FP needs >= 20 kHz)")
F_PWM_SPEC = (decided(21e3, "Hz", "Intel 4-wire PWM fan spec rev 1.3 sec 2.1.1: 21 kHz min"),
              decided(28e3, "Hz", "Intel 4-wire PWM fan spec rev 1.3 sec 2.1.1: 28 kHz max"))
V_PWM_PU = decided(5.25, "V", "Intel 4-wire PWM fan spec rev 1.3 sec 2.1.3: fan PWM input pulled up to at most 5.25 V")
V_PWM_IL = decided(0.8, "V", "Intel 4-wire PWM fan spec rev 1.3 sec 2.1.3: VIL max 0.8 V at the fan")
R_PWM_PU_MIN = decided(3.3e3, "Ω", "#83 decision 2026-10-26 (option 1): supported fans pull PWM up through >= 3.3 kΩ")
TACH_PPR = decided(2, "", "Intel 4-wire PWM fan spec rev 1.3 sec 2.1.4: two tach pulses per revolution")
RPM_MAX = decided(12000, "rpm", "#83: fastest supported fan, a 40 mm fan at full speed")

# ---------------------------------------------------------------- no datasheet yet
V_TACH_OL = assume(0.5, "V", "fan tach open-collector low level at 0.33 mA (Intel spec: open collector, no VOL given)")
C_CABLE = assume(100e-12, "F", "fan cable (<= 0.5 m) plus the fan's tach output capacitance")

# ---------------------------------------------------------------- the design: reference -> (LCSC, value)
DESIGN = {
    "U1": ("C3662793", None), "CIN": ("C307331", 100e-9),
    "RILMA": ("C25900", 4.7e3), "RILMB": ("C25867", 1.5e3),   # in series: 6.2 kΩ
    "CDVDT": ("C1538", 4.7e-9), "CTMR": ("C1538", 4.7e-9),
    "REN": ("C25741", 100e3), "RFLT": ("C25744", 10e3),
    "COUT": ("C29823", 4.7e-6), "DOUT": ("C8598", None),
    "RPU": ("C25744", 10e3), "Q1": ("C8545", None), "RS": ("C25104", 330),
    "RTPU": ("C25744", 10e3), "RTS": ("C25744", 10e3), "DT": ("C19077442", 6.2), "CT": ("C15195", 10e-9),
}
R_TOL, C_TOL = 0.01, 0.10
V_RAIL_MAX, V_TVS = ip.ov_window()[1], ip.VC_TVS
V_LO, V_HI = lp.V3V3_MIN, lp.V3V3_MAX

PARTS = load_parts()


def part(ref):
    return PARTS[DESIGN[ref][0]]


def val(ref):
    return DESIGN[ref][1]


def r_ilm():
    return val("RILMA") + val("RILMB")


def ilim():
    """(min, max) eFuse limit: Equation 5 at the RILM tolerance corners, with the spread of the 6.65 kΩ table row."""
    row_typ = K_ILIM / RILM_MAX
    lo = K_ILIM / (r_ilm() * (1 + R_TOL)) * ILIM_6650[0] / row_typ
    hi = K_ILIM / (r_ilm() * (1 - R_TOL)) * ILIM_6650[1] / row_typ
    return lo, hi


def sink_max():
    """Highest current the PWM sink passes: the source resistor sets it, with the gate at +3V3 max and VGS(th) min."""
    return (V_HI - VTH_MIN) / (val("RS") * (1 - R_TOL))


def rds_q(vgs):
    """2N7002 RDS(on) at a gate drive below the datasheet's 5 V limit: the 5 V maximum scaled by the overdrive over
    VGS(th) max (linear region, RDS ∝ 1 / (VGS - VGS(th)))."""
    return RDS_Q_5V * (VGS_RDS - VTH_MAX) / (vgs - VTH_MAX)


def pwm_vol(i):
    """Fan PWM pin low level at sink current i, gate at +3V3 min less the RS drop (needs the gate overdrive checked
    separately)."""
    rs = val("RS") * (1 + R_TOL)
    return i * (rs + rds_q(V_LO - i * rs))


def checks():
    out = []
    lo, hi = ilim()

    # FN-01: rail range and transients
    out.append(at_most("FN-01", "rail max / eFuse VIN operating max", V_RAIL_MAX / st.VIN_EF_OP, 1.0, ""))
    out.append(at_most("FN-01", "TVS clamp vs eFuse VIN abs max", V_TVS, st.VIN_EF_ABS, "V", "transient"))

    # FN-02: current limit and start
    out.append(at_most("FN-02", "RILM max (tolerance) vs the datasheet range", r_ilm() * (1 + R_TOL), RILM_MAX, "Ω",
                       f"RILM {r_ilm():.0f} Ω in series, {lo:.2f}-{hi:.2f} A"))
    out.append(at_least("FN-02", "eFuse minimum trip / fan rating", lo / I_FAN, 1.1, ""))
    out.append(at_most("FN-02", "fan start current / eFuse minimum trip", START_K * I_FAN / lo, 1.0, ""))
    out.append(at_most("FN-02", "eFuse TJ at the trip maximum", po.TA_MAX + hi ** 2 * st.RON_EF * st.RTH_EF,
                       0.8 * st.TJ_EF, "°C"))
    sr = st.K_DVDT / (val("CDVDT") * 1e12 * (1 - C_TOL)) * st.I_DVDT[1] / st.I_DVDT_TYP  # V/ms, fastest
    t_rise = V_RAIL_MAX / sr * 1e-3
    p_start = START_K * I_FAN * V_RAIL_MAX / 2   # fan at its start current during the whole ramp, half the rail across U1
    out.append(at_most("FN-02", "start power during the ramp vs 100 ms-to-shutdown power", p_start, st.P_TSD_100MS, "W",
                       f"rise {1e3 * t_rise:.0f} ms"))
    sr_slow = st.K_DVDT / (val("CDVDT") * 1e12 * (1 + C_TOL)) * st.I_DVDT[0] / st.I_DVDT_TYP
    out.append(at_most("FN-02", "slowest rise time", V_RAIL_MAX / sr_slow * 1e-3, 0.2, "s"))
    i_cout = sr * 1e3 * val("COUT") * (1 + C_TOL)
    out.append(at_most("FN-02", "COUT charging current at the fastest slew / minimum trip", i_cout / lo, 0.1, "",
                       f"{1e3 * i_cout:.1f} mA"))
    out.append(at_least("FN-02", "COUT after tolerance and bias / SLVSFC9C 8.3.1 minimum",
                        val("COUT") * (1 - C_TOL) * C_BIAS_EO, C_OUT_EF, "F", "#172"))
    t_tmr_max = val("CTMR") * (1 + C_TOL) * st.DV_TMR[1] / st.I_TMR[0]
    out.append(at_most("FN-02", "current-limit blanking, max", t_tmr_max, 10e-3, "s", "a short is cut within 10 ms"))

    # FN-03: enable and fault lines (off at power-up)
    out.append(at_most("FN-03", "EN with the expander in reset / shutdown threshold",
                       st.I_EN_LKG * val("REN") * (1 + R_TOL) / st.V_SD_F_MIN, 0.5, ""))
    out.append(at_least("FN-03", "EN driven high / UVLO rising max", V_LO / st.V_EN_R[1], 1.5, ""))
    out.append(at_most("FN-03", "EN driven high / EN max", V_HI / st.EN_MAX, 1.0, ""))
    out.append(at_most("FN-03", "FLT pull-up current / 2 mA", V_HI / (val("RFLT") * (1 - R_TOL)) / 2e-3, 1.0, ""))

    # FN-04: PWM drive
    out.append(at_least("FN-04", "PWM frequency vs fan spec min", F_PWM, F_PWM_SPEC[0], "Hz"))
    out.append(at_most("FN-04", "PWM frequency vs fan spec max", F_PWM, F_PWM_SPEC[1], "Hz"))
    i_fan_pu = V_PWM_PU / R_PWM_PU_MIN
    out.append(at_most("FN-04", "fan PWM low level at the strongest supported pull-up", pwm_vol(i_fan_pu), V_PWM_IL, "V",
                       f"{1e3 * i_fan_pu:.1f} mA"))
    out.append(at_least("FN-04", "gate overdrive at VGS(th) max / RS drop at that current",
                        (V_LO - part("Q1")["vgs_th_max_v"]) / (i_fan_pu * val("RS") * (1 + R_TOL)), 1.0, ""))
    out.append(at_most("FN-04", "MCU sink into the gate pull-up / 2 mA", V_HI / (val("RPU") * (1 - R_TOL)) / 2e-3, 1.0, ""))

    # FN-05: every fan pin survives the fan's 12 V (rail max) indefinitely
    i_sink = sink_max()
    p_q = (V_RAIL_MAX - i_sink * val("RS") * (1 - R_TOL)) * i_sink
    out.append(at_most("FN-05", "Q1 TJ with the rail on the PWM pin", po.TA_MAX + p_q * RTH_Q, 0.8 * TJ_Q, "°C",
                       f"{1e3 * i_sink:.1f} mA, {1e3 * p_q:.0f} mW"))
    out.append(at_most("FN-05", "RS power in that fault / rating", i_sink ** 2 * val("RS") / part("RS")["power_w"], 0.5, ""))
    out.append(at_most("FN-05", "TVS clamp / Q1 VDS", V_TVS / part("Q1")["voltage_v"], 0.8, ""))
    vz_lo, vz_hi, i_zl, p_z = st.logic_zener(part("DT"))
    i_fault = (V_RAIL_MAX - vz_lo) / (val("RTS") * (1 - R_TOL))
    out.append(at_most("FN-05", "DT power with the rail on the tach pin / rating", i_fault * vz_hi / p_z, 0.8, ""))
    out.append(at_most("FN-05", "RTS power with the rail on the tach pin / rating",
                       i_fault ** 2 * val("RTS") / part("RTS")["power_w"], 0.5, ""))
    out.append(at_most("FN-05", "RTPU power with the rail on the tach pin / rating",
                       (V_RAIL_MAX - V_LO) ** 2 / val("RTPU") / part("RTPU")["power_w"], 0.5, ""))
    out.append(at_most("FN-05", "tach input on the zener vs the FT pin abs max", vz_hi, V_LO + po.V_PIN_OVER,
                       "V"))
    out.append(at_most("FN-05", "TVS clamp / DOUT VRRM", V_TVS / VRRM_D, 0.8, ""))
    out.append(at_most("FN-05", "eFuse limit max / DOUT IF (cable inductance at turn-off)", hi / IF_D, 0.8, ""))

    # FN-06: tach input
    v_open = V_LO - i_zl * (val("RTPU") + val("RTS")) * (1 + R_TOL)
    out.append(at_least("FN-06", "tach open (pull-up less the zener leakage) / MCU VIH", v_open / (mcu.VIH_K * V_HI), 1.1, "",
                        f"{v_open:.2f} V"))
    out.append(at_most("FN-06", "tach low / MCU VIL", V_TACH_OL, mcu.VIL_K * V_LO, "V"))
    half = 1 / (2 * RPM_MAX / 60 * TACH_PPR)
    tau = (val("RTPU") + val("RTS")) * (1 + R_TOL) * (val("CT") * (1 + C_TOL) + C_CABLE)
    out.append(at_most("FN-06", "tach rise time constant / half tach period at full speed", tau / half, 0.2, "",
                       f"{1e3 * half:.2f} ms half period"))

    # FN-07: derating of the remaining parts (SCH-ELE-01)
    for ref, v in (("CIN", V_RAIL_MAX), ("COUT", V_RAIL_MAX), ("CDVDT", V_RAIL_MAX + 5), ("CT", V_HI)):
        out.append(at_least("FN-07", f"{ref} rating / working voltage", part(ref)["voltage_v"] / v, 2.0, ""))
    out.append(at_most("FN-07", "CONN contact current at the eFuse maximum / PH rating", hi / 2.0, 0.8, "",
                       "JST PH 2 A per contact (listing C131334)"))
    return out


def report():
    lo, hi = ilim()
    lines = ["| Ref | Part | Value |", "|---|---|---|"]
    lines += [f"| {r} | {PARTS[c]['mpn']} ({c}) | {v if v is not None else ''} |" for r, (c, v) in DESIGN.items()]
    lines += ["", f"eFuse limit {lo:.2f}-{hi:.2f} A (RILM {r_ilm():.0f} Ω); PWM sink at most {1e3 * sink_max():.1f} mA.", ""]
    lines += ["| Req | Check | Value | Limit | Result | Note |", "|---|---|---|---|---|---|"]
    lines += [c.line() for c in checks()]
    lines += ["", "Assumptions still open:"]
    lines += [f"- {p:g} {p.unit}: {p.src[len('ASSUMPTION '):]}" for p in Param.registry[FIRST:]
              if p.src.startswith("ASSUMPTION")]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
