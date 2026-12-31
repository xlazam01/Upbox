"""Storage and I/O (REQ-IO): component values and checks for eeprom.kicad_sch (the AT24C256C), io_expander.kicad_sch
(the TCA6416A, its INT pull-up and the panel LEDs) on the Base Unit, and ext_io.kicad_sch (the TLA2528 and the status LED)
on the Extension Module. It also checks the internal I2C bus as a whole: addresses, capacitance, rise time and load.

Run `python hw/calc/storage_io.py` for the report that goes into the design note; the tests assert every check.
Application circuits: TCA6416A SCPS194F Figure 9-1 p26; TLA2528 SBAS961A Figure 51 p33; AT24C256C Atmel-8568F section 4 p3."""
import math
import pathlib
import tomllib

import logic_power as lp
import mcu
import power_output as po
import sensors as sn
import stepper as st
from calc import HW, Param, assume, at_least, at_most, decided, ds, load_parts

FIRST = len(Param.registry)  # this module's own inputs start here (the report lists only these)

S_EE = "microchip-at24c256c-datasheet.pdf"
S_EXP = "ti-tca6416a-datasheet.pdf"
S_TLA = "ti-tla2528-datasheet.pdf"
S_RED = "kento-kt-0603r-datasheet.pdf"
S_GRN = "kento-kt-0805g-datasheet.pdf"
S_INA = "ti-ina226-datasheet.pdf"

# ---------------------------------------------------------------- AT24C256C
EE_PAGES = ds(512, "", S_EE, "Atmel-8568F p4 5 memory organization: 512 pages of 64 bytes")
EE_ENDURANCE = ds(1e6, "cycles", S_EE, "Atmel-8568F p5 Table 5-3 endurance 1,000,000 write cycles (25 °C, page mode, 3.3 V)")
EE_RETENTION = ds(40, "years", S_EE, "Atmel-8568F p1 features: data retention 40 years")
EE_TWR = ds(5e-3, "s", S_EE, "Atmel-8568F p5 Table 5-3 tWR write cycle time max")
EE_VCC = (ds(1.7, "V", S_EE, "Atmel-8568F p4 Table 5-2 VCC1 min"), ds(5.5, "V", S_EE, "Atmel-8568F p4 Table 5-2 VCC1 max"))
EE_FSCL = ds(1e6, "Hz", S_EE, "Atmel-8568F p5 Table 5-3 fSCL max at 2.5-5.0 V")
EE_C_SDA = ds(8e-12, "F", S_EE, "Atmel-8568F p4 Table 5-1 CI/O (SDA) max")
EE_IOL = ds(2.1e-3, "A", S_EE, "Atmel-8568F p4 Table 5-2 VOL2 0.4 V at IOL = 2.1 mA, VCC = 3.0 V")

# ---------------------------------------------------------------- TCA6416A
EXP_VCC = (ds(1.65, "V", S_EXP, "SCPS194F p6 6.3 VCCI/VCCP min"), ds(3.6, "V", S_EXP, "SCPS194F p6 6.3 VCCI/VCCP max above 85 °C"))
EXP_VIH_K = ds(0.7, "", S_EXP, "SCPS194F p6 6.3 VIH min 0.7 x VCCP (P-ports), 0.7 x VCCI (RESET)")
EXP_VIL_K = ds(0.3, "", S_EXP, "SCPS194F p6 6.3 VIL max 0.3 x VCCP (P-ports)")
EXP_IOL_65 = ds(25e-3, "A", S_EXP, "SCPS194F p6 6.3 IOL P-port max at TJ ≤ 65 °C")
EXP_I_GND = ds(200e-3, "A", S_EXP, "SCPS194F p5 6.1 continuous current through GND")
EXP_VOL = ds(0.25, "V", S_EXP, "SCPS194F p7 6.5 VOL P-port max at IOL = 8 mA, VCCP = 3 V")
EXP_IOL_TEST = ds(8e-3, "A", S_EXP, "SCPS194F p7 6.5 VOL test current 8 mA")
EXP_I_IN = ds(1e-6, "A", S_EXP, "SCPS194F p7 6.5 IIH / IIL P port max (input or high-Z)")
EXP_I_RESET = ds(0.1e-6, "A", S_EXP, "SCPS194F p7 6.5 II RESET max")
EXP_INT_IOL = ds(3e-3, "A", S_EXP, "SCPS194F p7 6.5 IOL INT min at VOL = 0.4 V")
EXP_C_SDA = ds(8e-12, "F", S_EXP, "SCPS194F p8 6.5 Cio SDA max")
EXP_FSCL = ds(400e3, "Hz", S_EXP, "SCPS194F p9 6.6 fscl Fast mode max")
EXP_TW = ds(4e-9, "s", S_EXP, "SCPS194F p9 6.7 tW reset pulse duration min")

