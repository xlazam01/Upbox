"""v1 power budget (REQ-PB): load currents, input and link currents, losses and box heat.

Run `python hw/calc/power_budget.py` for the report; the tests assert every check. Load currents are taken at 12 V
for resistive loads; converter loads (Servo Rail, Light Output constant current, logic) are taken at VS min, where
they draw the most input current."""
from calc import Param, assume, at_least, at_most, decided
import input_protection as ip
import logic_power as lp
import power_output as po
import fan_output as fn
import flat_panel as fp
import stepper as st

FIRST = len(Param.registry)  # this module's own inputs start here (the report lists only these)

# ---------------------------------------------------------------- input stage (#32, REQ-IP)
I_IN_RATED = ip.I_RATED
I_IN_WARN = decided(11, "A", "#29 decision 2026-10-25: firmware warns at ~11 A (was 14 A in #32)")
I_IN_LATCH = ip.I_LATCH
I_HW_TRIP_MIN = ip.VCL[0] / ip.r_shunt(+1)  # LM5069 current limit, lowest corner
R_SHUNT = ip.r_shunt(+1)
P_SHUNT_RATED = ip.part("RSHUNT")["power_w"]
V_FET = ip.VDS_IRFS  # the lower-rated of the two input FETs
VS_MIN, VS_MAX, V_TVS, TA_MAX = po.VS_MIN, po.VS_MAX, ip.VC_TVS, po.TA_MAX

# ---------------------------------------------------------------- outputs (ADR 0006, ADR 0007, #33)
SLOW_TRIP = decided(1.1, "", "#33: slow firmware trip at 1.1x rating for 2 s, the highest sustained current")
I_PO6 = decided(6, "A", "#5 / ADR 0007: 6 A Power Output on the Extension Module")
I_CAM = decided(5, "A", "#30 decision 2026-10-25: Base Unit camera output rated 5 A (ADR 0007 amended)")
I_PO3 = decided(3, "A", "#5 / ADR 0007: 3 A Power Output, two on the Base Unit")
I_DEW = decided(1.5, "A", "#30 decision 2026-10-25 (ADR 0007 amended): Dew Channel rated 1.5 A for RCA jacks")

# ---------------------------------------------------------------- motors (#34)
I_STEP_BASE, I_STEP_EXT = st.I_DRAW_BASE, st.I_DRAW_EXT  # #34 worst-case branch draws, via REQ-ST
I_EFUSE_STEP_BASE_MIN = st.ilim("Base")[0]  # REQ-ST: RILM 750 Ω, datasheet row
I_EFUSE_STEP_EXT_MIN = st.ilim("Ext")[0]  # REQ-ST: RILM 1.65 kΩ, datasheet row
I_STEP_HOLD = assume(0.15, "A", "12 V draw of one holding stepper at IHOLD ~30 % of 0.8 A; until the stepper block")
P_TMC_HOLD = st.tmc_loss(st.HOLD_FRAC * st.I_RUN_DEFAULT)  # REQ-ST: holding at 30 % of the 0.8 A default

# ---------------------------------------------------------------- Flat Panel Port (#35)
V_SERVO_MAX = decided(7.4, "V", "#35: highest Servo Rail setting")
I_SERVO_PEAK = decided(3, "A", "#35: servo peak, lasts seconds")
P_SERVO_BUCK_PEAK = decided(1.4, "W", "#35: TPS5430 loss at a sustained 7.4 V / 3 A")
I_SERVO_IDLE = decided(0.05, "A", "#35: servo idle draw, tens of mA")
I_LIGHT = decided(1.0, "A", "#35: Light Output rating")
I_EFUSE_LIGHT_MIN = fp.light_ilim()[0]  # REQ-FP: RILM 2.2 kΩ, Equation 5 with the 3.32 kΩ row's spread
ETA_BUCK = assume(0.85, "", "TPS5430 / LM3409 efficiency at full load; datasheets join with the Flat Panel block")

# ---------------------------------------------------------------- Fan Output (#83, REQ-FN)
I_FAN, I_FAN_TYP = fn.I_FAN, fn.I_FAN_TYP  # the fan's heat goes outside: it sits on the outside of the top wall
I_EFUSE_FAN_MIN = fn.ilim()[0]
RTH_BOX_FAN = assume(2.0, "K/W", "1455L1201 with a 40 mm fan blowing on the top wall; estimate only, no check rests on it")

# ---------------------------------------------------------------- logic (#37)
I_3V3_CAP = decided(0.6, "A", "#37: TPS560430X 600 mA")
P_LOGIC_BUCK = decided(0.1, "W", "#37: ~0.1 W in the buck at 150 mA from 15 V")
USB_BUDGET = decided(0.2, "A", "PR #56 decision 2026-10-26: bMaxPower 200 mA in USB-only operation (#37 had 100 mA)")
ETA_LOGIC, I_3V3_TYP, I_3V3_MAX = lp.ETA, lp.I_3V3_TYP, lp.I_3V3_MAX  # REQ-LP

