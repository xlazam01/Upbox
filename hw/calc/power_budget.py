"""v1 power budget (REQ-PB): load currents, input and link currents, losses and box heat.

Run `python hw/calc/power_budget.py` for the report; the tests assert every check. Load currents are taken at 12 V
for resistive loads; converter loads (Servo Rail, Light Output constant current, logic) are taken at VS min, where
they draw the most input current."""
import json
import math
import os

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
I_HOST = decided(5, "A", "#30 decision 2026-10-25: Base Unit 5 A output (ADR 0007 amended); the Host output since #125")
I_PO3 = decided(3, "A", "#5 / ADR 0007: 3 A Power Output, two on the Base Unit")
I_DEW = decided(1.5, "A", "#30 decision 2026-10-25 (ADR 0007 amended): Dew Channel rated 1.5 A for RCA jacks")

# ---------------------------------------------------------------- motors (#34)
I_STEP_BASE, I_STEP_EXT = st.I_DRAW_BASE, st.I_DRAW_EXT  # #34 worst-case branch draws, via REQ-ST
I_EFUSE_STEP_BASE_MIN = st.ilim("Base")[0]  # REQ-ST: RILM 750 Ω, datasheet row
I_EFUSE_STEP_EXT_MIN = st.ilim("Ext")[0]  # REQ-ST: RILM 1.65 kΩ, datasheet row
I_STEP_HOLD = assume(0.15, "A", "12 V draw of one holding stepper, estimated at IHOLD ~30 % of 0.8 A; bring-up measures it "
                     "at the 0.33 A hold cap (REQ-PB open point 10)")
P_TMC_HOLD = st.tmc_loss(st.I_HOLD_CAP)  # REQ-ST ST-13: holding at the 0.33 A hold cap (#149, STRICT2-02)
P_TMC_RUN = st.tmc_loss(st.I_RUN_MAX)  # REQ-ST ST-03 (#127, STRICT-05): moving at the 1.1 A run current cap
P_RSENSE_RUN = 2 * st.I_RUN_MAX ** 2 * st.cval("RSA")  # REQ-ST ST-04: both sense resistors of one channel at the cap
T_MOVE = decided(180, "s", "#127 (MartinLaza, 2026-10-28): firmware moves one Base Unit motor at a time at the run current "
                 "cap, at most 3 min per move; moves happen while imaging, so the moving case starts from the typical rig")
TA_ACCEPT = decided(50.5, "°C", "#149 (MartinLaza, 2026-10-28, review B3 / STRICT2-02): with holding at the 0.33 A cap the "
                    "thermal design case and the moving case may run up to 0.5 K over the 50 °C TA_MAX (accepted risk)")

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
C_BOX = assume(200, "J/K", "heat capacity of the 1455L1201 extrusion (~150 g aluminium), the board and its parts; estimate "
               "150-300 J/K, the bring-up measurement of the box time constant replaces it")
DT_AIR = assume(5, "K", "inside air above the extrusion wall; #80: parts sink into board copper only, so all heat crosses the inside air; the bring-up measurement confirms it (fan fallback #83)")
T_OUTDOOR = assume(35, "°C", "highest outdoor ambient for observing; until the system requirements fix it")

