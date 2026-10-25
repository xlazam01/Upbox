"""v1 power budget (REQ-PB): load currents, input and link currents, losses and box heat.

Run `python hw/calc/power_budget.py` for the report; the tests assert every check. Load currents are taken at 12 V
for resistive loads; converter loads (Servo Rail, Light Output constant current, logic) are taken at VS min, where
they draw the most input current."""
from calc import Param, assume, at_least, at_most, decided
import power_output as po

FIRST = len(Param.registry)  # this module's own inputs start here (the report lists only these)

# ---------------------------------------------------------------- input stage (#32)
I_IN_RATED = decided(15, "A", "#10 / #32: input rating 15 A")
I_IN_WARN = decided(14, "A", "#32 round 2-3: firmware warns at ~14 A from the INA226")
I_IN_LATCH = decided(16, "A", "#32 round 2-3: firmware latches off at > ~16 A for 2 s")
I_HW_TRIP_MIN = decided(19.4, "A", "#32 round 2-3: LM5069 trip 19.4-24.6 A with the 2.5 mΩ shunt")
R_SHUNT = decided(2.5e-3, "Ω", "#32 round 2-3: shared 2.5 mΩ 4-terminal shunt")
P_SHUNT_RATED = decided(2.0, "W", "#32 round 2-3: shunt rated ≥ 2 W")
R_FET = decided(0.75e-3, "Ω", "#32 round 2-3: IRFS7430TRL7PP 0.75 mΩ, one in the ideal diode and one in the hot-swap")
V_FET = decided(40, "V", "#32 round 2-3: IRFS7430TRL7PP 40 V")
I_FUSE = decided(20, "A", "#32 round 2-3: Littelfuse 0297020 20 A mini blade backstop")
VS_MIN, VS_MAX, V_TVS, TA_MAX = po.VS_MIN, po.VS_MAX, po.V_TVS, po.TA_MAX
FET_HOT = assume(1.7, "", "IRFS7430 RDS(on) at TJ ~125 °C vs 25 °C, typical for 40 V trench FETs; datasheet joins with #32")
R_FUSE = assume(3.4e-3, "Ω", "0297020 cold resistance, typical 20 A mini blade; datasheet joins with #32")
FUSE_CONT = assume(0.75, "", "fuse continuous load ≤ 75 % of rating at 25 °C (Littelfuse fuseology); joins with #32")
FUSE_HOT = assume(0.9, "", "mini blade thermal rerating at 50 °C; datasheet joins with #32")

# ---------------------------------------------------------------- outputs (ADR 0006, ADR 0007, #33)
SLOW_TRIP = decided(1.1, "", "#33: slow firmware trip at 1.1x rating for 2 s, the highest sustained current")
I_PO6 = decided(6, "A", "#5 / ADR 0007: 6 A Power Output, one on each board")
I_PO3 = decided(3, "A", "#5 / ADR 0007: 3 A Power Output, two on the Base Unit")
I_DEW = decided(3, "A", "ADR 0007: Dew Channel rating, two on each board")

# ---------------------------------------------------------------- motors (#34)
I_STEP_BASE = decided(2.8, "A", "#34: Base Unit motor branch worst-case draw (Focusers 1-2)")
I_STEP_EXT = decided(1.4, "A", "#34: Extension Module motor branch worst-case draw (Rotator)")
I_EFUSE_STEP_BASE_MIN = decided(3.6, "A", "#34: Base Unit eFuse 4.0 A, minimum trip 3.6 A")
I_EFUSE_STEP_EXT_MIN = decided(1.8, "A", "#34: Extension Module eFuse 2.0 A, minimum trip 1.8 A")
I_STEP_HOLD = assume(0.15, "A", "12 V draw of one holding stepper at IHOLD ~30 % of 0.8 A; until the stepper block")
P_TMC_HOLD = assume(0.15, "W", "TMC2226 loss while holding; datasheet joins with the stepper block")

# ---------------------------------------------------------------- Flat Panel Port (#35)
V_SERVO_MAX = decided(7.4, "V", "#35: highest Servo Rail setting")
I_SERVO_PEAK = decided(3, "A", "#35: servo peak, lasts seconds")
P_SERVO_BUCK_PEAK = decided(1.4, "W", "#35: TPS5430 loss at a sustained 7.4 V / 3 A")
I_SERVO_IDLE = decided(0.05, "A", "#35: servo idle draw, tens of mA")
I_LIGHT = decided(1.0, "A", "#35: Light Output rating")
V_LIGHT_CC = decided(10, "V", "#35: constant-current mode for Vf ≤ about 10 V")
I_EFUSE_LIGHT_MIN = decided(1.35, "A", "#35: Light eFuse ILIM ~1.5 A, minimum trip 1.35 A")
ETA_BUCK = assume(0.85, "", "TPS5430 / LM3409 efficiency at full load; datasheets join with the Flat Panel block")

