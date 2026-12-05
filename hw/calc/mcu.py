"""Controller MCU (REQ-MCU): component values and checks for the STM32G0B1RCT6 sheet of the Base Unit.

Run `python hw/calc/mcu.py` for the report that goes into the design note; the tests assert every check.
Supply scheme: DS13560 Rev 2 Figure 15 p65; HSE: Figure 20 p84 and Table 42 p83; NRST: Figure 27 p100; ADC: Table 62 p102.
The pin assignment is fw/pinmap/UpBox.ioc (ADR 0009); this module covers what sits around the pins."""
import math

import logic_power as lp
import power_output as po
from calc import Param, assume, at_least, at_most, decided, ds, load_parts

FIRST = len(Param.registry)  # this module's own inputs start here (the report lists only these)

S_MCU = "st-stm32g0b1-datasheet.pdf"
S_XTAL = "yxc-x32258mob4si-crystal-datasheet.pdf"

# ---------------------------------------------------------------- STM32G0B1 (DS13560 Rev 2)
VDD_RANGE = (ds(1.7, "V", S_MCU, "DS13560 Rev 2 p67 Table 24 VDD min"), ds(3.6, "V", S_MCU, "DS13560 Rev 2 p67 Table 24 VDD max"))
VREF_MIN = ds(2.0, "V", S_MCU, "DS13560 Rev 2 p100 Table 61 VREF+ min for VDDA ≥ 2 V (and VREF+ ≤ VDDA)")
I_INJ_FTE = ds(5e-3, "A", S_MCU, "DS13560 Rev 2 p95 Table 56 FT_e injected current max")
I_INJ_SUM = ds(25e-3, "A", S_MCU, "DS13560 Rev 2 p67 Table 22 total injected current")
I_IO_SUM = ds(80e-3, "A", S_MCU, "DS13560 Rev 2 p67 Table 22 total current sourced by all I/Os")
VIH_K = ds(0.7, "", S_MCU, "DS13560 Rev 2 p94 Table 55 VIH min 0.7 x VDDIO (tested)")
VIL_K = ds(0.3, "", S_MCU, "DS13560 Rev 2 p94 Table 55 VIL max 0.3 x VDDIO (tested)")
I_LKG = ds(70e-9, "A", S_MCU, "DS13560 Rev 2 p94 Table 55 input leakage FT_xx max, 0 < VIN ≤ VDDIO")
R_PD_INT = (ds(25e3, "Ω", S_MCU, "DS13560 Rev 2 p94 Table 55 RPD min"), ds(55e3, "Ω", S_MCU, "DS13560 Rev 2 p94 Table 55 RPD max"))
R_PU_NRST = (ds(25e3, "Ω", S_MCU, "DS13560 Rev 2 p99 Table 59 RPU min"), ds(55e3, "Ω", S_MCU, "DS13560 Rev 2 p99 Table 59 RPU max"))
C_NRST = ds(100e-9, "F", S_MCU, "DS13560 Rev 2 p100 Figure 27 recommended 0.1 µF on NRST")
C_VDD = (ds(100e-9, "F", S_MCU, "DS13560 Rev 2 p65 Figure 15 VDD/VDDA 1 x 100 nF"),
         ds(4.7e-6, "F", S_MCU, "DS13560 Rev 2 p65 Figure 15 VDD/VDDA 1 x 4.7 µF"))
C_VREF = (ds(100e-9, "F", S_MCU, "DS13560 Rev 2 p65 Figure 15 VREF+ 100 nF"), ds(1e-6, "F", S_MCU, "DS13560 Rev 2 p65 Figure 15 VREF+ 1 µF"))
IDD_RUN = ds(9.9e-3, "A", S_MCU, "DS13560 Rev 2 p72 Table 28 IDD(Run) 64 MHz from flash, max at 130 °C")
I_REF_ADC = ds(65e-6, "A", S_MCU, "DS13560 Rev 2 p102 Table 61 IDDV(ADC) from VREF+ at 2.5 MSps typ")
GM_CRIT_MAX = ds(1.5e-3, "A/V", S_MCU, "DS13560 Rev 2 p83 Table 42 Gm maximum critical crystal transconductance")
C_STRAY = ds(10e-12, "F", S_MCU, "DS13560 Rev 2 p84: PCB and MCU pin capacitance, 10 pF as a rough estimate, added to CL1 and CL2 (per pin; upper end of the stray range)")
C_PIN = ds(5e-12, "F", S_MCU, "DS13560 Rev 2 p94 Table 55 CIO I/O pin capacitance typ")
RAIN_MAX = ds(15e3, "Ω", S_MCU, "DS13560 Rev 2 p102 Table 62 max RAIN, 12 bits, 39.5 sampling cycles")
F_HSE = ds(8e6, "Hz", S_MCU, "DS13560 Rev 2 p83 Table 42 fOSC_IN typ 8 MHz (4-48 MHz)")