# ---------------------------------------------------------------- TLA2528
TLA_AVDD = (ds(2.35, "V", S_TLA, "SBAS961A p4 6.3 AVDD min"), ds(5.5, "V", S_TLA, "SBAS961A p4 6.3 AVDD max"))
TLA_PIN_OVER = ds(0.3, "V", S_TLA, "SBAS961A p4 6.1 AINx/GPOx max AVDD + 0.3 V")
TLA_PIN_I = ds(10e-3, "A", S_TLA, "SBAS961A p4 6.1 current through any pin except supply pins")
TLA_CSH = ds(12e-12, "F", S_TLA, "SBAS961A p5 6.5 CSH sampling capacitance typ")
TLA_ERR_TYP = (ds(0.3, "LSB", S_TLA, "SBAS961A p5 6.5 input offset error typ, post calibration"),
               ds(0.5, "LSB", S_TLA, "SBAS961A p5 6.5 INL typ"),
               ds(0.05, "%FSR", S_TLA, "SBAS961A p5 6.5 gain error typ"))
TLA_VIH_K = ds(0.7, "", S_TLA, "SBAS961A p5 6.5 GPIO VIH min 0.7 x AVDD")
TLA_VIL_K = ds(0.3, "", S_TLA, "SBAS961A p5 6.5 GPIO VIL max 0.3 x AVDD")
TLA_VOL_K = ds(0.2, "", S_TLA, "SBAS961A p5 6.5 GPIO VOL max 0.2 x AVDD at ISINK = 2 mA")
TLA_VOL_TEST = ds(2e-3, "A", S_TLA, "SBAS961A p5 6.5 GPIO VOL test current 2 mA")
TLA_IOL = ds(5e-3, "A", S_TLA, "SBAS961A p5 6.5 GPIO IOL max")
TLA_SDA_IOL = ds(3e-3, "A", S_TLA, "SBAS961A p5 6.5 SDA IOL at VOL = 0.4 V, standard and fast mode")
TLA_TR = ds(120e-9, "s", S_TLA, "SBAS961A p6 6.6 tR SCL rise time max (one column for standard, fast and fast-plus)")
TLA_IAVDD = ds(40e-6, "A", S_TLA, "SBAS961A p5 6.5 IAVDD max, I2C fast mode, AVDD = 5 V")
T_STRETCH = ds(1.4e-6, "s", S_TLA, "SBAS961A p6 6.8 tSTRETCH max, clock stretch per conversion")
TLA_C_DEC = (ds(200e-9, "F", S_TLA, "SBAS961A p33 9.1 AVDD capacitor min"), ds(20e-9, "F", S_TLA, "SBAS961A p33 9.1 DVDD capacitor min"),
             ds(1e-6, "F", S_TLA, "SBAS961A p33 Figure 51 DECAP 1 µF"))

# ---------------------------------------------------------------- LEDs (graph readings are typical curves at 25 °C)
RED_VF_MAX = ds(2.4, "V", S_RED, "Rev A.0 p3 VF max at IF = 20 mA")
RED_VF_MIN = ds(1.8, "V", S_RED, "Rev A.0 p3 VF min at IF = 20 mA")
RED_VF_TYP = (ds(1.85, "V", S_RED, "Rev A.0 p5 IF vs VF, about 1 mA, read from graph"),
              ds(2.05, "V", S_RED, "Rev A.0 p5 IF vs VF, 20 mA, read from graph"))
