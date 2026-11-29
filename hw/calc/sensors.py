"""Ambient Sensor and Dew Probes (REQ-SN): component values and checks for ambient_sensor.kicad_sch (supply switch,
current limit, I2C pull-ups and ESD for the cabled SHT40), probe_head.kicad_sch (the SHT40 on the break-off tab) and
dew_probe.kicad_sch (one NTC input, instantiated per Dew Probe).

Run `python hw/calc/sensors.py` for the report that goes into the design note; the tests assert every check.
Application circuit: SHT4x datasheet Version 2 Figure 1 p3; SCH-ELE-05 / SCH-ELE-06 (REQ-SCH); Dew Probe ESD clamp #81."""
import math

import esd
import logic_power as lp
import mcu
from calc import Param, assume, at_least, at_most, decided, ds, load_parts

FIRST = len(Param.registry)  # this module's own inputs start here (the report lists only these)

S_SHT = "sensirion-sht4x-datasheet.pdf"
S_ESD = lp.S_ESD
S_PFET = lp.S_PFET
S_MCU = mcu.S_MCU

# ---------------------------------------------------------------- SHT40
VDD_SHT_MIN = ds(1.08, "V", S_SHT, "Version 2 p1 supply voltage 1.08-3.6 V")
VDD_SHT_MAX = ds(3.6, "V", S_SHT, "Version 2 p1 supply voltage 1.08-3.6 V")
PIN_OVER = ds(0.3, "V", S_SHT, "Version 2 p8 Table 5 max voltage on any pin VDD + 0.3 V")
I_MEAS = ds(500e-6, "A", S_SHT, "Version 2 p7 Table 3 supply current while measuring, max")
P_HEAT_LOW = ds(20e-3, "W", S_SHT, "Version 2 p14 Table 7 heater command 0x1E / 0x15: 20 mW (at 3.3 V)")
RP_MIN_SHT = ds(390, "Ω", S_SHT, "Version 2 p7 Table 3 pull-up resistors min for VDD ≥ 1.62 V")
VIH_SHT = ds(0.7, "", S_SHT, "Version 2 p7 Table 3 VIH min 0.7 x VDD")
RH_ERR = {  # max RH error at 25 °C, Figure 2 (read from graph): %RH -> ±%RH
    50: ds(3.5, "%RH", S_SHT, "Version 2 p4 Figure 2 SHT40 max at 50 %RH, read from graph"),
    90: ds(3.5, "%RH", S_SHT, "Version 2 p4 Figure 2 SHT40 max at 90 %RH, read from graph"),
    100: ds(5.0, "%RH", S_SHT, "Version 2 p4 Figure 2 SHT40 max at 100 %RH, read from graph"),
}
RH_ERR_TYP = ds(1.8, "%RH", S_SHT, "Version 2 p4 Table 1 SHT40 RH accuracy typ")
T_ERR = {  # max temperature error, Figure 6 (read from graph): °C -> ±°C
    -20: ds(0.7, "K", S_SHT, "Version 2 p6 Figure 6 SHT40 max at -20 °C, read from graph"),
    0: ds(0.4, "K", S_SHT, "Version 2 p6 Figure 6 SHT40 max at 0-65 °C"),
}
T_ERR_TYP = {
    -20: ds(0.4, "K", S_SHT, "Version 2 p6 Figure 6 SHT40 typ at -20 °C, read from graph"),
    0: ds(0.2, "K", S_SHT, "Version 2 p6 Figure 6 SHT40 typ at 0-65 °C"),
}