# ---------------------------------------------------------------- board-to-board link (#40)
LINK_PINS_12V = decided(8, "", "#40: 8 contacts of 12 V on the 2x20 socket")
I_CONTACT = decided(3, "A", "#40: contact rating 3 A")
LINK_IMBALANCE = assume(1.2, "", "current sharing between parallel contacts within ±20 %")

# ---------------------------------------------------------------- box heat (#14, #41)
RTH_BOX = decided(17 / 5, "K/W", "#41 resolution: 1455L1201 ~17 K rise at 5 W, extrusion wall to outdoor air")
DT_AIR = assume(5, "K", "inside air above the extrusion wall; #80: parts sink into board copper only, so all heat crosses the inside air; the bring-up measurement confirms it (fan fallback #83)")
T_OUTDOOR = assume(35, "°C", "highest outdoor ambient for observing; until the system requirements fix it")

# ---------------------------------------------------------------- hard short on an output (ADR 0007)
I_SC_PEAK = po.ds(95, "A", po.S08, "Rev 1.11 p40 Table 17 P_8.7.21.1 IL(OVL0) max at -40 °C")
L_CABLE = assume(2e-6, "H", "2 m output cable loop, ~1 µH/m; sets dI/dt in a hard short")
V_RAIL_MIN = assume(9.0, "V", "lowest rail during a short that keeps the 7.4 V Servo Rail in regulation")
C_RAIL = ip.val("CBULK") * (1 - ip.C_BULK_TOL)  # REQ-IP bulk capacitor at its low tolerance

# ---------------------------------------------------------------- loads: name -> (board, rating A, worst A, typical A)
# worst = highest sustained input current the protection allows; typical = a full imaging rig (assumptions)
TYP = {
    "Camera Base": assume(2.0, "A", "typical rig: cooled camera at full TEC"),
    "PO3 Base 1": assume(1.5, "A", "typical rig: mount tracking with some slewing"),
    "PO3 Base 2": assume(1.0, "A", "typical rig: guide camera, filter wheel"),
    "PO6 Ext": assume(3.0, "A", "typical rig: mini PC"),
    "Dew": assume(0.6, "A", "typical rig: 1 A strap at 60 % duty, per channel"),
}


def servo_in(vs):
    return V_SERVO_MAX * I_SERVO_PEAK / (ETA_BUCK * vs)


def logic_in(i_3v3, vs):
    return 3.3 * i_3v3 / (ETA_LOGIC * vs)