RED_IF = ds(25e-3, "A", S_RED, "Rev A.0 p3 IF DC forward current max")
GRN_VF_MAX = ds(3.1, "V", S_GRN, "Rev A.0 p3 VF max at IF = 5 mA")
GRN_VF_MIN = ds(2.6, "V", S_GRN, "Rev A.0 p3 VF min at IF = 5 mA")
GRN_VF_TYP = (ds(2.4, "V", S_GRN, "Rev A.0 p5 IF vs VF, 1 mA, read from graph"),
              ds(2.68, "V", S_GRN, "Rev A.0 p5 IF vs VF, 5 mA, read from graph"))
GRN_IF = ds(30e-3, "A", S_GRN, "Rev A.0 p3 IF DC forward current max")

# ---------------------------------------------------------------- other parts on the bus or the lines
INA_C = ds(3e-12, "F", S_INA, "SBOS547C p5 input capacitance typ (no maximum given)")
RFLT_PD = ds(19, "Ω", st.S_EF, "SLVSFC9C p18 Figure 6-35 FLTb pull-down resistance, highest up to 140 °C, read from graph")
I_FLT_LKG = ds(1e-6, "A", st.S_EF, "SLVSFC9C p10 6.5 IFLTLKG max")
VNF_NRST = ds(350e-9, "s", mcu.S_MCU, "DS13560 Rev 2 p99 Table 59 VNF(NRST) shortest pulse the MCU acts on")

# ---------------------------------------------------------------- project decisions
MOVES_MIN = decided(1e6, "moves", "#39: settings and Focuser / Rotator positions saved after every move, over 1 million writes")
WRITES_PER_MOVE = decided(2, "", "#39: a 'moving' marker at move start and the position at move end")
RING_PAGES = decided(256, "", "REQ-FW, EEPROM: the ring has the 16 KB from 0x4000, one record to a page (#349)")
RECORD = decided(48, "", "REQ-FW, EEPROM: bytes of a record of the ring (#349)")
T_CYCLE_WAIT = decided(6e-3, "s", "#349: the firmware waits so long for the write cycle, instead of polling")
F_I2C_INT = decided(400e3, "Hz", "#39: internal I2C at 400 kHz, capped by the TCA6416A")
ADDR = {  # internal I2C bus, 7-bit addresses (#39)
    "TLA2528 (Extension Module)": decided(0x10, "", "#39: TLA2528 at 0x10, ADDR resistors not fitted (SBAS961A Table 2 p15)"),
    "TCA6416A": decided(0x20, "", "#39: TCA6416A at 0x20, ADDR to GND (SCPS194F Figure 9-1 note A)"),
    "INA226 input": decided(0x40, "", "#39: INA226 input 0x40"),
    "SHT40 internal": decided(0x44, "", "#188: SHT40-AD1F inside-air sensor, fixed 0x44 (SHT4x Table 7); free since #126"),
    "AT24C256C": decided(0x50, "", "#39: AT24C256C at 0x50, A2-A0 to GND (Atmel-8568F section 7 p9)"),
}
N_INA = sum(name.startswith("INA226") for name in ADDR)  # the input one only (#126 and its follow-up dropped the Light and Servo ones)
ADDR_BOOT = decided(0x5D, "", "#39: STM32 ROM bootloader I2C address on I2C1 (AN2606), must stay free")
IS_RATE = decided(1e3, "Hz", "#39: the TLA2528 auto-sequence reads the 3 Extension IS channels at 1 kHz")

# ---------------------------------------------------------------- no datasheet yet
LIFE = assume(10, "years", "product life; no system requirement yet")
MOVES_NIGHT = assume(5000, "moves", "heavy use: autofocus every few minutes plus manual moves, per night, every night of the year")
START_BUDGET = assume(20e-3, "s", "acceptable delay between a move command and the first step (the marker is committed first)")
TLA_ERR_MAX = assume(6.5, "LSB", "TLA2528 total error: SBAS961A gives typical figures only (offset + INL + gain = 2.8 LSB); "
                                 "taken as the STM32's 6.5 LSB maximum")