# ---------------------------------------------------------------- ESD array and supply switch
C_ESD = ds(3.5e-12, "F", S_ESD, "Doc ID 11265 Rev 5 p2 Table 2 Ci/o-GND max at VR = 1.65 V")
RDS_SW = ds(0.085, "Ω", S_PFET, "Rev 3.1 p2 RDS(ON) max at VGS = -2.5 V")
I_RM_ESD = lp.I_RM_ESD  # USBLC6 leakage, also on each Dew Probe tip (#81)
VCL_ESD = ds(31.2, "V", S_ESD, "Doc ID 11265 Rev 5 p4 2.1 VCL+ for IEC 61000-4-2 level 4 contact, 8 kV / 330 Ω, VBUS = 5 V")
C_MCU_PIN = ds(5e-12, "F", S_MCU, "DS13560 Rev 2 p94 Table 55 CIO typ")
ET_ADC = ds(6.5, "LSB", S_MCU, "DS13560 Rev 2 p103 Table 63 ET max, 2 V < VDDA < 3.6 V, full temperature range")

# ---------------------------------------------------------------- project decisions
F_I2C_AMB = decided(100e3, "Hz", "#38: Ambient Sensor I2C at 100 kHz")
TR_SM = decided(1000e-9, "s", "I2C-bus spec UM10204 Table 10: Standard-mode rise time max 1000 ns")
C_BUS_MAX = decided(400e-12, "F", "I2C-bus spec UM10204 / SCH-ELE-05: bus capacitance limit 400 pF")
L_CABLE_MAX = decided(3, "m", "#38: Ambient Sensor cable up to 3 m")
DEW_TARGET = decided(1.0, "K", "#38: dew point ±1 °C at 50-95 %RH, -20 to +30 °C")
OPTIC_TARGET = decided(1.0, "K", "#38: optic (Dew Probe) temperature ±1 °C, -20 to +30 °C; judged on the root-sum-square of the tolerances (decided on the #38 contract PR, 2026-10-26), worst case reported")
T_RANGE = (decided(-20, "°C", "#38: accuracy range low end"), decided(30, "°C", "#38: accuracy range high end"))
NTC_R25 = decided(10e3, "Ω", "#38: Dew Probe 10 kΩ NTC")
NTC_B = decided(3950, "K", "#38: Dew Probe B = 3950")
T_OPEN = decided(-40, "°C", "#38: a reading colder than -40 °C means the probe is unplugged")
T_SHORT = decided(125, "°C", "#38: a reading hotter than 125 °C means the probe is shorted")
MAGNUS = (decided(17.62, "", "Magnus coefficient a over water (WMO / Sonntag 1990)"),
          decided(243.12, "°C", "Magnus coefficient b over water (WMO / Sonntag 1990)"))
ADC_BITS = mcu.po.ADC_BITS

# ---------------------------------------------------------------- no datasheet yet
C_CABLE = assume(100e-12, "F/m", "TRRS cable line capacitance to the other conductors (typical audio cable)")
R_CABLE = assume(0.1, "Ω/m", "TRRS cable conductor resistance (~28 AWG), per conductor")
C_SHT_PIN = assume(10e-12, "F", "SHT40 pin and probe-head trace capacitance; not in the datasheet")
NTC_R_TOL = assume(0.01, "", "builder-supplied NTC: R25 ±1 % (common B3950 probes are ±1 %)")
NTC_B_TOL = assume(0.01, "", "builder-supplied NTC: B ±1 %")
NTC_DISS = assume(1.5e-3, "W/K", "NTC dissipation constant in a probe housing on a dew strap")

# ---------------------------------------------------------------- the design: reference -> (LCSC, value)
AMBIENT = {  # ambient_sensor.kicad_sch (Base Unit)
    "QAMB": ("C15127", None), "RGATE": ("C25741", 100e3), "RLIM": ("C17901", 100.0), "CAMB": ("C52923", 1e-6),
    "RPSDA": ("C25879", 2.2e3), "RPSCL": ("C25879", 2.2e3), "UESD": ("C7519", None),
    "RSSDA": ("C25076", 100.0), "RSSCL": ("C25076", 100.0),  # between the clamp and the MCU (review 2026-11-29, 1.4)
}
PROBE_HEAD = {"U1": ("C7461846", None), "C1": ("C1525", 100e-9)}  # probe_head.kicad_sch (break-off tab)
INTERNAL = {"U1": ("C7461846", None), "C1": ("C1525", 100e-9)}  # internal_sensor.kicad_sch (#188, inside air)
DEW = {"RPU": ("C25744", 10e3), "RS": ("C11702", 1e3), "CF": ("C1525", 100e-9),  # dew_probe.kicad_sch, per probe
       "UESD": ("C7519", None), "CVBUS": ("C1525", 100e-9)}  # #172: 100 nF at UESD VBUS (ST Fig. 18)  # #81: ESD clamp on the jack tip, I/O1 only, VBUS on +3V3
