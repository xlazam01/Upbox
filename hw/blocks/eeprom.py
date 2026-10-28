"""EEPROM sheet (REQ-IO): the AT24C256C that holds the settings, the Box Name and the Stepper Channel positions, on
the Base Unit only.

Parts and values are EEPROM in hw/calc/storage_io.py (CODES below must match it), part data from hw/parts.toml.
Topology: AT24C256C Atmel-8568F section 4 p3; REQ-IO. Layout: +3V3 and C1 above the part, the address and WP straps
to GND, the bus to the right."""
import pathlib
import tomllib

from schgen import Page

with open(pathlib.Path(__file__).resolve().parent.parent / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]

C0402 = "Capacitor_SMD:C_0402_1005Metric"

NOTE = """EEPROM
Purpose: AT24C256C (32 KB) at 0x50 on the internal I2C: settings and Box Name (two copies each) and the Stepper Channel positions in a CRC'd, sequence-numbered, wear-levelled ring. A2-A0 and WP to GND, so writes are always enabled.
Requirements: IO-01, IO-02, IO-03, IO-12, IO-13, IO-14, IO-15 (docs/requirements/REQ-IO-storage-io.md)
Status: REVIEW
Interface: I2C_INT_SDA, I2C_INT_SCL (bidir); +3V3, GND (system rails)
Key refs: AT24C256C Atmel-8568F section 4 p3, section 7 p9 (address); values and checks hw/calc/storage_io.py; deviations in REQ-IO (approved on PR #64)
Renamed symbol: Memory_EEPROM:24LC256 for U1: same SOIC-8 package and pin numbers as the AT24C256C (1-3 A0-A2, 4 GND, 5 SDA, 6 SCL, 7 WP, 8 VCC).
Open: the I2C pull-ups are on the MCU sheet (MC-09); rise time is REQ-IO open point 1."""

# role -> LCSC, as in EEPROM of hw/calc/storage_io.py
CODES = {"U1": "C6482", "C1": "C1525"}

FUNCTION = """Non-volatile storage: an AT24C256C (32 KB) on the internal I²C bus.

NORMAL OPERATION
- Holds the settings and the Box Name, two copies each.
- Holds the stepper positions in a wear-levelled ring of records with CRC and sequence numbers. The ring lasts at least 1 million moves.
- Writes are always enabled.

FAULTS AND HOW THE BLOCK REACTS
- Power lost during a move: firmware marks a move before the first step, so an interrupted move is detected at the next start.
- A record torn by power loss fails its CRC, and the previous record is used."""


def lcsc(code):
    return {"MPN": PARTS[code]["mpn"], "LCSC": code}


def build():
    p = Page("EEPROM", "eeprom")
    p.note(NOTE, (12, 10), (176, 17))
    pwr = iter(range(1, 99))

    def rail(lib, value, at):
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", value, at, txt="lib")

    def gnd(at):
        rail("GND", "GND", at)

    # renamed stock symbol: 24LC256 has the AT24C256C's SOIC-8 pinout (SCH-PRT-01 option 2)
    u = p.part("Memory_EEPROM:24LC256", "U1", "AT24C256C", (110, 80), 0, "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
               txt={"Reference": (3, -9, "left"), "Value": (3, -7.5, "left")}, Role="U1", **lcsc(CODES["U1"]))
    c1 = p.part("Device:C", "C1", "100nF 16V X7R", (92, 73), 0, C0402, Role="C1", **lcsc(CODES["C1"]),
               txt={"Reference": (-2.5, -0.8, "right"), "Value": (-2.5, 0.8, "right")})

    # VCC with C1 straight at the pin
    vcc = u.pin(8)
    p.wire(vcc, (vcc[0], 70), (vcc[0], 68))
    rail("+3V3", "+3V3", (vcc[0], 68))
    p.wire((vcc[0], 70), c1.pin(1))
    p.junction((vcc[0], 70))
    gnd(c1.pin(2))
    gnd(u.pin(4))

    # A0-A2 to GND: address 0x50
    a0, a1, a2 = u.pin(1), u.pin(2), u.pin(3)
    for a in (a0, a1, a2):
        p.wire(a, (98, a[1]))
    p.wire((98, a0[1]), (98, a1[1]), (98, a2[1]), (98, a2[1] + 4))
    p.junction((98, a1[1]))
    p.junction((98, a2[1]))
    gnd((98, a2[1] + 4))

    # WP to GND: writes enabled; the bus to the right
    wp = u.pin(7)
    p.wire(wp, (122, wp[1]), (122, wp[1] + 4))
    gnd((122, wp[1] + 4))
    for pin, name in ((5, "I2C_INT_SDA"), (6, "I2C_INT_SCL")):
        a = u.pin(pin)
        p.wire(a, (140, a[1]))
        p.hlabel(name, (140, a[1]), "bidirectional", 0)
    p.sides(FUNCTION)
    return p
