"""JLC placement corrections from hw/jlc_cpl_fixes.toml (#261): KiCad position -> what JLC's CPL needs.

    fixes = jlcfix.load()                                   # or load(path)
    rot = fixes.rotation("SOT-23", 90.0, "C20917")          # degrees for the CPL
    x, y = fixes.centre("TO-263-7_TabPin4", 46.2, -74.8, -90.0, "C500543")
    fixes.rules_for("TO-263-7_TabPin4", "C500543")          # the entries that touched this part (for the manifest)

Standard library only (python 3.11+).
"""
import datetime
import math
import pathlib
import re
import tomllib

FILE = pathlib.Path(__file__).resolve().parents[2] / "jlc_cpl_fixes.toml"


def _wrap(rot):
    rot = (rot + 180) % 360 - 180
    return 180.0 if rot == -180 else rot


class Fixes:
    def __init__(self, data):
        self.data = data
        self.rotations = data.get("rotation", [])
        self.centres = data.get("centre", [])
        self.pending = data.get("pending", [])
        self._fp = {id(e): re.compile(e["footprint"]) for e in self.rotations + self.centres if "footprint" in e}

    def _match(self, e, footprint, lcsc):
        if "lcsc" in e:
            return e["lcsc"] == lcsc
        return bool(self._fp[id(e)].search(footprint))

    def rotation(self, footprint, rot, lcsc=""):
        """KiCad rotation -> JLC rotation. A part rule (lcsc) replaces the footprint rule."""
        by_part = [e for e in self.rotations if "lcsc" in e and e["lcsc"] == lcsc]
        rules = by_part or [e for e in self.rotations if "footprint" in e and self._match(e, footprint, lcsc)][:1]
        return _wrap(rot + sum(e["add"] for e in rules))

    def centre(self, footprint, x, y, rot, lcsc=""):
        """KiCad origin (x, y mm as in kicad-cli's position file, y up) -> package centre for the JLC CPL."""
        lx = ly = 0.0
        for e in self.centres:
            if self._match(e, footprint, lcsc):
                lx += e["offset"][0]
                ly += e["offset"][1]
        if not (lx or ly):
            return x, y
        a = math.radians(rot)
        # KiCad rotates counter-clockwise on screen; local y points down on the board, the position file's y up
        dx = lx * math.cos(a) + ly * math.sin(a)
        dy_down = -lx * math.sin(a) + ly * math.cos(a)
        return x + dx, y - dy_down

    def rules_for(self, footprint, lcsc=""):
        """Notes of the rotation and centre entries that apply to this part."""
        by_part = [e for e in self.rotations if e.get("lcsc") == lcsc]
        rot = by_part or [e for e in self.rotations if "footprint" in e and self._match(e, footprint, lcsc)][:1]
        return [e["note"] for e in rot + [e for e in self.centres if self._match(e, footprint, lcsc)]]

    def pending_for(self, ref, lcsc=""):
        return [e for e in self.pending if ref in e.get("refs", []) or (lcsc and e.get("lcsc") == lcsc)]

    def problems(self):
        """Everything wrong with the file, as strings."""
        out = []
        for kind, entries, value in (("rotation", self.rotations, "add"), ("centre", self.centres, "offset")):
            for i, e in enumerate(entries, 1):
                where = f"[[{kind}]] {i}"
                if ("footprint" in e) == ("lcsc" in e):
                    out.append(f"{where}: give exactly one of footprint, lcsc")
                if value not in e:
                    out.append(f"{where}: {value} is missing")
                elif kind == "rotation" and e["add"] % 90:
                    out.append(f"{where}: add must be a multiple of 90")
                elif kind == "centre" and len(e["offset"]) != 2:
                    out.append(f"{where}: offset is [x, y]")
                if not isinstance(e.get("checked"), datetime.date):
                    out.append(f"{where}: checked must be the date it was checked in JLC's 2D preview")
                if not str(e.get("note", "")).strip():
                    out.append(f"{where}: note says which parts and what JLC showed")
        for i, e in enumerate(self.pending, 1):
            if not e.get("refs") or not str(e.get("note", "")).strip():
                out.append(f"[[pending]] {i}: refs and note are required")
        return out


def load(path=None):
    with open(path or FILE, "rb") as f:
        return Fixes(tomllib.load(f))