# ---------------------------------------------------------------- PCB copper of the 12 V spine (#111, #121)
RHO_CU_20 = decided(1.7241e-8, "Ω·m", "#111: annealed copper at 20 °C, IEC 60028 (1/58 Ω·mm²/m)")
ALPHA_CU = decided(0.00393, "1/K", "#111: annealed copper temperature coefficient at 20 °C, IEC 60028")
T_CU = decided(60, "°C", "#111: spine copper taken at 60 °C, 10 K above the 50 °C inside air")
T_OZ = decided(35e-6, "m", "#105: JLC 4-layer 1 oz outer / 0.5 oz inner; 1 oz finished copper ~35 µm")
SPINE = decided(60, "oz·mm", "#111: spine cross-section Σ(width × oz) on L1+L3+L4, J1 → bulk → output switches")
P_SPINE_MAX = decided(0.14, "W", "#111, raised from 0.10 W on #177 by MartinLaza: the layer-change vias at the SMD ends; PB-08 still passes")
DT_EXT_MARGIN = decided(0.2, "K", "#111: the J14 branch keeps the Extension heat case 0.2 K below the inside-air limit")
# The board check (pcbgen --check, #115) samples the spine's copper and reports each segment as the length of a
# 60 oz·mm spine with the same resistance; these lengths are that figure, so spine_r(length, SPINE) is the board's.
BOARD_SPINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "base_unit", "out", "spine.json")


def board_spine(role):
    """A spine length (m) as the Base Unit's `pcbgen --check` last wrote it to the committed out/spine.json, so the
    budget never runs on a hand-copied figure."""
    with open(BOARD_SPINE, encoding="utf-8") as f:
        d = json.load(f)
    return d["roles_mm"][role] * 1e-3


L_SPINE_IN = decided(board_spine("in"), "m", "#115: board, J1 → input protection → bulk, as length at 60 oz·mm, layer-change vias included (pcbgen --check → hw/base_unit/out/spine.json)")
L_SPINE_OUT = assume(40e-3, "m", "spine bulk → the back-edge output switches; until the switch row is placed (#116)")
L_SPINE_LINK = decided(board_spine("link"), "m", "#115: board, CBULK → J14 on the L3 plane (about 10 oz·mm over 47 mm), as length at 60 oz·mm, layer-change vias included (pcbgen --check → hw/base_unit/out/spine.json)")


def spine_r(length, oz_mm):
    """Resistance of a spine segment: copper at T_CU, cross-section Σ(width × oz) in oz·mm."""
    return RHO_CU_20 * (1 + ALPHA_CU * (T_CU - 20)) * length / (oz_mm * T_OZ * 1e-3)


# ---------------------------------------------------------------- hard short on an output (ADR 0007)
I_SC_PEAK = po.ds(95, "A", po.S08, "Rev 1.11 p40 Table 17 P_8.7.21.1 IL(OVL0) max at -40 °C")
L_CABLE = assume(2e-6, "H", "2 m output cable loop, ~1 µH/m; sets dI/dt in a hard short")
V_RAIL_MIN = assume(9.0, "V", "lowest rail during a short that keeps the 7.4 V Servo Rail in regulation")
C_RAIL = ip.val("CBULK") * (1 - ip.C_BULK_TOL)  # REQ-IP bulk capacitor at its low tolerance

# ---------------------------------------------------------------- loads: name -> (board, rating A, worst A, typical A)
# worst = highest sustained input current the protection allows; typical = a full imaging rig (assumptions)
TYP = {
    "Host Base": assume(3.0, "A", "typical rig: mini PC as the Host (#125)"),
    "PO3 Base 1": assume(2.0, "A", "typical rig: cooled camera at full TEC (#125)"),
    "PO3 Base 2": assume(1.5, "A", "typical rig: mount tracking with some slewing"),
    "PO6 Ext": assume(1.0, "A", "typical rig: guide camera, filter wheel"),
    "Dew": assume(0.6, "A", "typical rig: 1 A strap at 60 % duty, per channel"),
}


def servo_in(vs):
    return V_SERVO_MAX * I_SERVO_PEAK / (ETA_BUCK * vs)


def logic_in(i_3v3, vs):
    return 3.3 * i_3v3 / (ETA_LOGIC * vs)


