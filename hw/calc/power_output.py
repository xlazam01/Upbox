"""Power Output channel (REQ-PO): component values and checks for power_output.kicad_sch.

Run `python hw/calc/power_output.py` for the report that goes into the design note; the tests assert every check.
Topology: BTS7008-1EPP datasheet Rev 1.11, Figure 37 p50, Table 22 p51 (see REQ-PO for the deviations)."""
import esd
from calc import assume, at_least, at_most, decided, ds, load_parts

S08 = "infineon-bts7008-1epp-datasheet-en.pdf"
S04 = "infineon-bts7004-1epp-datasheet-en.pdf"
S_MCU = "st-stm32g0b1-datasheet.pdf"

# ---------------------------------------------------------------- switch: BTS7008-1EPP
VS_ABS_MAX = ds(28, "V", S08, "Rev 1.11 p7 Table 3 P_4.1.0.1 VS max")
TJ_MAX = ds(150, "°C", S08, "Rev 1.11 p7 Table 3 P_4.1.0.19 TJ max")
IL_NOM = ds(11, "A", S08, "Rev 1.11 p28 Table 13 P_7.5.20.8 IL(NOM) at TA = 85 °C")
TA_IL_NOM = ds(85, "°C", S08, "Rev 1.11 p28 Table 13 P_7.5.20.8 test condition")
RDS_150 = ds(0.016, "Ω", S08, "Rev 1.11 p27 Table 13 P_7.5.20.2 RDS(ON)_150 max")
RTH_JA_2S2P = ds(33.7, "K/W", S08, "Rev 1.11 p10 Table 6 P_4.4.0.3 RthJA typ, JEDEC 2s2p, EP vias into the first inner layer")
RTH_JA = decided(70, "K/W", "#80 rule 2 as restated in #116: per-switch RthJA target, met by the plane path "
                 "(docs/design/thermal-path.md); the datasheet's 2s2p figure times about 1.7 for 0.5 oz inner copper")
E_ON = ds(1.5e-3, "J", S08, "Rev 1.11 p29 P_7.5.20.14 EON typ at VS = 18 V")
E_OFF = ds(1.65e-3, "J", S08, "Rev 1.11 p29 P_7.5.20.15 EOFF typ at VS = 18 V")
VDI_TH_MAX = ds(2.0, "V", S08, "Rev 1.11 p14 Table 7 P_5.4.0.1 VDI(TH) max")
VDI_TH_MIN = ds(0.8, "V", S08, "Rev 1.11 p14 Table 7 P_5.4.0.1 VDI(TH) min")
IDI_H_MAX = ds(25e-6, "A", S08, "Rev 1.11 p14 Table 7 P_5.4.0.5 IDI(H) max at VDI = 2 V")
IGND_ON_MAX = ds(3e-3, "A", S08, "Rev 1.11 p19 P_6.5.23.3 IGND(ON_D) max")
IIS_FAULT_MIN = ds(4.4e-3, "A", S08, "Rev 1.11 p48 Table 20 P_9.6.4.1 IIS(FAULT) min")
IIS_FAULT_MAX = ds(10e-3, "A", S08, "Rev 1.11 p48 Table 20 P_9.6.4.1 IIS(FAULT) max")
VSIS_K_MAX = ds(1.0, "V", S08, "Rev 1.11 p47 Table 19 P_9.6.0.6 VS - VIS saturation in kILIS operation, max")
K08 = ds(14800, "", S08, "Rev 1.11 p49 Table 21 P_9.7.20.22 kILIS18 typ at IL = 10 A")
K08_TOL = ds(0.043, "", S08, "Rev 1.11 p49 Table 21 P_9.7.20.22 kILIS18 tolerance ±4.3 %")
TAU_MIN = ds(1e-6, "s", S08, "Rev 1.11 p51 Table 22 CSENSE: (RADC + RIS_PROT) x CSENSE longer than 1 µs")
COUT_ESD = ds(10e-9, "F", S08, "Rev 1.11 p51 Table 22 COUT 10 nF: protection of the output during ESD events and BCI")
V_ESD_OUT = ds(4e3, "V", S08, "Rev 1.11 p8 Table 3 VESD(HBM)_OUT, OUT vs GND and VS connected")
E_AS = ds(70e-3, "J", S08, "Rev 1.11 p9 P_4.2.1.3 EAS max, single pulse")