# ---------------------------------------------------------------- HSE crystal: YSX321SL X32258MOB4SI 8 MHz 12 pF (3225)
ESR_XTAL = ds(150, "Ω", S_XTAL, "p3 §2 motional resistance R1 max")
C0_XTAL = ds(3e-12, "F", S_XTAL, "p3 §2 shunt capacitance C0 max")
CL_XTAL = ds(12e-12, "F", S_XTAL, "p3 §2 load capacitance CL")
DL_XTAL = ds(100e-6, "W", S_XTAL, "p3 §1 maximum drive level GL (100 µW, the only value given)")
C1_XTAL = ds(5e-15, "F", S_XTAL, "p3 §2 motional capacitance C1 max")
F_TOL = ds(10e-6, "", S_XTAL, "p3 §2 frequency tolerance at 25 °C f_tol")
F_TEM = ds(20e-6, "", S_XTAL, "p3 §2 stability over temperature f_tem")
F_AGE = ds(3e-6, "/year", S_XTAL, "p3 §2 frequency ageing f_age")
T_XTAL_MIN = ds(-40, "°C", S_XTAL, "p3 §2 operating temperature min")

# ---------------------------------------------------------------- project decisions
SAMPLE_CYCLES = decided(39.5, "", "REQ-MCU MC-07: every ADC channel samples for 39.5 ADC cycles at 35 MHz (1.13 µs)")
R_DEW_PULLUP = decided(10e3, "Ω", "#38: Dew Probe NTC 10 kΩ with a 10 kΩ pull-up")
R_DEW_SERIES = decided(1e3, "Ω", "#38: 1 kΩ RS in series with the Dew Probe ADC input (sensors.py DEW RS, SN-10)")
F_I2C = decided(400e3, "Hz", "#39: internal I2C at 400 kHz (Fast-mode)")
TR_I2C = decided(300e-9, "s", "I2C-bus spec UM10204 Table 10: Fast-mode rise time max 300 ns")
IOL_I2C = decided(3e-3, "A", "I2C-bus spec UM10204 Table 9: Fast-mode VOL 0.4 V at 3 mA sink")
VOL_I2C = decided(0.4, "V", "I2C-bus spec UM10204 Table 9: VOL max at 3 mA")
T_BOX_MIN = decided(-20, "°C", "REQ-MCU MC-04: coldest night the box is used in (no system requirement yet)")
F_ERR_MAX = decided(500e-6, "", "REQ-MCU MC-04: HSE total frequency error at most ±500 ppm, a fifth of USB full-speed's ±0.25 % (USB 2.0 §7.1.11)")
AGE_YEARS = decided(10, "year", "REQ-MCU MC-04: crystal ageing counted over 10 years")
CX_REF = decided(10e-12, "F", "REQ-MCU MC-04, accepted 2026-12-01 (MartinLaza, review S2): the WeAct STM32G0B1 and STM32G47x CoreBoards run an 8 MHz 10 pF 3225 crystal on 2 x 10 pF with no REXT, as do MartinLaza's earlier boards; UpBox drives its crystal no harder than that reference")

# ---------------------------------------------------------------- no datasheet yet
I_PERIPH = assume(10e-3, "A", "USB, ADC, timers, USARTs, I2C on top of the bare run current; until bring-up")
I_GPIO_SRC = assume(10e-3, "A", "sum of current the GPIOs source into loads (IN, DEN, STEP/DIR, gates; LEDs are on the expander)")
C_I2C_BUS = assume(150e-12, "F", "internal I2C bus: 4 devices (INA226, AT24C256C, TCA6416A, TLA2528 over the link), ~10 pF each plus wiring; kept at 150 pF (IO-12 estimates 56 pF)")
C_UART_BUS = assume(60e-12, "F", "TMC UART bus: 3 driver pins and the link to the Extension Module")
C_TRACE = assume(1.5e-12, "F", "OSC pad and track per pin on the hand board (PF0 8.8 mm, PF1 12.5 mm with R802, 0.13 mm on F.Cu over the In1 GND plane)")
BAUD_UART = decided(115200, "Bd", "REQ-MCU MC-15: TMC UART at 115200 Bd (TMC2209 adapts to the master)")
R_DEN_SERIES = po.val("RDEN")  # each Power Output sheet has its own series resistor on DEN (PO-08)

