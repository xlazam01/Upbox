"""Build the Base Unit front plates (RCA and Micro-Fit Dew Channel versions) with the SolidCraft CLI.

Usage:  python -I cad/front_plate/build_front.py [--eval]

Writes front_<variant>.sc / .step / .3mf next to this file; the 3MF lies on its print face, ready to slice. --eval builds and measures, writes nothing.

Frames
- Plate frame (the model): X = board x - 49.5 (the board is centred in the 1455L1201), Z = height above the
  plate centre, Y = through the plate. The inner face is Y = 0, the outer face Y = -T, so SolidCraft's front
  view (from -Y) is the builder's view of the front, board left on the left.
- Board frame: hw/base_unit/board.toml (back edge y 0, front edge y 118); the hand board of record is the same
  frame shifted by (+37.5, +36.3).

Sources
- Plate 102.87 x 30.48 x 1.50, holes Ø4.2 (0.165 in) on 95.00 x 22.48: Hammond 1455L1201 drawing via #92.
- Board top 7.24 above the inside bottom, inside height 27.36: board.toml [counterparts] (#92), so the board top
  sits 1.56 + 7.24 = 8.80 above the plate's bottom edge (walls taken as equal top and bottom: VERIFY).
- Connector x and axis heights: hand board footprints (hw/base_unit_hand) and board.toml [counterparts].
"""
import json
import math
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLI = r"C:/Program Files/SolidCraft/solidcraft-cli.exe"

# Plate (Hammond 1455L1201 end plate)
W, H, T = 102.87, 30.48, 1.5
HOLE_DX, HOLE_DZ, HOLE_D = 95.00, 22.48, 4.2
CORNER_R = 1.0
BOARD_CX = 49.5                  # board x of the plate centre
BOARD_TOP = 1.56 + 7.24 - H / 2  # board top in plate Z: -6.44

CLR = 0.3                        # per side round a housing
# Micro-Fit 3.0 43045 right angle: housing 8.77 above the board (STEP model), width per footprint fab outline.
MF_TOP = 8.77
MF_BOTTOM = -0.3                 # below the board top: the plug housing sits flush with the board
LATCH_W, LATCH_TOP = 4.4, 11.8   # receptacle latch arm and press tab, above the board top (VERIFY on a sample)

# name, board x of the housing centre, housing width
MF_COMMON = [("MOTOR 2", 74.375 - 3.0, 13.15),   # J12 2x3, pin 1 at 74.375, rotation 180
             ("FLAT", 88.275 - 1.5, 10.15)]   # J13 2x2
MF_DEW = [("DEW 1", 15.65, 7.15), ("DEW 2", 44.827, 7.15)]   # J17 / J18 2x1 (#188)
RCA = [("DEW 1", 12.15), ("DEW 2", 41.327)]                  # J9 / J10 RCJ-04, axis 6.5, barrel Ø8.3
RCA_AXIS, RCA_D = 6.5, 8.8
PROBE = [("PROBE 1", 26.738), ("PROBE 2", 55.915)]           # J4 / J5 MJ1-3510, axis 2.5, nose Ø5.0
PROBE_AXIS, PROBE_D = 2.5, 6.5   # Ø6.5 lets the plug's neck through the plate, so the plate eats no engagement

# Two label rows, so neighbouring labels clear each other and the screw holes; both inside the bezel window
# (plate Z -13.8 to 13.8). The probe labels go below their ports.
# Edges, by direction in the print (outer face on the bed): edges through the plate are filleted, face rims
# chamfered (print-check style). Fillet R0.5 in a window corner still clears a housing corner 0.3 inside it.
WIN_R, JOIN_R = 0.5, 0.3       # window and notch corners; the two corners where the notch meets the window
FRONT_C, OPEN_C, BACK_C = 0.4, 0.3, 0.3   # outer-face rim (elephant foot), opening rims there, inner-face rim

LABEL_Z_HIGH, LABEL_Z_LOW, LABEL_H, LABEL_SPACING, LABEL_DEPTH = 8.0, -10.3, 2.6, 0.25, 0.4
LOW_LABELS = {"PROBE 1", "PROBE 2"}


def bx(x):
    return round(x - BOARD_CX, 4)


def box_cut(name, cx, cz, lx, lz):
    return {"command": "solid.box", "params": {
        "name": name, "operation": "cut", "length": lx, "width": T + 2, "height": lz,
        "center": [round(cx, 4), -T / 2, round(cz, 4)]}}


def cyl_cut(name, cx, cz, d):
    return {"command": "solid.cylinder", "params": {
        "name": name, "operation": "cut", "diameter": d, "height": T + 2,
        "base": [round(cx, 4), -T - 1, round(cz, 4)], "axis": [0, 1, 0]}}


def micro_fit(label, x, w):
    cx = bx(x)
    z0, z1 = BOARD_TOP + MF_BOTTOM, BOARD_TOP + MF_TOP + CLR
    zl = BOARD_TOP + LATCH_TOP
    tag = label.replace(" ", "")
    hw, hl, ym = w / 2 + CLR, LATCH_W / 2, -T / 2
    r = lambda v: round(v, 4)
    corners = [[r(cx + s * hw), ym, r(z)] for s in (1, -1) for z in (z0, z1)] + \
              [[r(cx + s * hl), ym, r(zl)] for s in (1, -1)]
    joins = [[r(cx + s * hl), ym, r(z1)] for s in (1, -1)]
    cuts = [box_cut(f"MF_{tag}", cx, (z0 + z1) / 2, w + 2 * CLR, z1 - z0),
            box_cut(f"Latch_{tag}", cx, (z1 + zl) / 2 - 0.01, LATCH_W, zl - z1 + 0.02),
            {"command": "solid.fillet", "params": {"name": f"WinR_{tag}", "radius": WIN_R, "edges": corners}},
            {"command": "solid.fillet", "params": {"name": f"JoinR_{tag}", "radius": JOIN_R, "edges": joins}}]
    return cuts, [cx, -T, r(z0)]


