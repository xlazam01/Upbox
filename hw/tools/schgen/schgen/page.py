"""What block code writes: one Page per sheet file, with every part, wire and label at an explicit position.

Positions are in grid units of 50 mil (1.27 mm), so everything lands on the KiCad connection grid
(SCH-RDB-08). Sheet coordinates grow down and right, as in KiCad."""
import math

from .library import Library

G = 1.27  # mm per grid unit

# text angle in the file is relative to the symbol; these keep field text horizontal on screen
_FIELD_ANGLE = {0: 0, 90: 270, 180: 0, 270: 90}


def mm(g):
    return round(g * G, 4)


class Part:
    def __init__(self, page, symbol, ref, value, at, rot, mirror, unit, footprint, fields):
        if rot not in _FIELD_ANGLE:
            raise ValueError(f"{ref}: rotation {rot} is not a multiple of 90")
        if mirror not in (None, "x", "y"):
            raise ValueError(f"{ref}: mirror must be None, 'x' or 'y'")
        self.page, self.symbol, self.ref, self.value = page, symbol, ref, value
        self.at, self.rot, self.mirror, self.unit = at, rot, mirror, unit
        self.footprint, self.fields = footprint or "", fields
        self.text = {}  # field -> (x, y, justify or None) in grid units; absent = hidden at the origin
        self.lib_text = False  # True: keep the library's field placement (power symbols)
        self.dnp = False  # True: footprint only, not fitted at assembly (no setup fee)
        self.in_bom = True  # False: board copper only, no BOM line or placement file entry (a test pad, #175)

    @property
    def power(self):
        return self.ref.startswith("#")

    def pin(self, number):
        """Sheet position of a pin, in grid units. Library symbols are drawn y-up."""
        for n, px, py in self.symbol.pins(self.unit):
            if n == str(number):
                gx, gy = self.to_sheet(px, py)
                if abs(gx - round(gx)) > 1e-6 or abs(gy - round(gy)) > 1e-6:
                    raise ValueError(f"{self.ref} pin {number} is off the 50 mil grid")
                return (round(gx), round(gy))
        raise KeyError(f"{self.ref} has no pin {number}")

    def pin_out(self, number):
        """The unit step pointing out of the body at a pin, in sheet grid directions (y down)."""
        a = math.radians(self.symbol.angles[str(number)])
        ox, oy = self.to_sheet(0, 0)
        px, py = self.to_sheet(-math.cos(a) * G, -math.sin(a) * G)
        return (round(px - ox), round(py - oy))

    def to_sheet(self, x, y):
        """A point in library coordinates (mm, y up) to sheet grid units: rotate, then mirror."""
        lx, ly = x / G, -y / G
        a = math.radians(self.rot)
        sx = lx * math.cos(a) + ly * math.sin(a)
        sy = -lx * math.sin(a) + ly * math.cos(a)
        if self.mirror == "x":
            sy = -sy
        elif self.mirror == "y":
            sx = -sx
        return self.at[0] + sx, self.at[1] + sy

    def place_text(self, field, at, justify=None):
        self.text[field] = (at[0], at[1], justify)


class SheetSymbol:
    def __init__(self, name, child, at, size, pins, fields):
        self.name, self.child, self.at, self.size = name, child, at, size
        self.fields = fields  # name -> (value, (x, y) grid or None)
        self.pins = {}        # name -> (shape, side, row)
        shapes = dict(child.hlabels_by_name())
        for pname, row in pins:
            if pname not in shapes:
                raise KeyError(f"sheet {name}: {child.stem} has no hierarchical label {pname}")
            shape = shapes[pname]
            # bidirectional (buses such as I2C) go right with the outputs: they run towards the controller
            side = "left" if shape == "input" else "right" if shape in ("output", "bidirectional") else None
            if side is None:
                raise ValueError(f"sheet {name}: pin {pname} has shape {shape}; only input/output/bidirectional "
                                 "are placed")
            self.pins[pname] = (shape, side, row)
        missing = set(shapes) - set(self.pins)
        if missing:
            raise KeyError(f"sheet {name}: no sheet pin for {sorted(missing)}")

    def pin(self, name):
        _, side, row = self.pins[name]
        return (self.at[0] + (self.size[0] if side == "right" else 0), self.at[1] + row)