PROBES_ON_VREF = 2  # Dew Probes 1-2 on the Base Unit pull up to VREF+
R_TOL = 0.01

PARTS = load_parts()


def part(table, ref):
    return PARTS[table[ref][0]]


def val(table, ref):
    return table[ref][1]


def r_ntc(t_c, r25=None, b=None):
    r25 = NTC_R25 if r25 is None else r25
    b = NTC_B if b is None else b
    return r25 * math.exp(b * (1 / (t_c + 273.15) - 1 / 298.15))


def t_from_r(r):
    return 1 / (1 / 298.15 + math.log(r / NTC_R25) / NTC_B) - 273.15


def code(t_c, r25=None, b=None, rpu=None, i_leak=0.0):
    """ADC code for a probe temperature (ratiometric: pull-up and ADC share VREF+). i_leak is a current drawn from the
    probe node (the ESD clamp's leakage, either sign); it shifts the node by i_leak x (pull-up ‖ NTC), taken against
    the lowest VREF+ so the shift in codes is the largest."""
    rpu = val(DEW, "RPU") if rpu is None else rpu
    r = r_ntc(t_c, r25, b)
    return 2 ** ADC_BITS * (r / (r + rpu) - i_leak * r * rpu / (r + rpu) / lp.V3V3_MIN)


def t_from_code(c):
    """Firmware's conversion with nominal parts."""
    r = val(DEW, "RPU") * c / (2 ** ADC_BITS - c)
    return t_from_r(r)


def optic_error(t_c):
    """Worst-case Dew Probe error at a temperature: NTC R25 and B, pull-up, ADC total error, ESD clamp leakage and
    self-heating."""
    worst = 0.0
    for r25 in (NTC_R25 * (1 - NTC_R_TOL), NTC_R25 * (1 + NTC_R_TOL)):
        for b in (NTC_B * (1 - NTC_B_TOL), NTC_B * (1 + NTC_B_TOL)):
            for rpu in (val(DEW, "RPU") * (1 - R_TOL), val(DEW, "RPU") * (1 + R_TOL)):
                for et in (-ET_ADC, ET_ADC):
                    for il in (-I_RM_ESD, I_RM_ESD):
                        worst = max(worst, abs(t_from_code(code(t_c, r25, b, rpu, il) + et) - t_c))
    r = r_ntc(t_c)
    v_ref = lp.V3V3_MAX
    p_self = (v_ref * r / (r + val(DEW, "RPU"))) ** 2 / r
    return worst + p_self / NTC_DISS


def optic_error_rss(t_c):
    """Root-sum-square of the independent tolerance terms (NTC R25, NTC B, pull-up, ADC total error, ESD clamp leakage)
    plus self-heating,
    which is a bias and adds linearly. SN-08 is judged on this; optic_error gives the worst case."""
    terms = [abs(t_from_code(code(t_c, r25=NTC_R25 * (1 + NTC_R_TOL))) - t_c),
             abs(t_from_code(code(t_c, b=NTC_B * (1 + NTC_B_TOL))) - t_c),
             abs(t_from_code(code(t_c, rpu=val(DEW, "RPU") * (1 + R_TOL))) - t_c),
             abs(t_from_code(code(t_c) + ET_ADC) - t_c),
             abs(t_from_code(code(t_c, i_leak=I_RM_ESD)) - t_c)]
    r = r_ntc(t_c)
    p_self = (lp.V3V3_MAX * r / (r + val(DEW, "RPU"))) ** 2 / r
    return math.sqrt(sum(e * e for e in terms)) + p_self / NTC_DISS


