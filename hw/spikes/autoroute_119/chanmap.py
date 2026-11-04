"""Combined map for #119 global routing: open connections grouped by block pair, L3 spine windows (no channel),
L3 islands, routed L1/L4 copper faint. usage: chanmap.py project vdir out.png out.json"""
import sys, os, json, math, collections
sys.path.insert(0, "hw/tools/pcbgen")
import pcbnew, config, layout
from PIL import Image, ImageDraw, ImageFont

project, vdir, out, outj = sys.argv[1:5]
cfg = config.load(project)
ox, oy = cfg["board"]["origin"]
b = pcbnew.LoadBoard(os.path.join(vdir, "base_unit.kicad_pcb"))
drc = json.load(open(os.path.join(vdir, "out", "drc.json"), encoding="utf-8"))
mm = pcbnew.ToMM
S = 9
W, H = int(cfg["board"]["width"] * S) + 20, int(cfg["board"]["length"] * S) + 20
LEG = 560
img = Image.new("RGB", (W + LEG, H), "white")
d = ImageDraw.Draw(img, "RGBA")
try:
    font = ImageFont.truetype("arial.ttf", 13); small = ImageFont.truetype("arial.ttf", 11)
except OSError:
    font = small = ImageFont.load_default()
P = lambda x, y: ((x - ox) * S + 10, (y - oy) * S + 10)  # KiCad mm -> px
Q = lambda x, y: (x * S + 10, y * S + 10)                # board frame mm -> px
d.rectangle([10, 10, W - 10, H - 10], outline="black", width=2)

# block rects
blocks = cfg.get("block", [])
for blk in blocks:
    for r in blk["rects"]:
        d.rectangle([Q(r[0], r[1]), Q(r[2], r[3])], outline=(150, 150, 150), width=1)
    r = blk["rects"][0]
    d.text(Q(r[0] + 0.4, r[1] + 0.3), blk["sheet"].replace("_1", "").replace("_", " "), fill=(120, 120, 120), font=small)

# L3 islands: In2 zones other than the plane
for z in b.Zones():
    if z.GetLayer() == pcbnew.In2_Cu and not z.GetIsRuleArea() and z.GetNetname() != "+12V_IN":
        o = z.Outline()
        for i in range(o.OutlineCount()):
            ch = o.Outline(i)
            pts = [P(mm(ch.CPoint(k).x), mm(ch.CPoint(k).y)) for k in range(ch.PointCount())]
            if len(pts) > 2:
                d.polygon(pts, fill=(150, 0, 190, 45), outline=(150, 0, 190))

# routed copper, faint: L1 red, L4 blue
g = layout.group(b, layout.ROUTED)
routed = {t.m_Uuid.AsString() for t in layout.flat(g)} if g else set()
for t in b.GetTracks():
    if t.GetClass() != "PCB_TRACK":
        continue
    c = {pcbnew.F_Cu: (220, 60, 60, 70), pcbnew.B_Cu: (60, 90, 230, 70)}.get(t.GetLayer())
    if c:
        s, e = t.GetStart(), t.GetEnd()
        d.line([P(mm(s.x), mm(s.y)), P(mm(e.x), mm(e.y))], fill=c, width=max(1, int(mm(t.GetWidth()) * S)))
for fp in b.GetFootprints():
    for p in fp.Pads():
        bx = p.GetBoundingBox()
        d.rectangle([P(mm(bx.GetX()), mm(bx.GetY())), P(mm(bx.GetRight()), mm(bx.GetBottom()))], fill=(170, 170, 170))

