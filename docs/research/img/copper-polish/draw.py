"""Draw the copper-polish example figures as SVG (stdlib only). Units are mm, drawn at S px/mm.

Usage: python draw.py docs/research/img/copper-polish  (docs/research/copper-polish.md)
"""
import math
import os
import sys

S = 36  # px per mm
FONT = "font-family='Segoe UI, Helvetica, Arial, sans-serif'"

# KiCad-like layer colours
F_CU = "#c83434"
B_CU = "#4d7fc4"
IN1 = "#7a9a3a"   # L2 GND
IN2 = "#c9a227"   # L3 +12V
FOREIGN = "#d98c2b"  # a track of another net on F.Cu
PAD = "#b88a2e"
EDGE = "#e0c33a"
OK = "#2e7d32"
BAD = "#c62828"
INK = "#222"
MUTED = "#666"


class Panel:
    def __init__(self, w, h, title, verdict=None):
        self.w, self.h, self.title, self.verdict = w, h, title, verdict
        self.items = []

    # geometry helpers, all in mm
    def poly(self, pts, fill, op=0.85, stroke="none", sw=0.0, dash=None):
        p = " ".join(f"{x*S:.1f},{y*S:.1f}" for x, y in pts)
        d = f" stroke-dasharray='{dash}'" if dash else ""
        self.items.append(f"<polygon points='{p}' fill='{fill}' fill-opacity='{op}' stroke='{stroke}' stroke-width='{sw*S:.1f}'{d}/>")

    def rect(self, cx, cy, w, h, fill, op=0.9, stroke="none", sw=0.0, dash=None, r=0.0):
        d = f" stroke-dasharray='{dash}'" if dash else ""
        self.items.append(
            f"<rect x='{(cx-w/2)*S:.1f}' y='{(cy-h/2)*S:.1f}' width='{w*S:.1f}' height='{h*S:.1f}' rx='{r*S:.1f}' "
            f"fill='{fill}' fill-opacity='{op}' stroke='{stroke}' stroke-width='{sw*S:.1f}'{d}/>")

    def circle(self, cx, cy, d, fill, op=1.0, stroke="none", sw=0.0, dash=None):
        ds = f" stroke-dasharray='{dash}'" if dash else ""
        self.items.append(f"<circle cx='{cx*S:.1f}' cy='{cy*S:.1f}' r='{d/2*S:.1f}' fill='{fill}' fill-opacity='{op}' "
                          f"stroke='{stroke}' stroke-width='{sw*S:.1f}'{ds}/>")

    def line(self, pts, color, w, op=1.0, dash=None, cap="round"):
        p = " ".join(f"{x*S:.1f},{y*S:.1f}" for x, y in pts)
        d = f" stroke-dasharray='{dash}'" if dash else ""
        self.items.append(f"<polyline points='{p}' fill='none' stroke='{color}' stroke-opacity='{op}' "
                          f"stroke-width='{max(w*S, 1):.1f}' stroke-linecap='{cap}' stroke-linejoin='round'{d}/>")

    def path(self, d_mm, fill, op=0.9):
        self.items.append(f"<path d='{d_mm}' fill='{fill}' fill-opacity='{op}' transform='scale({S})'/>")

    def via(self, x, y, pad=0.6, drill=0.3, color=F_CU, tent=False):
        self.circle(x, y, pad, color)
        self.circle(x, y, drill, "#fff" if not tent else "#ddd", stroke="#333", sw=0.02)

    def antipad(self, x, y, d, color=IN1):
        self.circle(x, y, d, "#fff", op=1, stroke=color, sw=0.04, dash="3,2")

    def text(self, x, y, s, size=11, color=INK, anchor="start", weight="normal"):
        s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.items.append(f"<text x='{x*S:.1f}' y='{y*S:.1f}' font-size='{size}' fill='{color}' text-anchor='{anchor}' "
                          f"font-weight='{weight}' {FONT}>{s}</text>")

    def callout(self, x, y, tx, ty, s, color=INK, anchor="start"):
        self.line([(x, y), (tx, ty)], color, 0.02)
        self.circle(x, y, 0.15, color)
        self.text(tx + (0.1 if anchor == "start" else -0.1), ty + 0.12, s, 10.5, color, anchor)

    def dim(self, x1, y1, x2, y2, s, off=0.0, color=MUTED, size=10):
        """Dimension line between two points, label at the middle, offset perpendicular by off mm."""
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy) or 1
        nx, ny = -dy / L * off, dx / L * off
        a, b = (x1 + nx, y1 + ny), (x2 + nx, y2 + ny)
        self.line([a, b], color, 0.015)
        for (px, py) in (a, b):
            tx, ty = -dy / L * 0.12, dx / L * 0.12
            self.line([(px - tx, py - ty), (px + tx, py + ty)], color, 0.015)
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        self.text(mx + nx * 0.6 / (abs(off) or 1) * 0.3, my - 0.12, s, size, color, "middle")

    def svg(self, ox, oy):
        head = []
        head.append(f"<g transform='translate({ox},{oy})'>")
        head.append(f"<rect x='0' y='0' width='{self.w*S}' height='{self.h*S}' fill='#fbfaf7' stroke='#ccc'/>")
        body = "".join(self.items)
        col = OK if self.verdict == "good" else BAD if self.verdict == "bad" else INK
        mark = " ✓" if self.verdict == "good" else " ✗" if self.verdict == "bad" else ""
        t = (f"<text x='0' y='-10' font-size='14' font-weight='600' fill='{col}' {FONT}>"
             f"{self.title.replace('&', '&amp;')}{mark}</text>")
        return "".join(head) + body + t + "</g>"