def rh_err(rh, typ=False):
    if typ:
        return RH_ERR_TYP
    if rh <= 90:
        return RH_ERR[90]
    return RH_ERR[90] + (RH_ERR[100] - RH_ERR[90]) * (rh - 90) / 10


def t_err(t, typ=False):
    table = T_ERR_TYP if typ else T_ERR
    if t >= 0:
        return table[0]
    return table[0] + (table[-20] - table[0]) * (-t) / 20


def dew_point(t, rh):
    a, b = MAGNUS
    g = math.log(rh / 100) + a * t / (b + t)
    return b * g / (a - g)


def dew_error(typ=False):
    """Worst dew-point error over -20..+30 °C and 50..95 %RH from the SHT40's RH and T errors (all sign combinations)."""
    worst = 0.0
    for t in range(int(T_RANGE[0]), int(T_RANGE[1]) + 1, 5):
        for rh in range(50, 96, 5):
            td = dew_point(t, rh)
            for st in (-1, 1):
                for sr in (-1, 1):
                    rh_m = min(100.0, rh + sr * rh_err(rh, typ))
                    worst = max(worst, abs(dew_point(t + st * t_err(t, typ), rh_m) - td))
    return worst


def amb_vdd(i_load, v_supply):
    """Box-side probe supply node (after QAMB and RLIM): the pull-ups and the cable start here."""
    return v_supply - i_load * (val(AMBIENT, "RLIM") * (1 + R_TOL) + RDS_SW)


