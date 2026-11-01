"""Internal Sensor sheet (REQ-SN): an SHT40 that reads the Base Unit's inside air on the internal I2C (#188).

Parts and values are INTERNAL in hw/calc/sensors.py (CODES below must match it), part data from hw/parts.toml.
Topology: SHT4x datasheet Figure 1, as on the Probe Head; the bus pull-ups are on the MCU sheet (MC-09)."""
import pathlib
import tomllib

from schgen import Page

with open(pathlib.Path(__file__).resolve().parent.parent / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]

NOTE = """Internal Sensor
Purpose: SHT40-AD1F (SHT40-AD1B second source) at 0x44 on the internal I2C, reading the inside air: bring-up checks PB-08's margin with it, and firmware reports it, warns and feeds the motor thermal-budget model (REQ-ST open point 8). 100 nF at the chip.
Requirements: SN-11, SN-13, SN-15 (docs/requirements/REQ-SN-sensors.md)
Status: REVIEW
Interface: I2C_INT_SDA, I2C_INT_SCL (bidir); +3V3, GND (system rails)
Key refs: SHT4x datasheet Figure 1, Table 7 (address 0x44); values and checks hw/calc/sensors.py and hw/calc/storage_io.py (address)
Open: placed away from the hot groups (thermal-path rule 12); its reading against the PB-08 model is a bring-up check."""

CODES = {"U1": "C7461846", "C1": "C1525"}  # role -> LCSC, as in INTERNAL of hw/calc/sensors.py

FUNCTION = """An SHT40 temperature and humidity sensor for the air inside the Base Unit.

NORMAL OPERATION
- On the internal I²C at 0x44, read by the MCU; 100 nF at the chip.
- It reads the inside air, not the MCU die: firmware reports it, warns, and uses it in the motor thermal-budget model.

NOT IN THIS BLOCK
- The bus pull-ups: MCU sheet."""


def lcsc(code):
    return {"MPN": PARTS[code]["mpn"], "LCSC": code}


def build():
    p = Page("Internal Sensor", "internal_sensor")
    p.note(NOTE, (12, 10), (200, 14))
    u = p.part("Sensor_Humidity:SHT4x", "U1", "SHT40-AD1F", (100, 70), 0,
               "Sensor_Humidity:Sensirion_DFN-4_1.5x1.5mm_P0.8mm_SHT4x_NoCentralPad",
               txt={"Reference": (5, -3, "left"), "Value": (5, -1.5, "left")}, Role="U1", **lcsc(CODES["U1"]))
    c1 = p.part("Device:C", "C1", "100nF 16V X7R", (120, 63), 0, "Capacitor_SMD:C_0402_1005Metric", Role="C1",
                **lcsc(CODES["C1"]))
    vdd = u.pin(3)
    p.wire((vdd[0], 56), (vdd[0], 60), c1.pin(1))
    p.wire((vdd[0], 60), vdd)
    p.junction((vdd[0], 60))
    p.part("power:+3V3", "#PWR1", "+3V3", (vdd[0], 56), txt="lib")
    p.part("power:GND", "#PWR2", "GND", c1.pin(2), txt="lib")
    p.part("power:GND", "#PWR3", "GND", u.pin(4), txt="lib")
    for pin, name in ((1, "I2C_INT_SDA"), (2, "I2C_INT_SCL")):
        a = u.pin(pin)
        p.wire(a, (70, a[1]))
        p.hlabel(name, (70, a[1]), "bidirectional", 180)
    p.sides(FUNCTION)
    return p