# ---------------------------------------------------------------- fallback: BTS7004-1EPP (PO-09)
VS_ABS_MAX_04 = ds(28, "V", S04, "Rev 1.11 p7 Table 3 P_4.1.0.1 VS max")
IL_NOM_04 = ds(15, "A", S04, "Rev 1.11 p28 Table 13 IL(NOM) at TA = 85 °C")
RDS_150_04 = ds(0.008, "Ω", S04, "Rev 1.11 p27 Table 13 P_7.5.11.2 RDS(ON)_150 max")
K04 = ds(20000, "", S04, "Rev 1.11 p49 Table 21 P_9.7.11.22 kILIS18 typ at IL = 10 A")
K04_TOL = ds(0.050, "", S04, "Rev 1.11 p49 Table 21 P_9.7.11.22 kILIS18 tolerance ±5.0 %")
IIS_FAULT_MAX_04 = ds(10e-3, "A", S04, "Rev 1.11 p48 Table 20 IIS(FAULT) max")

# ---------------------------------------------------------------- project decisions
I_OUT = decided(6, "A", "ADR 0007 / #33: Power Output rating, the larger of 6 A and 3 A")
TRIP_FAST = decided(1.5, "", "#33: fast firmware trip at 1.5x rating for 10 ms")
I_PWM = decided(3, "A", "ADR 0007: Dew Channel current on the same switch stage")
F_PWM = decided(100, "Hz", "#33: heat sized for 100 Hz PWM")
VS_MIN = decided(11, "V", "#15 research section 1: input window 11-15 V")
VS_MAX = decided(15.5, "V", "#15 research section 1 / #32: input over-voltage cutoff about 15.5 V")
V_TVS = decided(26.0, "V", "#150: SMCJ16A clamp VC at IPP (was the SMCJ15A at 24.4 V, #32); datasheet in the input block")
TA_MAX = decided(50, "°C", "#28 decision 3: maximum ambient inside the box until the system requirements fix it")

# ---------------------------------------------------------------- +3V3 rail (REQ-LP) and MCU side (REQ-MCU)
V3V3_MIN = decided(3.22, "V", "REQ-LP: +3V3 low limit (TPS560430 VREF -1.5 %, 1 % divider), asserted by LP-01")
V3V3_MAX = decided(3.42, "V", "REQ-LP: +3V3 high limit (TPS560430 VREF +1.5 %, 1 % divider), asserted by LP-01")
VDDA = decided(3.3, "V", "REQ-MCU: VDDA is VDD, +3V3 behind the VDD ferrite (nominal, sets the ADC step)")
V_PIN_OVER = ds(4.0, "V", S_MCU, "DS13560 Rev 2 p66 Table 21 VIN on FT_xx pins ≤ VDD + 4.0 V (the IS pins are FT_a / FT_ea)")
ADC_BITS = ds(12, "bit", S_MCU, "DS13560 Rev 2 p101 Table 61 12-bit resolution")
RPU_MCU_MIN = ds(25e3, "Ω", S_MCU, "DS13560 Rev 2 p94 Table 55 RPU weak pull-up 25-55 kΩ; the ROM bootloader turns "
                 "it on at some pins (AN2606 Rev 70 Table 111: PD0 FDCAN1_Rx, PB10 I2C2_SCL)")
V_IN_MARGIN = assume(0.5, "V", "design margin on the IN high level above VDI(TH) max")

# ---------------------------------------------------------------- the design: reference -> (LCSC, value)
DESIGN = {
    "RIN": ("C25900", 4700), "RDEN": ("C25900", 4700), "RBIAS": ("C25900", 4700),
    "RGND": ("C25118", 47), "RPD": ("C25792", 47000),
    "RSENSE": ("C25867", 1500), "RIS_PROT": ("C25117", 470), "RADC": ("C25900", 4700),
    "CVS": ("C307331", 100e-9), "CVSGND": ("C53134", 47e-9), "COUT": ("C15195", 10e-9), "CSENSE": ("C1530", 220e-12),
    "DZ1": ("C19077437", 3.3), "U1": ("C534828", None),
}
R_TOL, C_TOL = 0.01, 0.10  # from the part listings: thick film ±1 %, X7R ±10 %

PARTS = load_parts()


def part(ref):
    return PARTS[DESIGN[ref][0]]


def val(ref):
    return DESIGN[ref][1]


def zener_range():
    """Worst case over the zener and its alternative, so either part can be fitted."""
    z = part("DZ1")
    alt = PARTS[z["alternative"]]
    return min(z["vz_min_v"], alt["vz_min_v"]), max(z["vz_max_v"], alt["vz_max_v"])