def checks():
    out = []
    v_lo, v_hi = lp.V3V3_MIN, lp.V3V3_MAX
    r_cab = R_CABLE * L_CABLE_MAX

    # SN-01: sensor supply during a measurement and with the low heater on, worst I2C load (both pull-ups pulled low)
    i_pu = 2 * v_lo / val(AMBIENT, "RPSDA")
    v_meas = amb_vdd(I_MEAS + i_pu, v_lo) - I_MEAS * 2 * r_cab
    out.append(at_least("SN-01", "SHT40 VDD while measuring / VDD min", v_meas / VDD_SHT_MIN, 1.5, "", f"{v_meas:.2f} V"))
    i_heat = P_HEAT_LOW / 3.3 * 1.1  # heater current at nominal VDD, +10 % for the lower VDD
    v_heat = amb_vdd(i_heat + i_pu, v_lo) - i_heat * 2 * r_cab
    out.append(at_least("SN-01", "SHT40 VDD with the low heater on / VDD min", v_heat / VDD_SHT_MIN, 1.5, "", f"{v_heat:.2f} V"))
    out.append(at_most("SN-01", "SHT40 VDD max", v_hi, VDD_SHT_MAX, "V"))

    # SN-02: no SHT40 pin above VDD + 0.3 V (pull-ups on the node after RLIM, so the bus follows the sensor supply)
    out.append(at_most("SN-02", "bus high minus SHT40 VDD, low heater on", i_heat * 2 * r_cab, PIN_OVER, "V",
                       "only the cable's supply drop is left"))
    out.append(at_least("SN-02", "bus high at the MCU, low heater on / MCU VIH", amb_vdd(i_heat, v_lo) / (mcu.VIH_K * v_hi),
                        1.0, ""))

    # SN-03: short circuit at the jack (Tip to Sleeve), the per-connector current limit
    i_sc = v_hi / (val(AMBIENT, "RLIM") * (1 - R_TOL))
    out.append(at_most("SN-03", "RLIM power with the jack shorted / rating", v_hi * i_sc / part(AMBIENT, "RLIM")["power_w"], 0.5,
                       "", f"{1e3 * i_sc:.0f} mA"))
    out.append(at_most("SN-03", "short current / USB-only headroom (200 mA - worst 3.3 V load)", i_sc / (0.2 - lp.I_3V3_MAX), 1.0,
                       "", "a shorted probe in USB-only mode stays within bMaxPower"))

    # SN-04: I2C at 100 kHz over 3 m (UM10204, SCH-ELE-05)
    c_bus = C_CABLE * L_CABLE_MAX + C_ESD + C_MCU_PIN + C_SHT_PIN
    out.append(at_most("SN-04", "bus capacitance / 400 pF", c_bus / C_BUS_MAX, 1.0, "", f"{1e12 * c_bus:.0f} pF, ESD array {1e12 * C_ESD:.1f} pF"))
    rp = val(AMBIENT, "RPSDA")
    out.append(at_most("SN-04", "rise time / Standard-mode limit", 0.8473 * rp * (1 + R_TOL) * c_bus / TR_SM, 1.0, ""))
    out.append(at_least("SN-04", "pull-up / SHT40 minimum", rp * (1 - R_TOL) / RP_MIN_SHT, 1.0, ""))
    v_low = mcu.VOL_I2C + val(AMBIENT, "RSSDA") * (1 + R_TOL) * v_hi / (rp * (1 - R_TOL))
    out.append(at_most("SN-04", "bus low at the sensor through the series resistor / 0.3 x VDD", v_low / (0.3 * v_lo), 1.0, "",
                       f"{v_low:.2f} V with the MCU at its 0.4 V limit"))
    out.append(at_least("SN-04", "pull-up / 3 mA sink limit", rp * (1 - R_TOL) / ((v_hi - mcu.VOL_I2C) / mcu.IOL_I2C), 1.0, ""))

    # SN-05: supply switch off at reset, fully on from the expander
    out.append(at_least("SN-05", "QAMB VGS on minus VGS(th) max", v_lo - lp.VTH_PFET[1], 1.2, "V", "RDS(on) taken at -2.5 V"))
    out.append(at_most("SN-05", "QAMB VGS in reset (gate pulled to the source)", 0.0, lp.VTH_PFET[0], "V", "off"))
    out.append(at_most("SN-05", "RGATE power / rating", v_hi ** 2 / val(AMBIENT, "RGATE") / part(AMBIENT, "RGATE")["power_w"], 0.5, ""))

    # SN-06: ESD array (SCH-ELE-05)
    out.append(at_most("SN-06", "probe supply max vs USBLC6 VRM", v_hi, lp.V_RM_ESD, "V"))

    # SN-07: dew point accuracy from the SHT40 (typical; the maximum figures are reported)
    out.append(at_most("SN-07", "dew point error, SHT40 typical, -20..30 °C, 50..95 %RH", dew_error(typ=True), DEW_TARGET, "K",
                       f"with the datasheet maximum figures: {dew_error():.2f} K"))

    # SN-08: Dew Probe (optic) temperature accuracy
    temps = range(int(T_RANGE[0]), int(T_RANGE[1]) + 1, 5)
    rss = max(optic_error_rss(t) for t in temps)
    worst = max(optic_error(t) for t in temps)
    out.append(at_most("SN-08", "optic temperature error (root-sum-square), -20..30 °C", rss, OPTIC_TARGET, "K",
                       f"worst case (all tolerances stacked): {worst:.2f} K"))

    # SN-09: unplugged and shorted probes are told apart from real readings
    out.append(at_least("SN-09", "open margin: full scale minus the -40 °C code", 2 ** ADC_BITS - 1 - code(T_OPEN), 4 * ET_ADC,
                        "LSB"))
    out.append(at_least("SN-09", "short margin: the 125 °C code above zero", code(T_SHORT), 4 * ET_ADC, "LSB"))

    # SN-10: the ADC input and the reference it shares
    r_src = val(DEW, "RPU") + val(DEW, "RS")
    out.append(at_most("SN-10", "Dew Probe source impedance / RAIN max", r_src / mcu.RAIN_MAX, 1.0, "",
                       f"{r_src / 1e3:.0f} kΩ (pull-up ‖ NTC ≤ pull-up)"))
    out.append(at_least("SN-10", "CF / ADC sample capacitor", val(DEW, "CF") / 5e-12, 1000, "",
                        "charge sharing below 1/1000 of a step"))
    i_vref = PROBES_ON_VREF * v_hi / val(DEW, "RPU")
    out.append(at_least("SN-10", "VREF+ with the Dew Probes on it", lp.V3V3_MIN - (mcu.i_vdd() + i_vref) * mcu.part("FBVDD")["dcr_ohm"]
                        - i_vref * mcu.part("FBREF")["dcr_ohm"], mcu.VREF_MIN, "V"))
    out.append(at_most("SN-10", "off-board current per Dew Probe jack (shorted probe)", v_hi / val(DEW, "RPU"), 0.4e-3, "A",
                       "#38: the pull-up limits the 3.3 V leaving the box"))

    # SN-14: Dew Probe ESD clamp (#81, IEC 61000-4-2 level 4)
    out.append(at_most("SN-14", "UESD VBUS (+3V3 max) vs USBLC6 VRM", v_hi, lp.V_RM_ESD, "V", "the leakage figure holds"))
    leak = max(abs(t_from_code(code(t, i_leak=I_RM_ESD)) - t) for t in temps)
    out.append(at_most("SN-14", "optic error from the UESD leakage alone, -20..30 °C", leak, 0.1, "K",
                       f"{1e9 * I_RM_ESD:.0f} nA max; included in SN-08"))
    q_rs = (VCL_ESD - v_lo) / (val(DEW, "RS") * (1 - R_TOL)) * 5 * esd.TAU
    out.append(at_most("SN-14", "strike step on CF behind RS at the USBLC6 clamp", q_rs / (val(DEW, "CF") * (1 - 0.1)),
                       0.1, "V", "the ADC pin never leaves its rails"))

    # SN-11: derating
    for table, ref, v in ((DEW, "RPU", v_hi), (DEW, "RS", v_hi), (AMBIENT, "RPSDA", v_hi)):
        out.append(at_most("SN-11", f"{ref} power / rating", v ** 2 / val(table, ref) / part(table, ref)["power_w"], 0.5, "",
                           "whole rail across it, upper bound"))
    for table, ref in ((AMBIENT, "CAMB"), (DEW, "CF"), (PROBE_HEAD, "C1"), (INTERNAL, "C1")):
        out.append(at_least("SN-11", f"{ref} rating / +3V3 max", part(table, ref)["voltage_v"] / v_hi, 2.0, ""))
    return out


