"""Floorplan R3 spike: assign the MCU pins for a floorplan candidate, inside the pin map's rules.

    python pins.py board.json candidates.toml <candidate> [--write out.json]

Every MCU net wants the pin nearest to where the rest of the net lies in the candidate. The solver gives each
net a pin its signal can use (ST's pin data for the G0B1 and the G0B0, the rules of fw/pinmap/README.md), at the
least total distance, for each of the four MCU rotations. The result is checked with fw/pinmap/pinmap.py's own
check before it is printed. Nothing is written to the .ioc: that stays a CubeMX edit (ADR 0009).
"""
import itertools
import json
import pathlib
import re
import sys
import tomllib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "fw" / "pinmap"))
import pinmap  # noqa: E402
from plan import Plan, centre  # noqa: E402

# fw/pinmap/README.md, "How the choices were made"
PROBE = {"PA2", "PA3", "PA9", "PA10", "PC10", "PC11", "PB6", "PB7", "PB10", "PB11", "PA4", "PA5", "PA6", "PA7",
         "PB12", "PB13", "PB14", "PB15", "PD0", "PD1"}          # the ROM bootloader listens on these
DRIVEN_HIGH = {"PA9", "PA2", "PC10", "PD1", "PA6", "PB14"}      # and drives these high (#154)
RX_HIGH = {"PA10", "PC11", "PA3"}                               # outputs here are pulled high
WEAK = {"PC13", "PC14", "PC15"}
ADC_CLEAN = {"PA0", "PA1", "PC4", "PC5", "PB0", "PB1", "PB2"}
STEP_TIMERS = ("TIM1", "TIM3", "TIM4")
FIXED = {"USB_DM": "PA11", "USB_DP": "PA12", "SWDIO": "PA13", "SWCLK": "PA14", "LIGHT_SET": "PA4",
         "LIGHT_PWM": "PC1", "SERVO_OUT": "PB8", "OSC_IN": "PF0", "OSC_OUT": "PF1"}
ON_WHEN_HIGH = re.compile(r"IN_|DEN_|HSWAP_UVLO_LATCH|.*EFUSE_EN")
HARMLESS = re.compile(r"DIR\d|LINK_SPARE")
BIG = 1e6


def hungarian(cost):
    """Rows to columns at least total cost (rows <= columns). Returns the column of each row."""
    n, m = len(cost), len(cost[0])
    u, v, p, way = [0.0] * (n + 1), [0.0] * (m + 1), [0] * (m + 1), [0] * (m + 1)
    for i in range(1, n + 1):
        p[0], j0 = i, 0
        minv, used = [float("inf")] * (m + 1), [False] * (m + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], float("inf"), 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j], way[j] = cur, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            p[j0] = p[way[j0]]
            j0 = way[j0]
    out = [0] * n
    for j in range(1, m + 1):
        if p[j]:
            out[p[j] - 1] = j - 1
    return out


