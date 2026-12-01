"""Ambient Sensor sheet (REQ-SN): the switched, current-limited supply, I2C pull-ups and ESD array for the cabled
SHT40 probe head, on the Base Unit.

Parts and values are AMBIENT in hw/calc/sensors.py (CODES below must match it), part data from hw/parts.toml.
Topology: SHT4x datasheet Figure 1, SCH-ELE-05; REQ-SN. Layout: +3V3 -> AO3401A -> 100 Ω -> AMB_VDD along the top,
SDA and SCL left to right through the USBLC6 below it; the SCL pull-up takes AMB_VDD from a return loop underneath so
the two bus lines never cross."""
import pathlib
import tomllib

from schgen import Page

with open(pathlib.Path(__file__).resolve().parent.parent / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]

R0402, C0402 = "Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric"

NOTE = """Ambient Sensor
Purpose: supply, pull-ups and ESD for the cabled SHT40 Ambient Sensor (2.5 mm TRRS: Tip AMB_VDD, R1 AMB_SDA, R2 AMB_SCL, Sleeve GND): AO3401A switch off at reset (gate pull-up), 100 Ω current limit, 1 µF hold-up, 2.2 kΩ pull-ups after the limit, USBLC6-2SC6 on the bus, 100 Ω series resistors to the MCU. I2C3 at 100 kHz.
Requirements: SN-01, SN-02, SN-03, SN-04, SN-05, SN-06, SN-11, SN-12, SN-13 (docs/requirements/REQ-SN-sensors.md)
Status: REVIEW
Interface: AMB_PWR_EN_N (in); AMB_VDD (out); I2C_AMB_SDA, I2C_AMB_SCL, AMB_SDA, AMB_SCL (bidir); +3V3, GND (system rails)
Key refs: SHT4x datasheet Figure 1, Table 5; values and checks hw/calc/sensors.py; deviations in REQ-SN (approved on PR #62)
Package exceptions: R2 (RLIM 1206, jack short)
Bulk capacitors: C1 (CAMB, AMB_VDD hold-up)
Open: I2C_AMB_x and AMB_x are one net each (MCU side and jack side names); U1 next to the jack."""

# role -> LCSC, as in AMBIENT of hw/calc/sensors.py
CODES = {"QAMB": "C15127", "RGATE": "C25741", "RLIM": "C17901", "CAMB": "C52923", "RPSDA": "C25879",
         "RPSCL": "C25879", "UESD": "C7519", "RSSDA": "C25076", "RSSCL": "C25076"}

FUNCTION = """Connects the cabled SHT40 Ambient Sensor (temperature and humidity, for the dew point) over a 2.5 mm TRRS jack.

NORMAL OPERATION
- The MCU reads the sensor on its own I²C bus at 100 kHz, over up to 3 m of cable.
- AMB_PWR_EN_N switches the sensor's supply through a current-limit resistor. The supply is off while the expander is in reset.
- The sensor gets at least 1.5 × its minimum supply at the far end of the cable, heater on.
- The dew point is within ±1 °C at 50–95 %RH and −20 to +30 °C.

FAULTS AND HOW THE BLOCK REACTS
- Short at the jack: the resistor limits the current, within its rating and within the USB-only budget.
- Sensor unpowered: no sensor pin is driven more than 0.3 V above its own supply.
- ESD on the bus lines at the jack."""


def lcsc(code):
    return {"MPN": PARTS[code]["mpn"], "LCSC": code}


