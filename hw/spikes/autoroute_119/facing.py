"""Pin facing review (#119): permute the movable MCU nets over the movable pins so each leaves the LQFP on the side
that faces its target. Legality follows fw/pinmap/README (probe pins, EXTI lines, weak pins, G0B0 signals).
usage: facing.py board.kicad_pcb out.json [--probe-step]"""
import json, math, re, sys, itertools, collections
import pcbnew

PCB, OUT = sys.argv[1:3]
PROBE_STEP = "--probe-step" in sys.argv
ox, oy = 37.5, 36.3
mm = pcbnew.ToMM
b = pcbnew.LoadBoard(PCB)
mcu = {p["name"]: p for p in json.load(open("hw/pins/mcu_pins.json"))["pins"]}
num2name = {str(p["number"]): n for n, p in mcu.items()}

def sigs(path):  # pin name -> set of signals
    x = open(path, encoding="utf-8").read()
    return {m.group(1): set(re.findall(r'Name="([^"]+)"', m.group(2)))
            for m in re.finditer(r'<Pin Name="([^"]+)" Position="\d+" Type="[^"]*"(?: Variant="[^"]*")?>(.*?)</Pin>', x, re.S)}
g1, g0 = sigs("fw/pinmap/st/STM32G0B1R(B-C-E)Tx.xml"), sigs("fw/pinmap/st/STM32G0B0RETx.xml")
short = lambda n: n.split("-")[0].split(" ")[0]
def timers(pin):
    a = {s for s in g1.get(pin, set()) if re.match(r"TIM(1|3|4)_CH\d$", s)}
    b0 = g0.get(pin, g0.get(short(pin), set()))
    return {s for s in a if s in b0}

# pools (fw/pinmap/README: bootloader probe rules, #154)
NONPROBE = ["PA15", "PB5", "PC3", "PC7", "PC8", "PC9", "PD2", "PD6", "PC0", "PC12", "PC2", "PD3", "PD4", "PD8", "PD9",
            "PC6", "PB9", "PA8"]
PROBE_LOW = ["PA7", "PB12", "PB13", "PB15", "PD0"]      # bootloader SPI/FDCAN inputs: outputs pulled down only
DRIVEN_HIGH = ["PC10", "PD1"]                            # bootloader TX, driven high: DIR lines tolerate it
PULLUP = ["PC11", "PA10"]                                # USART RX probes: outputs pulled up only
WEAK = ["PC13", "PC14-OSC32_IN (PC14)", "PC15-OSC32_OUT (PC15)"]
POOL = NONPROBE + PROBE_LOW + DRIVEN_HIGH + PULLUP + WEAK

def kind(net, sig, bias):
    if net.startswith("STEP") and net[4:].isdigit(): return "step"
    if net.startswith("DIR"): return "dir"
    if sig.startswith("GPXTI"): return "exti"
    if bias and bias.startswith("pull-up"): return "out_pu"
    return "out_pd"
nets = {mcu[p]["net"]: dict(pin=p, kind=kind(mcu[p]["net"], mcu[p]["signal"], mcu[p]["bias"])) for p in POOL}
exti_line = lambda pin: int(re.match(r"P[A-F](\d+)", short(pin)).group(1))
FIXED_LINES = {10}  # FAN_TACH on PB10

def legal(net, pin):
    k = nets[net]["kind"]
    if pin in WEAK: return k == "exti" and (net.startswith("HOME") or net == "VBUS_SENSE")
    if k == "step":
        return bool(timers(pin)) and (pin in NONPROBE or (PROBE_STEP and pin in PROBE_LOW))
    if k == "dir": return pin in NONPROBE + DRIVEN_HIGH + (PROBE_LOW if PROBE_STEP else [])
    if k == "exti": return pin in NONPROBE
    if k == "out_pu": return pin in NONPROBE + PULLUP
    return pin in NONPROBE + PROBE_LOW

def valid(assign):  # assign: net -> pin
    lines = [exti_line(p) for n, p in assign.items() if nets[n]["kind"] == "exti"]
    if len(lines) != len(set(lines)) or FIXED_LINES & set(lines): return False
    tims = []
    for n, p in assign.items():
        if nets[n]["kind"] == "step":
            ts = {t.split("_")[0] for t in timers(p)}
            tims.append(ts)
    # each STEP needs its own timer
    return any(len(set(c)) == len(c) for c in itertools.product(*tims))

# geometry: pad positions in board frame
pad = {}
far = collections.defaultdict(lambda: collections.defaultdict(list))
for fp in b.GetFootprints():
    for p in fp.Pads():
        x, y = mm(p.GetPosition().x) - ox, mm(p.GetPosition().y) - oy
        if fp.GetReference() == "U801":
            pad[num2name.get(p.GetNumber())] = (x, y)
        elif p.GetNetname():
            if math.hypot(x - 72.0, y - 49.5) > 8.5:
                far[p.GetNetname().lstrip("/")][fp.GetSheetname() or fp.GetReference()].append((x, y))
targets = {n: [tuple(sum(c) / len(v) for c in zip(*v)) for v in far[n].values()] for n in far}
X0, X1, Y0, Y1 = 66.3 - 1.0, 77.7 + 1.0, 43.8 - 1.0, 55.2 + 1.0   # pin field + 1 mm
CORN = [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]