# ---------------------------------------------------------------- the design: reference -> (LCSC, value)
DESIGN = {
    "U1": ("C3034735", None),
    "FBVDD": ("C1002", None), "CVDD1": ("C19666", 4.7e-6), "CVDD2": ("C1525", 100e-9), "CVBAT": ("C1525", 100e-9),
    "FBREF": ("C1002", None), "CREF1": ("C52923", 1e-6), "CREF2": ("C1525", 100e-9),
    "Y1": ("C2682775", None), "CX1": ("C1569", 4.7e-12), "CX2": ("C1569", 4.7e-12), "REXT": ("C17168", 0.0),
    "CNRST": ("C1525", 100e-9),
    "RBOOT": ("C25744", 10e3),
    "RSCL": ("C25879", 2.2e3), "RSDA": ("C25879", 2.2e3),
    "RDENPD": ("C25741", 100e3),
    "RUART": ("C11702", 1e3), "RUARTPU": ("C25900", 4.7e3),
}
R_TOL, C_TOL = 0.01, 0.10

PARTS = load_parts()


def part(ref):
    return PARTS[DESIGN[ref][0]]


def val(ref):
    return DESIGN[ref][1]


def i_vdd():
    """Current through the VDD ferrite: MCU run current, peripherals, HSE and the GPIO loads."""
    return IDD_RUN + I_PERIPH + I_GPIO_SRC


def adc_sources():
    """Analog source impedance at each ADC pin (upper bounds), name -> Ω."""
    rs = po.val("RSENSE")
    return {
        "Power Output SENSE (RADC + RIS_PROT + RSENSE)": po.val("RADC") + po.val("RIS_PROT") + rs,
        "Dew Probe (10 kΩ pull-up ‖ NTC, + 1 kΩ RS)": R_DEW_PULLUP + R_DEW_SERIES,
    }


def stray_range():
    """Stray capacitance per OSC pin (low, high): the pin's CIO plus pad and track, up to DS13560's 10 pF estimate."""
    return C_PIN + C_TRACE, C_STRAY


def cl_seen(cs):
    """Load capacitance the crystal sees with stray cs on each pin (DS13560 p84: the stray adds to CL1 and CL2)."""
    c1, c2 = val("CX1") + cs, val("CX2") + cs
    return c1 * c2 / (c1 + c2)


def freq_error(cs):
    """Worst total HSE frequency error: load pull from the specified CL, tolerance, temperature, ageing."""
    pull = C1_XTAL / 2 * (1 / (C0_XTAL + cl_seen(cs)) - 1 / (C0_XTAL + CL_XTAL))
    return abs(pull) + F_TOL + F_TEM + F_AGE * AGE_YEARS, pull


def drive_level(cx, cs):
    """Upper bound of the crystal drive with the full 3.3 V swing on OSC_IN: motional current w * V * (C_IN + 2 C0),
    C_IN = cx + cs (Pierce node, C0 carries the anti-phase OSC_OUT swing), at the maximum ESR."""
    i_m = 2 * math.pi * F_HSE * (cx + cs + 2 * C0_XTAL) * lp.V3V3_MAX / (2 * math.sqrt(2))
    return ESR_XTAL * i_m ** 2