TLA_C_SDA = assume(10e-12, "F", "TLA2528 SDA pin capacitance; not in the datasheet")
C_TRACE = assume(1e-12, "F/cm", "internal I2C trace capacitance per cm on a 4-layer board, both boards")
L_TRACE = assume(20, "cm", "internal I2C route length: about 15 cm on the Base Unit and 5 cm on the Extension Module")
C_LINK = assume(2e-12, "F", "board-to-board link pin pair capacitance per line")
C_INT_NET = assume(20e-12, "F", "EXP_INT net: TCA6416A INT pin, MCU pin and trace")
INA_RATE = assume(100, "Hz", "INA226 readings per device per second (current and bus voltage)")
I_LED_MIN = assume(0.2e-3, "A", "LED current still clearly visible through a light pipe in the dark")
I_LED_MAX = assume(3e-3, "A", "LED current above which a panel LED is too bright for night use")

# ---------------------------------------------------------------- the design: reference -> (LCSC, value)
EEPROM = {"U1": ("C6482", None), "C1": ("C1525", 100e-9)}  # eeprom.kicad_sch (Base Unit)
EXPANDER = {  # io_expander.kicad_sch (Base Unit)
    "U1": ("C182336", None), "CVCCI": ("C1525", 100e-9), "CVCCP": ("C1525", 100e-9), "RINT": ("C25744", 10e3),
    "DSTG": ("C2297", None), "RSTG": ("C25117", 470.0), "DSTR": ("C2286", None), "RSTR": ("C25867", 1.5e3),
    "DPWR": ("C2297", None), "RPWR": ("C25117", 470.0),
    "RSP1": ("C25741", 100e3), "RSP2": ("C25741", 100e3),  # spare-line pull-downs (SCPS194F Figure 9-1 note E)
    "RSP3": ("C25741", 100e3), "RSP4": ("C25741", 100e3), "RSP5": ("C25741", 100e3), "RSP6": ("C25741", 100e3),  # ADR 0013
}
EXT = {  # ext_io.kicad_sch (Extension Module)
    "U1": ("C2866175", None), "FBA": ("C1002", None), "CAVDD": ("C52923", 1e-6), "CDVDD": ("C52923", 1e-6),
    "CDECAP": ("C52923", 1e-6), "DEXT": ("C2286", None), "REXT": ("C25867", 1.5e3),
}
R_TOL, C_TOL = 0.01, 0.10

PARTS = load_parts()
BOARD = tomllib.loads((HW.parent / "fw" / "pinmap" / "board_pins.toml").read_text(encoding="utf-8"))


def part(table, ref):
    return PARTS[table[ref][0]]


def val(table, ref):
    return table[ref][1]


def ring_pages():
    return min(RING_PAGES, EE_PAGES)


def lifetime_moves():
    """Moves until the ring's pages reach their rated cycles. Every record write is counted as a full page cycle."""
    return EE_ENDURANCE * ring_pages() / WRITES_PER_MOVE


def i_avdd():
    """TLA2528 AVDD current through FBA: the Extension Dew Probe pull-ups (shorted probes) plus the ADC."""
    return sn.PROBES_ON_VREF * lp.V3V3_MAX / sn.val(sn.DEW, "RPU") + TLA_IAVDD


def avdd_range():
    return lp.V3V3_MIN - i_avdd() * part(EXT, "FBA")["dcr_ohm"], lp.V3V3_MAX


def led_current(v_supply, vf, r, r_driver):
    return max(v_supply - vf, 0) / (r + r_driver)


