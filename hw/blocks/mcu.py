"""MCU sheet (REQ-MCU): the STM32G0B1RCT6 and what sits directly around it, one instance on the Base Unit.

Parts and values are DESIGN in hw/calc/mcu.py (CODES below must match it), part data from hw/parts.toml. Pins and nets
come from hw/pins/mcu_pins.json (generated from fw/pinmap/UpBox.ioc, ADR 0009): every pin net becomes a hierarchical
label at the end of a short stub. Topology: DS13560 Figure 15 p65 (supplies), Figure 20 p84 (HSE), Figure 27 p100
(NRST); REQ-MCU. Layout: the MCU in the middle, VDD/VREF+ filters above it, the HSE crystal at the top left; the
pull resistors on shared nets sit below the MCU and join their nets by local labels."""
import json
import textwrap
import pathlib
import tomllib

from schgen import Page

HW = pathlib.Path(__file__).resolve().parent.parent
with open(HW / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]
PINS = json.loads((HW / "pins" / "mcu_pins.json").read_text(encoding="utf-8"))["pins"]

R0402, C0402, C0603 = ("Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric",
                       "Capacitor_SMD:C_0603_1608Metric")
L0603 = "Inductor_SMD:L_0603_1608Metric"
FB_TXT = {"Reference": (4, -0.8, "left"), "Value": (4, 0.8, "left")}

# role -> LCSC, as in DESIGN of hw/calc/mcu.py
CODES = {"U1": "C3034735", "FBVDD": "C1002", "CVDD1": "C19666", "CVDD2": "C1525", "CVBAT": "C1525",
         "FBREF": "C1002", "CREF1": "C52923", "CREF2": "C1525", "Y1": "C2682775", "CX1": "C1569", "CX2": "C1569", "REXT": "C17168",
         "CNRST": "C1525", "RBOOT": "C25744", "RSCL": "C25879", "RSDA": "C25879",
         "RDENPD": "C25741", "RUART": "C11702", "RUARTPU": "C25900"}

# pin number -> handled by its own circuit below, not by a plain stub
SPECIAL = {7: "VREF+", 10: "PF0", 11: "PF1", 55: "PD5"}
BIDIR = ("I2C", "USB", "SYS_SW", "USART", "GPIO_Analog")

FUNCTION = """The STM32G0B1 controller and the parts it needs to run: supply filtering, clock, reset, boot and the shared pull-ups.

NORMAL OPERATION
- Runs from +3V3 through a ferrite, with the decoupling DS13560 shows. VREF+ is filtered and also feeds the Dew Probes (VREF_PROBE).
- An 8 MHz crystal gives the clock, starting reliably down to −20 °C.
- Boots from flash. A firmware update starts from the Host's command, which enters the ROM bootloader; SWD on the 3-pin header stays available.
- NRST also resets the I/O expander, so every MCU reset puts all switched loads off.
- Holds the internal I²C pull-ups (EEPROM, I/O expander, INA226), the TMC2209 UART pull-up and series resistor, and the DEN pull-down.

FAULTS AND HOW THE BLOCK REACTS
- In reset: DEN is held low, so no current-sense output is driven, and every expander line returns to an input.
- A Power Output fault drives current into the IS pins; it stays within the pin limits.

SECOND SOURCES
- STM32G0B1RET6 is a drop-in; STM32G0B0RET6 fits the same footprint unchanged."""


def shape(pin):
    """Sheet-pin direction of a pin-map net, from the MCU's side (SCH-HIE-06)."""
    sig = pin["signal"] or ""
    if sig.startswith(BIDIR):
        return "bidirectional"
    if sig.startswith(("GPXTI", "ADC")):
        return "input"
    return "output"   # GPIO_Output, timer channels, DAC


def lcsc(code):
    return {"MPN": PARTS[code]["mpn"], "LCSC": code}


def labels():
    """(name, shape) of every hierarchical label on the sheet."""
    out = [(p["net"], shape(p)) for p in PINS if p["net"]]
    return out + [("NRST", "bidirectional"), ("VREF_PROBE", "output")]


