"""UpBox hand board silkscreen: hide ref/value, functional labels on top, pin names on bottom, logo on top.
Run with KiCad's python: python.exe -I hw/tools/tidy/silk_hand.py <board> [--dry-run],
with MYLIB_LOGO set to the myLib_Logo.pretty folder. Earlier labels (marked by the UPBOX_SILK group) are replaced."""
import math, os, sys
sys.stdout.reconfigure(encoding="utf-8")
import pcbnew

BOARD = sys.argv[1]
DRY = "--dry-run" in sys.argv
LOGO_LIB = os.environ.get("MYLIB_LOGO")   # folder myLib_Logo.pretty (personal library, not in the repo)
if not LOGO_LIB:
    sys.exit("set MYLIB_LOGO to the myLib_Logo.pretty folder")
LOGO = ("Logo_WorksOnMySky_18mm", 125.5, 84.0)
GROUP = "UPBOX_SILK"
M = pcbnew.FromMM
mm = pcbnew.ToMM

b = pcbnew.LoadBoard(BOARD)
F, B = pcbnew.F_SilkS, pcbnew.B_SilkS

# --- remove an earlier run
old = [g for g in b.Groups() if g.GetName() == GROUP]
for g in old:
    items = [it for it in g.GetItems()]
    g.RemoveAll()
    b.Remove(g)
    for it in items:
        b.Remove(it)
logos = [fp for fp in b.GetFootprints() if str(fp.GetFPID().GetLibNickname()) == "myLib_Logo"]
for fp in logos:
    b.Remove(fp)
if old or logos:   # proxies go stale after Remove(): save the cleaned board, start again in a fresh process
    import subprocess
    if DRY:
        sys.exit("an earlier run is on the board: run without --dry-run (it replaces it)")
    b.Save(BOARD)
    print("removed the earlier run")
    sys.exit(subprocess.run([sys.executable, "-I", __file__, BOARD]).returncode)

# --- hide ref/value on silk
hidden = 0
for fp in b.GetFootprints():
    for t in (fp.Reference(), fp.Value()):
        if t.GetLayer() in (F, B) and t.IsVisible():
            t.SetVisible(False); hidden += 1

# --- obstacles per silk layer
def rect_of(bb, pad=0.0):
    return (mm(bb.GetLeft()) - pad, mm(bb.GetTop()) - pad, mm(bb.GetRight()) + pad, mm(bb.GetBottom()) + pad)

hard = {F: [], B: []}
soft = {F: [], B: []}          # courtyards: avoid if possible (text under a part is invisible)
for fp in b.GetFootprints():
    for p in fp.Pads():
        r = rect_of(p.GetBoundingBox(), 0.2)
        if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
            r = r + (fp.GetReference() + ' pad ' + p.GetNumber(),); hard[F].append(r); hard[B].append(r)
        else:
            hard[B if p.IsOnLayer(pcbnew.B_Cu) else F].append(r + (fp.GetReference() + ' smd ' + p.GetNumber(),))
    for g in fp.GraphicalItems():
        if g.GetLayer() in (F, B) and (g.GetClass() != "PCB_TEXT" or g.IsVisible()):
            if g.GetClass() == "PCB_SHAPE" and g.GetShape() == pcbnew.SHAPE_T_SEGMENT:
                s, e = g.GetStart(), g.GetEnd()        # segments as thin boxes along them (sampled)
                n = max(1, int(mm((e - s).EuclideanNorm()) / 0.3))
                for i in range(n + 1):
                    x = mm(s.x + (e.x - s.x) * i / n); y = mm(s.y + (e.y - s.y) * i / n)
                    hard[g.GetLayer()].append((x - 0.2, y - 0.2, x + 0.2, y + 0.2, fp.GetReference() + ' silk'))
            else:
                hard[g.GetLayer()].append(rect_of(g.GetBoundingBox(), 0.15) + (fp.GetReference() + ' ' + g.GetClass(),))
    side = B if fp.IsFlipped() else F
    cy = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
    if cy.OutlineCount():
        soft[side].append((fp.GetReference(), rect_of(cy.BBox(), 0.0)))