def loads():
    """name -> (board, rating, worst sustained, typical), all input currents in A."""
    out = {
        "Host Base": ("Base", I_HOST, I_HOST * SLOW_TRIP, TYP["Host Base"]),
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
        "2 TMC2209 holding": 2 * P_TMC_HOLD,
        "fan eFuse at the fan rating": I_FAN ** 2 * fn.st.RON_EF,
    }
    left = I_IN_LATCH - fixed_base_in()
    switched = 0.0
    for name, pwm in (("Host Base", False), ("PO3 Base 1", False), ("PO3 Base 2", False),
                      ("Dew 1", True), ("Dew 2", True)):
        i = min(loads()[name][2], max(left, 0.0))
        left -= i
        switched += i
        parts[f"switch {name} at {i:.2f} A"] = switch_loss(i, pwm)
    parts.update(spine_loss(I_IN_LATCH, switched, 0.0))
    return parts


def move_power():
    """Extra box heat while one Base Unit motor moves at the 1.1 A run current cap (#127): its driver at the ST-03 loss and
    its two sense resistors at the cap instead of holding; the other motor holds. The switched channels keep their current;
    a moving motor draws more, which only takes current (and heat) from them."""
    return P_TMC_RUN + P_RSENSE_RUN - P_TMC_HOLD


def inside_air(p_box):
    return T_OUTDOOR + p_box * RTH_BOX + DT_AIR


def move_rise(t):
    """Inside-air rise after one motor has moved for t seconds, from the steady state (box as one lumped RC)."""
    return move_power() * RTH_BOX * (1 - math.exp(-t / (RTH_BOX * C_BOX)))


def move_time_max(p_base):
    """Longest move at the cap before the inside air reaches TA_ACCEPT (#149), from the steady state at p_base."""
    k = (TA_ACCEPT - inside_air(p_base)) / (move_power() * RTH_BOX)
    return float("inf") if k >= 1 else -RTH_BOX * C_BOX * math.log(1 - k) if k > 0 else 0.0


def move_rest_min():
    """Shortest rest after each T_MOVE move, so that back-to-back moves from the typical rig stay at TA_ACCEPT (#149): the
    periodic steady state peaks at P R (1 - e^-a) / (1 - e^-(a+b)), a and b the move and rest over the time constant."""
    tau = RTH_BOX * C_BOX
    k = (TA_ACCEPT - inside_air(sum(typical_heat().values()))) / (move_power() * RTH_BOX)
    x = (1 - math.exp(-T_MOVE / tau)) / k
    return float("inf") if x >= 1 else -tau * math.log(1 - x) - T_MOVE


def fixed_base_in():
    """Input current of the Base Unit loads that run in every heat case: 3.3 V at its maximum, both motors holding, the fan."""
    return logic_in(I_3V3_MAX, VS_MIN) + 2 * I_STEP_HOLD + I_FAN


def spine_loss(i_in, i_out, i_link):
    """Copper loss of the 12 V spine (#111): J1 → bulk at the input current, bulk → output switches at their sum,
    bulk → J14 at the Extension Module's current."""
    return {
        f"spine J1 → bulk at {i_in:.2f} A": i_in ** 2 * spine_r(L_SPINE_IN, SPINE),
        f"spine bulk → output switches at {i_out:.2f} A": i_out ** 2 * spine_r(L_SPINE_OUT, SPINE),
        f"spine bulk → J14 at {i_link:.2f} A": i_link ** 2 * spine_r(L_SPINE_LINK, SPINE),
    }


def is_spine(name):
    return name.startswith("spine ")


def extension_case():
    """Base Unit heat with the input at its latch and the Extension Module taking all it can through the link (#111): the
    fixed Base Unit loads as in the thermal design case, the Base Unit's switched channels off, the Extension Module at
    its worst sustained current or the rest of the latch, whichever is less."""
    i_link = min(total("worst", "Ext"), I_IN_LATCH - fixed_base_in())
    parts = {
        "input path": input_path_loss(I_IN_LATCH),
        "logic buck + 3.3 V loads": P_LOGIC_BUCK + 3.3 * I_3V3_MAX,
        "Servo Rail idle": 0.1,
        "2 TMC2209 holding": 2 * P_TMC_HOLD,
        "fan eFuse at the fan rating": I_FAN ** 2 * fn.st.RON_EF,
    }
    parts.update(spine_loss(I_IN_LATCH, 0.0, i_link))
    return parts, i_link