def note():
    names = {s: sorted(n for n, sh in labels() if sh == s) for s in ("input", "output", "bidirectional")}
    iface = (f'{", ".join(names["input"])} (in); {", ".join(names["output"])} (out); '
             f'{", ".join(names["bidirectional"])} (bidir); +3V3, GND (system rails)')
    iface = "\n  ".join(textwrap.wrap(iface, 190))   # indented lines continue the heading
    return f"""MCU
Purpose: STM32G0B1RCT6 controller (G0B1RET6 drop-in, G0B0RET6 second source, ADR 0010) with supply filters, 8 MHz HSE, NRST, a pull-down on PA14-BOOT0 (boot from flash; the firmware enters the ROM bootloader on the host's update command, #102), internal I2C pull-ups, DEN_BASE pull-down and the TMC UART series and pull-up resistors; the VREF+ node is exported as VREF_PROBE for the Dew Probes. Pins from hw/pins/mcu_pins.json (fw/pinmap/UpBox.ioc).
Requirements: MC-01, MC-02, MC-03, MC-04, MC-05, MC-06, MC-07, MC-09, MC-10, MC-11, MC-12, MC-13, MC-14, MC-15 (docs/requirements/REQ-MCU-controller.md)
Status: REVIEW
Interface: {iface}
Key refs: DS13560 Fig 15 p65, Fig 20 p84, Fig 27 p100; values and checks hw/calc/mcu.py; deviations in REQ-MCU (approved on PR #57)
Package exceptions: L1, L2 (0603 ferrites), C1 (4.7 µF 0603, DS13560 Fig 15)
Open: PA2 is LIGHT_VSENSE (the pin 3 voltage of the Flat Panel, ADR 0013), an analog input on a bootloader USART2_TX probe pin (the divider on the Light Output sheet takes a bootloader drive); PC1 is unused since ADR 0013; IS and IN bias resistors sit on the Power Output and stepper sheets, the FAN_PWM and FAN_TACH pull-ups on the Fan Output sheet."""