def report():
    lines = []
    for title, table in (("Ambient Sensor (Base Unit)", AMBIENT), ("Probe head (break-off tab)", PROBE_HEAD),
                         ("Internal Sensor (Base Unit, #188)", INTERNAL),
                         ("Dew Probe input (per probe)", DEW)):
        lines += [f"{title}:", "", "| Ref | Part | Value |", "|---|---|---|"]
        lines += [f"| {r} | {PARTS[c]['mpn']} ({c}) | {v if v is not None else ''} |" for r, (c, v) in table.items()]
        lines += [""]
    i_heat = P_HEAT_LOW / 3.3 * 1.1
    lines += [f"Rejected (#38 layout): pull-ups before RLIM leave the bus {i_heat * val(AMBIENT, 'RLIM'):.2f} V above the SHT40's "
              f"VDD with the low heater on, against VDD + 0.3 V (SHT4x Table 5).",
              f"Dew Probe codes: -40 °C {code(T_OPEN):.0f}, -20 °C {code(-20):.0f}, 30 °C {code(30):.0f}, 125 °C {code(T_SHORT):.0f}.", ""]
    lines += ["| Req | Check | Value | Limit | Result | Note |", "|---|---|---|---|---|---|"]
    lines += [c.line() for c in checks()]
    lines += ["", "Assumptions still open:"]
    lines += [f"- {p:g} {p.unit}: {p.src[len('ASSUMPTION '):]}" for p in Param.registry[FIRST:]
              if p.src.startswith("ASSUMPTION")]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
