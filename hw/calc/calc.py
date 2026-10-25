"""Calculations-as-code helpers (SCH-CAL-02): every input number carries its source, and every check is an
assertion with the requirement it serves."""
import pathlib
import tomllib
from dataclasses import dataclass

HW = pathlib.Path(__file__).resolve().parent.parent
DATASHEETS = HW / "datasheets"


class Param(float):
    """A number with its unit and source. Arithmetic on it gives plain floats."""

    registry = []

    def __new__(cls, value, unit, src):
        self = super().__new__(cls, value)
        self.unit, self.src = unit, src
        Param.registry.append(self)
        return self


def ds(value, unit, sheet, where):
    """A datasheet value. sheet: file name under hw/datasheets; where: revision, page, table, parameter number."""
    return Param(value, unit, f"DS {sheet}: {where}")


def decided(value, unit, where):
    """A value fixed by a project decision (ADR, issue)."""
    return Param(value, unit, f"DECISION {where}")


def assume(value, unit, why):
    """A value with no source yet. Listed in the report so it gets replaced."""
    return Param(value, unit, f"ASSUMPTION {why}")


def load_parts():
    with open(HW / "parts.toml", "rb") as f:
        return tomllib.load(f)["parts"]


@dataclass
class Check:
    req: str      # requirement ID the check serves
    name: str
    value: float
    limit: float
    unit: str
    ok: bool
    note: str = ""

    def line(self):
        mark = "PASS" if self.ok else "FAIL"
        return f"| {self.req} | {self.name} | {self.value:.4g} {self.unit} | {self.limit:.4g} {self.unit} | {mark} | {self.note} |"


def at_most(req, name, value, limit, unit, note=""):
    return Check(req, name, value, limit, unit, value <= limit, note)


def at_least(req, name, value, limit, unit, note=""):
    return Check(req, name, value, limit, unit, value >= limit, note)
