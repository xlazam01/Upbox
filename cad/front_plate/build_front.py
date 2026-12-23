"""Build the Base Unit fronts (RCA and Micro-Fit Dew Channel versions) and the back with the SolidCraft CLI.

Each front is one printed part that replaces both the Hammond end plate and its polycarbonate bezel: a front wall
with the connector openings, and a skirt that slips over the tube end like the bezel's, so the front works as a
bumper and covers the aluminium's sharp end edges.

Usage:  python -I cad/front_plate/build_front.py [--eval] [rca] [molex] [back] [lid]   (default: all)

Writes front_rca, front_molex and back .sc / .step / .3mf next to this file. The 3MF lies on its print face, one
object with two parts, Base and White: give White the second filament. --eval builds and measures, writes nothing.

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
import xml.etree.ElementTree as ET
import zipfile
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
# Jacks: a tight hole round the nose, and a step from the outside for the plug body (Ø9.0 at the shoulder on both the
# 3.5 and 2.5 mm plugs, MartinLaza; Ø10.5 at their request, so it goes in easily). The step's floor is flush with the nose's face, so the plug clicks in fully
# (MartinLaza, test print 2026-12-23: a floor 0.45 in front of the nose kept it out). The nose ends 0.05 behind the
# wall on the front and 0.2 inside it on the back (STEP), 1.55 and 1.3 from the outer face; the floor is on the next
# 0.2 layer, so it never stands proud of the nose. A collar on the inner face carries it (board edge at 1.0).
JACK_D, JACK_STEP_D = 5.3, 10.5
JACK_FLOOR, JACK_FLOOR_BACK = 1.6, 1.4       # step depth from the outer face
COLLAR_D, COLLAR_L = 12.5, 0.7               # floor 0.6 thick on the front, 0.8 on the back
SKIN = 0.4                       # USB-C: 2 layers at 0.2; its step is T - SKIN deep

# Edges, by direction in the print (outer face on the bed): edges through the plate are filleted, face rims
# chamfered (print-check style). Fillet R0.5 in a window corner still clears a housing corner 0.3 inside it.
WIN_R, JOIN_R = 0.5, 0.3       # window and notch corners; the two corners where the notch meets the window
FRONT_C, OPEN_C = 0.6, 0.3      # outer-face rim (on the bed: bumper edge and elephant foot), opening rims there
SKIRT_OUT_C, SKIRT_IN_C = 0.3, 0.4   # skirt mouth: outside, and the lead-in onto the tube (0.7 of 1.415 left)

# Labels: windows cut through the face, with a white patch buried behind them, so only the letters show the second
# colour and the outside stays one colour. Printed face down: FACE_T of base; one layer base then white; one layer white
# then base; the rest base. PATCH_T must be exactly 2 layers: that is 2 filament changes, any more layers add 2 each.
# The white bonds to the face from behind and holds the loose letter centres (O, A, B, D, P, R).
FACE_T, PATCH_T, PATCH_M = 0.4, 0.4, 0.8     # face over the patch, patch thickness, patch margin round the text
PATCH_JOIN = 2.4                             # patches closer than this become one, so no thin web stays between them
# Short codes at 6 mm instead of full names at 3 mm, which were hard to print and to read (MartinLaza, 2026-12-22).
LABEL_CODE = {"MOTOR 1": "M1", "MOTOR 2": "M2", "OUT1": "O1", "OUT2": "O2", "HOST": "H", "AMBIENT": "A",
              "DEW 1": "D1", "DEW 2": "D2", "PROBE 1": "P1", "PROBE 2": "P2", "FLAT": "F"}   # USB and 12V as they are
LABEL_FONT, LABEL_H = "C:/Windows/Fonts/FRADMCN.TTF", 6.0    # Franklin Gothic Demi Cond
# Extra letter spacing per code, from the font's own side bearings: 0.85 between the letters of a code (two lines of
# plastic), so that neighbouring codes, 2.4 or more apart, do not run together.
LABEL_SPACING = {"M1": -0.6, "M2": 0.05, "O1": -0.4, "O2": 0.25, "D1": -0.35, "D2": 0.3, "P1": -0.1, "P2": 0.55,
                 "USB": 0.15, "12V": 0.55}
LABEL_GAP = 1.5                              # from an opening's rim to the text above it (the patch takes 0.8 of it)
LABEL_W = {}                                 # text widths, measured by label_widths()
BASE_COLOR, WHITE_COLOR = "#3c4046", "#f4f4f0"     # preview colours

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
# O2 and O1 stand 0.7 apart from each other, 12V moves in from the screw.
BACK_LABEL_DX = {"OUT2": -0.7, "OUT1": 0.7, "12V": -0.9}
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

# Label heights: one row over the latch notches; USB and 12V right above their own lower openings (MartinLaza).
LABEL_Z = round(BOARD_TOP + LATCH_TOP + OPEN_C + LABEL_GAP + LABEL_H / 2, 2)
LABEL_Z_OWN = {"USB": round(BOARD_TOP + USB_AXIS + USB_H / 2 + OPEN_C + LABEL_GAP + LABEL_H / 2, 2),
               "12V": round(BOARD_TOP + XT60[4] + XT60_CLR + OPEN_C + LABEL_GAP + LABEL_H / 2, 2)}


# Crush ribs: the board is 118 long in the 120 tube, so it slides 1.0 at each end and rattles. A rib on each side
# of the inner face reaches 0.1 past the board's end edge, so the two panels clamp the board when screwed on and the
# ribs crush to take up the tolerance. At x = +-46.2 both board ends are free of parts (the nearest: XT60 at 44.8 on the
# back, J13 at 42.35 on the front), and the rib stands on the tube's slot ledge (z -7.84 there, from x 45.2).
RIB_X, RIB_W, RIB_L = 46.2, 1.2, 1.1         # centre, width, length from the inner face (board edge at 1.0)
RIB_Z0, RIB_Z1 = -7.69, -5.9                 # 0.15 over the ledge, 0.54 over the board top

# Fronts only: a block on the inner face, inside the tube end, 4.0 thick above the board (5.5 with the wall) and 3.0
# below it, where the connectors' pegs start at 3.25. The board's front edge (at 1.0) sits in a slot between the two, and each connector body in a pocket, so no light passes round them
# (MartinLaza, 2026-12-23). The outside does not move, so the plugs seat as tested. Heights ending in _B are above the
# board top. Only connectors stand within 5 of the board's front edge. The tube's screw bosses are at x 43.58 below the board, its
# side rails at x 47.1 beside it.
BLOCK_L, LIP_L = 4.0, 3.0                    # 2.0 at first; "make it even thicker" (MartinLaza, 2026-12-23)
BLOCK_X, BLOCK_Z1 = 46.6, 7.0                # above the board: half width, top
LIP_X, LIP_Z0 = 43.0, -10.25                 # the lip below the board: half width, bottom
SLOT_Z0_B, SLOT_Z1_B = -1.51 - 0.30, 0.40    # board 1.51 thick, 0.3 under it and 0.4 over it: the tube's slot holds it
SLOT_FLOOR = 0.7                             # slot bottom, 0.3 short of the board edge: only the crush ribs touch it
# Pockets, clearance round the bodies' silhouettes in the board STEP. The Micro-Fit bodies differ (2x1 / 2x2 / 2x3).
POCKET_CLR = 0.25
MF_BODY_W = {3.8: 7.16, 6.9: 10.15, 9.9: 12.65}
MF_BODY_Z0_B, MF_BODY_Z1_B = -1.0, 7.46 + 0.34     # down into the slot; the housing's top
RCA_BODY_W, RCA_BODY_Z0_B, RCA_BODY_Z1_B, RCA_BODY_Y = 10.0, -1.7, 11.59, 1.1    # RCJ-04 block, from 1.4 behind the wall
# The Dew Probe jack's body behind its nose, from 3.2: 6.0 left and 4.5 right of the axis, up to 5.09.
JACK_BODY_X0, JACK_BODY_X1, JACK_BODY_Z1_B, JACK_BODY_Y = -6.0, 4.5, 5.09, 2.9
JACK_ROOM_D = 5.8                            # round the nose behind the 0.7 of the tested tight hole
# A hood over each Micro-Fit header closes the latch hole from inside. The header's latch ramp (2.0 wide, up to 8.86)
# has its catch at 2.9 to 3.4; the plug's latch arm has room to LATCH_ROOM_L (VERIFY on a plug). A back wall could not
# pass the ramp when the panel goes on, so the hood is open at the back and a separate lid closes it, pushed in from
# behind once the panel is on the board. MartinLaza wanted no gap there (2026-12-23). One lid fits every hood.
LATCH_ROOM_L, HOOD_L, HOOD_WALL = 7.0, 8.5, 1.2
LID_T, LID_W, LID_CLR = 1.2, 4.2, 0.1        # end plate; plug width (hoods are 4.3 and 4.4 inside) and gap to the roof
LID_Z0_B = 7.46 + 0.20                       # the lid's bottom, over the housing's top
LID_COPIES = 4                               # on its print plate: the Micro-Fit front needs 4, the RCA front 2


def bx(x):
    return round(x - BOARD_CX, 4)


def box_cut(name, cx, cz, lx, lz):
    return {"command": "solid.box", "params": {
        "name": name, "operation": "cut", "length": lx, "width": T + 2, "height": lz,
        "center": [round(cx, 4), -T / 2, round(cz, 4)]}}


def box_y(name, operation, x0, x1, y0, y1, z0, z1):
    return {"command": "solid.box", "params": {
        "name": name, "operation": operation, "length": round(x1 - x0, 4), "width": round(y1 - y0, 4),
        "height": round(z1 - z0, 4),
        "center": [round((x0 + x1) / 2, 4), round((y0 + y1) / 2, 4), round((z0 + z1) / 2, 4)]}}


def latch_w(w):
    return min(LATCH_W, w + 2 * MF_CLR)


def inner_boxes(variant):
    """The fronts' block as boxes (name, x0, x1, y0, y1, z0, z1): what is joined to the wall, then what is cut from it.
    The jack rooms are the only round cuts and come from inner_steps()."""
    b = BOARD_TOP
    add = [("BlockTop", -BLOCK_X, BLOCK_X, -0.2, BLOCK_L, b + SLOT_Z1_B, BLOCK_Z1),
           ("BlockLip", -LIP_X, LIP_X, -0.2, LIP_L, LIP_Z0, b + SLOT_Z0_B),
           ("SlotFloor", -LIP_X + 0.7, LIP_X - 0.7,     # ends inside FLAT's pocket: no fin beside it
            -0.2, SLOT_FLOOR, b + SLOT_Z0_B - 0.4, b + SLOT_Z1_B + 0.4)]
    cut = []
    for label, x, w in MF_COMMON + (MF_DEW if variant == "molex" else []):
        tag, cx, hl = label.replace(" ", ""), bx(x), latch_w(w) / 2
        hb = MF_BODY_W[w] / 2 + POCKET_CLR
        add.append((f"Hood_{tag}", cx - hl - HOOD_WALL, cx + hl + HOOD_WALL, BLOCK_L - 0.2, HOOD_L,
                    b + MF_BODY_Z1_B + 0.05, b + LATCH_TOP + HOOD_WALL))
        cut += [(f"Pocket_{tag}", cx - hb, cx + hb, 0.0, BLOCK_L + 0.4, b + MF_BODY_Z0_B, b + MF_BODY_Z1_B),
                (f"LatchRoom_{tag}", cx - hl, cx + hl, -0.2, HOOD_L + 0.4, b + MF_BODY_Z1_B - 0.2, b + LATCH_TOP)]
    for label, x in PROBE:
        cut.append((f"Pocket_{label.replace(' ', '')}", bx(x) + JACK_BODY_X0 - POCKET_CLR,
                    bx(x) + JACK_BODY_X1 + POCKET_CLR, JACK_BODY_Y, BLOCK_L + 0.4, b + SLOT_Z1_B - 0.3,
                    b + JACK_BODY_Z1_B + POCKET_CLR))
    if variant == "rca":
        for label, x in RCA:
            hb = RCA_BODY_W / 2 + POCKET_CLR
            cut.append((f"Pocket_RCA_{label.replace(' ', '')}", bx(x) - hb, bx(x) + hb, RCA_BODY_Y, BLOCK_L + 0.4,
                        b + RCA_BODY_Z0_B, b + RCA_BODY_Z1_B + POCKET_CLR))
    return add, cut


def inner_steps(variant):
    add, cut = inner_boxes(variant)
    cmds = [box_y(n, "join", *v) for n, *v in add] + [box_y(n, "cut", *v) for n, *v in cut]
    for label, x in PROBE:
        cmds.append({"command": "solid.cylinder", "params": {
            "name": f"{label.replace(' ', '')}Room", "operation": "cut", "diameter": JACK_ROOM_D,
            "height": round(BLOCK_L + 0.4 - COLLAR_L, 4),
            "base": [round(bx(x), 4), COLLAR_L, round(BOARD_TOP + PROBE_AXIS, 4)], "axis": [0, 1, 0]}})
        # the round room breaks into the slot: straight sides there, or it leaves knife edges
        cmds.append(box_y(f"{label.replace(' ', '')}RoomFoot", "cut", bx(x) - 2.5, bx(x) + 2.5, COLLAR_L + 0.05,
                          BLOCK_L + 0.4, BOARD_TOP + SLOT_Z1_B - 0.3, BOARD_TOP + PROBE_AXIS - 1.0))
    edges = [[s * BLOCK_X, BLOCK_L / 2, BLOCK_Z1] for s in (1, -1)]
    edges += [[round(x, 4), (BLOCK_L + HOOD_L) / 2, round(v[5], 4)]
              for n, *v in add if n.startswith("Hood_") for x in v[:2]]
    cmds.append({"command": "solid.fillet", "params": {"name": "BlockR", "radius": 1.0, "edges": edges}})
    return cmds


def inner_volume(variant, step=0.1):
    """Volume added behind the wall (Y > 0), by counting cells between the boxes' Y limits: the rough check's share."""
    add, cut = inner_boxes(variant)
    ribs = [("", s * RIB_X - RIB_W / 2, s * RIB_X + RIB_W / 2, 0, RIB_L, RIB_Z0, RIB_Z1) for s in (1, -1)]
    zc, total = BOARD_TOP + PROBE_AXIS, 0
    jacks = [bx(x) for _, x in PROBE]
    rnd = [(cx, y0, y1, d) for cx in jacks for y0, y1, d in ((0, JACK_FLOOR - T, JACK_STEP_D),
                                                             (0, COLLAR_L, JACK_D), (COLLAR_L, 9, JACK_ROOM_D))]
    barrels = [(bx(x), 0, RCA_BODY_Y, RCA_D) for _, x in RCA] if variant == "rca" else []
    ys = sorted({0.0} | {round(v, 4) for r in add + cut + ribs for v in r[3:5] if v > 0}
                | {round(v, 4) for r in rnd for v in r[1:3] if 0 < v < 9})
    for y0, y1 in zip(ys, ys[1:]):
        y = (y0 + y1) / 2
        A = [r for r in add + ribs if r[3] < y < r[4]]
        C = [r for r in cut if r[3] < y < r[4]]
        R = [(cx, zc, d) for cx, a, b, d in rnd if a < y < b] + \
            [(cx, BOARD_TOP + RCA_AXIS, d) for cx, a, b, d in barrels if a < y < b]
        n = 0
        for i in range(int(96 / step)):
            x = -48 + (i + 0.5) * step
            ax = [r for r in A if r[1] < x < r[2]]
            if not ax:
                continue
            cx_ = [r for r in C if r[1] < x < r[2]]
            rx = [r for r in R if abs(x - r[0]) < r[2] / 2]
            for k in range(int(18 / step)):
                z = -11 + (k + 0.5) * step
                n += any(r[5] < z < r[6] for r in ax) and not any(r[5] < z < r[6] for r in cx_) and \
                    not any((x - c) ** 2 + (z - h) ** 2 < d * d / 4 for c, h, d in rx)
        total += n * step * step * (y1 - y0)
    return total


def step_box(name, cx, cz, lx, lz):
    """A pocket from the outer face, T - SKIN deep (from 0.2 outside the face, so the cutter is not flush)."""
    return {"command": "solid.box", "params": {
        "name": name, "operation": "cut", "length": lx, "width": T - SKIN + 0.2, "height": lz,
        "center": [round(cx, 4), round(-T - 0.2 + (T - SKIN + 0.2) / 2, 4), round(cz, 4)]}}


def step_cyl(name, cx, cz, d, depth):
    return {"command": "solid.cylinder", "params": {
        "name": name, "operation": "cut", "diameter": d, "height": round(depth + 0.2, 4),
        "base": [round(cx, 4), -T - 0.2, round(cz, 4)], "axis": [0, 1, 0]}}


def jack(name, cx, floor):
    """Collar inside, plug-body step down to the floor, tight nose hole; returns them and the step's rim pick (its top)."""
    zc = BOARD_TOP + PROBE_AXIS
    collar = {"command": "solid.cylinder", "params": {     # joined from 0.2 inside the wall, as the ribs
        "name": f"{name}Collar", "operation": "join", "diameter": COLLAR_D, "height": round(COLLAR_L + 0.2, 4),
        "base": [round(cx, 4), -0.2, round(zc, 4)], "axis": [0, 1, 0]}}
    return ([collar, step_cyl(f"{name}Step", cx, zc, JACK_STEP_D, floor), cyl_cut(name, cx, zc, JACK_D)],
            [cx, -T, round(zc + JACK_STEP_D / 2, 4)])


