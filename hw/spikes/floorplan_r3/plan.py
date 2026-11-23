"""Floorplan R3 spike: score a floorplan candidate before anything is placed.

    python plan.py board.json candidates.toml <name> [<name> ...] [--png DIR]

Every entity of board.json (a sheet's parts, or one root part) is a rigid body that a candidate may move
(`to` = new centre of its bounding box, `rot` = 0/90/180/270). `free` parts (the MCU, the link) have a free
pinout: each of their nets leaves from the point of the body nearest to the rest of the net.

Scores, all coarse and for comparing candidates with each other:
  signals   pin-level ratsnest (MST) length and crossings, then a global route on a 2 mm grid over F.Cu + B.Cu
            with negotiated congestion; capacity per cell from the copper the pads and power pours leave free
  power     12 V path from the bulk capacitor to each connector, as sum(I^2 * L), and the link length
  mechanics the Extension's three supports (H2, H3, J14), and bodies that collide after the moves
"""
import heapq
import json
import math
import sys
import tomllib
from collections import Counter, defaultdict

G = 2.0                 # global-route cell, mm
SUB = 0.5               # raster for free copper, mm
PITCH = 0.30            # track + clearance, mm
DERATE = 0.6            # share of the free copper a router really uses (vias, fan-out, bends)
SIGNAL = {"Default"}
LOADS = {"J6": 5.0, "J7": 3.0, "J8": 3.0, "J9": 1.5, "J10": 1.5, "J11": 1.5, "J12": 1.5, "J13": 2.5, "J16": 0.3}
I_LINK = 10.8
BULK = "C207"


def centre(b):
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


def union(boxes):
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