def leds():
    """name -> (low-corner current, high-corner current, LED rating). Upper Vf bound: the datasheet maximum at its test
    current (the LEDs run below it). Lower Vf bound at about 1 mA: the datasheet minimum less the typical curve's drop
    from the test current to 1 mA."""
    red = (RED_VF_MAX, RED_VF_MIN - (RED_VF_TYP[1] - RED_VF_TYP[0]), RED_IF)
    grn = (GRN_VF_MAX, GRN_VF_MIN - (GRN_VF_TYP[1] - GRN_VF_TYP[0]), GRN_IF)
    r_exp = EXP_VOL / EXP_IOL_TEST                    # TCA6416A sink as a resistance
    r_tla = TLA_VOL_K * lp.V3V3_MAX / TLA_VOL_TEST    # TLA2528 open-drain sink as a resistance
    out = {}
    for name, (vf_hi, vf_lo, i_rate), (table, ref), r_drv in (
            ("status green (TCA6416A)", grn, (EXPANDER, "RSTG"), r_exp),
            ("status red (TCA6416A)", red, (EXPANDER, "RSTR"), r_exp),
            ("power (+3V3)", grn, (EXPANDER, "RPWR"), 0.0),
            ("Extension status (TLA2528)", red, (EXT, "REXT"), r_tla)):
        r = val(table, ref)
        out[name] = (led_current(lp.V3V3_MIN, vf_hi, r * (1 + R_TOL), r_drv),
                     led_current(lp.V3V3_MAX, vf_lo, r * (1 - R_TOL), 0.0), i_rate)
    return out


def bus_capacitance():
    """Internal I2C, one line (SDA is the larger): every device pin, the link and the traces."""
    return (sn.C_MCU_PIN + N_INA * INA_C + EE_C_SDA + EXP_C_SDA + TLA_C_SDA + C_LINK + C_TRACE * L_TRACE)


def bus_load():
    """Fraction of the bus time in use at 400 kHz. Clocks per transfer: 9 per byte (8 + ACK) plus the address byte."""
    tla = IS_RATE * (9 + 3 * 18) / F_I2C_INT + IS_RATE * 3 * T_STRETCH  # address once, 2 bytes per IS channel
    ina = N_INA * INA_RATE * 2 * (9 + 9 + 9 + 2 * 9) / F_I2C_INT           # pointer write + repeated start + 2-byte read
    return tla + ina


def expander_lines():
    exp = {k: v for k, v in BOARD["expander"]["base"].items() if isinstance(v, dict)}
    used = {k: v for k, v in exp.items() if v["dir"] != "spare"}
    return exp, used