def build():
    p = Page("MCU", "mcu", paper="A3")
    p.note(note(), (12, 10), (300, 22))
    pwr, flg = iter(range(1, 99)), iter(range(1, 99))

    def rail(lib, value, at):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, txt="lib")

    def gnd(at):
        rail("GND", "GND", at)

    def part(lib, ref, role, val, at, rot=0, fp=None, **kw):
        return p.part(lib, ref, val, at, rot, fp, Role=role, **lcsc(CODES[role]), **kw)

    def res(ref, role, val, at, rot=0, **kw):
        return part("Device:R", ref, role, val, at, rot, R0402, **kw)

    def cap(ref, role, val, at, fp=C0402, **kw):
        return part("Device:C", ref, role, val, at, 0, fp, **kw)

    cx, cy = 150, 110
    u = part("MCU_ST_STM32G0:STM32G0B1RCTx", "U1", "U1", "STM32G0B1RCT6", (cx, cy), 0,
             "Package_QFP:LQFP-64_10x10mm_P0.5mm", txt={"Reference": (3, 40, "left"), "Value": (3, 41.5, "left")})

    # ---------------------------------------------------------------- pin stubs to hierarchical labels
    for pin in PINS:
        n, a = pin["number"], u.pin(pin["number"])
        if pin["type"] != "I/O" or n in SPECIAL:
            continue
        left = a[0] < cx
        net = pin["net"] or ("NRST" if n == 12 else None)
        if net is None:
            p.nc(a)
            continue
        end = (108 if left else 192, a[1])
        p.wire(a, end)
        p.hlabel(net, end, "bidirectional" if net == "NRST" else shape(pin), 180 if left else 0)

    # PD5: 1 kΩ in series to the TMC_UART bus (MC-15)
    a = u.pin(55)
    ruart = res("R6", "RUART", "1k", (118, a[1]), 90, txt={"Reference": (0, -1.6, None), "Value": (0, 1.6, None)})
    p.wire(a, ruart.pin(2))
    p.wire(ruart.pin(1), (108, a[1]))
    p.hlabel("TMC_UART", (108, a[1]), "bidirectional", 180)

    # ---------------------------------------------------------------- supplies: +3V3 -> VBAT; +3V3 -> FBVDD -> VDD -> FBREF -> VREF+
    vbat, vdd, vref = u.pin(6), u.pin(8), u.pin(7)
    p.wire(vbat, (vbat[0], 60), (vbat[0], 50), (170, 50), (194, 50))
    rail("+3V3", "+3V3", (170, 50))
    p.junction((170, 50))
    cvbat = cap("C3", "CVBAT", "100nF 16V X7R", (144, 63),
                txt={"Reference": (-2.5, -0.8, "right"), "Value": (-2.5, 0.8, "right")})
    p.wire((vbat[0], 60), cvbat.pin(1))
    p.junction((vbat[0], 60))
    gnd(cvbat.pin(2))

    fbvdd = part("Device:FerriteBead", "L1", "FBVDD", "600R@100MHz", (194, 53), 0, L0603, txt=FB_TXT)
    cvdd1 = cap("C1", "CVDD1", "4.7uF 16V X5R", (160, 61), C0603)
    cvdd2 = cap("C2", "CVDD2", "100nF 16V X7R", (176, 61))
    p.wire(vdd, (vdd[0], 58), cvdd1.pin(1), cvdd2.pin(1), (186, 58), (194, 58), (218, 58))
    p.wire(fbvdd.pin(2), (194, 58))
    for q in (cvdd1.pin(1), cvdd2.pin(1), (186, 58), (194, 58)):
        p.junction(q)
    for q in (cvdd1, cvdd2):
        gnd(q.pin(2))
    p.wire((186, 58), (186, 54))
    p.part("power:PWR_FLAG", f"#FLG{next(flg)}", "PWR_FLAG", (186, 54), txt="hide")   # VDD fed by the ferrite

    fbref = part("Device:FerriteBead", "L2", "FBREF", "600R@100MHz", (218, 52), 0, L0603, txt=FB_TXT)
    cref1 = cap("C4", "CREF1", "1uF 25V X5R", (130, 43))
    cref2 = cap("C5", "CREF2", "100nF 16V X7R", (148, 43))
    p.wire((218, 58), fbref.pin(2))
    p.wire(fbref.pin(1), (218, 40), cref2.pin(1), cref1.pin(1), (124, 40), (124, 50), (124, vref[1]), vref)
    p.wire((124, 50), (112, 50))                                 # VREF+ node to the Dew Probe pull-ups (REQ-SN)
    p.junction((124, 50))
    p.hlabel("VREF_PROBE", (112, 50), "output", 180)
    for q in (cref1, cref2):
        p.junction(q.pin(1))
        gnd(q.pin(2))

    # ---------------------------------------------------------------- HSE (Fig 20): Y1 on PF0/PF1, CX1/CX2 to GND,
    # REXT in series with OSC_OUT (AN2867 drive-level trim, fitted 0 Ω; MC-04)
    osc_in, osc_out = u.pin(10), u.pin(11)
    y1 = part("Device:Crystal_GND24", "Y1", "Y1", "8MHz 12pF", (100, 62), 0, "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
              txt={"Reference": (0, -4.2, None), "Value": (0, -5.8, None)})
    left_txt = {"Reference": (-2.5, -0.8, "right"), "Value": (-2.5, 0.8, "right")}
    cx1 = cap("C6", "CX1", "4.7pF 50V C0G", (94, 65), txt=left_txt)
    cx2 = cap("C7", "CX2", "4.7pF 50V C0G", (116, 65), txt=left_txt)
    rext = res("R2", "REXT", "0R", (85, 62), 90, txt={"Reference": (0, -3.4, None), "Value": (0, -1.8, None)})
    r_mcu, r_xtal = sorted((rext.pin(1), rext.pin(2)))
    p.wire(osc_in, (120, osc_in[1]), (120, 62), cx2.pin(1), y1.pin(3))
    p.wire(osc_out, (78, osc_out[1]), (78, 62), r_mcu)
    p.wire(r_xtal, cx1.pin(1), y1.pin(1))
    for q in (cx1, cx2):
        p.junction(q.pin(1))
        gnd(q.pin(2))
    gnd(y1.pin(2))                                               # case pins 2 and 4
    gnd(u.pin(9))

    # ---------------------------------------------------------------- shared-net parts, joined by local labels
    def pull(ref, role, val, x, net, up):
        """A pull resistor at column x below the MCU, its net by a local label on the left."""
        r = res(ref, role, val, (x, 175))
        top, bot = r.pin(1), r.pin(2)
        if up:
            rail("+3V3", "+3V3", top)
            p.wire(bot, (x - 8, bot[1]))
            p.label(net, (x - 8, bot[1]), 180)
        else:
            p.wire(top, (x - 8, top[1]))
            p.label(net, (x - 8, top[1]), 180)
            gnd(bot)
        return r

    pull("R3", "RSCL", "2.2k", 60, "I2C_INT_SCL", True)
    pull("R4", "RSDA", "2.2k", 90, "I2C_INT_SDA", True)
    pull("R7", "RUARTPU", "4.7k", 120, "TMC_UART", True)
    pull("R5", "RDENPD", "100k", 150, "DEN_BASE", False)
    pull("R1", "RBOOT", "10k", 180, "SWCLK", False)          # PA14-BOOT0 low: boot from flash

    cn = cap("C8", "CNRST", "100nF 16V X7R", (210, 175))
    p.wire(cn.pin(1), (202, cn.pin(1)[1]))
    p.label("NRST", (202, cn.pin(1)[1]), 180)
    gnd(cn.pin(2))
    p.sides(FUNCTION)
    return p