def loads():
    """name -> (board, rating, worst sustained, typical), all input currents in A."""
    out = {
        "Camera Base": ("Base", I_CAM, I_CAM * SLOW_TRIP, TYP["Camera Base"]),
        "PO3 Base 1": ("Base", I_PO3, I_PO3 * SLOW_TRIP, TYP["PO3 Base 1"]),
        "PO3 Base 2": ("Base", I_PO3, I_PO3 * SLOW_TRIP, TYP["PO3 Base 2"]),
        "Dew 1": ("Base", I_DEW, I_DEW * SLOW_TRIP, TYP["Dew"]),
        "Dew 2": ("Base", I_DEW, I_DEW * SLOW_TRIP, TYP["Dew"]),
        "Steppers Base": ("Base", I_EFUSE_STEP_BASE_MIN, I_STEP_BASE, 2 * I_STEP_HOLD),
        "Servo Rail": ("Base", servo_in(VS_MIN), servo_in(VS_MIN), I_SERVO_IDLE * 5 / VS_MIN),
        "Light Output": ("Base", I_LIGHT, I_LIGHT, 0.0),
        "Fan": ("Base", I_FAN, I_FAN, I_FAN_TYP),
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


input_path_loss = ip.input_path_loss  # ideal-diode FET at its regulation drop, shunt, hot-swap FET


def switch_loss(i, pwm=False):
    p = i ** 2 * po.RDS_150
    return p + (po.E_ON + po.E_OFF) * po.F_PWM if pwm and i > 0 else p


def thermal_case():
    """Base Unit heat with the input at its sustained limit (the firmware latch). Fixed loads first, then the switched channels
    fill the rest of the latch current in rating order, each up to its worst sustained current. The motors hold (#34 thermal
    design case). The Light Output is off: flats are not taken with the input at its limit (#29 decision 2026-10-25). The fan
    runs at its rating; its own heat is outside the box (#83), and the box gets no cooling credit for it."""
    parts = {
        "input path": input_path_loss(I_IN_LATCH),
        "logic buck + 3.3 V loads": P_LOGIC_BUCK + 3.3 * I_3V3_MAX,
        "Servo Rail idle": 0.1,  # buck at tens of mA; the 1.4 W peak lasts seconds (#35)
        "2 TMC2226 holding": 2 * P_TMC_HOLD,
        "fan eFuse at the fan rating": I_FAN ** 2 * fn.st.RON_EF,
    }
    left = I_IN_LATCH - logic_in(I_3V3_MAX, VS_MIN) - 2 * I_STEP_HOLD - I_FAN
    for name, pwm in (("Camera Base", False), ("PO3 Base 1", False), ("PO3 Base 2", False),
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
        "fan eFuse": I_FAN_TYP ** 2 * fn.st.RON_EF,
    }
    for name in ("Camera Base", "PO3 Base 1", "PO3 Base 2", "Dew 1", "Dew 2"):
        parts[f"switch {name}"] = switch_loss(ld[name][3], pwm=name.startswith("Dew"))
    return parts


def checks():
    out = []

    # PB-02: a typical rig stays below the input warning level
    out.append(at_most("PB-02", "typical rig input current", total("typical"), I_IN_WARN, "A"))
    # PB-03: trip ordering on the input
    out.append(at_most("PB-03", "firmware latch below the LM5069 minimum trip", I_IN_LATCH, I_HW_TRIP_MIN, "A"))

    # PB-04: input path parts at the sustained limit, SCH-ELE-01 derating
    out.append(at_most("PB-04", f"shunt power / rating at {I_IN_LATCH:g} A", I_IN_LATCH ** 2 * R_SHUNT / P_SHUNT_RATED, 0.5, ""))
    out.append(at_most("PB-04", "FET VDS: TVS clamp / rating", V_TVS / V_FET, 0.8, ""))

    # PB-05: board-to-board link
    i_ext = total("worst", "Ext")
    out.append(at_most("PB-05", "link current per 12 V contact / rating",
                       i_ext / LINK_PINS_12V * LINK_IMBALANCE / I_CONTACT, 0.8, "",
                       f"Extension worst sustained {i_ext:.1f} A"))

    # PB-06: branch limits sit above the branch's own worst draw
    for name, worst, trip in (("Base motor eFuse", I_STEP_BASE, I_EFUSE_STEP_BASE_MIN),
                              ("Extension motor eFuse", I_STEP_EXT, I_EFUSE_STEP_EXT_MIN),
                              ("Light eFuse", I_LIGHT, I_EFUSE_LIGHT_MIN),
                              ("Fan eFuse", I_FAN, I_EFUSE_FAN_MIN)):
        out.append(at_least("PB-06", f"{name} minimum trip / worst draw", trip / worst, 1.1, ""))

    # PB-07: logic supply
    out.append(at_most("PB-07", "3.3 V worst load / buck capacity", I_3V3_MAX / I_3V3_CAP, 0.8, ""))
    i_vbus = lp.vbus_current(I_3V3_MAX)  # USB path through the PTC and the P-FET, VBUS at 4.40 V
    out.append(at_most("PB-07", "USB-only VBUS current (worst 3.3 V load)", i_vbus, USB_BUDGET, "A"))

    # PB-08: Base Unit heat in the 1455L1201
    for name, case in (("typical rig", typical_heat()), (f"{I_IN_LATCH:g} A thermal design case", thermal_case())):
        p_box = sum(case.values())
        t_air = T_OUTDOOR + p_box * RTH_BOX + DT_AIR
        out.append(at_most("PB-08", f"inside air, {name}", t_air, TA_MAX, "°C", f"P = {p_box:.2f} W into the 1455L1201"))

    # PB-09: hard short on an output, until the BTS7008 overload trip (ADR 0007)
    t_rise = I_SC_PEAK * L_CABLE / VS_MIN
    q = 0.5 * (I_SC_PEAK - I_HW_TRIP_MIN) * t_rise
    c_min = q / (VS_MIN - V_RAIL_MIN)
    out.append(at_most("PB-09", "rail bulk capacitance needed during a hard short", c_min, C_RAIL, "F",
                       f"{t_rise * 1e6:.0f} µs to {I_SC_PEAK:g} A; the LM5069 carries {I_HW_TRIP_MIN:g} A"))
    return out


# a check that fails on purpose until the named open point is decided (the test expects it to fail)
OPEN = {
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
    p_case = sum(thermal_case().values())
    lines += [f"With the fan running, estimate only (RTH {RTH_BOX_FAN:g} K/W assumed, not a check): inside air "
              f"{T_OUTDOOR + p_case * RTH_BOX_FAN + DT_AIR:.1f} °C in the thermal design case.", ""]
    lines += ["| Req | Check | Value | Limit | Result | Note |", "|---|---|---|---|---|---|"]
    lines += [c.line() + (" OPEN" if c.name in OPEN else "") for c in checks()]
    lines += ["", "Assumptions still open:"]
    lines += [f"- {p:g} {p.unit}: {p.src[len('ASSUMPTION '):]}" for p in Param.registry[FIRST:]
              if p.src.startswith("ASSUMPTION")]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
