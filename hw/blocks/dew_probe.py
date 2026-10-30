"""Dew Probe sheet (REQ-SN): one 10 kΩ NTC input, instantiated per Dew Probe (two on the Base Unit into MCU ADC pins,
two on the Extension Module into the TLA2528).

Parts and values are DEW in hw/calc/sensors.py (CODES below must match it), part data from hw/parts.toml.
Topology: VREF_PROBE -> RPU -> PROBE (jack tip) -> RS -> ADC with CF to GND, USBLC6 on PROBE (SCH-ELE-06, #81); REQ-SN."""
import pathlib
import tomllib

from schgen import Page

with open(pathlib.Path(__file__).resolve().parent.parent / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]

NOTE = """Dew Probe (one probe)
Purpose: 10 kΩ B3950 NTC input: 10 kΩ 1 % pull-up to the ADC's own reference (ratiometric), 1 kΩ + 100 nF filter at the ADC; unplugged and shorted probes read outside -40..+125 °C. USBLC6-2SC6 ESD clamp on the tip (#81, IEC 61000-4-2 level 4): I/O1 only, VBUS on +3V3, ≤ 150 nA counted in SN-08.
Requirements: SN-08, SN-09, SN-10, SN-11, SN-12, SN-13, SN-14 (docs/requirements/REQ-SN-sensors.md)
Status: REVIEW
Interface: VREF_PROBE (in); ADC (out); PROBE (bidir); +3V3, GND (system rails)
Key refs: values and checks hw/calc/sensors.py; deviations in REQ-SN (approved on PR #62 and #81)
Bulk capacitors: C2 (CVBUS, 100 nF at the clamp's VBUS pin on +3V3, ST Doc ID 11265 Fig. 18, #172)
Open: the jack's other contacts go to GND at the root (MJ1-3510 mono, or SJ1-3515 stereo with its ring, #194); U1 next to the jack."""

CODES = {"RPU": "C25744", "RS": "C11702", "CF": "C1525", "UESD": "C7519", "CVBUS": "C1525"}  # role -> LCSC, as in DEW of hw/calc/sensors.py
R0402 = "Resistor_SMD:R_0402_1005Metric"

FUNCTION = """One Dew Probe input: a 10 kΩ NTC thermistor on a 3.5 mm jack, for the temperature the dew control works from.

NORMAL OPERATION
- The NTC and a 1 % pull-up form a divider from the ADC's own reference (VREF_PROBE), so the reading is ratiometric.
- A filter at the ADC input keeps the sampling accurate.
- The temperature is within ±1 °C from −20 to +30 °C.

FAULTS AND HOW THE BLOCK REACTS
- Unplugged or shorted probe: reads far outside any real temperature, so firmware can report it.
- ESD of IEC 61000-4-2 level 4 on the probe tip, clamped at the jack.
- The jack limits the 3.3 V leaving the box."""


def lcsc(code):
    return {"MPN": PARTS[code]["mpn"], "LCSC": code}


def build():
    p = Page("Dew Probe", "dew_probe")
    p.note(NOTE, (12, 10), (200, 15))
    h = {"Reference": (0, -2.4, None), "Value": (0, 2.4, None)}
    rpu = p.part("Device:R", "R1", "10k 1%", (40, 60), 90, R0402, txt=h, Role="RPU", **lcsc(CODES["RPU"]))
    rs = p.part("Device:R", "R2", "1k", (60, 60), 90, R0402, txt=h, Role="RS", **lcsc(CODES["RS"]))
    cf = p.part("Device:C", "C1", "100nF 16V X7R", (72, 63), 0, "Capacitor_SMD:C_0402_1005Metric", Role="CF",
                **lcsc(CODES["CF"]))
    p.hlabel("VREF_PROBE", (26, 60), "input", 180)
    p.wire((26, 60), rpu.pin(1))
    p.wire(rpu.pin(2), (50, 60), rs.pin(1))
    p.wire((50, 60), (50, 76))
    p.junction((50, 60))
    u = p.part("Power_Protection:USBLC6-2SC6", "U1", "USBLC6-2SC6", (60, 76), 0, "Package_TO_SOT_SMD:SOT-23-6",
               txt={"Reference": (5, 4, "left"), "Value": (5, 5.5, "left")}, Role="UESD", **lcsc(CODES["UESD"]))
    p.hlabel("PROBE", (44, 76), "bidirectional", 180)
    p.wire((44, 76), u.pin(1))
    p.junction((50, 76))
    for n in (3, 4, 6):                                           # I/O2 unused; pin 6 is I/O1's other end
        p.nc(u.pin(n))
    p.part("power:+3V3", "#PWR2", "+3V3", u.pin(5), txt="lib")
    p.part("power:GND", "#PWR3", "GND", u.pin(2), txt="lib")
    cvb = p.part("Device:C", "C2", "100nF 16V X7R", (80, 80), 0, "Capacitor_SMD:C_0402_1005Metric", Role="CVBUS",
                 **lcsc(CODES["CVBUS"]))  # #172: at the clamp's VBUS pin (ST Fig. 18)
    p.part("power:+3V3", "#PWR4", "+3V3", cvb.pin(1), txt="lib")
    p.part("power:GND", "#PWR5", "GND", cvb.pin(2), txt="lib")
    p.wire(rs.pin(2), cf.pin(1), (86, 60))
    p.junction(cf.pin(1))
    p.part("power:GND", "#PWR1", "GND", cf.pin(2), txt="lib")
    p.hlabel("ADC", (86, 60), "output", 0)
    p.sides(FUNCTION)
    return p