def fillet(pts, r, n=6):
    """Round every corner of a closed polygon with radius r (a quadratic Bezier per corner, n segments)."""
    out = []
    k = len(pts)
    for i in range(k):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % k]
        v1 = (p0[0] - p1[0], p0[1] - p1[1])
        v2 = (p2[0] - p1[0], p2[1] - p1[1])
        l1, l2 = math.hypot(*v1), math.hypot(*v2)
        u1, u2 = (v1[0] / l1, v1[1] / l1), (v2[0] / l2, v2[1] / l2)
        ang = math.acos(max(-1, min(1, u1[0] * u2[0] + u1[1] * u2[1])))
        t = min(r / math.tan(ang / 2), l1 / 2, l2 / 2)
        a = (p1[0] + u1[0] * t, p1[1] + u1[1] * t)
        b = (p1[0] + u2[0] * t, p1[1] + u2[1] * t)
        for j in range(n + 1):
            s = j / n
            out.append(((1 - s) ** 2 * a[0] + 2 * (1 - s) * s * p1[0] + s * s * b[0],
                        (1 - s) ** 2 * a[1] + 2 * (1 - s) * s * p1[1] + s * s * b[1]))
    return out


def figure(path, panels, caption, legend=None):
    gap, top, left = 24, 34, 12
    W = left * 2 + sum(p.w * S for p in panels) + gap * (len(panels) - 1)
    H = top + max(p.h * S for p in panels) + 16
    leg_h = 26 if legend else 0
    cap_lines = caption.split("\n")
    cap_h = 18 * len(cap_lines) + 8
    out = [f"<svg xmlns='http://www.w3.org/2000/svg' width='{W:.0f}' height='{H+leg_h+cap_h:.0f}' "
           f"viewBox='0 0 {W:.0f} {H+leg_h+cap_h:.0f}'>",
           f"<rect width='100%' height='100%' fill='#ffffff'/>"]
    x = left
    for p in panels:
        out.append(p.svg(x, top))
        x += p.w * S + gap
    y = H
    if legend:
        lx = left
        for colr, name, kind in legend:
            if kind == "dash":
                out.append(f"<circle cx='{lx+7}' cy='{y+8}' r='7' fill='#fff' stroke='{colr}' stroke-dasharray='3,2' stroke-width='1.5'/>")
            elif kind == "via":
                out.append(f"<circle cx='{lx+7}' cy='{y+8}' r='7' fill='{colr}'/><circle cx='{lx+7}' cy='{y+8}' r='3.5' fill='#fff' stroke='#333' stroke-width='0.7'/>")
            else:
                out.append(f"<rect x='{lx}' y='{y+1}' width='14' height='14' fill='{colr}' fill-opacity='0.85'/>")
            out.append(f"<text x='{lx+20}' y='{y+13}' font-size='11' fill='{INK}' {FONT}>{name}</text>")
            lx += 20 + 7 * len(name) + 22
        y += leg_h
    for i, ln in enumerate(cap_lines):
        out.append(f"<text x='{left}' y='{y+16+18*i}' font-size='12' fill='{MUTED}' {FONT}>"
                   f"{ln.replace('&', '&amp;').replace('<', '&lt;')}</text>")
    out.append("</svg>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))


LEG_POUR = [(F_CU, "F.Cu +12V pour/track", "box"), (FOREIGN, "F.Cu other net", "box"),
            (B_CU, "B.Cu", "box"), (F_CU, "via 0.6/0.3", "via"), (PAD, "pad", "box")]


# ---------------------------------------------------------------- 1. pour before / after
def fig_pour(out):
    W, H = 18, 12

    def common(p):
        p.line([(0.4, 0.4), (W - 0.4, 0.4)], EDGE, 0.06)          # board edge along the top
        p.text(W - 0.5, 0.25, "board edge", 9, MUTED, "end")
        p.circle(2.5, 6, 2.6, PAD)                                # J: THT power pin
        p.circle(2.5, 6, 1.3, "#fff", stroke="#333", sw=0.02)
        p.rect(15.6, 6, 2.0, 3.0, PAD)                            # switch drain pad
        p.rect(15.6, 10.6, 1.0, 0.9, PAD)                         # bypass cap pad on the same net
        p.rect(15.6, 11.6, 1.0, 0.5, PAD, op=0.5)

    a = Panel(W, H, "Unpolished (raw fill around routed signals)", "bad")
    # raw pour: staircase top, neck under the foreign track, finger to the cap, acute wedge, sliver, island
    a.poly([(1.0, 2.4), (3.6, 2.4), (3.6, 1.9), (4.6, 1.9), (4.6, 2.6), (5.6, 2.6), (5.6, 2.0), (7.55, 2.0),
            (7.55, 8.85), (8.45, 8.85), (8.45, 2.0), (9.0, 2.0), (9.0, 1.55), (13.8, 1.55), (13.8, 1.8),
            (9.3, 1.8), (9.3, 2.0), (17.2, 2.0), (17.2, 7.4), (13.15, 9.75), (15.72, 9.75), (15.72, 10.15),
            (15.48, 10.15), (15.48, 9.95), (12.8, 9.95), (10.9, 9.15),
            (8.45, 9.15), (8.45, 9.4), (1.0, 9.4)], F_CU, op=0.55)
    # foreign signal straight down into the pour
    a.line([(8.0, 0.9), (8.0, 8.55)], FOREIGN, 0.15)
    a.circle(8.0, 8.55, 0.45, FOREIGN)
    # second foreign track at an arbitrary angle leaves an acute wedge
    a.line([(10.4, 11.8), (17.6, 7.0)], FOREIGN, 0.15)
    # island: copper with no connection, left between the board edge and the foreign track
    a.poly([(8.45, 0.8), (9.6, 0.8), (9.6, 1.25), (8.45, 1.25)], F_CU, op=0.55, stroke=BAD, sw=0.03, dash="4,2")
    common(a)
    a.callout(8.0, 9.0, 5.0, 10.9, "neck 0.30 mm carries the full 12 V current", BAD)
    a.callout(12.0, 1.67, 13.4, 0.95, "sliver 0.25 mm", BAD)
    a.callout(8.9, 1.0, 4.4, 1.0, "island (no net)", BAD, "end")
    a.callout(4.1, 1.95, 1.2, 3.3, "staircase outline", BAD)
    a.callout(13.3, 9.7, 10.0, 11.4, "acute wedge < 90° (acid trap)", BAD)
    a.callout(15.6, 10.05, 16.6, 9.3, "finger 0.24 mm", BAD)

    b = Panel(W, H, "Polished", "good")
    b.poly(fillet([(1.0, 2.0), (17.2, 2.0), (17.2, 7.25), (14.6, 8.98), (1.0, 8.98)], 0.8), F_CU, op=0.55)
    # foreign signal drops to B.Cu outside the pour and passes underneath
    b.line([(8.0, 0.9), (8.0, 1.25)], FOREIGN, 0.15)
    b.via(8.0, 1.25, 0.45, 0.2, FOREIGN)
    b.line([(8.0, 1.25), (8.6, 1.85), (8.6, 10.5)], B_CU, 0.15, op=0.8, dash="6,4")
    # second foreign track rerouted at 0/45° with a constant gap; the pour edge runs parallel at 0.3 mm
    b.line([(10.4, 11.8), (11.2, 11.0), (14.2, 11.0), (17.6, 7.6)], FOREIGN, 0.15)
    # cap pad joined by a real track instead of a finger
    b.line([(15.6, 8.6), (15.6, 10.2)], F_CU, 0.5, op=0.85)
    common(b)
    b.callout(1.2, 2.2, 1.5, 1.2, "filleted corners, same 0.3 mm gap everywhere", OK)
    b.callout(8.0, 1.25, 9.5, 0.95, "signal hops to B.Cu outside the pour", OK)
    b.callout(15.6, 9.6, 11.0, 10.3, "0.5 mm track, not a neck", OK)
    b.callout(3.0, 8.98, 3.6, 10.6, "no slivers or islands", OK)
    b.dim(17.6, 7.6, 17.2, 7.25, "", 0)
    b.text(16.0, 8.15, "0.3", 9.5, MUTED)

    figure(os.path.join(out, "01-pour-before-after.svg"), [a, b],
           "Fig. 1  Pour polish on a +12V net (12 V clearance 0.3 mm). Left: what a raw fill leaves after autorouting. Right: the same area after the polish pass:\n"
           "obstacle moved off the current path, outline corners filleted, a sub-minimum neck replaced by a sized track, sliver and island deleted.  Rules P2-P6.",
           LEG_POUR)


# ---------------------------------------------------------------- 2. layer change through a via array
def fig_vias(out):
    W, H = 13, 9
    pad_cx, pad_w = 10.8, 3.0

    def base(p, title, verdict):
        pp = Panel(W, H, title, verdict)
        pp.rect(6.0, 4.5, 9.6, 3.6, F_CU, op=0.55)             # 3.6 mm wide F.Cu track
        pp.rect(pad_cx, 4.5, pad_w, 3.6, PAD)                    # FET drain / connector SMD pad
        pp.text(pad_cx, 2.35, "SMD pad", 10, INK, "middle")
        pp.line([(0.8, 7.6), (3.2, 7.6)], INK, 0.03)
        pp.poly([(3.2, 7.4), (3.6, 7.6), (3.2, 7.8)], INK, op=1)
        pp.text(0.8, 8.3, "current on L3 (+12V plane)", 9.5, MUTED)
        return pp

    a = base(None, "Vias across the flow, at the pad end", "good")
    pitch = 1.5
    xs = [7.4, 8.9]
    ys = [4.5 - pitch, 4.5, 4.5 + pitch]
    for x in xs:
        for y in ys:
            a.antipad(x, y, 1.2)
    for x in xs:
        for y in ys:
            a.via(x, y)
    a.dim(xs[1] + 0.3, ys[2], pad_cx - pad_w / 2, ys[2], "", 0)
    a.callout(9.05, 6.3, 9.6, 7.9, "≥ 0.25 mm to pad", OK)
    a.dim(xs[0], ys[0], xs[0], ys[1], "1.5", -0.6)
    a.callout(7.4, 3.0 - 0.6, 3.0, 1.0, "L2 GND antipad 1.2 mm (0.6 + 2×0.3)", IN1)
    a.callout(7.4, 3.75, 1.4, 2.0, "web ≥ 0.3 mm of GND between vias", OK)

    b = Panel(W, H, "Vias in a line along the flow", "bad")
    b.rect(6.0, 4.5, 9.6, 3.6, F_CU, op=0.55)
    b.rect(pad_cx, 4.5, pad_w, 3.6, PAD)
    for x in (2.0, 3.5, 5.0, 6.5, 8.0):
        b.antipad(x, 4.5, 1.2)
    for x in (2.0, 3.5, 5.0, 6.5, 8.0):
        b.via(x, 4.5)
    b.callout(8.0, 4.2, 8.0, 1.4, "nearest via takes most of the current", BAD)
    b.callout(2.0, 4.8, 1.0, 7.2, "far vias: little current, half the track idle", BAD)

    c = Panel(W, H, "Pitch < antipad: GND plane slot", "bad")
    c.rect(6.0, 4.5, 9.6, 3.6, F_CU, op=0.55)
    c.rect(pad_cx, 4.5, pad_w, 3.6, PAD)
    ys2 = [4.5 - 1.0 * k for k in (-1.5, -0.5, 0.5, 1.5)]
    c.rect(7.6, 4.5, 1.2, 4.2, "#fff", op=1, stroke=IN1, sw=0.04, dash="3,2", r=0.6)
    for y in ys2:
        c.via(7.6, y)
    c.callout(7.6, 6.6, 3.0, 7.9, "antipads merge: a 4 mm slot in L2", BAD)
    c.callout(8.2, 3.0, 9.0, 1.4, "pitch 1.0 mm", BAD)
    c.text(0.6, 1.1, "return current of signals over the slot detours", 9.5, BAD)

    figure(os.path.join(out, "02-power-via-array.svg"), [a, b, c],
           "Fig. 2  A +12V F.Cu track (1 oz) handing its current to the L3 plane at an SMD pad. 0.6/0.3 vias, 12 V clearance 0.3 mm, so the L2 GND antipad is 1.2 mm.\n"
           "Good: a block of vias right at the pad, rows across the flow, pitch 1.5 mm keeps a 0.3 mm GND web between antipads.  Rules V1-V4.",
           [(F_CU, "F.Cu +12V", "box"), (PAD, "pad", "box"), (F_CU, "via 0.6/0.3", "via"), (IN1, "L2 GND antipad", "dash")])


# ---------------------------------------------------------------- 3. teardrops
def fig_teardrops(out):
    W, H = 13, 6

    def scene(title, verdict, tear):
        p = Panel(W, H, title, verdict)
        # track into a fan-out via
        p.line([(0.6, 1.8), (3.2, 1.8)], F_CU, 0.15)
        if tear:
            p.path("M 2.45 1.725 Q 2.95 1.725 3.18 1.56 L 3.18 2.04 Q 2.95 1.875 2.45 1.875 Z", F_CU, 1)
        p.via(3.4, 1.8, 0.45, 0.2)
        p.text(3.9, 1.95, "via 0.45/0.2", 10, INK)
        # track into a 0402 pad
        p.rect(4.2, 4.3, 0.6, 0.5, PAD)
        p.line([(0.6, 4.3), (3.9, 4.3)], F_CU, 0.15)
        if tear:
            p.path("M 3.2 4.225 Q 3.75 4.225 3.92 4.06 L 3.92 4.54 Q 3.75 4.375 3.2 4.375 Z", F_CU, 1)
        p.text(4.7, 4.45, "0402 pad", 10, INK)
        p.text(0.6, 1.45, "0.15 mm track", 9.5, MUTED)
        # drill wander sketch
        if not tear:
            p.circle(3.47, 1.86, 0.2, "none", stroke=BAD, sw=0.02, dash="2,2")
            p.callout(3.5, 2.05, 5.6, 2.9, "drill off-centre → ring breaks at the track", BAD)
        else:
            p.callout(2.9, 1.95, 4.6, 3.0, "teardrop keeps the joint if the drill wanders", OK)
        return p

    figure(os.path.join(out, "03-teardrops.svg"), [scene("No teardrops", "bad", False), scene("Teardrops", "good", True)],
           "Fig. 3  Teardrops where a thin track meets a much wider via or pad: 0.15 mm into a 0.45/0.2 fan-out via (0.125 mm ring) and into a 0402 pad.\n"
           "KiCad 10 adds them as zones (Edit > Edit Teardrops). Not needed on pours or on tracks as wide as the pad.  Rule T1.")


# ---------------------------------------------------------------- 4. stitching rows along a GND pour edge
def fig_stitching(out):
    W, H = 18, 8

    a = Panel(W, H, "Edge row and finger stitching", "good")
    a.line([(0.3, 0.6), (W - 0.3, 0.6)], EDGE, 0.06)
    a.text(W - 0.4, 0.45, "board edge", 9, MUTED, "end")
    a.poly([(0.3, 0.9), (W - 0.3, 0.9), (W - 0.3, 7.6), (0.3, 7.6)], IN1, op=0.30)  # GND pour on F.Cu
    a.line([(0.3, 3.5), (6.0, 3.5), (6.75, 4.25), (W - 0.3, 4.25)], FOREIGN, 0.15)
    a.line([(0.3, 6.2), (W - 0.3, 6.2)], FOREIGN, 0.15)
    pitch = 5.5
    x = 1.0
    while x < W - 0.5:
        a.via(x, 1.5, 0.45, 0.2, IN1)
        x += pitch
    # finger between two signals stitched at both ends and every pitch
    for xv in (1.0, 6.5, 12.0, 17.0):
        a.via(xv, 5.2, 0.45, 0.2, IN1)
    a.dim(1.0, 1.5, 6.5, 1.5, "5.5 mm", -0.55)
    a.dim(0.4, 0.6, 0.4, 0.9, "", 0)
    a.callout(0.45, 0.75, 1.6, 2.6, "pour 0.3 mm from edge (copper_edge)", MUTED)
    a.callout(12.0, 5.2, 12.6, 7.25, "finger stitched along its length", OK)

    b = Panel(W, H, "Unstitched finger and bare edge", "bad")
    b.line([(0.3, 0.6), (W - 0.3, 0.6)], EDGE, 0.06)
    b.poly([(0.3, 0.9), (W - 0.3, 0.9), (W - 0.3, 7.6), (0.3, 7.6)], IN1, op=0.30)
    b.line([(0.3, 3.5), (6.0, 3.5), (6.75, 4.25), (W - 0.3, 4.25)], FOREIGN, 0.15)
    b.line([(0.3, 6.2), (W - 0.3, 6.2)], FOREIGN, 0.15)
    b.via(1.0, 5.2, 0.45, 0.2, IN1)
    b.callout(8.0, 5.2, 8.5, 7.3, "17 mm finger tied at one end: a stub antenna", BAD)
    b.callout(7.0, 1.3, 8.0, 2.4, "no edge vias: the edge radiates", BAD)

    figure(os.path.join(out, "04-gnd-stitching.svg"), [a, b],
           "Fig. 4  GND pour on an outer layer stitched to the L2 plane with 0.45/0.2 vias. The 5.5 mm pitch (decided 2026-10-30) is λ/20 at about 1.4 GHz.\n"
           "Every pour finger longer than the pitch gets a via at its free end and one per pitch along it.  Rules S1-S3.",
           [(IN1, "GND pour (F.Cu)", "box"), (FOREIGN, "signal", "box"), (IN1, "GND via 0.45/0.2", "via")])


# ---------------------------------------------------------------- 5. exposed pad thermal vias
def fig_epad(out):
    W, H = 12, 9

    def pkg(p):
        # QFN-28 5x5-ish outline with 0.5 mm pitch pins
        p.rect(5, 4.5, 5.0, 5.0, "none", op=0, stroke=MUTED, sw=0.03, dash="4,3")
        for i in range(7):
            o = -1.5 + i * 0.5
            p.rect(5 + o, 4.5 - 2.35, 0.25, 0.7, PAD)
            p.rect(5 + o, 4.5 + 2.35, 0.25, 0.7, PAD)
            p.rect(5 - 2.35, 4.5 + o, 0.7, 0.25, PAD)
            p.rect(5 + 2.35, 4.5 + o, 0.7, 0.25, PAD)

    a = Panel(W, H, "Via grid, solid, open vias, windowpane paste", "good")
    a.rect(5, 4.5, 8.6, 8.0, F_CU, op=0.30)        # GND pour around the package
    a.rect(5, 4.5, 6.4, 6.4, "#fbfaf7", op=1)
    a.rect(5, 4.5, 3.1, 3.1, PAD)
    pkg(a)
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            a.via(5 + i * 1.0, 4.5 + j * 1.0, 0.6, 0.3, F_CU)
    for (cx, cy) in ((4.5, 4.0), (5.5, 4.0), (4.5, 5.0), (5.5, 5.0)):
        a.rect(cx, cy, 0.62, 0.62, "none", op=0, stroke="#555", sw=0.025, dash="2,2")
    a.dim(4.0, 3.5, 5.0, 3.5, "1.0", -0.35)
    a.callout(6.0, 5.5, 6.4, 8.6, "0.3 mm drill, open (≤ 0.33 mm)", OK)
    a.callout(5.5, 5.0, 7.6, 0.6, "paste windows between vias", OK)

    b = Panel(W, H, "Spokes on the pad, one via", "bad")
    b.rect(5, 4.5, 8.6, 8.0, F_CU, op=0.30)
    b.rect(5, 4.5, 6.4, 6.4, "#fbfaf7", op=1)
    b.rect(5, 4.5, 4.0, 4.0, F_CU, op=0.30)
    b.rect(5, 4.5, 3.6, 3.6, "#fbfaf7", op=1)
    b.rect(5, 4.5, 3.1, 3.1, PAD)
    for (x1, y1, x2, y2) in ((5, 2.95, 5, 2.5), (5, 6.05, 5, 6.5), (3.45, 4.5, 3.0, 4.5), (6.55, 4.5, 7.0, 4.5)):
        b.line([(x1, y1), (x2, y2)], F_CU, 0.25)
    pkg(b)
    b.via(5, 4.5, 0.6, 0.3)
    b.callout(5, 6.2, 6.0, 8.6, "spokes on an exposed pad", BAD)
    b.callout(5.0, 4.5, 1.0, 8.6, "one via", BAD)

    figure(os.path.join(out, "05-epad-thermal-vias.svg"), [a, b],
           "Fig. 5  Exposed pad of a 5 × 5 mm QFN on 0.5 mm pitch (TMC2209-class). 3 × 3 vias 0.6/0.3 at 1.0 mm pitch into L2 GND, solid connection, open\n"
           "(drill ≤ 0.33 mm limits wicking, TI SLMA002H; decided 2026-10-30), paste split into windows that miss the vias. Follow the part's datasheet land pattern first.  Rules E1-E4.",
           [(PAD, "pad", "box"), (F_CU, "GND pour", "box"), (F_CU, "via 0.6/0.3", "via")])


# ---------------------------------------------------------------- 6. pour ending at a fine-pitch pin + pad connections
def fig_finepitch(out):
    W, H = 11, 8

    def msop(p):
        for i in range(5):
            x = 3.0 + i * 0.5
            p.rect(x, 2.0, 0.3, 1.0, PAD)
            p.rect(x, 6.0, 0.3, 1.0, PAD)
        p.rect(4.0, 4.0, 3.0, 3.0, "none", op=0, stroke=MUTED, sw=0.03, dash="4,3")
        p.text(4.0, 4.1, "MSOP-10", 10, MUTED, "middle")

    a = Panel(W, H, "Pour floods the pin row", "bad")
    a.poly([(2.0, 0.2), (10.6, 0.2), (10.6, 1.35), (3.85, 1.35), (3.85, 2.5), (3.65, 2.5), (3.65, 1.35),
            (3.35, 1.35), (3.35, 2.5), (3.15, 2.5), (3.15, 1.2), (2.0, 1.2)], F_CU, op=0.55)
    msop(a)
    a.callout(3.25, 2.2, 0.4, 3.4, "copper between pins", BAD)
    a.callout(3.75, 1.5, 6.0, 3.0, "pour fused to pin 3 at full width", BAD)

    b = Panel(W, H, "Pad-width neck, then the pour", "good")
    b.poly([(5.2, 0.2), (10.6, 0.2), (10.6, 1.0), (5.6, 1.0), (5.2, 0.6)], F_CU, op=0.55)
    msop(b)
    b.line([(4.0, 2.0), (4.0, 0.9), (4.4, 0.5), (5.5, 0.5)], F_CU, 0.3, op=0.9)
    b.callout(4.0, 1.25, 0.3, 1.5, "0.30 mm = pad width", OK)
    b.callout(4.2, 0.7, 6.0, 2.6, "widens only after the pin row", OK)

    c = Panel(W, H, "Pads on a pour", None)
    c.rect(5.5, 4.0, 10.4, 7.0, F_CU, op=0.30)
    # 0402 with both pads on spokes (symmetric)
    for x in (1.8, 2.8):
        c.rect(x, 2.0, 0.6, 0.6, "#fbfaf7", op=1)
    for x in (2.0, 2.6):
        c.rect(x, 2.0, 0.5, 0.5, PAD)
    for x in (2.0, 2.6):
        c.line([(x, 1.75), (x, 1.5)], F_CU, 0.25)
        c.line([(x, 2.25), (x, 2.5)], F_CU, 0.25)
    c.line([(1.75, 2.0), (1.5, 2.0)], F_CU, 0.25)
    c.line([(2.85, 2.0), (3.1, 2.0)], F_CU, 0.25)
    c.text(1.3, 3.15, "0402 both pads", 10, OK)
    c.text(1.3, 3.55, "same spokes ✓", 10, OK)
    # asymmetric 0402
    c.rect(7.4, 2.0, 0.5, 0.5, PAD)
    c.rect(8.4, 2.0, 1.2, 1.0, "#fbfaf7", op=1)
    c.rect(8.0, 2.0, 0.5, 0.5, PAD)
    c.line([(8.25, 2.0), (9.6, 2.0)], FOREIGN, 0.15)
    c.text(6.6, 3.15, "one pad solid,", 10, BAD)
    c.text(6.6, 3.55, "one on 0.15 ✗ tombstone", 10, BAD)
    # THT high-current pin solid vs spokes
    c.circle(2.5, 5.7, 2.4, PAD)
    c.circle(2.5, 5.7, 1.2, "#fff", stroke="#333", sw=0.02)
    c.text(4.0, 5.6, "power THT pin: solid", 10, OK)
    c.text(4.0, 6.0, "or 4 wide spokes ✓", 10, OK)

    figure(os.path.join(out, "06-finepitch-and-pad-connections.svg"), [a, b, c],
           "Fig. 6  Ending a pour at a 0.5 mm-pitch pin and connecting pads to pours. The pour stops before the pin row; a pad-width track leaves the pin\n"
           "straight out and widens only once clear. Small passives get the same connection on both pads.  Rules P7, R1-R3.",
           [(F_CU, "F.Cu pour", "box"), (PAD, "pad", "box"), (FOREIGN, "0.15 mm track", "box")])


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    fig_pour(out)
    fig_vias(out)
    fig_teardrops(out)
    fig_stitching(out)
    fig_epad(out)
    fig_finepitch(out)
    print("ok")
