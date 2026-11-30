"""UpBox hand board silkscreen: hide ref/value, functional labels on top, pin names on bottom, logo on top.

    python.exe -I hw/tools/tidy/silk_hand.py <board> [--dry-run]      (KiCad's python)

MYLIB_LOGO must name the myLib_Logo.pretty folder (personal library, not in the repo). Earlier labels (the
UPBOX_SILK group) and the logo are replaced.

Rules every label is placed by (a label that can't meet them is reported, never forced):
  - JLCPCB legend: text >= 1.0 mm high with a stroke of height/6 (>= 0.15 mm, the 1:6 ratio JLC prefers), and
    >= CLR_PAD from any pad or hole (JLC: 0.15 mm), so nothing is clipped by the mask openings
  - readable after assembly: never under a part's body (its fab outline) or on its silk
  - not confusing: a label is the nearest label-able thing to what it names (a test point label is closer to its
    own pad than to any other test point, a pin name closer to its pin than to the neighbouring pins, a connector
    name closer to its connector than to any other), and labels of different things keep CLR_OTHER apart
  - close: the nearest free spot wins (gap from the target first, then the slide along it, then the side order);
    a name with variants ('STEPPER 1', 'STEPPER\\n1', 'MOT\\n1') takes the first that fits
Footprint outlines drawn thinner than 0.15 mm (KiCad's libraries use 0.12) are widened to JLC's minimum, except
where the wider line would touch another part's pad or silk.
The logo and the board name below it are one block, centred between the nearest courtyards (or the board edge)
left and right of it and above and below it, inside LOGO_AREA.
"""
import math, os, subprocess, sys
sys.stdout.reconfigure(encoding="utf-8")
import pcbnew

BOARD = sys.argv[1]
DRY = "--dry-run" in sys.argv
LOGO_LIB = os.environ.get("MYLIB_LOGO")
if not LOGO_LIB:
    sys.exit("set MYLIB_LOGO to the myLib_Logo.pretty folder")
LOGO = "Logo_WorksOnMySky_18mm"
LOGO_AREA = (98.0, 70.0, 137.0, 104.0)     # where the logo block may go: the empty middle right of the top side
TITLE, TITLE_H, TITLE_GAP = "UpBox Base Unit v1", 1.2, 0.8
GROUP = "UPBOX_SILK"
H = 1.0                                     # JLCPCB minimum text height
MIN_LINE = 0.15                             # JLCPCB minimum silk line width
CLR_PAD, CLR_SILK, CLR_EDGE, CLR_BODY = 0.25, 0.2, 0.5, 0.15
CLR_SAME, CLR_OTHER = 0.6, 1.0              # between labels of one connector / of different things
AMBIG = 0.15                                # own target must be nearer than any other by this much
M, mm = pcbnew.FromMM, pcbnew.ToMM
F, B = pcbnew.F_SilkS, pcbnew.B_SilkS

b = pcbnew.LoadBoard(BOARD)

# --- remove an earlier run
old = [g for g in b.Groups() if g.GetName() == GROUP]
logos = [fp for fp in b.GetFootprints() if str(fp.GetFPID().GetLibNickname()) == "myLib_Logo"]
if old or logos:   # proxies go stale after Remove(): save the cleaned board, start again in a fresh process
    if DRY:
        sys.exit("an earlier run is on the board: run without --dry-run (it replaces it)")
    for g in old:
        items = list(g.GetItems())
        g.RemoveAll(); b.Remove(g)
        for it in items:
            b.Remove(it)
    for fp in logos:
        b.Remove(fp)
    b.Save(BOARD)
    print("removed the earlier run")
    sys.exit(subprocess.run([sys.executable, "-I", __file__] + sys.argv[1:]).returncode)