def cyl_cut(name, cx, cz, d, y1=1.0):
    return {"command": "solid.cylinder", "params": {
        "name": name, "operation": "cut", "diameter": d, "height": round(T + 1 + y1, 4),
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
    """(printed text, centre X in the panel's frame) of every label on a panel."""
    code = lambda n: LABEL_CODE.get(n, n)
    if variant == "back":
        out = [(n, cx) for n, cx, _ in BACK_MF] + [(XT60[0], XT60[1]), JACK, USB]
        return [(code(n), round(cx + BACK_LABEL_DX.get(n, 0.0), 4)) for n, cx in out]
    dew = [(n, x) for n, x, _ in MF_DEW] if variant == "molex" else RCA
    return [(code(n), bx(x)) for n, x in PROBE + [(n, x) for n, x, _ in MF_COMMON] + dew]


def text_step(text, x, z):
    return {"command": "sketch.text", "params": {
        "text": text, "at": [x, z], "height": LABEL_H, "letter_spacing": LABEL_SPACING.get(text, 0.0), "align": "center",
        "vertical_align": "middle", "font": LABEL_FONT}}


def label_z(text):
    return LABEL_Z_OWN.get(text, LABEL_Z)


def label_widths(texts):
    """Measure each text's width in SolidCraft once, for the patch sizes."""
    todo = [s for s in texts if s not in LABEL_W]
    if not todo:
        return
    cmds = []
    for i, s in enumerate(todo):
        cmds += [{"command": "sketch.create", "params": {"name": f"W{i}", "plane": {
                      "origin": [0, 0, 0], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]}}},
                 text_step(s, 0, 100 * i), {"command": "sketch.finish", "params": {}},
                 {"command": "solid.extrude", "params": {"name": f"E{i}", "sketch": f"W{i}", "operation": "new",
                                                         "distance": 1}}]
    r = subprocess.run([CLI, "eval", "-"], input=json.dumps({"commands": cmds}), capture_output=True, text=True,
                       encoding="utf-8", cwd=HERE)
    if r.returncode:
        sys.exit(r.stdout[-2000:] + r.stderr[-2000:])
    for b in json.loads(r.stdout)["bodies"]:
        lo, hi = b["bbox"]["min"], b["bbox"]["max"]
        s = todo[round((lo[1] + hi[1]) / 200)]
        LABEL_W[s] = max(LABEL_W.get(s, 0), 2 * max(-lo[0], hi[0]))


def patches(variant):
    """(x0, x1, z centre) of the white patches: one per label, neighbours closer than PATCH_JOIN merged."""
    labels = panel_labels(variant)
    label_widths([s for s, _ in labels])
    out = []
    for z in (LABEL_Z, *LABEL_Z_OWN.values()):
        row = sorted((x - LABEL_W[s] / 2 - PATCH_M, x + LABEL_W[s] / 2 + PATCH_M) for s, x in labels if label_z(s) == z)
        for a, b in row:
            if out and out[-1][2] == z and a - out[-1][1] < PATCH_JOIN:
                out[-1] = (out[-1][0], b, z)
            else:
                out.append((a, b, z))
    return [(round(a, 2), round(b, 2), z) for a, b, z in out]


def patch_box(name, a, b, z, operation):
    p = {"name": name, "operation": operation, "length": round(b - a, 4), "width": PATCH_T,
         "height": LABEL_H + 2 * PATCH_M, "center": [round((a + b) / 2, 4), round(-T + FACE_T + PATCH_T / 2, 4), z]}
    if operation == "new":
        p["body_name"] = name
    return {"command": "solid.box", "params": p}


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
    if variant != "back":
        cmds += inner_steps(variant)
    # Opening rims on the outer face, for the chamfer: a circle is picked at its top (+Z), away from its seam.
    rims = []
    for label, x in (PROBE if variant in ("rca", "molex") else []):
        cuts, rim = jack(label.replace(" ", ""), bx(x), JACK_FLOOR)
        cmds += cuts[1:]                   # no collar: the block carries the floor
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
        cuts, rim = jack("Jack", cx, JACK_FLOOR_BACK)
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
            cmds.append(cyl_cut("RCA_" + label.replace(" ", ""), bx(x), BOARD_TOP + RCA_AXIS, RCA_D,
                                RCA_BODY_Y + 0.3))     # on into the pocket
            rims.append([bx(x), -T, round(BOARD_TOP + RCA_AXIS + RCA_D / 2, 4)])
    # The letter windows, 0.2 deeper than the face; the sketch plane's normal is -Y, so the text reads from the front.
    cmds.append({"command": "sketch.create", "params": {"name": "LabelSketch", "plane": {
        "origin": [0, -T, 0], "x_dir": [1, 0, 0], "y_dir": [0, 0, 1]}}})
    cmds += [text_step(s, x, label_z(s)) for s, x in panel_labels(variant)]
    cmds.append({"command": "sketch.finish", "params": {}})
    cmds.append({"command": "solid.extrude", "params": {"name": "LabelWindows", "sketch": "LabelSketch",
                                                         "operation": "cut", "distance": round(FACE_T + 0.2, 4),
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
    cmds.append({"command": "appearance.assign", "params": {"bodies": [body_name(variant)], "color": BASE_COLOR}})
    # The patches' room, after the chamfers: it sets the letter centres free as solids of their own.
    ps = patches(variant)
    cmds += [patch_box(f"Room_{i + 1}", *p, "cut") for i, p in enumerate(ps)]
    white = [f"{body_name(variant)}_White{i + 1}" for i in range(len(ps))]
    cmds += [patch_box(n, *p, "new") for n, p in zip(white, ps)]
    cmds.append({"command": "appearance.assign", "params": {"bodies": white, "color": WHITE_COLOR}})
    if export:   # relative: the CLI runs in this folder, so the committed script names no path of this machine
        cmds.append({"command": "file.export", "params": {"path": f"{stem(variant)}.3mf"}})
    return {"commands": cmds}


def build_lid():
    """The latch hoods' lid, in the front's frame but centred on X = 0."""
    b, y1, w = BOARD_TOP, HOOD_L + LID_T, LATCH_W / 2 + HOOD_WALL
    top = b + LATCH_TOP + HOOD_WALL
    return {"commands": [
        {"command": "solid.box", "params": {
            "name": "Plate", "body_name": "LatchLid", "length": round(2 * w, 4), "width": LID_T,
            "height": round(top - b - LID_Z0_B, 4),
            "center": [0, round(HOOD_L + LID_T / 2, 4), round((top + b + LID_Z0_B) / 2, 4)]}},
        {"command": "solid.fillet", "params": {"name": "PlateR", "radius": 1.0, "edges": [
            [round(s * w, 4), round(HOOD_L + LID_T / 2, 4), round(top, 4)] for s in (1, -1)]}},
        box_y("Plug", "join", -LID_W / 2, LID_W / 2, LATCH_ROOM_L, HOOD_L + 0.2, b + LID_Z0_B + 0.1,
              b + LATCH_TOP - LID_CLR),
        # clears the hood's own R0.5 corners
        {"command": "solid.fillet", "params": {"name": "PlugR", "radius": 0.7, "edges": [
            [round(s * LID_W / 2, 4), round((LATCH_ROOM_L + HOOD_L) / 2, 4), round(b + LATCH_TOP - LID_CLR, 4)]
            for s in (1, -1)]}},
        {"command": "solid.chamfer", "params": {"name": "PlugLeadIn", "distance": 0.3, "edges": [
            [round(s * LID_W / 2, 4), LATCH_ROOM_L, round(b + 9.7, 4)] for s in (1, -1)]}},
        {"command": "solid.chamfer", "params": {"name": "BedRim", "distance": 0.3,
                                                "edges": [[0, round(y1, 4), round(top, 4)]]}},
        {"command": "appearance.assign", "params": {"bodies": ["LatchLid"], "color": BASE_COLOR}},
        {"command": "file.export", "params": {"path": "latch_lid.3mf"}}]}


def lid_3mf(path):
    """LID_COPIES lids in a row, end plate on the bed, as one object."""
    ns = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
    q = lambda s: f"{{{ns}}}{s}"
    with zipfile.ZipFile(path) as z:
        model = next(n for n in z.namelist() if n.endswith(".model"))
        mesh = next(ET.fromstring(z.read(model)).iter(q("mesh")))
        other = [(i, z.read(i)) for i in z.namelist() if i.endswith((".rels", "[Content_Types].xml"))]
    vs = [tuple(float(v.get(k)) for k in "xyz") for v in mesh.iter(q("vertex"))]
    ts = [tuple(int(f.get(k)) for k in ("v1", "v2", "v3")) for f in mesh.iter(q("triangle"))]
    out = ['<?xml version="1.0" encoding="UTF-8"?>', f'<model unit="millimeter" xml:lang="en-US" xmlns="{ns}"><resources>'
           '<object id="1" type="model" name="latch_lid"><mesh><vertices>']
    for i in range(LID_COPIES):
        out += [f'<vertex x="{x + 12 * i:.6f}" y="{z:.6f}" z="{HOOD_L + LID_T - y:.6f}"/>' for x, y, z in vs]
    out.append("</vertices><triangles>")
    for i in range(LID_COPIES):
        out += ['<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(v + i * len(vs) for v in t) for t in ts]
    out.append('</triangles></mesh></object></resources><build><item objectid="1"/></build></model>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, data in other:
            z.writestr(n, data)
        z.writestr(model, "\n".join(out))


def main_lid(do_eval):
    script, p = build_lid(), HERE / "latch_lid.json"
    p.write_text(json.dumps(script, indent=1), encoding="utf-8")
    args = [CLI, "run", str(p), "--save", str(HERE / "latch_lid.sc"), "--out", str(HERE / "latch_lid.step")]
    if do_eval:
        args = [CLI, "eval", "-"]
        script["commands"].pop()
    r = subprocess.run(args, input=json.dumps(script), capture_output=True, text=True, encoding="utf-8", cwd=HERE)
    print(r.stdout[-3000:], r.stderr[-3000:])
    if r.returncode:
        sys.exit(r.returncode)
    if not do_eval:
        lid_3mf(HERE / "latch_lid.3mf")


def jack_volume(floor):
    return math.pi / 4 * (JACK_STEP_D ** 2 * floor + JACK_D ** 2 * (T + COLLAR_L - floor) - COLLAR_D ** 2 * COLLAR_L)


def expected(variant):
    """Volume of the base without the letter windows, fillets and chamfers, for a rough check."""
    v = (W * H - 4 * CORNER_R ** 2 * (1 - math.pi / 4)) * (T + SKIRT) - PW * PH * SKIRT
    v -= 4 * math.pi * (HOLE_D / 2) ** 2 * T
    v += 2 * RIB_W * RIB_L * (RIB_Z1 - RIB_Z0)
    v -= sum((b - a) * (LABEL_H + 2 * PATCH_M) for a, b, _ in patches(variant)) * PATCH_T
    if variant == "back":
        v -= jack_volume(JACK_FLOOR_BACK)
        v -= (XT60[2] + 2 * XT60_CLR) * (XT60[4] - XT60[3] + 2 * XT60_CLR) * T
        v -= (USB_W * USB_H - (4 - math.pi) * USB_R ** 2) * (T - SKIN)
        v -= ((USB_SHELL_W + 2 * USB_SHELL_CLR) * (USB_SHELL_H + 2 * USB_SHELL_CLR)
              - (4 - math.pi) * USB_SHELL_R ** 2) * SKIN
        v -= len(LED_HOLES) * math.pi * (LED_D / 2) ** 2 * T
        mfs = BACK_MF
    else:
        v -= len(PROBE) * math.pi / 4 * JACK_STEP_D ** 2 * T
        v += inner_volume(variant) - 2 * RIB_W * RIB_L * (RIB_Z1 - RIB_Z0)     # the ribs are in it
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


def two_part_3mf(path):
    """Rewrite SolidCraft's 3MF (a body per solid, box frame) as one object lying face down with the parts Base (the panel
    and its letter centres) and White (the patches), so the slicer asks for two filaments and nothing moves apart."""
    ns = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
    q = lambda s: f"{{{ns}}}{s}"
    with zipfile.ZipFile(path) as z:
        model = next(n for n in z.namelist() if n.endswith(".model"))
        root = ET.fromstring(z.read(model))
        other = [(i, z.read(i)) for i in z.namelist() if i.endswith((".rels", "[Content_Types].xml"))]
    parts = {"Base": ([], []), "White": ([], [])}
    for o in root.iter(q("object")):
        mesh = o.find(q("mesh"))
        if mesh is None:
            continue
        vs, ts = parts["White" if "_White" in o.get("name", "") else "Base"]
        n = len(vs)
        for v in mesh.iter(q("vertex")):
            x, y, zz = (float(v.get(k)) for k in "xyz")
            vs.append((x, -zz, y + T))
        ts += [tuple(int(f.get(k)) + n for k in ("v1", "v2", "v3")) for f in mesh.iter(q("triangle"))]
    assert abs(min(v[2] for v in parts["Base"][0])) < 1e-3, "the face is not on the bed"
    out = ['<?xml version="1.0" encoding="UTF-8"?>', f'<model unit="millimeter" xml:lang="en-US" xmlns="{ns}"><resources>']
    for i, (name, (vs, ts)) in enumerate(parts.items(), 1):
        out.append(f'<object id="{i}" type="model" name="{name}"><mesh><vertices>')
        out += [f'<vertex x="{x:.6f}" y="{y:.6f}" z="{zz:.6f}"/>' for x, y, zz in vs]
        out.append("</vertices><triangles>")
        out += [f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in ts]
        out.append("</triangles></mesh></object>")
    out.append(f'<object id="3" type="model" name="{path.stem}"><components><component objectid="1"/>'
               '<component objectid="2"/></components></object></resources><build><item objectid="3"/></build></model>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, data in other:
            z.writestr(n, data)
        z.writestr(model, "\n".join(out))
        z.writestr("Metadata/model_settings.config", "\n".join([     # OrcaSlicer: White on filament 2; supports off (seen to work in its CLI only)
            '<?xml version="1.0" encoding="UTF-8"?>', '<config><object id="3">',
            f'<metadata key="name" value="{path.stem}"/><metadata key="extruder" value="1"/>',
            '<metadata key="enable_support" value="0"/><metadata key="elefant_foot_compensation" value="0"/>',
            *(f'<part id="{i}" subtype="normal_part"><metadata key="name" value="{n}"/>'
              f'<metadata key="extruder" value="{i}"/></part>' for i, n in enumerate(parts, 1)),
            "</object></config>"]))


def main():
    do_eval = "--eval" in sys.argv
    every = ("rca", "molex", "back")
    if "lid" in sys.argv[1:] or not any(v in sys.argv[1:] for v in every):
        main_lid(do_eval)
        if "lid" in sys.argv[1:] and not any(v in sys.argv[1:] for v in every):
            return
    for variant in [v for v in every if v in sys.argv[1:]] or every:
        name = stem(variant)
        script = build(variant, export=not do_eval)
        p = HERE / f"{name}.json"
        p.write_text(json.dumps(script, indent=1), encoding="utf-8")
        print(f"{variant}: expected base volume {expected(variant):.1f} mm3, patches {patches(variant)}")
        if do_eval:
            args = [CLI, "eval", str(p)]
        else:
            args = [CLI, "run", str(p), "--save", str(HERE / f"{name}.sc"),
                    "--out", str(HERE / f"{name}.step")]
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", cwd=HERE)
        print(r.stdout[-3000:], r.stderr[-3000:])
        if r.returncode:
            sys.exit(r.returncode)
        if not do_eval:
            two_part_3mf(HERE / f"{name}.3mf")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