def v_sense(i_load, k, tol):
    """Highest sense voltage for a load current: lowest sense ratio, highest resistor."""
    return i_load / (k * (1 - tol)) * val("RSENSE") * (1 + R_TOL)


def fault_node(i_fault, vz):
    """IS fault current into RSENSE in parallel with RIS_PROT + zener. Returns (V at IS, zener current)."""
    rs, rp = val("RSENSE"), val("RIS_PROT")
    v = i_fault * rs
    if v <= vz:
        return v, 0.0
    v = (i_fault + vz / rp) / (1 / rs + 1 / rp)
    return v, (v - vz) / rp


def checks():
    out = []
    vz_min, vz_max = zener_range()
    i_trip = I_OUT * TRIP_FAST

    # PO-01 / PO-11: current and voltage derating of the switch (and the fallback)
    out.append(at_most("PO-11", "U1 load current / IL(NOM)", I_OUT / IL_NOM, 0.8, "",
                       "6 A also covers the 3 A outputs"))
    out.append(at_most("PO-09", "BTS7004 load current / IL(NOM)", I_OUT / IL_NOM_04, 0.8, ""))
    out.append(at_most("PO-11", "U1 VS max / VS abs max", VS_MAX / VS_ABS_MAX, 0.8, ""))
    out.append(at_most("PO-02", "TVS clamp vs VS abs max", V_TVS, min(VS_ABS_MAX, VS_ABS_MAX_04), "V", "transient"))
    out.append(at_most("PO-01", "TA max within the IL(NOM) test condition", TA_MAX, TA_IL_NOM, "°C"))

    # PO-10: junction temperature at the #80 rule 2 target RthJA, derated to 0.8 x TJ max (SCH-ELE-01, #80)
    out.append(at_least("PO-10", "RthJA target / datasheet 2s2p", RTH_JA / RTH_JA_2S2P, 1.7, "",
                        "the board's one 0.5 oz +12V plane against JEDEC's two 1 oz planes"))
    p_dc = I_OUT ** 2 * RDS_150
    out.append(at_most("PO-10", "TJ at 6 A DC", TA_MAX + p_dc * RTH_JA, 0.8 * TJ_MAX, "°C", f"P = {p_dc:.3f} W"))
    p_pwm = I_PWM ** 2 * RDS_150 + (E_ON + E_OFF) * F_PWM
    out.append(at_most("PO-10", "TJ at 3 A PWM 100 Hz", TA_MAX + p_pwm * RTH_JA, 0.8 * TJ_MAX, "°C",
                       f"P = {p_pwm:.3f} W, switching energy at 18 V (conservative)"))
    p_dc04 = I_OUT ** 2 * RDS_150_04
    out.append(at_most("PO-09", "BTS7004 TJ at 6 A DC", TA_MAX + p_dc04 * RTH_JA, 0.8 * TJ_MAX, "°C",
                       "same footprint and copper, the BTS7008 target"))

    # PO-04: sense range at the fast trip, for both switches
    for name, k, tol in (("BTS7008", K08, K08_TOL), ("BTS7004", K04, K04_TOL)):
        v = v_sense(i_trip, k, tol)
        out.append(at_most("PO-04", f"{name} SENSE at {i_trip:g} A", v, 1.0, "V",
                           "at or below the zener leakage test point (1 V), where its leakage is specified"))
        out.append(at_least("PO-04", f"{name} IS headroom VS min - VIS", VS_MIN - v, VSIS_K_MAX, "V"))
    # #152 (DIY2-01): the MMSZ5226B leaks up to 25 µA at 1 V; the zener path takes it from the IS current
    v = v_sense(i_trip, K08, K08_TOL)
    out.append(at_most("PO-04", "DZ1 leakage error at the fast trip / SENSE", part("DZ1")["ir_a"] * val("RSENSE") / v, K08_TOL, "",
                       "no larger than the BTS7008's own kILIS tolerance; the sense is indicative (#33)"))
    lsb = VDDA / 2 ** ADC_BITS / val("RSENSE") * K08
    out.append(at_most("PO-04", "load current per ADC count (BTS7008)", lsb, 0.02, "A", "indicative sense, #33"))

    # PO-05 / PO-06: fault current and the clamp
    v_fault_adc = vz_min if IIS_FAULT_MIN * val("RSENSE") * (1 - R_TOL) > vz_min else IIS_FAULT_MIN * val("RSENSE")
    out.append(at_least("PO-05", "SENSE in fault minus SENSE at trip", v_fault_adc - v_sense(i_trip, K08, K08_TOL),
                        1.0, "V", "firmware threshold between them"))
    out.append(at_most("PO-06", "SENSE max (zener max) vs ADC pin abs max", vz_max, V3V3_MIN + V_PIN_OVER, "V",
                       "REQ-MCU MC-08 checks the injected current"))

    # PO-11: resistor power ≤ 50 % at the worst fault (highest current, either zener limit)
    i_f = max(IIS_FAULT_MAX, IIS_FAULT_MAX_04)
    worst = [fault_node(i_f, vz) for vz in (vz_min, vz_max)]
    p_rs = max(v ** 2 / val("RSENSE") for v, _ in worst)
    p_rp = max(iz ** 2 * val("RIS_PROT") for _, iz in worst)
    p_z = max(iz * vz for (_, iz), vz in zip(worst, (vz_min, vz_max)))
    out.append(at_most("PO-11", "RSENSE power / rating (fault)", p_rs / part("RSENSE")["power_w"], 0.5, ""))
    out.append(at_most("PO-11", "RIS_PROT power / rating (fault)", p_rp / part("RIS_PROT")["power_w"], 0.5, ""))
    out.append(at_most("PO-11", "DZ1 power / rating (fault)", p_z / part("DZ1")["power_w"], 0.8, "",
                       "rating at 25 °C; the margin covers derating to 50 °C"))
    out.append(at_most("PO-11", "RGND power / rating", IGND_ON_MAX ** 2 * val("RGND") / part("RGND")["power_w"], 0.5, ""))
    out.append(at_most("PO-11", "RPD power / rating", VS_MAX ** 2 / val("RPD") / part("RPD")["power_w"], 0.5, ""))
    out.append(at_most("PO-11", "RBIAS power / rating", V3V3_MAX ** 2 / val("RBIAS") / part("RBIAS")["power_w"],
                       0.5, "", "MCU pin driving against the bias"))

    # PO-14: ESD on OUT (#81, IEC 61000-4-2 level 4): COUT per Table 22, the body diode (positive) and the output
    # clamp (negative) take the strike
    out.append(at_least("PO-14", "COUT vs the Table 22 ESD capacitor", val("COUT"), COUT_ESD, "F",
                        f"strike {esd.V_CONTACT / 1e3:g} kV against {V_ESD_OUT / 1e3:g} kV HBM on OUT"))
    out.append(at_most("PO-14", "strike energy / output clamp EAS", esd.E / E_AS, 0.1, "",
                       f"{1e3 * esd.E:.1f} mJ, most of it in the generator's 330 Ω"))

    # PO-11: ceramic capacitors rated ≥ 2x working voltage
    for ref, v_work in (("CVS", VS_MAX), ("CVSGND", VS_MAX), ("COUT", VS_MAX), ("CSENSE", vz_max)):
        out.append(at_least("PO-11", f"{ref} rating / working voltage", part(ref)["voltage_v"] / v_work, 2.0, ""))

    # PO-12: sense filter time constant at the tolerance limits
    tau = (val("RADC") + val("RIS_PROT")) * (1 - R_TOL) * val("CSENSE") * (1 - C_TOL)
    out.append(at_least("PO-12", "(RADC + RIS_PROT) x CSENSE, min", tau, TAU_MIN, "s"))

    # PO-07: power-up default through the IN bias resistor, MCU pin high-impedance
    v_in = V3V3_MIN - IDI_H_MAX * (val("RBIAS") + val("RIN"))
    out.append(at_least("PO-07", "IN with IN_BIAS at +3V3", v_in, VDI_TH_MAX + V_IN_MARGIN, "V",
                        "IN has an internal pull-down, so IN_BIAS at GND keeps it below VDI(TH) min"))
    v_boot = V3V3_MAX * val("RBIAS") * (1 + R_TOL) / (val("RBIAS") * (1 + R_TOL) + RPU_MCU_MIN)
    out.append(at_most("PO-07", "IN with IN_BIAS at GND and the ROM bootloader's pull-up on the MCU pin", v_boot,
                       VDI_TH_MIN, "V", "the output stays off during a firmware update (PB10 is I2C2_SCL in the bootloader)"))
    return out


def report():
    lines = ["| Req | Check | Value | Limit | Result | Note |", "|---|---|---|---|---|---|"]
    lines += [c.line() for c in checks()]
    lines += ["", "Assumptions still open:"]
    from calc import Param
    lines += [f"- {p:g} {p.unit}: {p.src[len('ASSUMPTION '):]}" for p in Param.registry if p.src.startswith("ASSUMPTION")]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