def checks():
    out = []
    v_lo, v_hi = lp.V3V3_MIN, lp.V3V3_MAX
    r_fb = part("FBVDD")["dcr_ohm"]
    vdd_lo = v_lo - i_vdd() * r_fb

    # MC-01: supply range and the VDD ferrite
    out.append(at_least("MC-01", "VDD min (behind the ferrite) / VDD min", vdd_lo / VDD_RANGE[0], 1.0, ""))
    out.append(at_most("MC-01", "+3V3 max / VDD max", v_hi / VDD_RANGE[1], 1.0, ""))
    out.append(at_most("MC-01", "VDD ferrite current / rating", i_vdd() / part("FBVDD")["current_a"], 0.8, "",
                       f"{1e3 * i_vdd():.0f} mA"))

    # MC-02: decoupling as Figure 15
    for ref, need in (("CVDD1", C_VDD[1]), ("CVDD2", C_VDD[0]), ("CREF1", C_VREF[1]), ("CREF2", C_VREF[0])):
        out.append(at_least("MC-02", f"{ref} / Figure 15 value", val(ref) / need, 1.0, ""))
    for ref in ("CVDD1", "CVDD2", "CVBAT", "CREF1", "CREF2", "CNRST"):
        out.append(at_least("MC-02", f"{ref} rating / +3V3 max", part(ref)["voltage_v"] / v_hi, 2.0, ""))

    # MC-03: VREF+ chained behind the VDD ferrite, so it can never exceed VDDA
    vref_lo = vdd_lo - I_REF_ADC * part("FBREF")["dcr_ohm"]
    out.append(at_least("MC-03", "VREF+ min", vref_lo, VREF_MIN, "V"))
    out.append(at_most("MC-03", "VREF+ minus VDDA (chained ferrites)", -I_REF_ADC * part("FBREF")["dcr_ohm"], 0.0, "V",
                       "VREF+ ≤ VDDA in every state"))

    # MC-04: HSE crystal (AN2867 method, DS13560 Table 42)
    g = 4 * ESR_XTAL * (2 * math.pi * F_HSE) ** 2 * (C0_XTAL + CL_XTAL) ** 2
    out.append(at_most("MC-04", "crystal gm_crit / Gm critical max", g / GM_CRIT_MAX, 0.5, "",
                       f"gm_crit {1e3 * g:.2f} mA/V"))
    for cs in stray_range():
        err, pull = freq_error(cs)
        out.append(at_most("MC-04", f"HSE frequency error, {1e12 * cs:.1f} pF stray per pin / limit", err / F_ERR_MAX, 1.0,
                           "", f"CL {1e12 * cl_seen(cs):.1f} pF, pull {1e6 * pull:+.0f} ppm, total ±{1e6 * err:.0f} ppm"))
    cs = stray_range()[1]
    d, d_ref = drive_level(val("CX1"), cs), drive_level(CX_REF, cs)
    out.append(at_most("MC-04", "crystal drive bound / WeAct reference (2 x 10 pF, no REXT)", d / d_ref, 1.0, "",
                       f"full-rail bound {1e6 * d:.0f} µW against the {1e6 * DL_XTAL:.0f} µW rating (reference "
                       f"{1e6 * d_ref:.0f} µW); accepted 2026-12-01"))
    out.append(at_most("MC-04", "crystal minimum temperature vs coldest use", T_XTAL_MIN, T_BOX_MIN, "°C"))
    out.append(at_least("MC-04", "CX1 rating / +3V3 max", part("CX1")["voltage_v"] / v_hi, 2.0, ""))

    # MC-05: NRST with the TCA6416A reset input on it (#39)
    out.append(at_least("MC-05", "CNRST / Figure 27 value", val("CNRST") / C_NRST, 1.0, ""))
    v_nrst = v_lo - 2 * 1e-6 * R_PU_NRST[1]  # TCA6416A RESET leakage taken as 1 µA plus the MCU's own
    out.append(at_least("MC-05", "NRST high with the expander on it / VIH", v_nrst / (VIH_K * v_hi), 1.1, ""))

    # MC-06: PA14-BOOT0 held low by RBOOT, boot from flash; no DFU button (#102)
    v_rel = I_LKG * val("RBOOT") * (1 + R_TOL)
    out.append(at_most("MC-06", "BOOT0 without a probe / VIL", v_rel / (VIL_K * v_lo), 0.5, ""))

    # MC-07: ADC source impedance at the chosen sampling time
    for name, r in adc_sources().items():
        out.append(at_most("MC-07", f"source impedance / RAIN max: {name}", r / RAIN_MAX, 1.0, "", f"{r / 1e3:.1f} kΩ"))

    # MC-08: analog pins in a Power Output fault (SENSE clamped by its zener, REQ-PO PO-06)
    _, vz_max = po.zener_range()  # the pin's voltage limit itself is REQ-PO PO-06
    i_inj = max(vz_max - v_lo, 0) / (po.val("RADC") * (1 - R_TOL))
    out.append(at_most("MC-08", "injected current per FT_ea pin / max", i_inj / I_INJ_FTE, 0.8, "",
                       "diode drop ignored, upper bound"))
    out.append(at_most("MC-08", "injected current, 5 IS pins in fault / total", 5 * i_inj / I_INJ_SUM, 0.8, ""))

    # MC-09: internal I2C pull-ups at 400 kHz (UM10204 7.1)
    rp_max = TR_I2C / (0.8473 * C_I2C_BUS)
    rp_min = (v_hi - VOL_I2C) / IOL_I2C
    r = val("RSCL")
    out.append(at_most("MC-09", "pull-up max (high corner) / rise-time limit", r * (1 + R_TOL) / rp_max, 1.0, "",
                       f"{rp_max / 1e3:.2f} kΩ at {1e12 * C_I2C_BUS:.0f} pF"))
    out.append(at_least("MC-09", "pull-up min (low corner) / 3 mA sink limit", r * (1 - R_TOL) / rp_min, 1.0, ""))
    out.append(at_most("MC-09", "pull-up power / rating", v_hi ** 2 / r / part("RSCL")["power_w"], 0.5, ""))

    # MC-10: I/O current totals
    out.append(at_most("MC-10", "GPIO sourced current / total", I_GPIO_SRC / I_IO_SUM, 0.8, ""))

    # MC-11: DEN low while the MCU is in reset (one pull-down for the Base Unit's DEN line)
    v_den = I_LKG * val("RDENPD")
    out.append(at_most("MC-11", "DEN_BASE in reset / BTS7008 VDI(TH) min", v_den / po.VDI_TH_MIN, 0.5, "",
                       "diagnosis off until firmware enables it"))
    out.append(at_least("MC-11", "DEN driven high through the pull-down / VDI(TH) max",
                        (v_lo - po.IDI_H_MAX * R_DEN_SERIES) / po.VDI_TH_MAX, 1.25, "",
                        "the pull-down only loads the MCU pin"))
    # MC-15: TMC2226 single-wire UART (PD5, USART2 half-duplex, open drain), TMC2226 p17 Figure 4.1
    t_rise = 2.2 * val("RUARTPU") * (1 + R_TOL) * C_UART_BUS
    out.append(at_most("MC-15", "UART rise time / 10 % of a bit", t_rise / (0.1 / BAUD_UART), 1.0, "",
                       f"{1e9 * t_rise:.0f} ns"))
    out.append(at_most("MC-15", "MCU pin current with a TMC2226 driving against it / 8 mA",
                       v_hi / (val("RUART") * (1 - R_TOL)) / 8e-3, 1.0, "", "the 1 kΩ limits a collision"))
    return out


