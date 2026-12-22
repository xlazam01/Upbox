"""Build the Base Unit fronts (RCA and Micro-Fit Dew Channel versions) and the back with the SolidCraft CLI.

Each front is one printed part that replaces both the Hammond end plate and its polycarbonate bezel: a front wall
with the connector openings, and a skirt that slips over the tube end like the bezel's, so the front works as a
bumper and covers the aluminium's sharp end edges.

Usage:  python -I cad/front_plate/build_front.py [--eval] [rca] [molex] [back] [labels]   (default: all)

Writes front_rca, front_molex, back and labels .sc / .step / .3mf next to this file; the 3MF lies on its print face,
ready to slice. labels is one plate with the label strips of all three panels (one filament change at STRIP_T). --eval builds and measures, writes nothing.

The back is the same bumper with the back-edge openings. It is modelled in its own frame, as seen from behind:
its X is minus the front frame's X (cad/enclosure turns it half a turn about Z onto the back tube end).

Frames
- Front frame (the model): X = board x - 49.5 (the board is centred in the 1455L1201), Z = height above the
  tube's centre, Y = along the tube. Y = 0 is the tube end, where the wall's inner face rests; the outer face is
  Y = -T and the skirt runs to Y = +SKIRT over the tube. SolidCraft's front view (from -Y) is the builder's view
  of the front, board left on the left.
- Board frame: hw/base_unit/board.toml (back edge y 0, front edge y 118); the hand board of record is the same
  frame shifted by (+37.5, +36.3).

Sources
- Hammond 1455L1201 drawing via #92 (docs/research/1455l1201-slot-geometry.md on its branch): tube outside
  103.00 x 30.51 with R4 outside corners, inside height 27.36; bezel outside 106.13 x 33.63 with R5.5 corners,
  R4 inside its 6.00 skirt; end plate 1.50, screw holes
  Ø4.2 (0.165 in) with an 82° countersink to Ø5.84 (0.230 in) on 95.00 x 22.48, for #6 thread-forming screws.
- Board top 7.24 above the inside bottom (board.toml [counterparts]), so 27.36/2 - 7.24 = 6.44 below the tube's
  centre (tube walls taken as equal top and bottom: VERIFY).
- The wall's inner face sits on the tube end: board.toml's panel gap (1.0 from the 118 mm board's edge, centred in
  the 120 mm tube) already puts the panel's inner face there.
- Connector x and axis heights: hand board footprints (hw/base_unit_hand) and board.toml [counterparts].
"""
import json
import math
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLI = r"C:/Program Files/SolidCraft/solidcraft-cli.exe"

# Front: the Hammond bezel's outside, one piece with a plate-thick wall
W, H = 106.13, 33.63             # outside, as the bezel
T = 1.5                          # front wall, as the end plate: the plugs lose no engagement against the original
SKIRT = 6.0                      # over the tube end, as the bezel's skirt
TUBE_W, TUBE_H, FIT = 103.00, 30.51, 0.15   # skirt pocket = tube + FIT per side: skirt wall 1.415
CORNER_R = 5.5                   # outside corners, along Y (vertical in the print): the bezel's R5.5
HOLE_DX, HOLE_DZ, HOLE_D = 95.00, 22.48, 4.2
CSK_D, CSK_HALF = 5.84, 41.0     # 82° countersink for the original #6 flat-head screws
BOARD_CX = 49.5                  # board x of the tube centre
BOARD_TOP = 7.24 - 27.36 / 2     # board top in front Z: -6.44
PW, PH = TUBE_W + 2 * FIT, TUBE_H + 2 * FIT
TUBE_R = 4.0                     # tube outside corners (drawing vector geometry: R4.03; the bezel skirt inside R4.04)
POCKET_R = TUBE_R + FIT          # concentric with the tube corner, so the skirt hugs it all round