class Page:
    _default_library = None

    def __init__(self, title, stem, paper="A4", library=None):
        self.title, self.stem, self.paper = title, stem, paper
        if library is None:
            if Page._default_library is None:
                Page._default_library = Library()
            library = Page._default_library
        self.library = library
        self.parts, self.wires, self.junctions, self.no_connects = [], [], [], []
        self.labels, self.hlabels, self.notes, self.sheets = [], [], [], []
        self.texts, self.mm_notes, self.tables = [], [], []  # side columns (sides.py), positions in mm
        self.placeholder = False  # True: interface only (hierarchical labels, no circuit yet); ERC excludes its labels

    def part(self, lib_id, ref, value, at, rot=0, footprint=None, mirror=None, unit=1, txt="auto", **fields):
        """Place a symbol. txt: 'auto' (beside a vertical two-pin part, above and below a horizontal one),
        'hide' (no visible text, for flags), 'lib' (library placement, for power symbols) or
        {field: (dx, dy, justify)} relative to `at`. Extra keyword fields (MPN, LCSC, ...) are hidden."""
        symbol = self.library.get(lib_id)
        p = Part(self, symbol, ref, value, at, rot, mirror, unit, footprint, fields)
        if txt == "auto" and len(symbol.pins(unit)) == 2:
            x1, x2 = p.pin(1)[0], p.pin(2)[0]
            if x1 == x2:  # vertical: text to the right
                dx = 2.5 if symbol.lib_id.endswith(":C") or "Zener" in symbol.lib_id else 2.0
                txt = {"Reference": (dx, -0.8, "left"), "Value": (dx, 0.8, "left")}
            else:         # horizontal: reference above, value below
                txt = {"Reference": (0, -2.4, None), "Value": (0, 2.4, None)}
        if txt == "lib":
            p.lib_text = True
        elif isinstance(txt, dict):
            for f, (dx, dy, j) in txt.items():
                p.place_text(f, (at[0] + dx, at[1] + dy), j)
        elif txt not in ("hide", "auto"):
            raise ValueError(f"{ref}: bad txt {txt!r}")
        self.parts.append(p)
        return p

    def wire(self, *pts):
        for a, b in zip(pts, pts[1:]):
            if a != b:
                if a[0] != b[0] and a[1] != b[1]:
                    raise ValueError(f"wire {a} -> {b} is not horizontal or vertical")
                self.wires.append((tuple(a), tuple(b)))

    def junction(self, p):
        self.junctions.append(tuple(p))

    def nc(self, p):
        self.no_connects.append(tuple(p))

    def label(self, text, p, rot=0):
        self.labels.append((text, tuple(p), rot))

    def hlabel(self, text, p, shape, rot=0):
        self.hlabels.append((text, tuple(p), shape, rot))

    def hlabels_by_name(self):
        return [(t, shape) for t, _, shape, _ in self.hlabels]

    def note(self, text, at, size):
        """The design note text box (SCH-NOT-01), top-left corner and size in grid units."""
        self.notes.append((text, tuple(at), tuple(size), 1.27))

    def sides(self, function):
        """Function text on the left of the circuit, the requirement table on the right (sides.py). Call it once,
        after the circuit is placed: it moves the circuit and sets the paper size."""
        from . import sides
        sides.layout(self, function)

    def sheet(self, name, child, at, size, pins, **fields):
        """A sheet symbol for `child`. pins: [(label name, row below the top edge)]; the side follows the
        child's label shape, inputs left, outputs and bidirectional right (SCH-HIE-06). Keyword fields are per-instance
        sheet fields (SCH-NOT-06): value, or (value, (x, y)) to place it."""
        f = {k: (v, None) if not isinstance(v, tuple) else v for k, v in fields.items()}
        s = SheetSymbol(name, child, at, size, pins, f)
        self.sheets.append(s)
        return s
