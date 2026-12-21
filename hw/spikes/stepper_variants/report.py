"""Metrics and a picture of one Stepper Channel in a pcbgen variant folder (read only).

    python report.py <variant dir> <check.txt> <out.png> [sheet] [x0 y0 x1 y1]

Prints: bulk capacitor + pad to the nearer VS pin, the supply loop (cap + pad -> VS pin -> exposed pad -> cap - pad ->
cap + pad, pad centres, the mean of the two caps and the area of the worse one), the four coil pin -> connector pin
distances (straight and at 0/45/90), the block's courtyard bounding box, and the check's lines for the sheet.
The picture is the variant's out/top.png cropped to the window, with the driver, the capacitor cans and the + pads drawn in.
"""
import json
import math
import os
import sys

import pcbnew
from PIL import Image, ImageDraw

sys.stdout.reconfigure(encoding="utf-8")
OX, OY = 37.5, 36.3
vdir, check, png = sys.argv[1:4]
sheet = sys.argv[4] if len(sys.argv) > 4 else "Stepper_Channel_2"
win = tuple(map(float, sys.argv[5:9])) if len(sys.argv) > 8 else (58, 76, 98, 118)
b = pcbnew.LoadBoard(os.path.join(vdir, "base_unit.kicad_pcb"))
mm = pcbnew.ToMM


def pos(pad):
    p = pad.GetPosition()
    return (mm(p.x) - OX, mm(p.y) - OY)


fps = [f for f in b.GetFootprints() if f.GetSheetname() == sheet]
drv = next(f for f in fps if f.GetValue().startswith("TMC"))
caps = [f for f in fps if f.GetValue().startswith("100uF")]
pin = {p.GetNumber(): pos(p) for p in drv.Pads() if p.GetNumber()}
_p = drv.GetPosition()
ep = (mm(_p.x) - OX, mm(_p.y) - OY)
conn = next(f for f in b.GetFootprints() if any(p.GetNetname().endswith(("2_OA1" if sheet.endswith("2") else "1_OA1")) for p in f.Pads())
            and f.GetReference().startswith("J"))


def oct_len(a, c):
    dx, dy = abs(a[0] - c[0]), abs(a[1] - c[1])
    return max(dx, dy) + (math.sqrt(2) - 1) * min(dx, dy)


def area(poly):
    return abs(sum(a[0] * c[1] - c[0] * a[1] for a, c in zip(poly, poly[1:] + poly[:1]))) / 2


print(f"{sheet} in {os.path.basename(vdir)}: driver at ({ep[0]:.2f}, {ep[1]:.2f}) rot {drv.GetOrientationDegrees():.0f}")
loops = []
for c in sorted(caps, key=lambda f: f.GetReference()):
    plus, minus = pos(c.FindPadByNumber("1")), pos(c.FindPadByNumber("2"))
    vs = min(("22", "28"), key=lambda n: math.dist(plus, pin[n]))
    poly = [plus, pin[vs], ep, minus]
    per = sum(math.dist(a, c2) for a, c2 in zip(poly, poly[1:] + poly[:1]))
    loops.append((math.dist(plus, pin[vs]), per, area(poly)))
    print(f"  {c.GetReference()} + pad ({plus[0]:.1f}, {plus[1]:.1f}) -> VS{vs} {math.dist(plus, pin[vs]):.1f} mm; "
          f"- pad -> exposed pad {math.dist(minus, ep):.1f} mm; loop {per:.1f} mm, {area(poly):.0f} mm2")
print(f"  bulk: + pad to VS mean {sum(l[0] for l in loops) / 2:.1f} mm (worst {max(l[0] for l in loops):.1f}); "
      f"loop mean {sum(l[1] for l in loops) / 2:.1f} mm; worst loop area {max(l[2] for l in loops):.0f} mm2")