# Micro-Fit 3.0 43045 right angle: housing 8.77 above the board (STEP model), width per footprint fab outline.
# The window takes the 43025 plug body, which must pass the wall to reach the header's face: 3.8 / 6.9 / 9.9 wide
# (2x1 / 2x2 / 2x3) and 6.9 tall without the latch (MartinLaza, measured), centred on the two terminal rows.
MF_PLUG_H, MF_ROWS, MF_CLR = 6.9, 3.77, 0.25   # rows' centre above the board top (header cavities in the STEP)
LATCH_W, LATCH_TOP = 4.4, 11.8   # receptacle latch arm and press tab, above the board top (VERIFY on a sample)
# The back's 2x1 headers stand 0.18 into the wall: a relief on the inner face round their face (4.72 x 7.02 at
# 0.1 behind it, 0.58 to 7.60 above the board top) + 0.2.
MF_RELIEF_W, MF_RELIEF_Z0, MF_RELIEF_Z1, MF_RELIEF_D = 5.12, 0.38, 7.80, 0.3

# name, board x of the housing centre, housing width
MF_COMMON = [("MOTOR 2", 74.375 - 3.0, 9.9),   # J12 2x3, pin 1 at 74.375, rotation 180
             ("FLAT", 88.275 - 1.5, 6.9)]   # J13 2x2
MF_DEW = [("DEW 1", 15.65, 3.8), ("DEW 2", 44.827, 3.8)]   # J17 / J18 2x1 (#188)
RCA = [("DEW 1", 12.15), ("DEW 2", 41.327)]                  # J9 / J10 RCJ-04, axis 6.5, barrel Ø8.3
RCA_AXIS, RCA_D = 6.585, 8.7     # barrel Ø8.30 and its axis measured in a section of the STEP; 0.2 per side
PROBE = [("PROBE 1", 26.738), ("PROBE 2", 55.915)]           # J4 / J5 MJ1-3510, axis 2.5, nose Ø5.0
PROBE_AXIS = 2.585               # nose Ø5.01 centre in a section of the STEP (MJ1-3510 and SJ1-4253x alike)
# Jacks: a tight hole round the nose in a thin skin, and a step from the outside for the plug body (Ø9.0 at the
# shoulder on both the 3.5 and 2.5 mm plugs, MartinLaza), so the plug seats against the skin, not the outer face.
JACK_D, JACK_STEP_D = 5.3, 9.4
SKIN = 0.4                       # 2 layers at 0.2; the step is T - SKIN deep

# Two label rows, so neighbouring labels clear each other and the screw holes. The probe labels go below their ports.
# Edges, by direction in the print (outer face on the bed): edges through the plate are filleted, face rims
# chamfered (print-check style). Fillet R0.5 in a window corner still clears a housing corner 0.3 inside it.
WIN_R, JOIN_R = 0.5, 0.3       # window and notch corners; the two corners where the notch meets the window
FRONT_C, OPEN_C = 0.6, 0.3      # outer-face rim (on the bed: bumper edge and elephant foot), opening rims there
SKIRT_OUT_C, SKIRT_IN_C = 0.3, 0.4   # skirt mouth: outside, and the lead-in onto the tube (0.7 of 1.415 left)

# Labels are separate strips in pockets of the outer face, so every panel prints in one colour. A strip prints face
# up: base in the panel's colour, one filament change at STRIP_T, then the raised letters. All strips share one plate.
STRIP_T, LETTER_H = 1.0, 0.6           # base thickness = height of the filament change; letters, 3 layers
STRIP_FIT, STRIP_C = 0.15, 0.3         # gap per side in the pocket; lead-in on the strip's back edge (its bed edge)
POCKET_D, POCKET_H, POCKET_RC = T - SKIN, 4.4, 1.0   # 0.1 deeper than the strip, for glue and the skin's sag
LABEL_Z_HIGH, LABEL_Z_LOW = 9.0, -12.2   # pocket centres: 1.44 above the latch notches, 1.24 below the jack steps
LABEL_H, LABEL_SPACING = 3.0, 0.25       # Arial Bold strokes about 0.5 wide: one line of a 0.4 nozzle
LOW_LABELS = {"PROBE 1", "PROBE 2", "AMBIENT"}
# pocket centre X and width; the high one is alike on all panels and stays 1 mm off the screw countersinks
HIGH_POCKET = (0.0, 86.8)
LOW_POCKET = {"front": (-8.17, 49.0), "back": (-23.4, 20.0)}