def normal(xy):
    x, y = xy
    if abs(x - 66.3) < 0.2: return (-1, 0)
    if abs(x - 77.7) < 0.2: return (1, 0)
    if abs(y - 43.8) < 0.2: return (0, -1)
    return (0, 1)

def seg_hits_box(a, b):
    for t in [i / 40 for i in range(1, 40)]:
        x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        if X0 + 0.05 < x < X1 - 0.05 and Y0 + 0.05 < y < Y1 - 0.05: return True
    return False

def path(pin, t):
    xy = pad[pin]; n = normal(xy)
    e = (xy[0] + n[0] * 1.6, xy[1] + n[1] * 1.6)
    if not seg_hits_box(e, t): return [xy, e, t]
    best = None
    for c in CORN:
        if not seg_hits_box(e, c) and not seg_hits_box(c, t):
            L = math.dist(e, c) + math.dist(c, t)
            if best is None or L < best[0]: best = (L, [xy, e, c, t])
    if best: return best[1]
    for c1, c2 in itertools.permutations(CORN, 2):
        if not seg_hits_box(e, c1) and not seg_hits_box(c1, c2) and not seg_hits_box(c2, t):
            L = math.dist(e, c1) + math.dist(c1, c2) + math.dist(c2, t)
            if best is None or L < best[0]: best = (L, [xy, e, c1, c2, t])
    return best[1]

plen = lambda pts: sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
def cost(net, pin): return sum(plen(path(pin, t)) for t in targets.get(net, []))
def away(net, pin):
    return sum(len(path(pin, t)) > 3 for t in targets.get(net, []))

def crossings(assign):
    segs = []
    for n, p in assign.items():
        for t in targets.get(n, []):
            pts = path(p, t); segs += [(n, a, b) for a, b in zip(pts[1:], pts[2:])]
    def X(p1, p2, p3, p4):
        d = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return d(p1, p2, p3) * d(p1, p2, p4) < 0 and d(p3, p4, p1) * d(p3, p4, p2) < 0
    return sum(X(a1, b1, a2, b2) for (n1, a1, b1), (n2, a2, b2) in itertools.combinations(segs, 2) if n1 != n2)

start = {n: v["pin"] for n, v in nets.items()}
assert valid(start), "current assignment fails the legality model"
A = dict(start)
if '--seed' in sys.argv:
    for l in json.load(open(sys.argv[sys.argv.index('--seed') + 1]))['log'][:9]:
        A[l[1]], A[l[2]] = A[l[2]], A[l[1]]
total = lambda A: sum(cost(n, p) for n, p in A.items())
before = total(A)
log = []
improved = True
while improved:
    improved = False; best = (0, None)
    ns = list(A)
    for i, a in enumerate(ns):
        for c in ns[i + 1:]:
            pa, pc = A[a], A[c]
            if not (legal(a, pc) and legal(c, pa)): continue
            d = cost(a, pc) + cost(c, pa) - cost(a, pa) - cost(c, pc)
            if d < best[0] - 0.05:
                B = dict(A); B[a], B[c] = pc, pa
                if valid(B): best = (d, B, (a, c))
    if best[1]: A = best[1]; improved = True; log.append((round(best[0], 1), best[2][0], best[2][1], A[best[2][0]], A[best[2][1]], crossings(A)))

side = lambda pin: {(-1, 0): "L", (1, 0): "R", (0, -1): "T", (0, 1): "B"}[normal(pad[pin])]
rows = []
for n in sorted(A, key=lambda n: mcu[start[n]]["number"]):
    o, w = start[n], A[n]
    rows.append(dict(net=n, kind=nets[n]["kind"], old=o, old_no=mcu[o]["number"], old_side=side(o), old_away=away(n, o),
                     new=w, new_no=mcu[w]["number"], new_side=side(w), new_away=away(n, w),
                     old_mm=round(cost(n, o), 1), new_mm=round(cost(n, w), 1),
                     timer=sorted(timers(w)) if nets[n]["kind"] == "step" else []))
res = dict(log=log, probe_step=PROBE_STEP, before_mm=round(before, 1), after_mm=round(total(A), 1),
           away_before=sum(away(n, p) for n, p in start.items()), away_after=sum(away(n, p) for n, p in A.items()),
           cross_before=crossings(start), cross_after=crossings(A), moved=sum(r["old"] != r["new"] for r in rows), rows=rows)
json.dump(res, open(OUT, "w"), indent=1)
print({k: v for k, v in res.items() if k not in ('rows', 'log')})
for i, l in enumerate(log): print(f'swap {i+1:2}: {l[0]:6} mm  {l[1]} -> {l[3]}, {l[2]} -> {l[4]}  crossings {l[5]}')
for r in rows:
    flag = "" if r["old"] == r["new"] else "  <-"
    print(f"{r['net']:20} {r['kind']:6} {r['old_no']:2} {r['old']:6} {r['old_side']} away{r['old_away']} {r['old_mm']:6}  ->  "
          f"{r['new_no']:2} {r['new']:6} {r['new_side']} away{r['new_away']} {r['new_mm']:6} {' '.join(r['timer'])}{flag}")