# L3 spine windows: no channel here
for s in cfg.get("spine", []):
    if "In2.Cu" not in s.get("layers", {}):
        continue
    hw = s["window"] / 2
    for (x0, y0), (x1, y1) in zip(s["path"], s["path"][1:]):
        L = math.hypot(x1 - x0, y1 - y0) or 1
        nx, ny = -(y1 - y0) / L * hw, (x1 - x0) / L * hw
        ux, uy = (x1 - x0) / L * hw, (y1 - y0) / L * hw  # extend ends by the half window
        poly = [(x0 - ux + nx, y0 - uy + ny), (x1 + ux + nx, y1 + uy + ny), (x1 + ux - nx, y1 + uy - ny),
                (x0 - ux - nx, y0 - uy - ny)]
        d.polygon([Q(*p) for p in poly], fill=(255, 60, 0, 40), outline=(230, 60, 0))
    x, y = s["path"][0]
    d.text(Q(x + 0.5, y + 0.5), s["name"].replace("12V spine ", "spine "), fill=(200, 50, 0), font=small)

# open connections by block pair
def block_of(x, y):
    bx, by = x - ox, y - oy
    for blk in blocks:
        for r in blk["rects"]:
            if r[0] <= bx <= r[2] and r[1] <= by <= r[3]:
                return blk["sheet"].replace("_1", "").replace("_", " ")
    return "board"

pairs = collections.defaultdict(list)
for u in drc["unconnected_items"]:
    a, c = u["items"][0], u["items"][1]
    net = a["description"].split("[")[1].split("]")[0]
    ka, kc = block_of(a["pos"]["x"], a["pos"]["y"]), block_of(c["pos"]["x"], c["pos"]["y"])
    key = " - ".join(sorted({ka, kc})) if ka != kc else ka + " (inside)"
    pairs[key].append((net, (a["pos"]["x"], a["pos"]["y"]), (c["pos"]["x"], c["pos"]["y"])))

PAL = [(230, 25, 75), (60, 180, 75), (0, 130, 200), (245, 130, 48), (145, 30, 180), (70, 200, 200), (240, 50, 230),
       (128, 128, 0), (0, 128, 128), (170, 110, 40), (128, 0, 0), (0, 0, 128), (90, 90, 90), (200, 160, 0)]
order = sorted(pairs.items(), key=lambda kv: -len(kv[1]))
ly = 14
d.text((W + 8, ly), f"Open connections by block pair ({len(drc['unconnected_items'])} total)", fill="black", font=font); ly += 22
rows = []
for i, (key, items) in enumerate(order):
    col = PAL[i % len(PAL)] if len(items) > 1 else (110, 110, 110)
    for net, p1, p2 in items:
        d.line([P(*p1), P(*p2)], fill=col + (230,), width=3)
        for p in (p1, p2):
            x, y = P(*p)
            d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=col)
    nets = sorted({n for n, _, _ in items})
    label = f"{len(items):2}  {key}"
    d.rectangle([W + 8, ly + 3, W + 22, ly + 13], fill=col)
    d.text((W + 28, ly), label, fill="black", font=font); ly += 16
    txt = ", ".join(n.lstrip("/") for n in nets)
    while txt:
        d.text((W + 40, ly), txt[:78], fill=(90, 90, 90), font=small); ly += 13; txt = txt[78:]
    ly += 3
    rows.append({"pair": key, "count": len(items), "nets": nets,
                 "ends": [[round(p1[0] - ox, 2), round(p1[1] - oy, 2), round(p2[0] - ox, 2), round(p2[1] - oy, 2)]
                          for _, p1, p2 in items]})
ly += 10
for c, t in [((255, 60, 0, 90), "L3 spine window: current path, no channel"),
             ((150, 0, 190, 90), "L3 island of another 12 V net"),
             ((220, 60, 60, 120), "routed L1 (faint)"), ((60, 90, 230, 120), "routed L4 (faint)")]:
    d.rectangle([W + 8, ly + 2, W + 22, ly + 13], fill=c); d.text((W + 28, ly), t, fill="black", font=font); ly += 18
img.save(out)
json.dump(rows, open(outj, "w"), indent=1)
print(out, img.size)
for r in rows:
    print(f"{r['count']:3} {r['pair']}: {', '.join(r['nets'])}")