# --- hide ref/value on silk; footprint outlines to JLCPCB's minimum line width (KiCad's libraries draw 0.12 mm)
hidden = widened = 0
widened_items = []
for fp in b.GetFootprints():
    for t in (fp.Reference(), fp.Value()):
        if t.GetLayer() in (F, B) and t.IsVisible():
            t.SetVisible(False); hidden += 1
    for g in fp.GraphicalItems():
        if g.GetLayer() in (F, B) and g.GetClass() == "PCB_SHAPE" and 0 < g.GetWidth() < M(MIN_LINE):
            widened_items.append((g, fp, g.GetWidth()))
            g.SetWidth(M(MIN_LINE)); widened += 1


# a wider line must not reach another part's pad or silk: those lines keep their width
foreign = {F: [], B: []}         # (bbox, pad shape or None, clearance in IU, footprint, silk item or None)
for f in b.GetFootprints():
    for p in f.Pads():
        for cu, mask, silk in ((pcbnew.F_Cu, pcbnew.F_Mask, F), (pcbnew.B_Cu, pcbnew.B_Mask, B)):
            if p.IsOnLayer(mask):
                s = p.GetEffectiveShape(cu)
                foreign[silk].append((s.BBox(), s, p.GetSolderMaskExpansion(cu), f.GetReference(), None))
    for g in f.GraphicalItems():
        if g.GetLayer() in (F, B) and g.GetClass() == "PCB_SHAPE":
            foreign[g.GetLayer()].append((g.GetBoundingBox(), None, 0, f.GetReference(), g))
narrowed = 0
for g, f, w0 in widened_items:
    bb = g.GetBoundingBox()
    sh = g.GetEffectiveShape()
    for obb, s, clr, of, og in foreign[g.GetLayer()]:
        if of == f.GetReference() or not bb.Intersects(obb.GetInflated(clr + M(0.1))):
            continue
        if (s or og.GetEffectiveShape()).Collide(sh, clr):     # silk shapes read live: their width may change
            g.SetWidth(w0); widened -= 1; narrowed += 1
            break


def box(bb):
    return (mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom()))


def rdist(a, c):
    """Gap between two rects (0 when they touch or overlap)."""
    return math.hypot(max(0.0, c[0] - a[2], a[0] - c[2]), max(0.0, c[1] - a[3], a[1] - c[3]))


def srect(r):
    return pcbnew.SHAPE_RECT(pcbnew.VECTOR2I(M(r[0]), M(r[1])), M(r[2] - r[0]), M(r[3] - r[1]))


# --- obstacles per silk layer: (bbox, shape, clearance, ref, kind)
obst = {F: [], B: []}
courtyards = {F: [], B: []}
for fp in b.GetFootprints():
    ref = fp.GetReference()
    for p in fp.Pads():
        for cu, silk in ((pcbnew.F_Cu, F), (pcbnew.B_Cu, B)):
            if p.IsOnLayer(cu):
                s = p.GetEffectiveShape(cu)
                obst[silk].append((box(s.BBox()), s, CLR_PAD, ref, "pad " + p.GetNumber()))
        if p.HasHole():
            s = p.GetEffectiveHoleShape()
            for silk in (F, B):
                obst[silk].append((box(s.BBox()), s, CLR_PAD, ref, "hole"))
    for g in fp.GraphicalItems():
        if g.GetLayer() in (F, B) and (g.GetClass() != "PCB_TEXT" or g.IsVisible()):
            s = g.GetEffectiveShape()
            obst[g.GetLayer()].append((box(s.BBox()), s, CLR_SILK, ref, "silk"))
    side = B if fp.IsFlipped() else F
    cy = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
    if cy.OutlineCount():   # the logo keeps off courtyards
        courtyards[side].append((box(cy.BBox()), cy, 0.0, ref, "courtyard"))
    # labels keep off the body (fab outline): silk under a part is hidden; next to it, inside the courtyard, is fine
    fab = [box(g.GetBoundingBox()) for g in fp.GraphicalItems()
           if g.GetLayer() == (pcbnew.B_Fab if fp.IsFlipped() else pcbnew.F_Fab) and g.GetClass() == "PCB_SHAPE"]
    if fab:
        r = (min(f[0] for f in fab), min(f[1] for f in fab), max(f[2] for f in fab), max(f[3] for f in fab))
        obst[side].append((r, srect(r), CLR_BODY, ref, "body"))
    elif cy.OutlineCount():
        obst[side].append((box(cy.BBox()), cy, 0.0, ref, "courtyard"))