def checks():
    out = []
    v_lo, v_hi = lp.V3V3_MIN, lp.V3V3_MAX

    # IO-01: EEPROM endurance and retention with the ring scheme
    out.append(at_least("IO-01", "lifetime moves / required moves", lifetime_moves() / MOVES_MIN, 1.0, "",
                        f"{ring_pages():.0f} ring pages, {lifetime_moves():.2g} moves"))
    years = lifetime_moves() / (MOVES_NIGHT * 365)
    out.append(at_least("IO-01", "years at heavy use / product life", years / LIFE, 1.0, "", f"{years:.0f} years"))
    out.append(at_least("IO-01", "data retention / product life", EE_RETENTION / LIFE, 1.0, ""))

    # IO-02: the move-start marker is committed before the first step
    # written with the device address and two word-address bytes, then read back with one more device address
    t_marker = (3 + RECORD) * 9 / F_I2C_INT + T_CYCLE_WAIT + (4 + RECORD) * 9 / F_I2C_INT
    out.append(at_least("IO-02", "wait for the write cycle / tWR max", T_CYCLE_WAIT / EE_TWR, 1.0, ""))
    out.append(at_most("IO-02", "marker commit time / move-start budget", t_marker / START_BUDGET, 1.0, "",
                       f"{1e3 * t_marker:.1f} ms with the read back, without a save before it"))

    # IO-03: EEPROM supply and bus speed
    out.append(at_least("IO-03", "+3V3 min / AT24C256C VCC min", v_lo / EE_VCC[0], 1.0, ""))
    out.append(at_most("IO-03", "+3V3 max / AT24C256C VCC max", v_hi / EE_VCC[1], 1.0, ""))

    # IO-04: TCA6416A reset from NRST (every MCU reset releases the lines)
    out.append(at_least("IO-04", "shortest external reset the MCU acts on / TCA6416A tW", VNF_NRST / EXP_TW, 1.0, "",
                        "internal resets pulse NRST far longer"))
    out.append(at_most("IO-04", "TCA6416A RESET leakage / MC-05 allowance (1 µA)", EXP_I_RESET / 1e-6, 1.0, ""))
    out.append(at_least("IO-04", "+3V3 min / TCA6416A VCC min", v_lo / EXP_VCC[0], 1.0, ""))
    out.append(at_most("IO-04", "+3V3 max / TCA6416A VCC max", v_hi / EXP_VCC[1], 1.0, ""))

    # IO-05: safe state of the power-switching lines while the expander is in reset (outputs high-Z, leakage only)
    v_en = (EXP_I_IN + st.I_EN_LKG) * st.sval("REN") * (1 + R_TOL)
    out.append(at_most("IO-05", "eFuse EN in expander reset / shutdown threshold", v_en / st.V_SD_F_MIN, 0.5, "",
                       "expander leakage added to ST-09"))
    v_gate = EXP_I_IN * sn.val(sn.AMBIENT, "RGATE") * (1 + R_TOL)
    out.append(at_most("IO-05", "Ambient Sensor switch |VGS| in expander reset / VGS(th) min", v_gate / lp.VTH_PFET[0], 0.5, "",
                       "off"))
    exp, used = expander_lines()
    unbiased = [k for k, v in used.items() if v["dir"] == "out" and "bias" not in v and not v["net"].startswith("LED_")]
    out.append(at_most("IO-05", "expander outputs without a reset bias (LEDs excepted)", len(unbiased), 0, "",
                       ", ".join(unbiased) or "every output has one"))

    # IO-06: expander fault inputs and INT
    v_flt_hi = v_lo - (I_FLT_LKG + EXP_I_IN) * st.sval("RFLT") * (1 + R_TOL)
    out.append(at_least("IO-06", "FLT high at the expander / VIH", v_flt_hi / (EXP_VIH_K * v_hi), 1.1, ""))
    v_flt_lo = v_hi * RFLT_PD / (st.sval("RFLT") * (1 - R_TOL) + RFLT_PD)
    out.append(at_most("IO-06", "FLT low at the expander / VIL", v_flt_lo / (EXP_VIL_K * v_lo), 0.5, ""))
    r_int = val(EXPANDER, "RINT")
    out.append(at_most("IO-06", "INT pull-up current / INT sink at 0.4 V", v_hi / (r_int * (1 - R_TOL)) / EXP_INT_IOL, 0.5, ""))
    t_int = 2.2 * r_int * (1 + R_TOL) * C_INT_NET
    out.append(at_most("IO-06", "INT rise time / 10 µs", t_int / 10e-6, 1.0, "", f"{1e6 * t_int:.2f} µs"))

    # IO-07: LEDs visible at the low corner, dim at the high corner, within the LED and driver ratings
    for name, (i_min, i_max, i_rate) in leds().items():
        out.append(at_least("IO-07", f"LED {name} current, low corner", i_min, I_LED_MIN, "A"))
        out.append(at_most("IO-07", f"LED {name} current, high corner", i_max, I_LED_MAX, "A"))
        out.append(at_most("IO-07", f"LED {name} current / LED rating", i_max / i_rate, 0.5, ""))
    i_exp = max(i for n, (_, i, _) in leds().items() if "TCA6416A" in n)
    out.append(at_most("IO-07", "LED sink per expander pin / IOL at TJ ≤ 65 °C", i_exp / EXP_IOL_65, 0.8, ""))
    out.append(at_most("IO-07", "LED sink at the TLA2528 pin / GPIO IOL", leds()["Extension status (TLA2528)"][1] / TLA_IOL, 0.8, ""))
    out.append(at_most("IO-07", "expander GND current / rating", 2 * i_exp / EXP_I_GND, 0.8, ""))

    # IO-08: expander capacity
    out.append(at_most("IO-08", "TCA6416A lines used", len(used), 16, ""))
    out.append(at_least("IO-08", "TCA6416A spare lines", len(exp) - len(used), 2, "", "room for a late signal"))

    # IO-09: TLA2528 supply and reference (AVDD is the reference)
    a_lo, a_hi = avdd_range()
    out.append(at_least("IO-09", "AVDD min (behind FBA) / TLA2528 AVDD min", a_lo / TLA_AVDD[0], 1.0, "", f"{a_lo:.3f} V"))
    out.append(at_most("IO-09", "AVDD max / TLA2528 AVDD max", a_hi / TLA_AVDD[1], 1.0, ""))
    out.append(at_most("IO-09", "FBA current / rating", i_avdd() / part(EXT, "FBA")["current_a"], 0.8, ""))
    for ref, need in (("CAVDD", TLA_C_DEC[0]), ("CDVDD", TLA_C_DEC[1]), ("CDECAP", TLA_C_DEC[2])):
        out.append(at_least("IO-09", f"{ref} / Figure 51 value", val(EXT, ref) / need, 1.0, ""))
    err_typ = TLA_ERR_TYP[0] + TLA_ERR_TYP[1] + TLA_ERR_TYP[2] / 100 * 2 ** po.ADC_BITS
    out.append(at_most("IO-09", "TLA2528 total error (taken) / MCU ADC ET max", TLA_ERR_MAX / sn.ET_ADC, 1.0, "",
                       f"typical sum {err_typ:.1f} LSB; SN-08 and SN-09 then hold for Dew Probes 3-4"))

    # IO-10: TLA2528 analog inputs: IS settling, Dew Probe charge sharing, the IS fault clamp
    c_is = po.val("CSENSE") * (1 - C_TOL)
    kick = TLA_CSH / (c_is + TLA_CSH)
    tau = (po.val("RADC") + po.val("RIS_PROT") + po.val("RSENSE")) * (1 + R_TOL) * (po.val("CSENSE") * (1 + C_TOL) + TLA_CSH)
    t_settle = tau * math.log(kick * 2 ** (po.ADC_BITS + 1))
    t_acq = 18 / F_I2C_INT  # the next channel acquires while the 2 data bytes of the previous one are read
    out.append(at_most("IO-10", "IS settling to 1/2 LSB / acquisition window", t_settle / t_acq, 1.0, "",
                       f"{1e6 * t_settle:.1f} µs of {1e6 * t_acq:.0f} µs"))
    step = TLA_CSH * a_hi / (sn.val(sn.DEW, "CF") * (1 - C_TOL)) / (a_lo / 2 ** po.ADC_BITS)
    out.append(at_most("IO-10", "Dew Probe charge-sharing step / 1 LSB", step, 1.0, "", "a single sample after any other channel"))
    droop = TLA_CSH * a_hi * IS_RATE * (sn.val(sn.DEW, "RPU") + sn.val(sn.DEW, "RS")) / (a_lo / 2 ** po.ADC_BITS)
    out.append(at_most("IO-10", "Dew Probe droop if sampled at the IS rate / 1 LSB", droop, 1.0, ""))
    _, vz_max = po.zener_range()
    out.append(at_most("IO-10", "IS clamp (zener max) vs AINx max (AVDD min + 0.3 V)", vz_max, a_lo + TLA_PIN_OVER, "V"))
    i_inj = max(vz_max - a_lo, 0) / (po.val("RADC") * (1 - R_TOL))
    out.append(at_most("IO-10", "IS fault current into an AINx pin / pin limit", i_inj / TLA_PIN_I, 0.8, ""))

    # IO-11: TLA2528 GPIO: the Extension stepper eFuse FLT input
    v_flt_hi = v_lo - I_FLT_LKG * st.sval("RFLT") * (1 + R_TOL)
    out.append(at_least("IO-11", "FLT high at the TLA2528 / GPIO VIH", v_flt_hi / (TLA_VIH_K * a_hi), 1.1, ""))
    out.append(at_most("IO-11", "FLT high above AVDD (pulled to +3V3, AVDD behind FBA)",
                       i_avdd() * part(EXT, "FBA")["dcr_ohm"], TLA_PIN_OVER, "V"))
    out.append(at_most("IO-11", "FLT low at the TLA2528 / GPIO VIL", v_flt_lo / (TLA_VIL_K * a_lo), 0.5, ""))

    # IO-12: the internal I2C bus as a whole
    addrs = [int(a) for a in ADDR.values()]
    out.append(at_most("IO-12", "duplicate addresses on the internal bus", len(addrs) - len(set(addrs)), 0, ""))
    out.append(at_most("IO-12", "devices at the ROM bootloader address", addrs.count(int(ADDR_BOOT)), 0, "", "0x5D stays free"))
    out.append(at_most("IO-12", "addresses outside 0x08-0x77", sum(not 0x08 <= a <= 0x77 for a in addrs), 0, ""))
    out.append(at_most("IO-12", "bus clock / slowest device", F_I2C_INT / min(EXP_FSCL, EE_FSCL), 1.0, ""))
    c_bus = bus_capacitance()
    out.append(at_most("IO-12", "bus capacitance estimate / MC-09 assumption", c_bus / mcu.C_I2C_BUS, 1.0, "",
                       f"{1e12 * c_bus:.0f} pF"))
    rp = mcu.val("RSCL") * (1 + R_TOL)
    t_r = 0.8473 * rp * c_bus
    out.append(at_most("IO-12", "rise time / TLA2528 tR (strictest device)", t_r / TLA_TR, 1.0, "", f"{1e9 * t_r:.0f} ns"))
    i_pu = (v_hi - mcu.VOL_I2C) / (mcu.val("RSDA") * (1 - R_TOL))
    out.append(at_most("IO-12", "pull-up current / weakest sink (AT24C256C at 0.4 V)",
                       i_pu / min(EE_IOL, EXP_INT_IOL, TLA_SDA_IOL), 1.0, "", f"{1e3 * i_pu:.2f} mA"))
    out.append(at_most("IO-12", "bus load at 400 kHz", bus_load(), 0.5, "", "TLA2528 IS sequence and INA226 polling"))

    # IO-13: derating
    for table, ref in ((EXPANDER, "RINT"), (EXPANDER, "RSTG"), (EXPANDER, "RSTR"), (EXPANDER, "RPWR"), (EXT, "REXT")):
        out.append(at_most("IO-13", f"{ref} power / rating", v_hi ** 2 / val(table, ref) / part(table, ref)["power_w"], 0.5, "",
                           "whole rail across it, upper bound"))
    for table, ref in ((EEPROM, "C1"), (EXPANDER, "CVCCI"), (EXPANDER, "CVCCP"), (EXT, "CAVDD"), (EXT, "CDVDD"),
                       (EXT, "CDECAP")):
        out.append(at_least("IO-13", f"{ref} rating / +3V3 max", part(table, ref)["voltage_v"] / v_hi, 2.0, ""))
    return out