class Pins:
    def __init__(self):
        self.kv = pinmap.parse_ioc()
        self.board = pinmap.load_board()
        self.b1, self.b0 = pinmap.load_st(pinmap.G0B1_XML), pinmap.load_st(pinmap.G0B0_XML)
        self.now = {p["label"] or {"RCC_OSC_IN": "OSC_IN", "RCC_OSC_OUT": "OSC_OUT"}[p["signal"]]: (n, p["signal"])
                    for n, p in pinmap.ioc_pins(self.kv).items()}
        self.bias = {k: v.get("bias") for k, v in self.board["mcu"].items()}
        self.names = [n for n, v in self.b1.items() if v[1] == "I/O" and n not in pinmap.NEVER and n in self.b0]
        self.pos = {n: self.b1[n][0] for n in self.names}

    def has(self, name, pat):
        f = lambda st: [s for s in st[name][2] if re.fullmatch(pat, s)]
        return sorted(set(f(self.b1)) & set(f(self.b0)))

    def kind(self, label):
        s = self.now[label][1]
        if s.startswith("ADC1"):
            return "adc"
        if re.match(r"S_TIM[134]_", s):
            return "step"
        if s.startswith("GPXTI"):
            return "exti"
        return {"GPIO_Output": "out", "GPIO_Analog": "spare", "S_TIM15_CH2": "fanpwm", "USART2_TX": "uart",
                "I2C1_SCL": "i2c", "I2C1_SDA": "i2c", "I2C2_SCL": "i2c", "I2C2_SDA": "i2c"}.get(s, "fixed")

    def allowed(self, label, name, timer=None):
        """The signal this net would use on this pin, or None."""
        sh, k = pinmap.short(name), self.kind(label)
        if label in FIXED:
            return self.now[label][1] if sh == FIXED[label] and "[PA11]" not in name and "[PA12]" not in name else None
        if k == "adc":
            ok = sh in ADC_CLEAN or (label == "SERVO_VSENSE" and sh == "PA2")
            s = self.has(name, r"ADC1_IN\d+")
            return s[0] if ok and s else None
        if k == "step":
            s = self.has(name, timer + r"_CH[1-4]")
            return "S_" + s[0] if s and sh not in WEAK and sh not in RX_HIGH else None
        if k == "fanpwm":
            return "S_TIM15_CH2" if self.has(name, "TIM15_CH2") else None
        if k == "uart":
            s = [x for x in self.has(name, r"USART\d_TX") if not x.startswith("USART3")]
            return s[0] if s and sh not in PROBE and sh not in WEAK and sh != "PA14" else None
        if k == "exti":
            if sh in PROBE and label != "FAN_TACH" or sh in DRIVEN_HIGH:
                return None
            if sh in WEAK and not re.match(r"HOME|VBUS_SENSE|HSWAP_PGD", label):
                return None
            return f"GPXTI{int(sh[2:])}"
        if k == "out":
            if sh in WEAK:
                return None
            if sh in DRIVEN_HIGH and ON_WHEN_HIGH.match(label):
                return None
            if sh in RX_HIGH and not (str(self.bias.get(label)).startswith("pull-up") or HARMLESS.match(label)):
                return None
            if sh in PROBE and not (self.bias.get(label) or HARMLESS.match(label)):
                return None
            return "GPIO_Output"
        if k == "spare":
            return "GPIO_Analog" if sh not in WEAK else None
        return None

    def i2c_options(self):
        """(instance, SCL pin, SDA pin) choices; the two buses take different instances."""
        out = []
        for inst in ("I2C1", "I2C2", "I2C3"):
            scl = [n for n in self.names if self.has(n, inst + "_SCL")]
            sda = [n for n in self.names if self.has(n, inst + "_SDA")]
            out += [(inst, a, b) for a in scl for b in sda
                    if abs(self.pos[a] - self.pos[b]) <= 2 and not {pinmap.short(a), pinmap.short(b)} & DRIVEN_HIGH]
        return out

    def check_rules(self, assign):
        """This file's rules on an assignment {label: (pin name, signal)}; used on today's pin map as a self-test."""
        bad = []
        for label, (name, sig) in assign.items():
            if self.kind(label) == "i2c":
                continue
            t = re.match(r"S_(TIM\d+)_", sig)
            if self.allowed(label, name, t.group(1) if t else None) is None:
                bad.append(f"{label} on {name}")
        return bad

    def solve(self, want, pinxy):
        """want {label: (x, y)}, pinxy {position: (x, y)}. Returns (cost, {label: (pin name, signal)})."""
        labels = [l for l in self.now if self.kind(l) != "i2c"]
        weight = {l: 0.2 if self.kind(l) == "spare" else 1.0 for l in self.now}
        dist = lambda l, n: weight[l] * (abs(pinxy[self.pos[n]][0] - want[l][0]) + abs(pinxy[self.pos[n]][1] - want[l][1])) if l in want else 0.0
        steps = sorted(l for l in labels if self.kind(l) == "step")
        opts = self.i2c_options()
        best = (float("inf"), None)
        for a in opts:
            for b in opts:
                if a[0] == b[0] or {a[1], a[2]} & {b[1], b[2]} or {pinmap.short(b[1]), pinmap.short(b[2])} & PROBE:
                    continue
                taken = {self.pos[n] for n in (a[1], a[2], b[1], b[2])}
                base = (dist("I2C_INT_SCL", a[1]) + dist("I2C_INT_SDA", a[2])
                        + dist("I2C_AMB_SCL", b[1]) + dist("I2C_AMB_SDA", b[2]))
                if base >= best[0]:
                    continue
                cols = [n for n in self.names if self.pos[n] not in taken]
                for perm in itertools.permutations(STEP_TIMERS):
                    timer = dict(zip(steps, perm))
                    forbid, ok = set(), False
                    for _ in range(12):                      # EXTI lines and positions must be unique: repair loop
                        cost = [[dist(l, n) if (l, n) not in forbid and self.allowed(l, n, timer.get(l)) else BIG
                                 for n in cols] for l in labels]
                        col = hungarian(cost)
                        total = base + sum(cost[i][c] for i, c in enumerate(col))
                        if total >= BIG:
                            break
                        res = {l: (cols[c], self.allowed(l, cols[c], timer.get(l))) for l, c in zip(labels, col)}
                        seen, clash = {}, None
                        for l, (n, s) in res.items():
                            key = ("pos", self.pos[n])
                            keys = [key] + ([("exti", s)] if s.startswith("GPXTI") else [])
                            for k in keys:
                                if k in seen:
                                    clash = (l, n) if dist(l, n) <= dist(seen[k], res[seen[k]][0]) else (seen[k], res[seen[k]][0])
                                seen[k] = l
                        if not clash:
                            ok = True
                            break
                        forbid.add(clash)
                    if ok and total < best[0]:
                        res.update({"I2C_INT_SCL": (a[1], a[0] + "_SCL"), "I2C_INT_SDA": (a[2], a[0] + "_SDA"),
                                    "I2C_AMB_SCL": (b[1], b[0] + "_SCL"), "I2C_AMB_SDA": (b[2], b[0] + "_SDA")})
                        best = (total, res)
        return best

    def validate(self, assign):
        """Run pinmap.py's own check on the assignment."""
        kv = {k: v for k, v in self.kv.items() if not re.match(r"(P[A-F]\d|Mcu\.Pin)", k)}
        real = [(n, s, None if l.startswith("OSC_") else l) for l, (n, s) in assign.items()]
        virt = [self.kv[f"Mcu.Pin{i}"] for i in range(int(self.kv["Mcu.PinsNb"])) if self.kv[f"Mcu.Pin{i}"].startswith("VP_")]
        for i, n in enumerate([r[0] for r in real] + virt):
            kv[f"Mcu.Pin{i}"] = n
        kv["Mcu.PinsNb"] = str(len(real) + len(virt))
        for n, s, l in real:
            kv[f"{n}.Signal"] = s
            if l:
                kv[f"{n}.GPIO_Label"] = l
        return pinmap.check(kv, self.board, self.b1, self.b0)