for d in b.GetDrawings():
    if d.GetLayer() in (F, B):
        s = d.GetEffectiveShape()
        obst[d.GetLayer()].append((box(s.BBox()), s, CLR_SILK, "board", "silk"))
e = box(b.GetBoardEdgesBoundingBox())
EDGE = (e[0] + CLR_EDGE, e[1] + CLR_EDGE, e[2] - CLR_EDGE, e[3] - CLR_EDGE)

group = pcbnew.PCB_GROUP(b); group.SetName(GROUP)
labels = {F: [], B: []}          # (rect, key)
report = []
_ext = {}


def mktext(txt, layer, x, y, h, rot):
    t = pcbnew.PCB_TEXT(b)
    t.SetText(txt); t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(M(h), M(h))); t.SetTextThickness(M(math.ceil(h / 6 * 100) / 100))
    t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER); t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
    t.SetMirrored(layer == B)
    t.SetTextAngleDegrees(rot)
    t.SetPosition(pcbnew.VECTOR2I(M(x), M(y)))
    return t


def extent(txt, layer, h, rot):
    """Ink box of the text relative to its anchor (exact stroke outline, thickness included)."""
    k = (txt, layer, h, rot)
    if k not in _ext:
        _ext[k] = box(mktext(txt, layer, 0, 0, h, rot).GetEffectiveTextShape().BBox())
    return _ext[k]


def blocked(r, layer, own, key, clr_other=CLR_OTHER):
    """None when the rect is free, else what blocks it."""
    if r[0] < EDGE[0] or r[1] < EDGE[1] or r[2] > EDGE[2] or r[3] > EDGE[3]:
        return "board edge"
    sr = None
    for bb, s, clr, ref, kind in obst[layer]:
        if kind == "courtyard" and ref in own:
            continue
        if r[0] - clr < bb[2] and r[2] + clr > bb[0] and r[1] - clr < bb[3] and r[3] + clr > bb[1]:
            sr = sr or srect(r)
            if s.Collide(sr, M(clr)):
                return f"{ref} {kind}"
    for lr, lk in labels[layer]:
        if rdist(r, lr) < (CLR_SAME if lk == key else clr_other):
            return "label"
    return None


def place(txt, layer, target, sides, **kw):
    """txt may be a tuple of variants, longest first ('HOST 5A', 'HOST\\n5A'): the first that fits is used."""
    variants = txt if isinstance(txt, tuple) else (txt,)
    kw.setdefault("key", variants[0])
    for i, v in enumerate(variants):
        t = place1(v, layer, target, sides, quiet=i < len(variants) - 1, **kw)
        if t:
            return t
    return None