# Back: X in the back's own frame (minus the front frame's X), measured on the hand board's STEP in
# cad/enclosure (part bodies, and a section 0.7 inside the tube end for the mating faces).
BACK_MF = [("HOST", 22.885, 3.8),      # J6 2x1, Host Output
           ("OUT1", 12.89, 3.8),       # J7 2x1, Power Output 1
           ("OUT2", 2.895, 3.8),       # J8 2x1, Power Output 2
           ("MOTOR 1", -10.105, 9.9)]  # J11 2x3
# J1 XT60PW-M: rectangular shell 15.50 wide, 0.08 to 8.19 above the board, R0.8 top corners (the D shape is only
# its cavity); the XT60H-F body is no bigger. Window = shell + 0.2.
XT60 = ("12V", 37.05, 15.5, 0.08, 8.19)
XT60_CLR, XT60_R = 0.2, 1.0
# The four Micro-Fit labels are wider than their 10 mm pitch allows: spread them up to 3 mm off their windows, for
# about 1.8 between labels, twice the space inside "MOTOR 1". USB (and DEW 1 on the RCA front) move in from the strip's end.
BACK_LABEL_DX = {"MOTOR 1": -3.0, "OUT2": -0.7, "OUT1": 1.0, "HOST": 2.7, "USB": 2.2}
RCA_LABEL_DX = {"DEW 1": 0.9}
JACK = ("AMBIENT", -23.40)             # J3 SJ1-4253x 2.5 mm jack, nose Ø5.01 (section), axis PROBE_AXIS
USB = ("USB", -40.33)                  # J2 HRO TYPE-C-31-M-12: shell 8.97 x 3.2, its face 0.3 inside the tube end
# Shell 8.94 x 3.19 (section), centre 1.735 above the board: a tight window in the skin, and a step the size of a
# typical plug overmold (12.3 x 6.5) from the outside, so the overmold gets within SKIN + 0.3 of the receptacle.
USB_AXIS, USB_W, USB_H, USB_R = 1.735, 12.3, 6.5, 2.0
USB_SHELL_W, USB_SHELL_H, USB_SHELL_CLR, USB_SHELL_R = 8.94, 3.19, 0.2, 1.5
# Light pinholes level with the LEDs, 2.2 mm in front of their sides: D1903 power and D1901 green status. Red D1902
# (status fault) sits at the USB-C opening's edge and shows through it. 2.0 apart, so Ø1.2 leaves 0.8 between them
# and 1.1 to the USB-C opening; no rim chamfer, which would cut those webs.
LED_HOLES = [("PowerLED", -30.45), ("StatusLED", -32.45)]   # D1903, D1901
LED_AXIS, LED_D = 0.64, 1.2            # LED body centre above the board top (0805, 0.04 to 1.19)


# Crush ribs: the board is 118 long in the 120 tube, so it slides 1.0 at each end and rattles. A rib on each side
# of the inner face reaches 0.1 past the board's end edge, so the two panels clamp the board when screwed on and the
# ribs crush to take up the tolerance. At x = +-46.2 both board ends are free of parts (the nearest: XT60 at 44.8 on the
# back, J13 at 42.35 on the front), and the rib stands on the tube's slot ledge (z -7.84 there, from x 45.2).
RIB_X, RIB_W, RIB_L = 46.2, 1.2, 1.1         # centre, width, length from the inner face (board edge at 1.0)
RIB_Z0, RIB_Z1 = -7.69, -5.9                 # 0.15 over the ledge, 0.54 over the board top


def bx(x):
    return round(x - BOARD_CX, 4)