def link_branch_max():
    """Longest J14 branch, as length (m) at 60 oz·mm, that keeps the Extension heat case DT_EXT_MARGIN below the
    limit."""
    parts, i_link = extension_case()
    rest = sum(p for n, p in parts.items() if not n.startswith("spine bulk → J14"))
    p_room = (TA_MAX - DT_EXT_MARGIN - T_OUTDOOR - DT_AIR) / RTH_BOX - rest
    if p_room <= 0:
        return 0.0
    return p_room / (i_link ** 2 * spine_r(1.0, SPINE))


def typical_heat():
    """Base Unit heat for the typical rig while imaging: Light Output off, motors holding."""
    ld = loads()
    parts = {
        "input path": input_path_loss(total("typical")),
        "logic buck + 3.3 V loads": P_LOGIC_BUCK + 3.3 * I_3V3_TYP,
        "Servo Rail idle": 0.1,
        "2 TMC2209 holding": 2 * P_TMC_HOLD,
        "fan eFuse": I_FAN_TYP ** 2 * fn.st.RON_EF,
    }
    switched = 0.0
    for name in ("Host Base", "PO3 Base 1", "PO3 Base 2", "Dew 1", "Dew 2"):
        parts[f"switch {name}"] = switch_loss(ld[name][3], pwm=name.startswith("Dew"))
        switched += ld[name][3]
    parts.update(spine_loss(total("typical"), switched, total("typical", "Ext")))
    return parts