def build(variant, export=False):
    cmds = [
        {"command": "solid.box", "params": {"name": "Plate", "body_name": f"Front_{variant}",
                                            "length": W, "width": T, "height": H, "center": [0, -T / 2, 0]}},
        {"command": "solid.fillet", "params": {"name": "Corners", "radius": CORNER_R, "edges": [
            [sx * W / 2, -T / 2, sz * H / 2] for sx in (1, -1) for sz in (1, -1)]}},
    ]
    for sx in (1, -1):
        for sz in (1, -1):
            cmds.append(cyl_cut(f"Screw_{'R' if sx > 0 else 'L'}{'T' if sz > 0 else 'B'}",
                                sx * HOLE_DX / 2, sz * HOLE_DZ / 2, HOLE_D))
    labels = []
    # Opening rims on the outer face, for the chamfer: a circle is picked at its top (+Z), away from its seam.
    rims = [[sx * HOLE_DX / 2, -T, sz * HOLE_DZ / 2 + HOLE_D / 2] for sx in (1, -1) for sz in (1, -1)]
    for label, x in PROBE:
        cmds.append(cyl_cut(label.replace(" ", ""), bx(x), BOARD_TOP + PROBE_AXIS, PROBE_D))
        rims.append([bx(x), -T, round(BOARD_TOP + PROBE_AXIS + PROBE_D / 2, 4)])
        labels.append((label, bx(x)))
    mfs = MF_COMMON + (MF_DEW if variant == "molex" else [])
    for label, x, w in mfs:
        cuts, rim = micro_fit(label, x, w)
        cmds += cuts
        rims.append(rim)
        labels.append((label, bx(x)))
    if variant == "rca":
        for label, x in RCA:
            cmds.append(cyl_cut("RCA_" + label.replace(" ", ""), bx(x), BOARD_TOP + RCA_AXIS, RCA_D))
            rims.append([bx(x), -T, round(BOARD_TOP + RCA_AXIS + RCA_D / 2, 4)])
            labels.append((label, bx(x)))
    # Labels debossed into the outer face. The sketch plane's normal is -Y, so the text reads from the front.
    cmds.append({"command": "sketch.create", "params": {"name": "LabelSketch", "plane": {
        "origin": [0, -T, 0], "x_dir": [1, 0, 0], "y_dir": [0, 0, 1]}}})
    for label, x in labels:
        cmds.append({"command": "sketch.text", "params": {"text": label, "at": [x, LABEL_Z_LOW if label in LOW_LABELS else LABEL_Z_HIGH],
                                                          "height": LABEL_H, "letter_spacing": LABEL_SPACING,
                                                          "align": "center", "vertical_align": "middle",
                                                          "font": "Arial", "bold": True}})
    cmds.append({"command": "sketch.finish", "params": {}})
    cmds.append({"command": "solid.extrude", "params": {"name": "Labels", "sketch": "LabelSketch",
                                                         "operation": "cut", "distance": LABEL_DEPTH,
                                                         "direction": "negative"}})
    # Chamfers last (a cut through a chamfered edge fails). One pick takes a whole tangent rim.
    cmds += [
        {"command": "solid.chamfer", "params": {"name": "FrontRim", "distance": FRONT_C, "edges": [[0, -T, H / 2]]}},
        {"command": "solid.chamfer", "params": {"name": "BackRim", "distance": BACK_C, "edges": [[0, 0, H / 2]]}},
        {"command": "solid.chamfer", "params": {"name": "OpeningRims", "distance": OPEN_C, "edges": rims}},
    ]
    cmds.append({"command": "body.print_face", "params": {"body": f"Front_{variant}", "point": [0, -T, -12.5]}})
    if export:   # the 3MF lies on its print face (the labelled outer face) at Z = 0, ready for the slicer
        cmds.append({"command": "file.export", "params": {"path": (HERE / f"front_{variant}.3mf").as_posix(),
                                                           "lay_on_print_faces": True}})
    return {"commands": cmds}


def expected(variant):
    """Volume without the labels, for the check before the label cut."""
    v = W * H * T - 4 * CORNER_R ** 2 * (1 - math.pi / 4) * T
    v -= 4 * math.pi * (HOLE_D / 2) ** 2 * T
    v -= len(PROBE) * math.pi * (PROBE_D / 2) ** 2 * T
    mf_h = MF_TOP + CLR - MF_BOTTOM
    latch_h = LATCH_TOP - MF_TOP - CLR
    mfs = MF_COMMON + (MF_DEW if variant == "molex" else [])
    for _, _, w in mfs:
        v -= ((w + 2 * CLR) * mf_h + LATCH_W * latch_h) * T
    if variant == "rca":
        v -= len(RCA) * math.pi * (RCA_D / 2) ** 2 * T
    return v


def main():
    do_eval = "--eval" in sys.argv
    for variant in ("rca", "molex"):
        script = build(variant, export=not do_eval)
        p = HERE / f"front_{variant}.json"
        p.write_text(json.dumps(script, indent=1), encoding="utf-8")
        print(f"{variant}: expected volume before labels {expected(variant):.1f} mm3")
        if do_eval:
            args = [CLI, "eval", str(p)]
        else:
            args = [CLI, "run", str(p), "--save", str(HERE / f"front_{variant}.sc"),
                    "--out", str(HERE / f"front_{variant}.step")]
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
        print(r.stdout[-3000:], r.stderr[-3000:])
        if r.returncode:
            sys.exit(r.returncode)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