def box_cut(name, cx, cz, lx, lz):
    return {"command": "solid.box", "params": {
        "name": name, "operation": "cut", "length": lx, "width": T + 2, "height": lz,
        "center": [round(cx, 4), -T / 2, round(cz, 4)]}}


def step_box(name, cx, cz, lx, lz):
    """A pocket from the outer face, T - SKIN deep (from 0.2 outside the face, so the cutter is not flush)."""
    return {"command": "solid.box", "params": {
        "name": name, "operation": "cut", "length": lx, "width": T - SKIN + 0.2, "height": lz,
        "center": [round(cx, 4), round(-T - 0.2 + (T - SKIN + 0.2) / 2, 4), round(cz, 4)]}}


def step_cyl(name, cx, cz, d):
    return {"command": "solid.cylinder", "params": {
        "name": name, "operation": "cut", "diameter": d, "height": T - SKIN + 0.2,
        "base": [round(cx, 4), -T - 0.2, round(cz, 4)], "axis": [0, 1, 0]}}


def jack(name, cx):
    """Tight nose hole in the skin plus the plug-body step; returns the cuts and the step's rim pick (its top)."""
    zc = BOARD_TOP + PROBE_AXIS
    return ([step_cyl(f"{name}Step", cx, zc, JACK_STEP_D), cyl_cut(name, cx, zc, JACK_D)],
            [cx, -T, round(zc + JACK_STEP_D / 2, 4)])


def cyl_cut(name, cx, cz, d):
    return {"command": "solid.cylinder", "params": {
        "name": name, "operation": "cut", "diameter": d, "height": T + 2,
        "base": [round(cx, 4), -T - 1, round(cz, 4)], "axis": [0, 1, 0]}}


def window(name, cx, z0, z1, w, r, ym=-T / 2):
    """A rectangular opening through the wall with its four through-edges rounded; rim pick on its bottom edge.
    ym: where along Y the corner edges are picked (inside the skin for an opening behind a step)."""
    rd = lambda v: round(v, 4)
    corners = [[rd(cx + s * w / 2), ym, rd(z)] for s in (1, -1) for z in (z0, z1)]
    cuts = [box_cut(name, cx, (z0 + z1) / 2, w, z1 - z0),
            {"command": "solid.fillet", "params": {"name": f"{name}R", "radius": r, "edges": corners}}]
    return cuts, [cx, -T, rd(z0)]


def mf_window(w):
    """Width and bottom/top Z of a Micro-Fit plug window."""
    ww = w + 2 * MF_CLR
    zc = BOARD_TOP + MF_ROWS
    return ww, zc - MF_PLUG_H / 2 - MF_CLR, zc + MF_PLUG_H / 2 + MF_CLR


def micro_fit(label, cx, w):
    """Window for a Micro-Fit plug of width w centred on cx (the wall's X), with the latch notch above it.
    A plug narrower than the notch gets one straight slot up to the latch tab instead."""
    ww, z0, z1 = mf_window(w)
    zl = BOARD_TOP + LATCH_TOP
    tag = label.replace(" ", "")
    r = lambda v: round(v, 4)
    if ww <= LATCH_W:
        return window(f"MF_{tag}", cx, z0, zl, ww, WIN_R)
    hw, hl, ym = ww / 2, LATCH_W / 2, -T / 2
    corners = [[r(cx + s * hw), ym, r(z)] for s in (1, -1) for z in (z0, z1)] + \
              [[r(cx + s * hl), ym, r(zl)] for s in (1, -1)]
    joins = [[r(cx + s * hl), ym, r(z1)] for s in (1, -1)]
    cuts = [box_cut(f"MF_{tag}", cx, (z0 + z1) / 2, ww, z1 - z0),
            box_cut(f"Latch_{tag}", cx, (z1 + zl) / 2 - 0.01, LATCH_W, zl - z1 + 0.02),
            {"command": "solid.fillet", "params": {"name": f"WinR_{tag}", "radius": WIN_R, "edges": corners}},
            {"command": "solid.fillet", "params": {"name": f"JoinR_{tag}", "radius": JOIN_R, "edges": joins}}]
    return cuts, [cx, -T, r(z0)]


