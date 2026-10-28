"""KiCad 10 standard symbol library reader. KiCad 10 stores each library as `<Lib>.kicad_symdir/` with one
`<Symbol>.kicad_sym` file per symbol. A schematic embeds every used symbol in `lib_symbols` under the
name `<Lib>:<Symbol>`, with derived (`extends`) symbols flattened. Single-file `<Lib>.kicad_sym` libraries
(as Linux packages may ship them) are read too."""
import copy
import os
import pathlib
import re

from . import sexpr as sx

_DEFAULT_DIRS = ("C:/Program Files/KiCad/10.0/share/kicad/symbols", "/usr/share/kicad/symbols")
PROJECT_LIB_DIR = pathlib.Path(__file__).resolve().parents[3] / "lib"  # hw/lib


def symbol_dir():
    """KICAD10_SYMBOL_DIR (KiCad's own variable) wins; otherwise the usual Windows and Linux installs."""
    for d in (os.environ.get("KICAD10_SYMBOL_DIR"), *_DEFAULT_DIRS):
        if d and pathlib.Path(d).is_dir():
            return pathlib.Path(d)
    raise FileNotFoundError("KiCad 10 symbol library not found; set KICAD10_SYMBOL_DIR")


class Symbol:
    """One library symbol: its embedded node and its pins as (number, x, y) in symbol coordinates (y up)."""

    def __init__(self, lib_id, node):
        self.lib_id, self.node = lib_id, node
        name = lib_id.split(":", 1)[1]
        self._pins = {}  # (unit, body_style) -> [(number, x, y)]
        self.angles = {}  # number -> pin angle in degrees: the direction from the connection point into the body
        for sub in sx.children(node, "symbol"):
            m = re.fullmatch(re.escape(name) + r"_(\d+)_(\d+)", sub[1])
            if not m:
                raise ValueError(f"{lib_id}: unexpected sub-symbol name {sub[1]!r}")
            for p in sx.children(sub, "pin"):
                at = sx.child(p, "at")
                num = str(sx.child(p, "number")[1])
                self._pins.setdefault((int(m[1]), int(m[2])), []).append((num, float(at[1]), float(at[2])))
                self.angles[num] = float(at[3]) if len(at) > 3 else 0.0

    def body(self, unit=1, body_style=1):
        """Points that bound the graphics of one unit, symbol coordinates (y up)."""
        name = self.lib_id.split(":", 1)[1]
        pts = []
        for sub in sx.children(self.node, "symbol"):
            u, b = (int(v) for v in sub[1][len(name) + 1:].split("_"))
            if u not in (0, unit) or b not in (0, body_style):
                continue
            for g in sx.children(sub, "rectangle"):
                pts += [(float(sx.child(g, k)[1]), float(sx.child(g, k)[2])) for k in ("start", "end")]
            for g in sx.children(sub, "polyline") + sx.children(sub, "bezier"):
                pts += [(float(p[1]), float(p[2])) for p in sx.children(sx.child(g, "pts"), "xy")]
            for g in sx.children(sub, "arc"):
                pts += [(float(sx.child(g, k)[1]), float(sx.child(g, k)[2])) for k in ("start", "mid", "end")]
            for g in sx.children(sub, "circle"):
                cx, cy = (float(v) for v in sx.child(g, "center")[1:3])
                r = float(sx.child(g, "radius")[1])
                pts += [(cx - r, cy - r), (cx + r, cy + r)]
        return pts

    def pins(self, unit=1, body_style=1):
        """Pins of one unit; unit 0 and body style 0 are shared by all units and styles."""
        return [p for (u, b), ps in sorted(self._pins.items()) if u in (0, unit) and b in (0, body_style)
                for p in ps]


class Library:
    """Standard library under `root`; `project` is a directory of project libraries (`<Lib>.kicad_symdir/`,
    SCH-PRT-01 option 3), searched first."""

    def __init__(self, root=None, project=None):
        self.root = pathlib.Path(root) if root else symbol_dir()
        self.project = pathlib.Path(project) if project else PROJECT_LIB_DIR
        self._cache, self._files = {}, {}

    def project_lib(self, lib, ext="kicad_symdir"):
        """The project library directory for `lib` (`.kicad_symdir` symbols, `.pretty` footprints), or None for a
        standard library."""
        path = self.project / f"{lib}.{ext}"
        return path if path.is_dir() else None

    def _raw(self, lib, name):
        path = (self.project_lib(lib) or self.root / f"{lib}.kicad_symdir") / f"{name}.kicad_sym"
        if path.is_file():
            node = sx.child(sx.parse(path.read_text(encoding="utf-8")), "symbol")
        else:  # single-file library, as some Linux packages ship it
            node = next((s for s in sx.children(self._lib_file(lib), "symbol") if s[1] == name), None)
            if node is None:
                raise KeyError(f"symbol {lib}:{name} not found under {self.root}")
        ext = sx.child(node, "extends")
        if ext is None:
            return node
        # derived symbol: the parent's graphics and pins under the child's name, the child's fields on top
        parent = copy.deepcopy(self._raw(lib, ext[1]))
        mine = {c[1]: c for c in sx.children(node, "property")}
        out = [node[0], node[1]]
        for c in parent[2:]:
            if isinstance(c, list) and c[0] == "property":
                out.append(mine.pop(c[1], c))
            elif isinstance(c, list) and c[0] == "symbol":
                out.append([c[0], sx.Str(node[1] + c[1][len(parent[1]):]), *c[2:]])
            else:
                out.append(c)
        tail = [i for i, c in enumerate(out) if isinstance(c, list) and c[0] == "property"]
        at = tail[-1] + 1 if tail else 2
        return out[:at] + list(mine.values()) + out[at:]

    def _lib_file(self, lib):
        if lib not in self._files:
            path = self.root / f"{lib}.kicad_sym"
            if not path.is_file():
                raise FileNotFoundError(f"library {lib} not found under {self.root} (no .kicad_symdir or .kicad_sym)")
            self._files[lib] = sx.parse(path.read_text(encoding="utf-8"))
        return self._files[lib]

    def get(self, lib_id):
        if lib_id not in self._cache:
            lib, name = lib_id.split(":", 1)
            node = copy.deepcopy(self._raw(lib, name))
            node[1] = sx.Str(lib_id)
            self._cache[lib_id] = Symbol(lib_id, node)
        return self._cache[lib_id]