def checks():
    out = []

    # PB-02: a typical rig stays below the input warning level
    out.append(at_most("PB-02", "typical rig input current", total("typical"), I_IN_WARN, "A"))
    # PB-03: trip ordering on the input
    out.append(at_most("PB-03", "firmware latch below the LM5069 minimum trip", I_IN_LATCH, I_HW_TRIP_MIN, "A"))

    # PB-04: input path parts at the sustained limit, SCH-ELE-01 derating
    out.append(at_most("PB-04", f"shunt power / rating at {I_IN_LATCH:g} A", I_IN_LATCH ** 2 * R_SHUNT / P_SHUNT_RATED, 0.5, ""))
    out.append(at_most("PB-04", "QRP / QOV VDS: input TVS (SMCJ20CA) clamp / rating", ip.VC_IN / V_FET, ip.K_TRANSIENT, "",
                       "approved transient exception (#123); the same check as IP-11 (#151, STRICT2-13)"))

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
    for name, case, limit in (("typical rig", typical_heat(), TA_MAX),
                              (f"{I_IN_LATCH:g} A thermal design case", thermal_case(), TA_ACCEPT)):
        p_box = sum(case.values())
        t_air = T_OUTDOOR + p_box * RTH_BOX + DT_AIR
        note = f"P = {p_box:.2f} W into the 1455L1201" + (", accepted over 50 °C (#149)" if limit > TA_MAX else "")
        out.append(at_most("PB-08", f"inside air, {name}", t_air, limit, "°C", note))
    p_typ = sum(typical_heat().values())
    out.append(at_most("PB-08", f"inside air, one motor moving {T_MOVE / 60:g} min at the {st.I_RUN_MAX:g} A cap, typical rig",
                       inside_air(p_typ) + move_rise(T_MOVE), TA_ACCEPT, "°C",
                       f"+{move_power():.2f} W from {inside_air(p_typ):.2f} °C, box {C_BOX:g} J/K (τ {RTH_BOX * C_BOX / 60:.0f} min), "
                       f"accepted over 50 °C (#149)"))
    ext, i_link = extension_case()
    p_box = sum(ext.values())
    out.append(at_most("PB-08", "inside air, Extension heat case", T_OUTDOOR + p_box * RTH_BOX + DT_AIR,
                       TA_MAX - DT_EXT_MARGIN, "°C",
                       f"P = {p_box:.2f} W, {i_link:.2f} A to the Extension Module, limit {DT_EXT_MARGIN:g} K under {TA_MAX:g} °C"))

    # PB-09: hard short on an output, until the BTS7008 overload trip (ADR 0007)
    t_rise = I_SC_PEAK * L_CABLE / VS_MIN
    q = 0.5 * (I_SC_PEAK - I_HW_TRIP_MIN) * t_rise
    c_min = q / (VS_MIN - V_RAIL_MIN)
    out.append(at_most("PB-09", "rail bulk capacitance needed during a hard short", c_min, C_RAIL, "F",
                       f"{t_rise * 1e6:.0f} µs to {I_SC_PEAK:g} A; the LM5069 carries {I_HW_TRIP_MIN:g} A"))

    # PB-10: spine copper loss in the thermal design case (#111)
    p_spine = sum(p for n, p in thermal_case().items() if is_spine(n))
    out.append(at_most("PB-10", "spine copper loss, thermal design case", p_spine, P_SPINE_MAX, "W",
                       f"{SPINE:g} oz·mm, copper at {T_CU:g} °C"))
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
    p_typ, p_case = sum(typical_heat().values()), sum(thermal_case().values())
    lines += [f"One motor moving at {st.I_RUN_MAX:g} A adds {move_power():.2f} W (driver {P_TMC_RUN:.2f} W, sense resistors "
              f"{P_RSENSE_RUN:.2f} W, less {P_TMC_HOLD:.2f} W holding); held for good it would give "
              f"{inside_air(p_typ + move_power()):.1f} °C from the typical rig. With the box at {C_BOX:g} J/K, a move may last "
              f"{move_time_max(p_typ):.0f} s from the typical rig ({move_time_max(p_typ) * 150 / C_BOX:.0f} s at 150 J/K) and "
              f"{move_time_max(p_case):.0f} s from the {I_IN_LATCH:g} A thermal design case. After each "
              f"{T_MOVE / 60:g} min move the motors rest at least {move_rest_min() / 60:.0f} min.", ""]
    ext, i_link = extension_case()
    lines += ["| Base Unit heat, Extension heat case | W |", "|---|---|"]
    lines += [f"| {n} | {p:.2f} |" for n, p in ext.items()]
    lines += [f"| **Total** | {sum(ext.values()):.2f} |", ""]
    lines += [f"J14 branch: the board's is **{L_SPINE_LINK * 1e3:.0f} mm** at {SPINE:g} oz·mm (pcbgen --check, #115); "
              f"up to **{link_branch_max() * 1e3:.0f} mm** keeps the Extension heat case {DT_EXT_MARGIN:g} K under "
              f"{TA_MAX:g} °C at {i_link:.2f} A. The board check (#109) also holds every spine section to the IPC-2221 "
              f"10 K floor.", ""]
    p_case = sum(thermal_case().values())
    lines += [f"With the fan running, estimate only (RTH {RTH_BOX_FAN:g} K/W assumed, not a check): inside air "
              f"{T_OUTDOOR + p_case * RTH_BOX_FAN + DT_AIR:.1f} °C in the thermal design case, "
              f"{T_OUTDOOR + (p_case + move_power()) * RTH_BOX_FAN + DT_AIR:.1f} °C with one motor moving at "
              f"{st.I_RUN_MAX:g} A for good.", ""]
    lines += ["| Req | Check | Value | Limit | Result | Note |", "|---|---|---|---|---|---|"]
    lines += [c.line() + (" OPEN" if c.name in OPEN else "") for c in checks()]
    lines += ["", "Assumptions still open:"]
    lines += [f"- {p:g} {p.unit}: {p.src[len('ASSUMPTION '):]}" for p in Param.registry[FIRST:]
              if p.src.startswith("ASSUMPTION")]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