def mf_relief(label, cx):
    """Pocket in the inner face round a header that stands into the wall (from 0.2 inside the face)."""
    z0, z1 = BOARD_TOP + MF_RELIEF_Z0, BOARD_TOP + MF_RELIEF_Z1
    return {"command": "solid.box", "params": {
        "name": f"Relief_{label.replace(' ', '')}", "operation": "cut", "length": MF_RELIEF_W,
        "width": MF_RELIEF_D + 0.2, "height": round(z1 - z0, 4),
        "center": [round(cx, 4), round(0.2 - (MF_RELIEF_D + 0.2) / 2, 4), round((z0 + z1) / 2, 4)]}}


def panel_labels(variant):
    """(text, centre X in the panel's frame) of every label on a panel."""
    if variant == "back":
        out = [(n, cx) for n, cx, _ in BACK_MF] + [(XT60[0], XT60[1]), JACK, USB]
        return [(n, round(cx + BACK_LABEL_DX.get(n, 0.0), 4)) for n, cx in out]
    out = [(n, bx(x)) for n, x in PROBE] + [(n, bx(x)) for n, x, _ in MF_COMMON]
    if variant == "molex":
        return out + [(n, bx(x)) for n, x, _ in MF_DEW]
    return out + [(n, round(bx(x) + RCA_LABEL_DX.get(n, 0.0), 4)) for n, x in RCA]


def pockets(variant):
    """(row name, centre X, centre Z, width) of a panel's two label pockets."""
    return [("Top", HIGH_POCKET[0], LABEL_Z_HIGH, HIGH_POCKET[1]),
            ("Low", LOW_POCKET["back" if variant == "back" else "front"][0], LABEL_Z_LOW,
             LOW_POCKET["back" if variant == "back" else "front"][1])]


def strip(variant, row, dx=0.0, y=None, joined=True):
    """One label strip lying face up: x = the panel's X + dx, y = the panel's Z unless given, base on z = 0.
    joined=False leaves the letters as bodies of their own, to colour them in the assembly."""
    _, cx, cz, w = next(p for p in pockets(variant) if p[0] == row)
    y = cz if y is None else y
    name = f"{body_name(variant)}_{row}"
    lx, ly, x = w - 2 * STRIP_FIT, POCKET_H - 2 * STRIP_FIT, cx + dx
    r4 = lambda v: round(v, 4)
    cmds = [
        {"command": "solid.box", "params": {"name": name, "body_name": name, "operation": "new", "length": r4(lx),
                                            "width": r4(ly), "height": STRIP_T, "center": [r4(x), y, STRIP_T / 2]}},
        {"command": "solid.fillet", "params": {"name": f"{name}_R", "radius": POCKET_RC - STRIP_FIT, "edges": [
            [r4(x + s * lx / 2), r4(y + u * ly / 2), STRIP_T / 2] for s in (1, -1) for u in (1, -1)]}},
        {"command": "solid.chamfer", "params": {"name": f"{name}_LeadIn", "distance": STRIP_C,
                                                "edges": [[r4(x), r4(y + ly / 2), 0]]}},
        # joined letters start 0.2 inside the base, so they are not flush on its face
        {"command": "sketch.create", "params": {"name": f"{name}_Text", "plane": {
            "origin": [0, 0, STRIP_T - (0.2 if joined else 0)], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]}}}]
    for text, lx0 in panel_labels(variant):
        if (text in LOW_LABELS) == (row == "Low"):
            cmds.append({"command": "sketch.text", "params": {
                "text": text, "at": [r4(lx0 + dx), y], "height": LABEL_H, "letter_spacing": LABEL_SPACING,
                "align": "center", "vertical_align": "middle", "font": "Arial", "bold": True}})
    cmds += [{"command": "sketch.finish", "params": {}},
             {"command": "solid.extrude", "params": {"name": f"{name}_Letters", "sketch": f"{name}_Text",
                                                     "operation": "join" if joined else "new",
                                                     "distance": LETTER_H + (0.2 if joined else 0)}}]
    return cmds