tot_s = tot_o = 0
for name, n in (("OB2", "1"), ("OB1", "26"), ("OA1", "24"), ("OA2", "21")):
    net = drv.FindPadByNumber(n).GetNetname()
    cp = next(pos(p) for p in conn.Pads() if p.GetNetname() == net)
    s, o = math.dist(pin[n], cp), oct_len(pin[n], cp)
    tot_s, tot_o = tot_s + s, tot_o + o
    routed = sum(mm(t.GetLength()) for t in b.GetTracks() if t.GetNetname() == net and t.GetClass() == "PCB_TRACK")
    print(f"  {name}: pin -> {conn.GetReference()} straight {s:.1f}, 0/45/90 {o:.1f}, copper on the board {routed:.1f} mm")
print(f"  coils: straight sum {tot_s:.1f}, 0/45/90 sum {tot_o:.1f} mm")
box = None
for f in fps:
    cy = f.GetCourtyard(pcbnew.F_CrtYd)
    r = cy.BBox() if cy.OutlineCount() else f.GetBoundingBox(False)
    r = (mm(r.GetLeft()) - OX, mm(r.GetTop()) - OY, mm(r.GetRight()) - OX, mm(r.GetBottom()) - OY)
    box = r if box is None else (min(box[0], r[0]), min(box[1], r[1]), max(box[2], r[2]), max(box[3], r[3]))
print(f"  block courtyard box [{box[0]:.1f}, {box[1]:.1f}, {box[2]:.1f}, {box[3]:.1f}] = {box[2] - box[0]:.1f} x {box[3] - box[1]:.1f} = "
      f"{(box[2] - box[0]) * (box[3] - box[1]):.0f} mm2")
drc = json.load(open(os.path.join(vdir, "out", "drc.json"), encoding="utf-8"))
kinds = {}
for v in drc.get("violations", []):
    if v["severity"] == "error":
        kinds[v["type"]] = kinds.get(v["type"], 0) + 1
        if v["type"] != "unconnected_items":
            print("  DRC error:", v["description"][:110], [(i["description"][:60], round(i["pos"]["x"] - OX, 2), round(i["pos"]["y"] - OY, 2)) for i in v["items"]])
print("  DRC errors:", kinds or "none", "| unconnected:", len(drc.get("unconnected_items", [])))
for line in open(check, encoding="utf-8", errors="replace"):
    if (sheet in line and ("metrics" in line or "congestion" in line or "warn" in line)) or line.startswith(("  warn near", "  FAIL", "  fail")) or " exit " in line:
        print(" ", line.strip()[:230])

# picture
im = Image.open(os.path.join(vdir, "out", "top.png")).convert("RGB")
k = im.size[0] / 101.0
px = lambda x, y: ((x + 1) * k, (y + 1) * k)
d = ImageDraw.Draw(im, "RGBA")
for c in caps:
    p = c.GetPosition()
    cx, cy_ = mm(p.x) - OX, mm(p.y) - OY
    x0, y0 = px(cx - 3.15, cy_ - 3.15)
    x1, y1 = px(cx + 3.15, cy_ + 3.15)
    d.ellipse([x0, y0, x1, y1], outline=(220, 60, 20, 255), width=5, fill=(255, 140, 0, 70))
    plus = pos(c.FindPadByNumber("1"))
    q = px(*plus)
    d.line([q[0] - 14, q[1], q[0] + 14, q[1]], fill=(255, 255, 0, 255), width=6)
    d.line([q[0], q[1] - 14, q[0], q[1] + 14], fill=(255, 255, 0, 255), width=6)
x0, y0 = px(ep[0] - 2.5, ep[1] - 2.5)
x1, y1 = px(ep[0] + 2.5, ep[1] + 2.5)
d.rectangle([x0, y0, x1, y1], outline=(30, 110, 230, 255), width=5)
for n in ("22", "28"):
    q = px(*pin[n])
    d.ellipse([q[0] - 9, q[1] - 9, q[0] + 9, q[1] + 9], fill=(230, 30, 30, 255))
im = im.crop(tuple(int(v) for v in (*px(win[0], win[1]), *px(win[2], win[3]))))
im.save(png)
print("  picture", png, im.size)