# ---------------------------------------------------------------- logic (#37)
I_3V3_CAP = decided(0.6, "A", "#37: TPS560430X 600 mA")
P_LOGIC_BUCK = decided(0.1, "W", "#37: ~0.1 W in the buck at 150 mA from 15 V")
USB_BUDGET = decided(0.1, "A", "#37: bMaxPower 100 mA in USB-only operation")
V_VBUS_MIN = decided(4.75, "V", "USB 2.0 VBUS minimum at the device")
V_SS14 = decided(0.5, "V", "#37: SS14 in the diode-OR, ~0.5 V at low current")
ETA_LOGIC = assume(0.8, "", "TPS560430X efficiency at 50-150 mA; datasheet joins with #37")
I_3V3_TYP = assume(0.06, "A", "MCU ~20 mA + 3 INA226 + expander + EEPROM + TMC VIO + LEDs + dividers; until #36/#37")
I_3V3_MAX = assume(0.15, "A", "both boards, all LEDs, Ambient Sensor heater pulse, 3.3 V leaving the box; until #36/#37")

# ---------------------------------------------------------------- board-to-board link (#40)
LINK_PINS_12V = decided(8, "", "#40: 8 contacts of 12 V on the 2x20 socket")
I_CONTACT = decided(3, "A", "#40: contact rating 3 A")
LINK_IMBALANCE = assume(1.2, "", "current sharing between parallel contacts within ±20 %")

# ---------------------------------------------------------------- box heat (#14, #41)
AREA_1455N = decided(0.061, "m²", "research/aluminium-enclosures: 1455N1601 outer surface, #14 / #41")
H_BOX = assume(8, "W/m²K", "natural convection + radiation, low end of 8-10 for anodised aluminium (enclosure research)")
DT_AIR = assume(5, "K", "inside air above the extrusion wall; until the thermal-path work measures it")
T_OUTDOOR = assume(35, "°C", "highest outdoor ambient for observing; until the system requirements fix it")

# ---------------------------------------------------------------- hard short on an output (ADR 0007)
I_SC_PEAK = po.ds(95, "A", po.S08, "Rev 1.11 p40 Table 17 P_8.7.21.1 IL(OVL0) max at -40 °C")
L_CABLE = assume(2e-6, "H", "2 m output cable loop, ~1 µH/m; sets dI/dt in a hard short")
V_RAIL_MIN = assume(9.0, "V", "lowest rail during a short that keeps the 7.4 V Servo Rail in regulation")
C_RAIL = assume(470e-6, "F", "bulk capacitance on the 12 V rail after the hot-swap; to be fixed by the input block")

# ---------------------------------------------------------------- loads: name -> (board, rating A, worst A, typical A)
# worst = highest sustained input current the protection allows; typical = a full imaging rig (assumptions)
TYP = {
    "PO6 Base": assume(1.5, "A", "typical rig: mount tracking with some slewing"),
    "PO3 Base 1": assume(2.0, "A", "typical rig: cooled camera at full TEC"),
    "PO3 Base 2": assume(1.0, "A", "typical rig: guide camera, filter wheel"),
    "PO6 Ext": assume(3.0, "A", "typical rig: mini PC"),
    "Dew": assume(0.6, "A", "typical rig: 1 A strap at 60 % duty, per channel"),
}


def servo_in(vs):
    return V_SERVO_MAX * I_SERVO_PEAK / (ETA_BUCK * vs)


def light_cc_in(vs):
    return V_LIGHT_CC * I_LIGHT / (ETA_BUCK * vs)


def logic_in(i_3v3, vs):
    return 3.3 * i_3v3 / (ETA_LOGIC * vs)