def build_labels(export=False):
    """All strips on one plate: leave out the front you do not build."""
    plate = [("rca", "Top", 0, 0), ("molex", "Top", 0, 7), ("back", "Top", 0, 14),
             ("rca", "Low", 0, 21), ("back", "Low", 53, 21), ("molex", "Low", 0, 28)]
    cmds = [c for v, row, dx, y in plate for c in strip(v, row, dx, y)]
    if export:
        cmds.append({"command": "file.export", "params": {"path": "labels.3mf"}})
    return {"commands": cmds}


def stem(variant):
    return "back" if variant == "back" else f"front_{variant}"


def body_name(variant):
    return "Back" if variant == "back" else f"Front_{variant}"


def build(variant, export=False):
    ym = (SKIRT - T) / 2
    cmds = [
        {"command": "solid.box", "params": {"name": "Body", "body_name": body_name(variant),
                                            "length": W, "width": T + SKIRT, "height": H, "center": [0, ym, 0]}},
        {"command": "solid.fillet", "params": {"name": "Corners", "radius": CORNER_R, "edges": [
            [sx * W / 2, ym, sz * H / 2] for sx in (1, -1) for sz in (1, -1)]}},
        # the pocket is cut from a rounded profile: a sharp box corner would break out through the R5.5 outside
        {"command": "sketch.create", "params": {"name": "PocketSketch", "plane": {
            "origin": [0, SKIRT + 1, 0], "x_dir": [1, 0, 0], "y_dir": [0, 0, 1]}}},
        {"command": "sketch.rectangle.rounded", "params": {"p0": [-PW / 2, -PH / 2], "p1": [PW / 2, PH / 2],
                                                           "radius": POCKET_R}},
        {"command": "sketch.finish", "params": {}},
        {"command": "solid.extrude", "params": {"name": "TubePocket", "sketch": "PocketSketch", "operation": "cut",
                                                "distance": SKIRT + 1}},
    ]
    for sx in (1, -1):    # joined from 0.2 inside the plate, so the box is not flush on its face
        cmds.append({"command": "solid.box", "params": {
            "name": f"Rib_{'R' if sx > 0 else 'L'}", "operation": "join", "length": RIB_W, "width": RIB_L + 0.2,
            "height": round(RIB_Z1 - RIB_Z0, 4), "center": [sx * RIB_X, round((RIB_L - 0.2) / 2, 4),
                                                             round((RIB_Z0 + RIB_Z1) / 2, 4)]}})
    csk_h = (CSK_D - HOLE_D) / 2 / math.tan(math.radians(CSK_HALF))
    for sx in (1, -1):
        for sz in (1, -1):
            tag = f"{'R' if sx > 0 else 'L'}{'T' if sz > 0 else 'B'}"
            x, z = sx * HOLE_DX / 2, sz * HOLE_DZ / 2
            cmds.append(cyl_cut(f"Screw_{tag}", x, z, HOLE_D))
            # countersink: the cone starts 0.2 outside the face, so it does not end flush on it
            cmds.append({"command": "solid.cone", "params": {
                "name": f"Csk_{tag}", "operation": "cut", "height": round(csk_h + 0.2, 4),
                "radius": round(CSK_D / 2 + 0.2 * math.tan(math.radians(CSK_HALF)), 4), "top_radius": HOLE_D / 2,
                "base": [x, -T - 0.2, z], "axis": [0, 1, 0]}})
    # Opening rims on the outer face, for the chamfer: a circle is picked at its top (+Z), away from its seam.
    rims = []
    for label, x in (PROBE if variant in ("rca", "molex") else []):
        cuts, rim = jack(label.replace(" ", ""), bx(x))
        cmds += cuts
        rims.append(rim)
    mfs = [] if variant == "back" else MF_COMMON + (MF_DEW if variant == "molex" else [])
    for label, x, w in mfs:
        cuts, rim = micro_fit(label, bx(x), w)
        cmds += cuts
        rims.append(rim)
    if variant == "back":
        for label, cx, w in BACK_MF:
            cuts, rim = micro_fit(label, cx, w)
            if w + 2 * MF_CLR <= LATCH_W:      # the 2x1 headers stand 0.18 into the wall
                cuts.append(mf_relief(label, cx))
            cmds += cuts
            rims.append(rim)
        label, cx, w, bottom, top = XT60
        cuts, rim = window("XT60", cx, BOARD_TOP + bottom - XT60_CLR, BOARD_TOP + top + XT60_CLR, w + 2 * XT60_CLR,
                           XT60_R)
        cmds += cuts
        rims.append(rim)
        label, cx = JACK
        cuts, rim = jack("Jack", cx)
        cmds += cuts
        rims.append(rim)
        label, cx = USB
        zc = BOARD_TOP + USB_AXIS
        # the overmold step, its corners rounded, then the shell window through the skin behind it
        cmds.append(step_box("USBStep", cx, zc, USB_W, USB_H))
        ys = round(-T + (T - SKIN) / 2, 4)
        cmds.append({"command": "solid.fillet", "params": {"name": "USBStepR", "radius": USB_R, "edges": [
            [round(cx + s * USB_W / 2, 4), ys, round(zc + u * USB_H / 2, 4)] for s in (1, -1) for u in (1, -1)]}})
        sw, sh = USB_SHELL_W + 2 * USB_SHELL_CLR, USB_SHELL_H + 2 * USB_SHELL_CLR
        cuts, _ = window("USB", cx, zc - sh / 2, zc + sh / 2, sw, USB_SHELL_R, ym=-SKIN / 2)
        cmds += cuts
        rims.append([cx, -T, round(zc - USB_H / 2, 4)])
        for name, cx in LED_HOLES:
            cmds.append(cyl_cut(name, cx, BOARD_TOP + LED_AXIS, LED_D))
    if variant == "rca":
        for label, x in RCA:
            cmds.append(cyl_cut("RCA_" + label.replace(" ", ""), bx(x), BOARD_TOP + RCA_AXIS, RCA_D))
            rims.append([bx(x), -T, round(BOARD_TOP + RCA_AXIS + RCA_D / 2, 4)])
    # Pockets for the label strips. The sketch plane's normal is -Y, so a negative extrude cuts into the plate.
    cmds.append({"command": "sketch.create", "params": {"name": "LabelPocketSketch", "plane": {
        "origin": [0, -T, 0], "x_dir": [1, 0, 0], "y_dir": [0, 0, 1]}}})
    for _, cx, cz, w in pockets(variant):
        cmds.append({"command": "sketch.rectangle.rounded", "params": {
            "p0": [round(cx - w / 2, 4), round(cz - POCKET_H / 2, 4)],
            "p1": [round(cx + w / 2, 4), round(cz + POCKET_H / 2, 4)], "radius": POCKET_RC}})
        rims.append([cx, -T, round(cz - POCKET_H / 2, 4)])
    cmds.append({"command": "sketch.finish", "params": {}})
    cmds.append({"command": "solid.extrude", "params": {"name": "LabelPockets", "sketch": "LabelPocketSketch",
                                                         "operation": "cut", "distance": round(POCKET_D, 4),
                                                         "direction": "negative"}})
    # Chamfers last (a cut through a chamfered edge fails). One pick takes a whole tangent rim.
    cmds += [
        {"command": "solid.chamfer", "params": {"name": "FrontRim", "distance": FRONT_C, "edges": [[0, -T, H / 2]]}},
        {"command": "solid.chamfer", "params": {"name": "SkirtOut", "distance": SKIRT_OUT_C,
                                                "edges": [[0, SKIRT, H / 2]]}},
        {"command": "solid.chamfer", "params": {"name": "SkirtLeadIn", "distance": SKIRT_IN_C,
                                                "edges": [[0, SKIRT, PH / 2]]}},
    ]
    if rims:
        cmds.append({"command": "solid.chamfer", "params": {"name": "OpeningRims", "distance": OPEN_C,
                                                            "edges": rims}})
    cmds.append({"command": "body.print_face", "params": {"body": body_name(variant), "point": [0, -T, -15.5]}})
    if export:   # the 3MF lies on its print face (the outer face) at Z = 0, ready for the slicer
        # relative: the CLI runs in this folder, so the committed script names no path of this machine
        cmds.append({"command": "file.export", "params": {"path": f"{stem(variant)}.3mf",
                                                           "lay_on_print_faces": True}})
    return {"commands": cmds}