def report():
    lines = []
    for title, table in (("EEPROM (Base Unit)", EEPROM), ("I/O expander and panel LEDs (Base Unit)", EXPANDER),
                         ("Extension I/O (Extension Module)", EXT)):
        lines += [f"{title}:", "", "| Ref | Part | Value |", "|---|---|---|"]
        lines += [f"| {r} | {PARTS[c]['mpn']} ({c}) | {v if v is not None else ''} |" for r, (c, v) in table.items()]
        lines += [""]
    lines += [f"EEPROM: {ring_pages():.0f}-page ring, {lifetime_moves():.2g} moves to rated wear "
              f"({lifetime_moves() / (MOVES_NIGHT * 365):.0f} years at {MOVES_NIGHT:g} moves a night).",
              "LED currents (low / high corner): " + "; ".join(f"{n} {1e3 * a:.2f} / {1e3 * b:.2f} mA"
                                                             for n, (a, b, _) in leds().items()) + ".",
              f"Internal I2C: {1e12 * bus_capacitance():.0f} pF estimated, bus load {100 * bus_load():.0f} %.", ""]
    lines += ["| Req | Check | Value | Limit | Result | Note |", "|---|---|---|---|---|---|"]
    lines += [c.line() for c in checks()]
    lines += ["", "Assumptions still open:"]
    lines += [f"- {p:g} {p.unit}: {p.src[len('ASSUMPTION '):]}" for p in Param.registry[FIRST:]
              if p.src.startswith("ASSUMPTION")]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
