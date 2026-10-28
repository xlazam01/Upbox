"""Probe Head sheet (REQ-SN): the SHT40 on the break-off tab at the far end of the Ambient Sensor cable.

Parts and values are PROBE_HEAD in hw/calc/sensors.py (CODES below must match it), part data from hw/parts.toml.
Topology: SHT4x datasheet Figure 1 (no pull-ups on the head; the box has them)."""
import pathlib
import tomllib

from schgen import Page

with open(pathlib.Path(__file__).resolve().parent.parent / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]

NOTE = """Probe Head
Purpose: SHT40-AD1F (SHT40-AD1B second source) humidity and temperature sensor on the break-off tab, 100 nF at the chip; powered and pulled up from the Base Unit over the TRRS cable.
Requirements: SN-01, SN-02, SN-12, SN-13 (docs/requirements/REQ-SN-sensors.md)
Status: REVIEW
Interface: VDD, SCL (in); SDA (bidir); GND (system rail)
Key refs: SHT4x datasheet Figure 1; values and checks hw/calc/sensors.py
Open: VDD comes only from the cable, so it carries a PWR_FLAG here; the tab's own connector or pads are chosen with the probe PCB."""

CODES = {"U1": "C7461846", "C1": "C1525"}  # role -> LCSC, as in PROBE_HEAD of hw/calc/sensors.py

FUNCTION = """The sensor end of the Ambient Sensor cable: an SHT40 temperature and humidity sensor on a break-off tab.

NORMAL OPERATION
- Powered and pulled up from the Base Unit over the TRRS cable, with a 100 nF capacitor at the chip.
- The Base Unit reads it over I²C at 100 kHz.

NOT IN THIS BLOCK
- Supply switching, current limiting, pull-ups and ESD: Ambient Sensor sheet."""


def lcsc(code):
    return {"MPN": PARTS[code]["mpn"], "LCSC": code}


def build():
    p = Page("Probe Head", "probe_head")
    p.note(NOTE, (12, 10), (200, 14))
    u = p.part("Sensor_Humidity:SHT4x", "U1", "SHT40-AD1F", (100, 70), 0,
               "Sensor_Humidity:Sensirion_DFN-4_1.5x1.5mm_P0.8mm_SHT4x_NoCentralPad",
               txt={"Reference": (5, -3, "left"), "Value": (5, -1.5, "left")}, Role="U1", **lcsc(CODES["U1"]))
    c1 = p.part("Device:C", "C1", "100nF 16V X7R", (120, 63), 0, "Capacitor_SMD:C_0402_1005Metric", Role="C1",
                **lcsc(CODES["C1"]))
    vdd = u.pin(3)
    p.hlabel("VDD", (70, 56), "input", 180)
    p.wire((70, 56), (vdd[0], 56), (vdd[0], 60), c1.pin(1))
    p.wire((vdd[0], 60), vdd)
    p.junction((vdd[0], 60))
    p.wire((vdd[0], 56), (vdd[0], 52))
    p.junction((vdd[0], 56))
    p.part("power:PWR_FLAG", "#FLG1", "PWR_FLAG", (vdd[0], 52), txt="hide")
    p.part("power:GND", "#PWR1", "GND", c1.pin(2), txt="lib")
    p.part("power:GND", "#PWR2", "GND", u.pin(4), txt="lib")
    for pin, name, shape in ((1, "SDA", "bidirectional"), (2, "SCL", "input")):
        a = u.pin(pin)
        p.wire(a, (70, a[1]))
        p.hlabel(name, (70, a[1]), shape, 180)
    p.sides(FUNCTION)
    return p