def jack_volume():
    return math.pi / 4 * (JACK_STEP_D ** 2 * (T - SKIN) + JACK_D ** 2 * SKIN)


def expected(variant):
    """Volume without the fillets and chamfers, for a rough check."""
    v = (W * H - 4 * CORNER_R ** 2 * (1 - math.pi / 4)) * (T + SKIRT) - PW * PH * SKIRT
    v -= 4 * math.pi * (HOLE_D / 2) ** 2 * T
    v += 2 * RIB_W * RIB_L * (RIB_Z1 - RIB_Z0)
    v -= sum(w * POCKET_H - (4 - math.pi) * POCKET_RC ** 2 for *_, w in pockets(variant)) * POCKET_D
    if variant == "back":
        v -= jack_volume()
        v -= (XT60[2] + 2 * XT60_CLR) * (XT60[4] - XT60[3] + 2 * XT60_CLR) * T
        v -= (USB_W * USB_H - (4 - math.pi) * USB_R ** 2) * (T - SKIN)
        v -= ((USB_SHELL_W + 2 * USB_SHELL_CLR) * (USB_SHELL_H + 2 * USB_SHELL_CLR)
              - (4 - math.pi) * USB_SHELL_R ** 2) * SKIN
        v -= len(LED_HOLES) * math.pi * (LED_D / 2) ** 2 * T
        mfs = BACK_MF
    else:
        v -= len(PROBE) * jack_volume()
        mfs = MF_COMMON + (MF_DEW if variant == "molex" else [])
    for _, _, w in mfs:
        ww, z0, z1 = mf_window(w)
        zl = BOARD_TOP + LATCH_TOP
        v -= (ww * (zl - z0) if ww <= LATCH_W else ww * (z1 - z0) + LATCH_W * (zl - z1)) * T
        if variant == "back" and ww <= LATCH_W:
            v -= (MF_RELIEF_W * (MF_RELIEF_Z1 - MF_RELIEF_Z0) - ww * (MF_RELIEF_Z1 - MF_RELIEF_Z0)) * MF_RELIEF_D
    if variant == "rca":
        v -= len(RCA) * math.pi * (RCA_D / 2) ** 2 * T
    return v


def main():
    do_eval = "--eval" in sys.argv
    every = ("rca", "molex", "back", "labels")
    for variant in [v for v in every if v in sys.argv[1:]] or every:
        name = "labels" if variant == "labels" else stem(variant)
        script = build_labels(not do_eval) if variant == "labels" else build(variant, export=not do_eval)
        p = HERE / f"{name}.json"
        p.write_text(json.dumps(script, indent=1), encoding="utf-8")
        if variant != "labels":
            print(f"{variant}: expected volume before fillets and chamfers {expected(variant):.1f} mm3")
        if do_eval:
            args = [CLI, "eval", str(p)]
        else:
            args = [CLI, "run", str(p), "--save", str(HERE / f"{name}.sc"),
                    "--out", str(HERE / f"{name}.step")]
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", cwd=HERE)
        print(r.stdout[-3000:], r.stderr[-3000:])
        if r.returncode:
            sys.exit(r.returncode)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