def report():
    lines = ["| Ref | Part | Value |", "|---|---|---|"]
    lines += [f"| {r} | {PARTS[c]['mpn']} ({c}) | {v if v is not None else ''} |" for r, (c, v) in DESIGN.items()]
    r_fb = part("FBVDD")["dcr_ohm"]
    lines += ["", f"VDD ferrite current {1e3 * i_vdd():.0f} mA, drop {1e3 * i_vdd() * r_fb:.0f} mV.",
              f"Rejected: VREF+ on its own ferrite from +3V3 (#37) sits up to "
              f"{1e3 * (i_vdd() - I_REF_ADC) * r_fb:.0f} mV above VDDA, against VREF+ ≤ VDDA (DS13560 Table 61).",
              f"Crystal drive, full-rail upper bound at the maximum ESR: {1e6 * drive_level(val('CX1'), C_STRAY):.0f} µW "
              f"against the {1e6 * DL_XTAL:.0f} µW rating, {1e6 * drive_level(CX_REF, C_STRAY):.0f} µW in the WeAct "
              f"reference design. The bound is not met by calculation; MC-04 accepts it against the reference "
              f"(2026-12-01). REXT stays 0 Ω: above about 180 Ω it costs the gm_crit margin (review 2026-12-01 S2).", ""]
    lines += ["| Req | Check | Value | Limit | Result | Note |", "|---|---|---|---|---|---|"]
    lines += [c.line() for c in checks()]
    lines += ["", "Assumptions still open:"]
    lines += [f"- {p:g} {p.unit}: {p.src[len('ASSUMPTION '):]}" for p in Param.registry[FIRST:]
              if p.src.startswith("ASSUMPTION")]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