def geometry(data, cand, rot):
    """Where each MCU net wants to leave, and where each pin position sits, with the MCU block turned by rot."""
    c = json.loads(json.dumps(cand))
    m = c.setdefault("moves", {}).setdefault("MCU_1", {})
    m["rot"] = (m.get("rot", 0) + rot) % 360
    c["free"] = sorted(set(c.get("free", [])) | {"U801"})
    p = Plan(data, c)
    pinxy = {int(q["num"]): centre(q["box"]) for q in p.pads if q["ref"] == "U801"}
    want = {}
    nets = {}
    for q in p.pads:
        nets.setdefault(q["net"], []).append((q["ref"], centre(q["box"])))
    for net, ts in nets.items():
        if not any(r == "U801" for r, _ in ts):
            continue
        others = [xy for r, xy in ts if r != "U801"]
        if others:
            label = {"Net-(U801-PF0)": "OSC_IN", "Net-(U801-PF1)": "OSC_OUT"}.get(net, net.lstrip("/"))
            want[label] = (sum(x for x, _ in others) / len(others), sum(y for _, y in others) / len(others))
    return want, pinxy, c


def main():
    data = json.load(open(sys.argv[1]))
    cand = tomllib.load(open(sys.argv[2], "rb"))[sys.argv[3]]
    P = Pins()
    bad = P.check_rules({l: v for l, v in P.now.items()})
    print("self-test, today's pin map against this file's rules:", "passes" if not bad else bad)
    rows = []
    for rot in (0, 90, 180, 270):
        want, pinxy, c = geometry(data, cand, rot)
        cost, res = P.solve(want, pinxy)
        if res is None:
            print(f"rot {rot}: no assignment")
            continue
        errs = P.validate(res)
        keep = sum(1 for l, (n, s) in res.items() if P.now[l][0] == n)
        print(f"rot {rot:3d}: distance {cost:6.0f} mm, {keep} of {len(res)} nets keep their pin, pinmap check: "
              + ("passes" if not errs else f"{len(errs)} errors, first: {errs[0]}"))
        rows.append((cost, rot, res, errs))
    rows = [r for r in rows if not r[3]] or rows
    cost, rot, res, errs = min(rows)
    print(f"\nbest: rot {rot}")
    for l, (n, s) in sorted(res.items(), key=lambda kv: P.pos[kv[1][0]]):
        was = P.now[l]
        print(f"  {P.pos[n]:2d} {pinmap.short(n):5s} {l:20s} {s:14s}" + ("" if was[0] == n else f"  was {P.pos[was[0]]:2d} {pinmap.short(was[0])} {was[1]}"))
    if "--write" in sys.argv:
        out = {"rot": rot, "pads": {str(P.pos[n]): l for l, (n, s) in res.items()},
               "signals": {l: [n, s] for l, (n, s) in res.items()}}
        json.dump(out, open(sys.argv[sys.argv.index("--write") + 1], "w"), indent=1)


if __name__ == "__main__":
    main()