def place1(txt, layer, target, sides, own=(), key=None, ambig=(), h=H, mingap=0.1, maxgap=1.5, maxslide=None,
           rot_lr=90, rot_ud=0, at=None, quiet=False, amb=AMBIG, clr_other=CLR_OTHER):
    """Put txt next to target (rect in mm) on the given sides ('U','D','L','R'; screen y grows down), at least
    mingap from it. ambig: (name, rect) of things the label must not look like it names: the target must be
    nearer by amb."""
    key = key or txt
    if maxslide is None:
        maxslide = 0.5
    cands = []
    if at:
        cands.append((0, at[0], at[1], at[2]))
    else:
        for si, side in enumerate(sides):
            rot = rot_ud if side in "UD" else rot_lr
            ex = extent(txt, layer, h, rot)
            w, hh = ex[2] - ex[0], ex[3] - ex[1]
            for gi in range(int(round((maxgap - mingap) / 0.1)) + 1):
                g = mingap + gi * 0.1
                for sj in range(-int(maxslide / 0.1), int(maxslide / 0.1) + 1):
                    s = sj * 0.1
                    cxm, cym = (target[0] + target[2]) / 2, (target[1] + target[3]) / 2
                    if side == "D":
                        x0, y0 = cxm + s - w / 2, target[3] + g
                    elif side == "U":
                        x0, y0 = cxm + s - w / 2, target[1] - g - hh
                    elif side == "R":
                        x0, y0 = target[2] + g, cym + s - hh / 2
                    else:
                        x0, y0 = target[0] - g - w, cym + s - hh / 2
                    cands.append((g + 0.6 * abs(s) + 0.4 * si, x0 - ex[0], y0 - ex[1], rot))
        cands.sort(key=lambda c: c[0])
    first = None
    for cost, x, y, rot in cands:
        ex = extent(txt, layer, h, rot)
        r = (x + ex[0], y + ex[1], x + ex[2], y + ex[3])
        why = blocked(r, layer, own, key, clr_other)
        if not why and ambig:
            mine = rdist(r, target)
            other = min(((rdist(r, ar), n) for n, ar in ambig), default=(99, ""))
            if other[0] < mine + amb:
                why = f"nearer to {other[1]}"
        if why:
            first = first or why
            continue
        t = mktext(txt, layer, x, y, h, rot)
        b.Add(t); group.AddItem(t)
        labels[layer].append((r, key))
        report.append(f"{'F' if layer == F else 'B'} {txt!r:14} at ({x:6.2f},{y:6.2f}) rot {rot:3}  gap "
                      f"{rdist(r, target):.2f}" + (f"   (nearest spot: {first})" if cost > 1.0 and first else ""))
        return t
    if not quiet:
        report.append(f"NO ROOM  {txt!r} on {'B' if layer == B else 'F'}: {first}")
    return None


def fp(ref):
    return b.FindFootprintByReference(ref)


def crt(ref):
    f = fp(ref)
    return box(f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd).BBox())


def padr(ref, num, layer=pcbnew.F_Cu):
    for p in fp(ref).Pads():
        if p.GetNumber() == num:
            return box(p.GetEffectiveShape(layer).BBox())


def padxy(ref, num):
    for p in fp(ref).Pads():
        if p.GetNumber() == num:
            q = p.GetPosition(); return mm(q.x), mm(q.y)


# ===== logo block on top: maximise its smallest clearance
logo = pcbnew.FootprintLoad(LOGO_LIB, LOGO)
logo.SetFPID(pcbnew.LIB_ID("myLib_Logo", LOGO)); logo.SetReference("LOGO1")
logo.Reference().SetVisible(False); logo.Value().SetVisible(False)
lb = box(logo.GetCourtyard(pcbnew.F_CrtYd).BBox()) if logo.GetCourtyard(pcbnew.F_CrtYd).OutlineCount() else None
if lb is None:
    lb = box(logo.GetBoundingBox(False))
lo = mm(logo.GetPosition().x), mm(logo.GetPosition().y)
rad = max(lb[2] - lb[0], lb[3] - lb[1]) / 2
tex = extent(TITLE, F, TITLE_H, 0)
# courtyards cover their parts' pads and silk: courtyards, holes and board silk are enough here
near = [o for o in courtyards[F] + obst[F] if (o[4] in ("courtyard", "hole") or o[3] == "board")
        and o[0][2] > LOGO_AREA[0] - 15 and o[0][0] < LOGO_AREA[2] + 15
        and o[0][3] > LOGO_AREA[1] - 15 and o[0][1] < LOGO_AREA[3] + 15]


def block_clear(cx, cy):
    ty = cy + rad + TITLE_GAP - tex[1]
    tr = (cx + tex[0], ty + tex[1], cx + tex[2], ty + tex[3])
    c = min(cx - rad - e[0], e[2] - cx - rad, cy - rad - e[1], e[3] - tr[3], tr[0] - e[0], e[2] - tr[2])
    for bb, s, clr, ref, kind in near:
        dx, dy = max(bb[0] - cx, 0, cx - bb[2]), max(bb[1] - cy, 0, cy - bb[3])
        c = min(c, math.hypot(dx, dy) - rad, rdist(tr, bb))
    return c, ty