class Plan:
    def __init__(self, data, cand):
        self.d, self.c = data, cand
        self.W, self.H = data["board"]
        ent_boxes = defaultdict(list)
        for ref, p in data["parts"].items():
            ent_boxes[p["ent"]].append(p["box"])
        self.ebox = {e: union(b) for e, b in ent_boxes.items()}
        self.moves = cand.get("moves", {})
        self.free = set(cand.get("free", []))
        self.flip = set(cand.get("flip", []))
        # `shift`: every part whose centre lies in `rect` moves by `d`, except the entities in `skip`
        # (blocks tied to an edge connector). Its pads and its block's copper there move with it.
        self.shifts = cand.get("shift", [])
        self.pshift = {r: self.shift_of(p["ent"], p["box"]) for r, p in data["parts"].items()}
        mv = lambda b, d: [b[0] + d[0], b[1] + d[1], b[2] + d[0], b[3] + d[1]]
        self.parts = {r: dict(p, box=mv(self.tbox(p["ent"], p["box"]), self.pshift[r]),
                              bottom=p["bottom"] != (r in self.flip)) for r, p in data["parts"].items()}
        self.pads = [dict(p, box=mv(self.tbox(p["ent"], p["box"]), self.pshift[p["ref"]])) for p in data["pads"]]
        if cand.get("pins"):                      # a pin assignment from pins.py: U801 pad number -> net label
            pm = json.load(open(cand["pins"]))["pads"]
            for p in self.pads:
                if p["ref"] == "U801" and p["num"] in pm and not pm[p["num"]].startswith("OSC_"):
                    p["net"] = "/" + pm[p["num"]]
        self.copper = [dict(k, box=mv(self.tbox(k["ent"], k["box"]), self.shift_of(k["ent"], k["box"])))
                       for k in data["copper"]]

    def shift_of(self, ent, b):
        x, y = centre(b)
        for s in self.shifts:
            r = s["rect"]
            if s.get("only") and ent not in s["only"]:
                continue
            if ent not in s.get("skip", []) and r[0] <= x <= r[2] and r[1] <= y <= r[3]:
                return s["d"]
        return (0.0, 0.0)

    # rigid-body transform of an entity
    def tpt(self, ent, x, y):
        m = self.moves.get(ent)
        if not m:
            return x, y
        cx, cy = centre(self.ebox[ent])
        dx, dy = x - cx, y - cy
        for _ in range(int(m.get("rot", 0) // 90) % 4):
            dx, dy = -dy, dx
        nx, ny = m.get("to", (cx, cy))
        return nx + dx, ny + dy

    def tbox(self, ent, b):
        p, q = self.tpt(ent, b[0], b[1]), self.tpt(ent, b[2], b[3])
        return [min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1])]

    # ---- signals
    def terminals(self):
        nets = defaultdict(list)
        for p in self.pads:
            n = self.d["nets"].get(p["net"])
            if not n or n["plane"] or n["class"] not in SIGNAL:
                continue
            nets[p["net"]].append((p["ref"], centre(p["box"])))
        # A free part's nets leave in the order their destinations lie round it: each net wants the point of the
        # body's outline towards the rest of the net, and the nets take evenly spaced pins in that order.
        out, sides, want = {}, Counter(), defaultdict(list)
        for net, ts in nets.items():
            fixed = [xy for r, xy in ts if r not in self.free]
            out[net] = list(fixed)
            for r in {r for r, _ in ts if r in self.free}:
                others = fixed or [xy for rr, xy in ts if rr != r]
                if others:
                    g = (sum(x for x, _ in others) / len(others), sum(y for _, y in others) / len(others))
                    want[r].append((self.ring_t(self.parts[r]["box"], g), net))
        for r, ws in want.items():
            b = self.parts[r]["box"]
            ws.sort()
            n = len(ws)
            circ = lambda a, c: min(abs(a - c), 1 - abs(a - c))
            off = min((k / (4 * n) for k in range(4 * n)), key=lambda o: sum(circ(t, (i / n + o) % 1) for i, (t, _) in enumerate(ws)))
            for i, (t, net) in enumerate(ws):
                x, y, s = self.ring_pt(b, (i / n + off) % 1)
                out[net].append((x, y))
                sides[(r, s)] += 1
        return {n: p for n, p in out.items() if len(p) > 1}, sides

    @staticmethod
    def ring_pt(b, t):
        """Point at fraction t of the outline, clockwise from the back-left corner, and its side."""
        w, h = b[2] - b[0], b[3] - b[1]
        d = t * 2 * (w + h)
        if d < w:
            return b[0] + d, b[1], "N"
        if d < w + h:
            return b[2], b[1] + d - w, "E"
        if d < 2 * w + h:
            return b[2] - (d - w - h), b[3], "S"
        return b[0], b[3] - (d - 2 * w - h), "W"

    @staticmethod
    def ring_t(b, g):
        w, h = b[2] - b[0], b[3] - b[1]
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        dx, dy = g[0] - cx, g[1] - cy
        if dx == 0 and dy == 0:
            return 0.0
        k = min((w / 2) / abs(dx) if dx else 1e9, (h / 2) / abs(dy) if dy else 1e9)
        x, y = cx + dx * k, cy + dy * k
        if abs(y - b[1]) < 1e-6:
            d = x - b[0]
        elif abs(x - b[2]) < 1e-6:
            d = w + y - b[1]
        elif abs(y - b[3]) < 1e-6:
            d = w + h + b[2] - x
        else:
            d = 2 * w + h + b[3] - y
        return d / (2 * (w + h))

    @staticmethod
    def mst(pts):
        todo, tree, edges = list(range(1, len(pts))), [0], []
        while todo:
            best = min(((abs(pts[a][0] - pts[b][0]) + abs(pts[a][1] - pts[b][1]), a, b) for a in tree for b in todo))
            edges.append((pts[best[1]], pts[best[2]]))
            tree.append(best[2])
            todo.remove(best[2])
        return edges

    def capacity(self):
        sx, sy = int(self.W / SUB) + 1, int(self.H / SUB) + 1
        blocked = {"F": bytearray(sx * sy), "B": bytearray(sx * sy)}

        def fill(layer, b, grow):
            for j in range(max(0, int((b[1] - grow) / SUB)), min(sy, int((b[3] + grow) / SUB) + 1)):
                row = j * sx
                for i in range(max(0, int((b[0] - grow) / SUB)), min(sx, int((b[2] + grow) / SUB) + 1)):
                    blocked[layer][row + i] = 1
        for p in self.pads:
            side = "B" if self.parts[p["ref"]]["bottom"] else "F"
            for layer in ("F", "B") if p["tht"] else (side,):
                fill(layer, p["box"], 0.15)
        for k in self.copper:
            fill(k["layer"], k["box"], 0.0)
        for k in self.c.get("keepout", []):
            for layer in ("F", "B"):
                fill(layer, k, 0.0)
        nx, ny = int(math.ceil(self.W / G)), int(math.ceil(self.H / G))
        n = int(G / SUB)
        cap = [[0.0] * nx for _ in range(ny)]
        for cy in range(ny):
            for cx in range(nx):
                for layer in ("F", "B"):
                    free = tot = 0
                    for j in range(cy * n, min(sy, cy * n + n)):
                        for i in range(cx * n, min(sx, cx * n + n)):
                            tot += 1
                            free += not blocked[layer][j * sx + i]
                    if tot:
                        cap[cy][cx] += G / PITCH * DERATE * free / (n * n)
        for s in self.c.get("no_via", []):          # a current strip on an inner layer: no layer changes over it
            for cy in range(ny):
                for cx in range(nx):
                    x, y = (cx + 0.5) * G, (cy + 0.5) * G
                    if s[0] <= x <= s[2] and s[1] <= y <= s[3]:
                        cap[cy][cx] *= 0.5
        return cap

    def route(self, nets, cap, passes=8):
        ny, nx = len(cap), len(cap[0])
        cell = lambda p: (min(nx - 1, max(0, int(p[0] / G))), min(ny - 1, max(0, int(p[1] / G))))
        edges = []
        for net, pts in nets.items():
            for a, b in self.mst(pts):
                if cell(a) != cell(b):
                    edges.append((net, cell(a), cell(b)))
        use = [[0.0] * nx for _ in range(ny)]
        hist = [[0.0] * nx for _ in range(ny)]
        paths = {}

        def astar(a, b, pf):
            pq, seen, came = [(0, 0, a, None)], {}, {}
            while pq:
                f, g, c, prev = heapq.heappop(pq)
                if c in seen:
                    continue
                seen[c] = g
                came[c] = prev
                if c == b:
                    break
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    x, y = c[0] + dx, c[1] + dy
                    if not (0 <= x < nx and 0 <= y < ny) or (x, y) in seen:
                        continue
                    k = cap[y][x]
                    over = max(0.0, use[y][x] + 1 - k) / max(k, 0.5)
                    step = (1 + hist[y][x]) * (1 + pf * over) if (x, y) != b else 1
                    heapq.heappush(pq, (g + step + abs(x - b[0]) + abs(y - b[1]), g + step, (x, y), c))
            path, c = [], b
            while c is not None:
                path.append(c)
                c = came.get(c)
            return path

        for it in range(passes):
            for i, (net, a, b) in enumerate(edges):
                if i in paths:
                    for x, y in paths[i]:
                        use[y][x] -= 1
                paths[i] = astar(a, b, 0.5 * (it + 1))
                for x, y in paths[i]:
                    use[y][x] += 1
            for y in range(ny):
                for x in range(nx):
                    if use[y][x] > cap[y][x]:
                        hist[y][x] += 0.3 * (use[y][x] - cap[y][x]) / max(cap[y][x], 0.5)
        length = sum((len(p) - 1) * G for p in paths.values())
        return use, length, len(edges)

    @staticmethod
    def crossings(nets):
        segs = [(n, a, b) for n, pts in nets.items() for a, b in Plan.mst(pts)]

        def ccw(a, b, c):
            return (c[1] - a[1]) * (b[0] - a[0]) - (b[1] - a[1]) * (c[0] - a[0])
        k = 0
        for i in range(len(segs)):
            n1, a, b = segs[i]
            for j in range(i + 1, len(segs)):
                n2, c, d = segs[j]
                if n1 != n2 and ccw(a, b, c) * ccw(a, b, d) < 0 and ccw(c, d, a) * ccw(c, d, b) < 0:
                    k += 1
        return k, sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for _, a, b in segs)

    # ---- power and mechanics
    def power(self):
        s = centre(self.parts[BULK]["box"])
        man = lambda p: abs(p[0] - s[0]) + abs(p[1] - s[1])
        i2l = sum(i * i * man(centre(self.parts[r]["box"])) for r, i in LOADS.items())
        b = self.parts["J14"]["box"]
        link = man((min(max(s[0], b[0]), b[2]), min(max(s[1], b[1]), b[3])))
        return i2l, link

    def supports(self):
        p = [centre(self.parts[r]["box"]) for r in ("H2", "H3", "J14")]
        side = [math.dist(p[i], p[(i + 1) % 3]) for i in range(3)]
        area = abs((p[1][0] - p[0][0]) * (p[2][1] - p[0][1]) - (p[2][0] - p[0][0]) * (p[1][1] - p[0][1])) / 2
        return side, area

    def collisions(self):
        items = [(r, p) for r, p in self.parts.items()]
        tht = defaultdict(list)
        for p in self.pads:
            if p["tht"]:
                tht[p["ref"]].append(p["box"])
        hits = Counter()

        def ov(a, b):
            w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
            return w * h if w > 0.05 and h > 0.05 else 0.0
        for i in range(len(items)):
            r1, p1 = items[i]
            for j in range(i + 1, len(items)):
                r2, p2 = items[j]
                if p1["ent"] == p2["ent"] or {r1, r2} in ({"J9", "J17"}, {"J10", "J18"}):
                    continue
                a = ov(p1["box"], p2["box"]) if p1["bottom"] == p2["bottom"] else 0.0
                if not a:      # a through-hole pad of one under the body of the other, whatever the side
                    a = sum(ov(t, p2["box"]) for t in tht.get(r1, [])) + sum(ov(t, p1["box"]) for t in tht.get(r2, []))
                if a:
                    hits[tuple(sorted((p1["ent"], p2["ent"])))] += a
        out = [r for r, p in self.parts.items()
               if p["box"][0] < -0.1 or p["box"][1] < -4 or p["box"][2] > self.W + 0.1 or p["box"][3] > self.H + 4]
        return hits, out

    def score(self, png=None, name=""):
        nets, sides = self.terminals()
        cross, rats = self.crossings(nets)
        cap = self.capacity()
        use, length, nedges = self.route(nets, cap)
        ny, nx = len(cap), len(cap[0])
        util = [[use[y][x] / cap[y][x] if cap[y][x] >= 1 else (9.9 if use[y][x] > 1 else 0) for x in range(nx)] for y in range(ny)]
        over = sum(max(0.0, use[y][x] - cap[y][x]) for y in range(ny) for x in range(nx) if cap[y][x] >= 1)
        hot = sum(1 for y in range(ny) for x in range(nx) if cap[y][x] >= 1 and util[y][x] > 0.7)
        full = sum(1 for y in range(ny) for x in range(nx) if cap[y][x] >= 1 and util[y][x] > 1.0)
        mc = centre(self.parts["U801"]["box"])
        near = [(x, y) for y in range(ny) for x in range(nx)
                if abs((x + .5) * G - mc[0]) <= 14 and abs((y + .5) * G - mc[1]) <= 14 and cap[y][x] >= 1]
        mcu_u = sum(use[y][x] for x, y in near) / max(1e-9, sum(cap[y][x] for x, y in near))
        mcu_over = sum(max(0.0, use[y][x] - cap[y][x]) for x, y in near)
        i2l, link = self.power()
        side, area = self.supports()
        hits, outside = self.collisions()
        res = {"nets": len(nets), "ratsnest": rats, "cross": cross, "route": length, "hot": hot, "full": full,
               "over": over, "mcu_util": mcu_u, "mcu_over": mcu_over, "i2l": i2l, "link": link,
               "side_min": min(side), "tri": area, "collide": sum(hits.values()), "hits": hits, "outside": outside,
               "sides": sides, "mcu": mc}
        if png:
            self.draw(png, name, util, cap)
        return res

    def draw(self, path, name, util, cap):
        from PIL import Image, ImageDraw
        s = 8
        im = Image.new("RGB", (int(self.W * s) + 1, int(self.H * s) + 1), "white")
        dr = ImageDraw.Draw(im)
        for y, row in enumerate(util):
            for x, u in enumerate(row):
                if u > 0.05:
                    t = min(1.0, u / 1.0)
                    col = (255, int(255 - 200 * t), int(200 - 200 * t)) if u <= 1.0 else (150, 0, 150)
                    dr.rectangle([x * G * s, y * G * s, (x + 1) * G * s, (y + 1) * G * s], fill=col)
        for k in self.copper:
            dr.rectangle([v * s for v in k["box"]], outline=(200, 120, 0))
        for r, p in self.parts.items():
            dr.rectangle([v * s for v in p["box"]], outline=(0, 0, 160) if p["bottom"] else (90, 90, 90))
        ents = defaultdict(list)
        for r, p in self.parts.items():
            ents[p["ent"]].append(p["box"])
        for e, bs in ents.items():
            b = union(bs)
            if len(bs) > 1:
                dr.rectangle([v * s for v in b], outline=(0, 140, 0), width=2)
            dr.text((b[0] * s + 3, b[1] * s + 2), e.replace("_1", "").replace("_", " "), fill=(0, 90, 0))
        im.save(f"{path}/{name}.png")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    png = sys.argv[sys.argv.index("--png") + 1] if "--png" in sys.argv else None
    if png:
        args.remove(png)
    data = json.load(open(args[0]))
    cands = tomllib.load(open(args[1], "rb"))
    rows = []
    for name in args[2:]:
        r = Plan(data, cands[name]).score(png, name)
        rows.append((name, r))
    print(f"{'candidate':14s} rats  cross route  hot full  over | mcu util over | I2L   link | sup.min  tri | collide")
    for name, r in rows:
        print(f"{name:14s} {r['ratsnest']:5.0f} {r['cross']:5d} {r['route']:5.0f} {r['hot']:4d} {r['full']:4d} {r['over']:5.0f} |"
              f"    {r['mcu_util']:4.2f} {r['mcu_over']:4.0f} | {r['i2l']:5.0f} {r['link']:4.0f} | {r['side_min']:6.0f} {r['tri']:5.0f} | {r['collide']:5.0f}")
    for name, r in rows:
        print(f"\n== {name}: {cands[name].get('note', '')}")
        print("  free-pin sides:", ", ".join(f"{k[0]} {k[1]} {v}" for k, v in sorted(r["sides"].items())) or "-")
        for k, v in r["hits"].most_common(8):
            print(f"  collide {k[0]} x {k[1]}: {v:.0f} mm2")
        if r["outside"]:
            print("  outside the board:", " ".join(r["outside"]))


if __name__ == "__main__":
    main()