e = b.GetBoardEdgesBoundingBox()
EX0, EY0, EX1, EY1 = mm(e.GetLeft()) + 0.6, mm(e.GetTop()) + 0.6, mm(e.GetRight()) - 0.6, mm(e.GetBottom()) - 0.6

def hits(r, lst):
    return any(r[0] < o[2] and r[2] > o[0] and r[1] < o[3] and r[3] > o[1] for o in lst)

group = pcbnew.PCB_GROUP(b); group.SetName(GROUP)
placed = []
report = []

def mktext(txt, layer, x, y, h, rot):
    t = pcbnew.PCB_TEXT(b)
    t.SetText(txt); t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(M(h), M(h))); t.SetTextThickness(M(0.15 if h >= 0.9 else 0.13))
    t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER); t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
    t.SetMirrored(layer == B)
    t.SetTextAngleDegrees(rot)
    t.SetPosition(pcbnew.VECTOR2I(M(x), M(y)))
    return t

def trect(txt, x, y, h, rot, pad=0.1):
    w = sum(0.95 if c in 'MW' else 0.8 for c in txt) * h + 0.15 + 2 * pad; hh = h * 1.15 + 2 * pad
    if rot % 180: w, hh = hh, w
    return (x - w / 2, y - hh / 2, x + w / 2, y + hh / 2)

def place(txt, layer, ax, ay, h=1.0, rots=(0,), maxr=6.0, own=None, fixed=False, cands=()):
    """Nearest free spot to (ax, ay). own = refs whose courtyard may be overlapped."""
    best = None
    steps = [(0.0, 0.0)] if fixed else [(0.0, 0.0)] + [
        (r * math.cos(a), r * math.sin(a))
        for r in [i * 0.25 for i in range(1, int(maxr / 0.25) + 1)]
        for a in [k * math.pi / max(4, int(r * 8)) for k in range(2 * max(4, int(r * 8)))]]
    trials = [(cx - ax, cy - ay, (crot,)) for cx, cy, crot in cands] + [(dx, dy, rots) for dx, dy in steps]
    for tier in (0, 1):
        for dx, dy, rr in trials:
            for rot in rr:
                r = trect(txt, ax + dx, ay + dy, h, rot)
                if r[0] < EX0 or r[1] < EY0 or r[2] > EX1 or r[3] > EY1:
                    continue
                if hits(r, hard[layer]) or hits(r, placed_rects[layer]):
                    continue
                if tier == 0 and hits(r, [o for ref, o in soft[layer] if ref not in (own or ())]):
                    continue
                best = (rot, r, dx, dy, tier); break
            if best: break
        if best: break
    if not best:
        report.append(f"NO ROOM  {txt!r} on {'B' if layer == B else 'F'} near ({ax:.1f},{ay:.1f})")
        return None
    rot, r, dx, dy, tier = best
    t = mktext(txt, layer, ax + dx, ay + dy, h, rot)
    if dx or dy:
        r0 = trect(txt, ax, ay, h, rots[0])
        why = [o[4] for o in hard[layer] + placed_rects[layer] if r0[0] < o[2] and r0[2] > o[0] and r0[1] < o[3] and r0[3] > o[1]]
        report.append(f'    {txt!r} first spot {tuple(round(v,2) for v in r0)} blocked by {why[:4]}')
    placed_rects[layer].append(r + ('label ' + txt,))
    b.Add(t); group.AddItem(t)
    off = math.hypot(dx, dy)
    report.append(f"{'F' if layer == F else 'B'} {txt!r:14} at ({ax+dx:.2f},{ay+dy:.2f}) off {off:.2f}"
                  f"{'  over a courtyard' if tier else ''}")
    return t

placed_rects = {F: [], B: []}