def loads():
    """name -> (board, rating, worst sustained, typical), all input currents in A."""
    out = {
        "PO6 Base": ("Base", I_PO6, I_PO6 * SLOW_TRIP, TYP["PO6 Base"]),
        "PO3 Base 1": ("Base", I_PO3, I_PO3 * SLOW_TRIP, TYP["PO3 Base 1"]),
        "PO3 Base 2": ("Base", I_PO3, I_PO3 * SLOW_TRIP, TYP["PO3 Base 2"]),
        "Dew 1": ("Base", I_DEW, I_DEW * SLOW_TRIP, TYP["Dew"]),
        "Dew 2": ("Base", I_DEW, I_DEW * SLOW_TRIP, TYP["Dew"]),
        "Steppers Base": ("Base", I_EFUSE_STEP_BASE_MIN, I_STEP_BASE, 2 * I_STEP_HOLD),
        "Servo Rail": ("Base", servo_in(VS_MIN), servo_in(VS_MIN), I_SERVO_IDLE * 5 / VS_MIN),
        "Light Output": ("Base", I_LIGHT, I_LIGHT, 0.0),
        "Logic 3.3 V": ("Base", logic_in(I_3V3_CAP, VS_MIN), logic_in(I_3V3_MAX, VS_MIN),
                        logic_in(I_3V3_TYP, VS_MIN)),
        "PO6 Ext": ("Ext", I_PO6, I_PO6 * SLOW_TRIP, TYP["PO6 Ext"]),
        "Dew 3": ("Ext", I_DEW, I_DEW * SLOW_TRIP, TYP["Dew"]),
        "Dew 4": ("Ext", I_DEW, I_DEW * SLOW_TRIP, TYP["Dew"]),
        "Stepper Ext": ("Ext", I_EFUSE_STEP_EXT_MIN, I_STEP_EXT, I_STEP_HOLD),
    }
    return out


def total(col, board=None):
    i = {"rating": 1, "worst": 2, "typical": 3}[col]
    return sum(v[i] for v in loads().values() if board in (None, v[0]))


def input_path_loss(i):
    """Ideal-diode FET + hot-swap FET (hot), shunt, fuse."""
    return i ** 2 * (2 * R_FET * FET_HOT + R_SHUNT + R_FUSE)


def switch_loss(i, pwm=False):
    p = i ** 2 * po.RDS_150
    return p + (po.E_ON + po.E_OFF) * po.F_PWM if pwm and i > 0 else p


def thermal_case():
    """Base Unit heat with the input at its sustained limit (16 A). Fixed loads first, then the switched channels
    fill the rest of the 16 A in rating order, each up to its worst sustained current. Light Output in constant
    current is the worst loss per amp, so it is on; the motors hold (#34 thermal design case)."""
    parts = {
        "input path": input_path_loss(I_IN_LATCH),
        "logic buck + 3.3 V loads": P_LOGIC_BUCK + 3.3 * I_3V3_MAX,
        "Light Output CC (LM3409)": V_LIGHT_CC * I_LIGHT * (1 / ETA_BUCK - 1),
        "Servo Rail idle": 0.1,  # buck at tens of mA; the 1.4 W peak lasts seconds (#35)
        "2 TMC2226 holding": 2 * P_TMC_HOLD,
    }
    left = I_IN_LATCH - light_cc_in(VS_MIN) - logic_in(I_3V3_MAX, VS_MIN) - 2 * I_STEP_HOLD
    for name, pwm in (("PO6 Base", False), ("PO3 Base 1", False), ("PO3 Base 2", False),
                      ("Dew 1", True), ("Dew 2", True)):
        i = min(loads()[name][2], max(left, 0.0))
        left -= i
        parts[f"switch {name} at {i:.2f} A"] = switch_loss(i, pwm)
    return parts


def typical_heat():
    """Base Unit heat for the typical rig while imaging: Light Output off, motors holding."""
    ld = loads()
    parts = {
        "input path": input_path_loss(total("typical")),
        "logic buck + 3.3 V loads": P_LOGIC_BUCK + 3.3 * I_3V3_TYP,
        "Servo Rail idle": 0.1,
        "2 TMC2226 holding": 2 * P_TMC_HOLD,
    }
    for name in ("PO6 Base", "PO3 Base 1", "PO3 Base 2", "Dew 1", "Dew 2"):
        parts[f"switch {name}"] = switch_loss(ld[name][3], pwm=name.startswith("Dew"))
    return parts


