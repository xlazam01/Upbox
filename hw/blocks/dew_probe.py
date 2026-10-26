"""Dew Probe sheet (REQ-SN): one 10 kΩ NTC input, instantiated per Dew Probe (two on the Base Unit into MCU ADC pins,
two on the Extension Module into the TLA2528).

Parts and values are DEW in hw/calc/sensors.py (CODES below must match it), part data from hw/parts.toml.
Topology: VREF_PROBE -> RPU -> PROBE (jack tip) -> RS -> ADC with CF to GND (SCH-ELE-06); REQ-SN."""
import pathlib
import tomllib

from schgen import Page

with open(pathlib.Path(__file__).resolve().parent.parent / "parts.toml", "rb") as _f:
    PARTS = tomllib.load(_f)["parts"]

NOTE = """Dew Probe (one probe)
Purpose: 10 kΩ B3950 NTC input: 10 kΩ 1 % pull-up to the ADC's own reference (ratiometric), 1 kΩ + 100 nF filter at the ADC; unplugged and shorted probes read outside -40..+125 °C.
Requirements: SN-08, SN-09, SN-10, SN-11, SN-12, SN-13 (docs/requirements/REQ-SN-sensors.md)
Status: DRAFT
Interface: VREF_PROBE (in); ADC (out); PROBE (bidir); GND (system rail)
Key refs: values and checks hw/calc/sensors.py; deviations in REQ-SN (approved on PR #62)
Open: the jack's other contacts go to GND at the root (PJ-320D)."""

CODES = {"RPU": "C25744", "RS": "C11702", "CF": "C1525"}  # role -> LCSC, as in DEW of hw/calc/sensors.py
R0402 = "Resistor_SMD:R_0402_1005Metric"


def lcsc(code):
    return {"MPN": PARTS[code]["mpn"], "LCSC": code}


def build():
    p = Page("Dew Probe", "dew_probe")
    p.note(NOTE, (12, 10), (200, 12))
    h = {"Reference": (0, -2.4, None), "Value": (0, 2.4, None)}
    rpu = p.part("Device:R", "R1", "10k 1%", (40, 60), 90, R0402, txt=h, Role="RPU", **lcsc(CODES["RPU"]))
    rs = p.part("Device:R", "R2", "1k", (60, 60), 90, R0402, txt=h, Role="RS", **lcsc(CODES["RS"]))
    cf = p.part("Device:C", "C1", "100nF 16V X7R", (72, 63), 0, "Capacitor_SMD:C_0402_1005Metric", Role="CF",
                **lcsc(CODES["CF"]))
    p.hlabel("VREF_PROBE", (26, 60), "input", 180)
    p.wire((26, 60), rpu.pin(1))
    p.wire(rpu.pin(2), (50, 60), rs.pin(1))
    p.wire((50, 60), (50, 66), (44, 66))
    p.junction((50, 60))
    p.hlabel("PROBE", (44, 66), "bidirectional", 180)
    p.wire(rs.pin(2), cf.pin(1), (86, 60))
    p.junction(cf.pin(1))
    p.part("power:GND", "#PWR1", "GND", cf.pin(2), txt="lib")
    p.hlabel("ADC", (86, 60), "output", 0)
    return p