def search(x0, y0, x1, y1, step):
    best = None
    y = y0
    while y <= y1 + 1e-9:
        x = x0
        while x <= x1 + 1e-9:
            c, ty = block_clear(x, y)
            if not best or c > best[0] + 1e-9:
                best = (c, x, y, ty)
            x += step
        y += step
    return best


def walls(cx, cy):
    """Nearest obstacle (or board edge) left, right, above and below the block, looking straight out of it."""
    down = rad + TITLE_GAP - tex[1] + tex[3]
    x0, x1, y0, y1 = cx - rad, cx + rad, cy - rad, cy + down
    bbs = [o[0] for o in near]
    left = max([r[2] for r in bbs if r[1] < y1 and r[3] > y0 and r[2] <= x0 + 1e-6] + [e[0]])
    right = min([r[0] for r in bbs if r[1] < y1 and r[3] > y0 and r[0] >= x1 - 1e-6] + [e[2]])
    top = max([r[3] for r in bbs if r[0] < x1 and r[2] > x0 and r[3] <= y0 + 1e-6] + [e[1]])
    bot = min([r[1] for r in bbs if r[0] < x1 and r[2] > x0 and r[1] >= y1 - 1e-6] + [e[3]])
    return left, right, top, bot, down


# start where the smallest clearance is largest (surely inside the empty area), then centre the block between its
# walls along each axis: that is the middle of the empty area as the eye sees it
best = search(LOGO_AREA[0] + rad, LOGO_AREA[1] + rad, LOGO_AREA[2] - rad, LOGO_AREA[3] - rad, 0.25)
best = search(best[1] - 0.25, best[2] - 0.25, best[1] + 0.25, best[2] + 0.25, 0.05)
lx, ly = best[1], best[2]
for _ in range(8):
    left, right, top, bot, down = walls(lx, ly)
    nx, ny = (left + right) / 2, (top + bot + rad - down) / 2
    if block_clear(nx, ny)[0] < 1.0:      # centring would crowd a diagonal neighbour: stay where it was
        break
    lx, ly = nx, ny
clear, ty = block_clear(lx, ly)
lx, ly, ty = round(lx, 2), round(ly, 2), round(ty, 2)
left, right, top, bot, down = walls(lx, ly)
report.append(f"logo walls: left {lx - rad - left:.2f}, right {right - lx - rad:.2f}, "
              f"top {ly - rad - top:.2f}, bottom {bot - ly - down:.2f} mm")
# the logo footprint's anchor may not be its centre
ox, oy = lo[0] - (lb[0] + lb[2]) / 2, lo[1] - (lb[1] + lb[3]) / 2
logo.SetPosition(pcbnew.VECTOR2I(M(lx + ox), M(ly + oy))); logo.SetLocked(True)
b.Add(logo)
title = mktext(TITLE, F, lx, ty, TITLE_H, 0)
b.Add(title); group.AddItem(title)
tr = (lx + tex[0], ty + tex[1], lx + tex[2], ty + tex[3])
labels[F].append(((lx - rad, ly - rad, lx + rad, ly + rad), "logo"))
labels[F].append((tr, "logo"))
report.append(f"logo block centre ({lx:.2f},{ly:.2f}), smallest clearance {clear:.2f} mm")

# ===== top: connector names
TPS = [("TP201", "VIN"), ("TP202", "12V TAP"), ("TP203", "12V"), ("TP204", "GND"), ("TP205", "PGD"),
       ("TP206", "ALERT"), ("TP301", "3V3"), ("TP302", "GND"), ("TP303", "CASE"), ("TP701", "VMOT"),
       ("TP702", "FLT"), ("TP703", "GND")]