def checks():
    out = []

    # PB-02: a typical rig stays below the input warning level
    out.append(at_most("PB-02", "typical rig input current", total("typical"), I_IN_WARN, "A"))
    # PB-03: trip ordering on the input
    out.append(at_most("PB-03", "firmware latch below the LM5069 minimum trip", I_IN_LATCH, I_HW_TRIP_MIN, "A"))
    out.append(at_most("PB-03", "firmware latch within the backstop fuse's continuous rating", I_IN_LATCH,
                       I_FUSE * FUSE_CONT * FUSE_HOT, "A", "fuse rerated for continuous load at 50 °C"))

    # PB-04: input path parts at the sustained limit, SCH-ELE-01 derating
    out.append(at_most("PB-04", "shunt power / rating at 16 A", I_IN_LATCH ** 2 * R_SHUNT / P_SHUNT_RATED, 0.5, ""))
    out.append(at_most("PB-04", "FET VDS: TVS clamp / rating", V_TVS / V_FET, 0.8, ""))

    # PB-05: board-to-board link
    i_ext = total("worst", "Ext")
    out.append(at_most("PB-05", "link current per 12 V contact / rating",
                       i_ext / LINK_PINS_12V * LINK_IMBALANCE / I_CONTACT, 0.8, "",
                       f"Extension worst sustained {i_ext:.1f} A"))

    # PB-06: branch limits sit above the branch's own worst draw
    for name, worst, trip in (("Base motor eFuse", I_STEP_BASE, I_EFUSE_STEP_BASE_MIN),
                              ("Extension motor eFuse", I_STEP_EXT, I_EFUSE_STEP_EXT_MIN),
                              ("Light eFuse", I_LIGHT, I_EFUSE_LIGHT_MIN)):
        out.append(at_least("PB-06", f"{name} minimum trip / worst draw", trip / worst, 1.1, ""))

    # PB-07: logic supply
    out.append(at_most("PB-07", "3.3 V worst load / buck capacity", I_3V3_MAX / I_3V3_CAP, 0.8, ""))
    i_vbus = 3.3 * I_3V3_TYP / (ETA_LOGIC * (V_VBUS_MIN - V_SS14))
    out.append(at_most("PB-07", "USB-only VBUS current (typical 3.3 V load)", i_vbus, USB_BUDGET, "A"))

    # PB-08: Base Unit heat in the 1455N
    for name, case in (("typical rig", typical_heat()), ("16 A thermal design case", thermal_case())):
        p_box = sum(case.values())
        t_air = T_OUTDOOR + p_box / (H_BOX * AREA_1455N) + DT_AIR
        out.append(at_most("PB-08", f"inside air, {name}", t_air, TA_MAX, "°C", f"P = {p_box:.2f} W into the 1455N"))

    # PB-09: hard short on an output, until the BTS7008 overload trip (ADR 0007)
    t_rise = I_SC_PEAK * L_CABLE / VS_MIN
    q = 0.5 * (I_SC_PEAK - I_HW_TRIP_MIN) * t_rise
    c_min = q / (VS_MIN - V_RAIL_MIN)
    out.append(at_most("PB-09", "rail bulk capacitance needed during a hard short", c_min, C_RAIL, "F",
                       f"{t_rise * 1e6:.0f} µs to {I_SC_PEAK:g} A; the LM5069 carries {I_HW_TRIP_MIN:g} A"))
    return out


# a check that fails on purpose until the named open point is decided (the test expects it to fail)
OPEN = {
    "firmware latch within the backstop fuse's continuous rating":
        "REQ-PB open point 1: 20 A fuse vs 16 A sustained latch",
    "inside air, 16 A thermal design case":
        "REQ-PB open point 2: thermal design case, outdoor ambient and extrusion length",
}


def report():
    lines = ["| Load | Board | Rating A | Worst sustained A | Typical A |", "|---|---|---|---|---|"]
    lines += [f"| {n} | {b} | {r:.2f} | {w:.2f} | {t:.2f} |" for n, (b, r, w, t) in loads().items()]
    lines += [f"| **Total** | | {total('rating'):.1f} | {total('worst'):.1f} | {total('typical'):.1f} |", ""]
    lines += ["| Base Unit heat, thermal design case | W |", "|---|---|"]
    lines += [f"| {n} | {p:.2f} |" for n, p in thermal_case().items()]
    lines += [f"| **Total** | {sum(thermal_case().values()):.2f} |", ""]
    lines += ["| Base Unit heat, typical rig | W |", "|---|---|"]
    lines += [f"| {n} | {p:.2f} |" for n, p in typical_heat().items()]
    lines += [f"| **Total** | {sum(typical_heat().values()):.2f} |", ""]
    lines += ["| Req | Check | Value | Limit | Result | Note |", "|---|---|---|---|---|---|"]
    lines += [c.line() + (" OPEN" if c.name in OPEN else "") for c in checks()]
    lines += ["", "Assumptions still open:"]
    lines += [f"- {p:g} {p.unit}: {p.src[len('ASSUMPTION '):]}" for p in Param.registry[FIRST:]
              if p.src.startswith("ASSUMPTION")]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