# --- logo on top
lx, ly = LOGO[1], LOGO[2]
logo = pcbnew.FootprintLoad(LOGO_LIB, LOGO[0])
logo.SetFPID(pcbnew.LIB_ID("myLib_Logo", LOGO[0])); logo.SetReference("LOGO1")
logo.SetPosition(pcbnew.VECTOR2I(M(lx), M(ly))); logo.SetLocked(True)
b.Add(logo)
rad = float(LOGO[0].split("_")[-1][:-2]) / 2
placed_rects[F].append((lx - rad, ly - rad, lx + rad, ly + rad))

def fp(ref):
    return b.FindFootprintByReference(ref)
def pad(ref, num):
    for p in fp(ref).Pads():
        if p.GetNumber() == num:
            q = p.GetPosition(); return mm(q.x), mm(q.y)
def crt(ref):
    return rect_of(fp(ref).GetCourtyard(pcbnew.F_CrtYd).BBox())

# ===== top: board name under the logo
place("UpBox Base Unit v1", F, lx, ly + rad + 1.6, h=1.2, maxr=2)

# ===== top: connectors on the back edge (y small): label just inside the courtyard
place("12V IN", F, 40.0, 44.5, rots=(90,), maxr=3, own=["J1"])
for ref, txt in [("J6", "HOST 5A"), ("J7", "OUT1 3A"), ("J8", "OUT2 3A"),
                 ("J11", "STEPPER 1"), ("J3", "AMBIENT"), ("J2", "USB")]:
    r = crt(ref); place(txt, F, (r[0] + r[2]) / 2, r[3] + 0.9, own=[ref])
# front edge (y large)
for ref, txt in [("J9", "DEW 1"), ("J4", "PROBE 1"), ("J10", "DEW 2"), ("J5", "PROBE 2"),
                 ("J12", "STEPPER 2"), ("J13", "FLAT PANEL")]:
    r = crt(ref); place(txt, F, (r[0] + r[2]) / 2, r[1] - 0.9, own=[ref, "J17", "J18"])
# inner connectors
r = crt("J14"); place("EXT LINK", F, (r[0] + r[2]) / 2, r[3] + 0.9, own=["J14"], maxr=3,
                       cands=[((r[0] + r[2]) / 2, r[1] - 0.9, 0), (r[0] - 0.9, (r[1] + r[3]) / 2, 90)])
place("1", F, pad("J14", "1")[0] + 1.6, pad("J14", "1")[1], h=0.8, maxr=1, own=["J14"])
r = crt("J15"); place("SWD", F, (r[0] + r[2]) / 2, r[1] - 0.8, own=["J15"])
r = crt("J16"); place("FAN", F, r[2] + 1.5, (r[1] + r[3]) / 2, rots=(90, 0), own=["J16"])

# test points: net names
for ref, txt in [("TP201", "VIN"), ("TP202", "12V TAP"), ("TP203", "12V"), ("TP204", "GND"),
                 ("TP205", "PGD"), ("TP206", "ALERT"), ("TP301", "3V3"), ("TP302", "GND"),
                 ("TP303", "CASE"), ("TP701", "VMOT"), ("TP702", "FLT"), ("TP703", "GND")]:
    x, y = pad(ref, "1"); w = len(txt) * 0.8 * 0.72 + 0.15; d = 1.3
    place(txt, F, x, y - 1.6, h=0.8, maxr=4, own=[ref],
          cands=[(x + d + w / 2, y, 0), (x - d - w / 2, y, 0), (x, y - d - 0.5, 0), (x, y + d + 0.5, 0)])

# panel LEDs (power, status green, status red) - small, vertical under each LED
# top has no room next to them: on the bottom, right behind each LED
for ref, txt in [("D1903", "PWR"), ("D1901", "STA"), ("D1902", "ERR")]:
    q = fp(ref).GetPosition(); place(txt, B, mm(q.x), mm(q.y) + 0.4, h=0.8, rots=(90,), maxr=1.0)