CONNS = [("J1", "12V IN", "DL", ()), ("J6", ("HOST 5A", "HOST\n5A"), "D", ()),
         ("J7", ("OUT1 3A", "OUT1\n3A"), "D", ()), ("J8", ("OUT2 3A", "OUT2\n3A"), "D", ()),
         ("J11", ("STEPPER 1", "STEPPER\n1", "MOTOR\n1", "MOT\n1", "M1"), "D", ()),
         ("J3", ("AMBIENT", "AMB"), "D", ()),
         ("J2", "USB", "D", ()),
         ("J9", "DEW 1", "U", ("J17",)), ("J4", "PROBE 1", "U", ()), ("J10", "DEW 2", "U", ("J18",)),
         ("J5", "PROBE 2", "U", ()), ("J13", ("FLAT PANEL", "FLAT\nPANEL"), "U", ()),
         ("J12", ("STEPPER 2", "STEPPER\n2", "MOTOR\n2", "MOT\n2", "M2"), "U", ()),
         ("J14", "EXT LINK", "UD", ()), ("J15", "SWD", "UD", ()), ("J16", "FAN", "RL", ())]
conn_r = {ref: crt(ref) for ref, *_ in CONNS}
for alt in ("J17", "J18"):            # alternative footprints on the dew jacks: same connector
    conn_r[alt] = crt(alt)
tp_r = {ref: padr(ref, "1") for ref, _ in TPS}
everything = [(r, x) for r, x in conn_r.items()] + [(r, x) for r, x in tp_r.items()]


def others(*mine):
    return [(n, r) for n, r in everything if n not in mine]


def conn_rect(ref, alts):
    r = conn_r[ref]
    for a in alts:
        a = conn_r[a]
        r = (min(r[0], a[0]), min(r[1], a[1]), max(r[2], a[2]), max(r[3], a[3]))
    return r


# test points first (a probe needs its label most), right next to the pad
for ref, txt in TPS:
    place(txt, F, tp_r[ref], "RLUD", own=(ref,), ambig=others(ref), mingap=0.4, maxgap=1.2, maxslide=1.0,
          rot_lr=0)
for ref, txt, sides, alts in CONNS:
    r = conn_rect(ref, alts)
    place(txt, F, r, sides, own=(ref,) + alts, ambig=others(ref, *alts),
          maxgap=3.0, maxslide=(r[2] - r[0]) / 2)
place("1", F, padr("J14", "1"), "RU", own=("J14",), ambig=[(f"J14 pad {n}", padr("J14", n)) for n in "23"],
      maxgap=1.0, maxslide=0.3, rot_lr=0)

# ===== bottom: names of the edge connectors without pin labels, right behind the connector
for ref, txt, sides, alts in [("J1", "12V IN", "D", ()), ("J2", "USB", "D", ()), ("J3", "AMBIENT", "D", ()),
                              ("J9", "DEW 1", "U", ("J17",)), ("J4", "PROBE 1", "U", ()),
                              ("J10", "DEW 2", "U", ("J18",)), ("J5", "PROBE 2", "U", ())]:
    r = conn_rect(ref, alts)
    place(txt, B, r, sides, own=(ref,) + alts, ambig=others(ref, *alts), maxgap=3.0, maxslide=(r[2] - r[0]) / 2,
          amb=1.5)

# ===== bottom: panel LEDs (power, status green, status red) right behind each LED (no room on top)
for ref, txt in [("D1903", "PWR"), ("D1901", "STA"), ("D1902", "ERR")]:
    q = padxy(ref, "1")
    x = mm(fp(ref).GetPosition().x)
    place(txt, B, (x - 0.01, 37.0, x + 0.01, 37.6), "D", key="LED", rot_ud=90, maxgap=0.6, maxslide=0.2,
          ambig=[(o, (mm(fp(o).GetPosition().x) - 0.01, 37.0, mm(fp(o).GetPosition().x) + 0.01, 37.6))
                 for o in ("D1901", "D1902", "D1903") if o != ref])