def build():
    p = Page("Ambient Sensor", "ambient_sensor", paper="A3")
    p.note(NOTE, (12, 10), (300, 18))
    pwr = iter(range(1, 99))

    def rail(lib, value, at):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, txt="lib")

    def gnd(at):
        rail("GND", "GND", at)

    def part(lib, ref, role, val, at, rot=0, fp=None, **kw):
        return p.part(lib, ref, val, at, rot, fp, Role=role, **lcsc(CODES[role]), **kw)

    def res(ref, role, val, at, rot=0, fp=R0402, **kw):
        return part("Device:R", ref, role, val, at, rot, fp, **kw)

    y, ysda, yscl, yret = 60, 80, 82, 94

    # ---------------------------------------------------------------- supply: +3V3 -> QAMB -> RLIM -> AMB_VDD
    q = part("Transistor_FET:AO3401A", "Q1", "QAMB", "AO3401A", (50, y + 2), 90, "Package_TO_SOT_SMD:SOT-23",
             mirror="y", txt={"Reference": (3, 4, "right"), "Value": (3, 5.5, "right")})  # mirrored: shows left-aligned
    rgate = res("R1", "RGATE", "100k", (40, y + 7))
    rlim = res("R2", "RLIM", "100R", (64, y), 90, "Resistor_SMD:R_1206_3216Metric",
               txt={"Reference": (0, -2.4, None), "Value": (0, 2.4, None)})
    camb = part("Device:C", "C1", "CAMB", "1uF 25V X5R", (74, y + 3), 0, C0402)
    rail("+3V3", "+3V3", (30, y))
    p.wire((30, y), (rgate.pin(1)[0], y), q.pin(2))              # source on +3V3
    p.wire((rgate.pin(1)[0], y), rgate.pin(1))
    p.junction((rgate.pin(1)[0], y))
    p.hlabel("AMB_PWR_EN_N", (20, y + 10), "input", 180)
    p.wire((20, y + 10), rgate.pin(2), (q.pin(1)[0], y + 10), q.pin(1))
    p.junction(rgate.pin(2))
    p.wire(q.pin(3), rlim.pin(1))                                 # drain to the current limit
    p.wire(rlim.pin(2), camb.pin(1), (90, y), (110, y), (160, y), (170, y))
    for pt in (camb.pin(1), (90, y), (110, y), (160, y)):
        p.junction(pt)
    gnd(camb.pin(2))
    p.hlabel("AMB_VDD", (170, y), "output", 0)

    # ---------------------------------------------------------------- bus: MCU side left, jack side right, ESD in line
    u = part("Power_Protection:USBLC6-2SC6", "U1", "UESD", "USBLC6-2SC6", (110, ysda), 0,
             "Package_TO_SOT_SMD:SOT-23-6", txt={"Reference": (5, 4, "left"), "Value": (5, 5.5, "left")})
    p.wire((110, y), u.pin(5))
    gnd(u.pin(2))
    rsda = res("R3", "RPSDA", "2.2k", (90, ysda - 3))
    rscl = res("R4", "RPSCL", "2.2k", (96, yscl + 3))
    p.wire((90, y), rsda.pin(1))
    for pin_l, pin_r, mcu, jack, yy in ((1, 6, "I2C_AMB_SDA", "AMB_SDA", ysda), (3, 4, "I2C_AMB_SCL", "AMB_SCL", yscl)):
        p.hlabel(mcu, (20, yy), "bidirectional", 180)
        mid = rsda.pin(2) if yy == ysda else rscl.pin(1)
        # series resistor between the clamp and the MCU pin (review 2026-11-29, 1.4): takes the clamp's residual
        sda = yy == ysda
        rs = res("R5" if sda else "R6", "RSSDA" if sda else "RSSCL", "100R", (36 if sda else 60, yy), 90,
                 txt={"Reference": (0, -4.4, None), "Value": (0, -2.4, None)} if sda else
                     {"Reference": (0, 2.4, None), "Value": (0, 4.4, None)})
        p.wire((20, yy), rs.pin(1))
        p.wire(rs.pin(2), mid, u.pin(pin_l))
        p.junction(mid)
        p.wire(u.pin(pin_r), (140, yy))
        p.hlabel(jack, (140, yy), "bidirectional", 0)
    p.wire((160, y), (160, yret), (96, yret), rscl.pin(2))      # AMB_VDD loop under the bus for the SCL pull-up
    p.sides(FUNCTION)
    return p