# ===== bottom: pin names (mirrored text, read from below)
LINK = {"+12V_IN": "12V", "GND": "GND", "+3V3": "3V3", "/I2C_INT_SDA": "SDA", "/I2C_INT_SCL": "SCL",
        "/IN_PO6_EXT": "PO6", "/IN_DEW3": "DEW3", "/IN_DEW4": "DEW4", "/STEP_EFUSE_EN_EXT": "STEN",
        "/ENN_EXT": "ENN", "/HOME3": "HOM3", "/DIAG3": "DIA3", "/DEN_EXT": "DEN", "/DIR3": "DIR3",
        "/STEP3": "STP3", "/TMC_UART": "UART", "/LINK_SPARE1": "SP1", "/LINK_SPARE2": "SP2",
        "/LINK_SPARE3": "SP3", "/LINK_SPARE4": "SP4", "/LINK_SPARE5": "SP5"}
for p in fp("J14").Pads():
    x, y = mm(p.GetPosition().x), mm(p.GetPosition().y)
    txt = LINK[p.GetNetname()]
    w = sum(0.95 if c in 'MW' else 0.72 for c in txt) * 0.8 + 0.15
    dx = (1.2 + w / 2) * (1 if int(p.GetNumber()) % 2 else -1)
    place(txt, B, x + dx, y, h=0.8, maxr=0.6, own=["J14"])
place("1", B, pad("J14", "1")[0], pad("J14", "1")[1] - 1.7, h=0.8, maxr=0.5)
place("EXT LINK", B, 72.7, crt("J14")[3] + 1.0, maxr=1.5)

for num, txt in [("1", "GND"), ("2", "CLK"), ("3", "DIO")]:
    x, y = pad("J15", num); place(txt, B, x, y + 2.5, h=0.8, rots=(90,), maxr=0.8)
place("SWD", B, 81.0, 75.2, maxr=1.5)
for num, txt in [("1", "GND"), ("2", "12V"), ("3", "TACH"), ("4", "PWM")]:
    x, y = pad("J16", num); place(txt, B, x - 2.4, y, h=0.8, maxr=0.8)
place("FAN", B, 91.0, 108.6, maxr=1.5)

def microfit(ref, names, title):
    ys = sorted({pad(ref, n)[1] for n in names})
    for n, txt in names.items():
        x, y = pad(ref, n)
        ty = y + 1.75 if y == max(ys) else y - 1.75
        place(txt, B, x, ty, h=0.8, maxr=0.6)
microfit("J11", {"1": "GND", "2": "B2", "3": "A2", "4": "HOME", "5": "B1", "6": "A1"}, "STEPPER 1")
microfit("J12", {"1": "GND", "2": "B2", "3": "A2", "4": "HOME", "5": "B1", "6": "A1"}, "STEPPER 2")
microfit("J13", {"1": "GND", "2": "12V", "3": "LED-", "4": "SRV"}, "FLAT PANEL")
for ref in ("J6", "J7", "J8"):
    for n, txt in (("1", "+"), ("2", "-")):
        x, y = pad(ref, n); place(txt, B, x + 1.9, y, h=1.0, maxr=0.6)
for ref, txt in [("J11", "STEPPER 1"), ("J6", "HOST 5A"), ("J7", "OUT1"), ("J8", "OUT2")]:
    x, y = pad(ref, "1"); place(txt, B, (crt(ref)[0] + crt(ref)[2]) / 2, crt(ref)[3] + 1.6, maxr=1.5)
for ref, txt in [("J12", "STEPPER 2"), ("J13", "FLAT PANEL")]:
    place(txt, B, (crt(ref)[0] + crt(ref)[2]) / 2, crt(ref)[1] - 1.7, maxr=1.5)

b.Add(group)
print(f"hid {hidden} ref/value texts; logo {LOGO[0]} on top at ({lx},{ly})")
print("\n".join(report))
if not DRY:
    b.Save(BOARD)
    print("saved")