# ===== bottom: pin names (mirrored text, read from below)
LINK = {"+12V_IN": "12V", "GND": "GND", "+3V3": "3V3", "/I2C_INT_SDA": "SDA", "/I2C_INT_SCL": "SCL",
        "/IN_PO6_EXT": "PO6", "/IN_DEW3": "DEW3", "/IN_DEW4": "DEW4", "/STEP_EFUSE_EN_EXT": "STEN",
        "/ENN_EXT": "ENN", "/HOME3": "HOM3", "/DIAG3": "DIA3", "/DEN_EXT": "DEN", "/DIR3": "DIR3",
        "/STEP3": "STP3", "/TMC_UART": "UART", "/LINK_SPARE1": "SP1", "/LINK_SPARE2": "SP2",
        "/LINK_SPARE3": "SP3", "/LINK_SPARE4": "SP4", "/LINK_SPARE5": "SP5"}


def pins(ref, names, sides_of, title=None, title_sides="UD", rot_ud=0, clr_other=CLR_OTHER):
    allp = {p.GetNumber(): box(p.GetEffectiveShape(pcbnew.B_Cu).BBox()) for p in fp(ref).Pads()
            if p.GetNumber()}             # numberless pads are mounting pegs, not pins
    for n, txt in names.items():
        place(txt, B, allp[n], sides_of(n), own=(ref,), key=ref, mingap=0.4, maxgap=1.0, maxslide=1.0, rot_lr=0,
              rot_ud=rot_ud, clr_other=clr_other,
              ambig=[(f"{ref} pad {m}", r) for m, r in allp.items() if m != n])
    if title:
        u = (min(r[0] for r in allp.values()), min(r[1] for r in allp.values()),
             max(r[2] for r in allp.values()), max(r[3] for r in allp.values()))
        place(title, B, u, title_sides, own=(ref,), key=ref, maxgap=2.5, maxslide=3.0)


# bottom view is mirrored: the pad's own left/right as seen on screen (board coordinates) is used here
pins("J14", {p.GetNumber(): LINK[p.GetNetname()] for p in fp("J14").Pads()},
     lambda n: "R" if int(n) % 2 else "L", "EXT LINK", "D")
place("1", B, padr("J14", "1", pcbnew.B_Cu), "U", own=("J14",), key="J14", maxgap=0.8, maxslide=0.2,
      ambig=[("J14 pad 2", padr("J14", "2", pcbnew.B_Cu))])
# J15's labels stand upright, across the EXT LINK names next to them: a smaller gap still reads apart
pins("J15", {"1": "GND", "2": "CLK", "3": "DIO"}, lambda n: "D", "SWD", "U", rot_ud=90, clr_other=0.5)
pins("J16", {"1": "GND", "2": "12V", "3": "TACH", "4": "PWM"}, lambda n: "L", "FAN", "U")


def microfit(ref, names, title):
    ys = sorted({padxy(ref, n)[1] for n in names})
    outer = "D" if ref in ("J11", "J6", "J7", "J8") else "U"      # the side away from the connector body
    pins(ref, names, lambda n: ("D" if padxy(ref, n)[1] == max(ys) else "U"), title, outer)


microfit("J11", {"1": "GND", "2": "B2", "3": "A2", "4": "HOME", "5": "B1", "6": "A1"}, "STEPPER 1")
microfit("J12", {"1": "GND", "2": "B2", "3": "A2", "4": "HOME", "5": "B1", "6": "A1"}, "STEPPER 2")
microfit("J13", {"1": "GND", "2": "12V", "3": "LED-", "4": "SRV"}, "FLAT PANEL")
for ref, title in (("J6", "HOST 5A"), ("J7", "OUT1"), ("J8", "OUT2")):
    pins(ref, {"1": "+", "2": "-"}, lambda n: "R", title, "D")

b.Add(group)
print(f"hid {hidden} ref/value texts, widened {widened} footprint silk lines to {MIN_LINE} mm "
      f"({narrowed} kept thin: wider they would touch another part's pad or silk)")
print("\n".join(report))
bad = [r for r in report if r.startswith("NO ROOM")]
if not DRY:
    b.Save(BOARD)
    print("saved" + (f" ({len(bad)} label(s) without room)" if bad else ""))
