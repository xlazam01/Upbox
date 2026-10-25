"""Per-sheet connectivity. A *wire group* is what is joined by wires, pins and junctions alone;
labels and power symbols then join wire groups into named nets."""
from .geometry import on_segment

GND_PREFIX = "GND"


def _key(p):
    return (round(p[0], 3), round(p[1], 3))


class Graph:
    def __init__(self, sheet):
        self.sheet = sheet
        self.parent = {}
        pts = set()
        for a, b in sheet.wires:
            pts |= {_key(a), _key(b)}
        self.pin_pts = []  # (symbol, pin, key)
        for s in sheet.symbols:
            for p in s.pins:
                k = _key(p.pos)
                self.pin_pts.append((s, p, k))
                pts.add(k)
        for lb in sheet.labels:
            pts.add(_key(lb.pos))
        for j in sheet.junctions:
            pts.add(_key(j))
        for sh in sheet.sheets:
            for sp in sh.pins:
                pts.add(_key(sp.pos))
        for p in pts:
            self.parent[p] = p
        for a, b in sheet.wires:
            self._union(_key(a), _key(b))
            for p in pts:
                if on_segment(p, a, b):
                    self._union(p, _key(a))

    def _find(self, p):
        while self.parent[p] != p:
            self.parent[p] = self.parent[self.parent[p]]
            p = self.parent[p]
        return p

    def _union(self, a, b):
        ra, rb = self._find(a), self._find(b)
        if ra != rb:
            self.parent[ra] = rb

    def group(self, point):
        return self._find(_key(point))

    def pins_in(self, group):
        return [(s, p) for s, p, k in self.pin_pts if self._find(k) == group]

    def labels_in(self, group):
        return [lb for lb in self.sheet.labels if self._find(_key(lb.pos)) == group]

    def sheet_pins_in(self, group):
        return [(sh, sp) for sh in self.sheet.sheets for sp in sh.pins if self._find(_key(sp.pos)) == group]

    def names(self, group):
        """Net names that reach this wire group: labels and power-symbol values."""
        out = {lb.name for lb in self.labels_in(group)}
        for s, p in self.pins_in(group):
            if s.power and s.value != "PWR_FLAG":
                out.add(s.value)
        return out

    def is_gnd(self, group):
        return any(n.startswith(GND_PREFIX) for n in self.names(group))
