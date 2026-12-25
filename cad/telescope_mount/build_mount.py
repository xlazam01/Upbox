"""Build the snap-on Vixen mount of the Base Unit: two snap clips, a clamp body and its loose jaw.

Usage:  python -I cad/telescope_mount/build_mount.py

Writes next to this file, per part (clip, clamp, jaw): .sc, .step (in the box frame) and .3mf (laid for printing);
and out/mount_assembly.sc / .step with the tube, the bumpers and a stand-in rail (not committed).

Frame: X across the box, Z up, origin at the tube's centre (as cad/front_plate). Y runs along the tube with 0 at the
MIDDLE of the tube here; the assembly moves the enclosure parts by -60.

The rail is a Vixen bar on top of the telescope, upside down: its wide face looks up at the box.
"""
import json
import math
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENC = HERE.parent / "enclosure"
FRONTS = HERE.parent / "front_plate"
OUT = HERE / "out"
CLI = r"C:/Program Files/SolidCraft/solidcraft-cli.exe"

# --- the box (cad/enclosure, cad/front_plate) ---
TUBE_X = 51.65          # half inner width: 103.30, the pocket width of the bumpers
TUBE_B = -15.27         # underside of the tube
TUBE_R, TUBE_CX, TUBE_CZ = 4.0, 47.5, 11.26   # top corner arc of the tube
FREE = 107.0            # length between the bumper skirts is 108.0 +- 0.5

# --- the rail ---
# measured by MartinLaza, 2026-12-25
RAIL_W = 43.4           # wide face
RAIL_N = 36.2           # narrow face
RAIL_T = 15.0
TAN = (RAIL_W - RAIL_N) / 2 / RAIL_T    # flanks 13.5 degrees from vertical

# --- clip ---
CLIP_L = 20.0
ARM = 2.8
NUT_D = 5.9             # pocket depth: 1/4"-20 nut 5.74 max, M6 nut 5.2 max
FLOOR = 2.4             # under the nuts, squeezed between nut and clamp
BASE = FLOOR + NUT_D
HOOK_A = 10.0           # hook underside from horizontal: below the friction angle, so it does not cam open
HOOK_X = 47.6           # hook tip
PRELOAD = 0.1
CLIP_Y = (FREE - CLIP_L) / 2
SCREW_X = 9.0           # per clip: M6 at -x, 1/4"-20 at +x; fit either (or both)
SCREW_D = 6.8           # clears M6 and 1/4"
CS_D = 13.4             # countersink for both heads
AF_M6, AF_14 = 10.2, 11.4   # nut pockets (nuts 10.0 and 11.11 across flats)

# --- clamp ---
ROOF = 6.0
GRIP = 13.0             # jaws end 2 mm above the rail's lower face, clear of the tube rings
FIX_X = -34.0
JAW_X = 31.0            # outer face of the jaw, clamped on the rail
TRAVEL = 7.5            # opens to 44.7 at the tips, so the rail goes in from below
WALL = 10.0
JAW_L = 100.0
SCREW_Y = 30.0

ZB = TUBE_B - BASE      # clip underside = clamp top
ZR = ZB - ROOF          # rail's wide face
ZJ = ZR - GRIP          # jaw ends
ZS = ZR - GRIP / 2      # clamping screws
WX = JAW_X + TRAVEL     # wall's inner face


def hook_z(x):
    a = math.radians(HOOK_A)
    tx, tz = TUBE_CX + TUBE_R * math.sin(a), TUBE_CZ + TUBE_R * math.cos(a)
    return tz - (x - tx) * math.tan(a) - PRELOAD


def clip_profile():
    o = TUBE_X + ARM
    right = [  # (x, z, fillet radius)
        (o, ZB, 4.0), (o, 17.0, 4.0), (o + 1.75, 23.0, 1.0), (o - 1.25, 23.0, 1.0),
        (HOOK_X, 16.4, 0.5), (HOOK_X, hook_z(HOOK_X), 0), (TUBE_X, hook_z(TUBE_X), 0.8), (TUBE_X, TUBE_B, 3.5)]
    return right + [(-x, z, r) for x, z, r in reversed(right)]


def clamp_profile():
    fix = lambda d: -RAIL_W / 2 + d * TAN
    return [(FIX_X, ZB, 3.0), (FIX_X, ZJ, 3.0), (fix(GRIP), ZJ, 0.8), (fix(1.0), ZR - 1.0, 0),
            (-RAIL_W / 2 - 1.0, ZR - 1.0, 0), (-RAIL_W / 2 - 1.0, ZR, 0), (WX, ZR, 2.0), (WX, ZJ, 0.8),
            (WX + WALL, ZJ, 3.0), (WX + WALL, ZB, 3.0)]


def jaw_profile():
    f = lambda d: RAIL_W / 2 - d * TAN
    return [(f(1.3), ZR - 1.3, 0), (f(GRIP), ZJ, 0.8), (JAW_X - 0.6, ZJ, 0), (JAW_X, ZJ + 0.6, 0),   # chamfers on the bed side
            (JAW_X, ZR - 2.3, 0), (JAW_X - 2.0, ZR - 0.3, 0), (f(0.3) + 1.0, ZR - 0.3, 0)]


def area(profile):
    """Area of the outline with its fillets."""
    n, a = len(profile), 0.0
    turn = sum(profile[i][0] * profile[(i + 1) % n][1] - profile[(i + 1) % n][0] * profile[i][1] for i in range(n)) / 2
    for i, (x, z, r) in enumerate(profile):
        if r:
            ax, az = profile[i - 1][0] - x, profile[i - 1][1] - z
            bx, bz = profile[(i + 1) % n][0] - x, profile[(i + 1) % n][1] - z
            t = math.acos((ax * bx + az * bz) / math.hypot(ax, az) / math.hypot(bx, bz))
            convex = (-ax * bz + az * bx) * turn > 0
            a += (-1 if convex else 1) * r * r * (1 / math.tan(t / 2) - (math.pi - t) / 2)
    return abs(turn) + a


def extrude(name, profile, length):
    cmds = [
        {"command": "sketch.create", "params": {"name": f"{name}Profile", "plane": {
            "origin": [0, 0, 0], "x_dir": [1, 0, 0], "y_dir": [0, 0, 1]}}},
        {"command": "sketch.line", "params": {"points": [[round(x, 4), round(z, 4)] for x, z, _ in profile], "closed": True}},
        {"command": "sketch.finish", "params": {}},
        {"command": "solid.extrude", "params": {"name": name, "sketch": f"{name}Profile", "distance": length,
                                                "direction": "symmetric", "operation": "new"}},
        {"command": "body.rename", "params": {"body": "Body1", "name": f"{name}Part"}}]
    for r in sorted({p[2] for p in profile if p[2]}, reverse=True):
        cmds.append({"command": "solid.fillet", "params": {
            "name": f"R{r}", "radius": r, "edges": [[round(x, 4), 0, round(z, 4)] for x, z, q in profile if q == r]}})
    return cmds


def hexagon(cx, cy, af):
    """Corners along sketch +-y of the XY plane, or +-x when used on YZ: the points look along the print direction."""
    r = af / math.sqrt(3)
    return [[round(cx + r * math.sin(math.radians(60 * k)), 4), round(cy + r * math.cos(math.radians(60 * k)), 4)] for k in range(6)]


def cut(name, plane, offset, shapes, distance, direction):
    cmds = [{"command": "sketch.create", "params": {"name": f"{name}Sketch", "plane": plane, "offset": str(round(offset, 4))}}]
    for s in shapes:
        if isinstance(s, tuple):
            cmds.append({"command": "sketch.circle.center", "params": {"center": [s[0], round(s[1], 4)], "radius": s[2] / 2}})
        else:
            cmds.append({"command": "sketch.line", "params": {"points": s, "closed": True}})
    return cmds + [{"command": "sketch.finish", "params": {}},
                   {"command": "solid.extrude", "params": {"name": name, "sketch": f"{name}Sketch", "distance": distance,
                                                           "direction": direction, "operation": "cut"}}]


def clip():
    c = extrude("Clip", clip_profile(), CLIP_L)
    c += cut("ScrewHoles", "XY", ZB - 1, [(-SCREW_X, 0, SCREW_D), (SCREW_X, 0, SCREW_D)], BASE + 2, "positive")
    c += cut("NutPockets", "XY", TUBE_B + 1, [hexagon(-SCREW_X, 0, AF_M6), hexagon(SCREW_X, 0, AF_14)], NUT_D + 1, "negative")
    hexa = lambda af: af * af * math.sqrt(3) / 2
    v = area(clip_profile()) * CLIP_L - 2 * math.pi / 4 * SCREW_D ** 2 * FLOOR - (hexa(AF_M6) + hexa(AF_14)) * NUT_D
    return c, v


def clamp():
    c = extrude("Clamp", clamp_profile(), FREE)
    for i, (x, y) in enumerate([(-SCREW_X, -CLIP_Y), (SCREW_X, -CLIP_Y), (-SCREW_X, CLIP_Y), (SCREW_X, CLIP_Y)]):
        c.append({"command": "solid.hole", "params": {"name": f"ClipScrew{i + 1}", "position": [x, y, round(ZR, 4)],
                                                      "direction": [0, 0, 1], "diameter": SCREW_D, "depth": ROOF + 1,
                                                      "type": "countersink", "cs_diameter": CS_D, "cs_angle": "90 deg"}})
    # YZ plane: sketch x = +Y, y = +Z
    swap = lambda h, cz: [[y, round(z, 4)] for z, y in h]
    c += cut("ScrewM5", "YZ", WX - 1, [(-SCREW_Y, ZS, 5.4), (SCREW_Y, ZS, 5.4)], WALL + 2, "positive")
    c += cut("NutsM5", "YZ", WX - 1, [swap(hexagon(ZS, s * SCREW_Y, 8.2), 0) for s in (-1, 1)], 5.5, "positive")
    r, k = SCREW_D / 2, CS_D / 2
    cs = math.pi / 3 * (k - r) * (k * k + k * r + r * r) + math.pi * r * r * (ROOF - (k - r))
    v = area(clamp_profile()) * FREE - 4 * cs - 2 * (8.2 ** 2 * math.sqrt(3) / 2 * 4.5 + math.pi * 2.7 ** 2 * (WALL - 4.5))
    return c, v


def jaw():
    c = extrude("Jaw", jaw_profile(), JAW_L)
    c += cut("ScrewSeats", "YZ", JAW_X + 1, [(-SCREW_Y, ZS, 5.4), (SCREW_Y, ZS, 5.4)], 6.0, "negative")
    return c, area(jaw_profile()) * JAW_L - 2 * math.pi * 2.7 ** 2 * 5


# 3MF placement: box frame -> bed (rows of a 3x4 matrix)
PRINT = {"clip": [1, 0, 0, 0, 0, 0, 1, 0, 0, -1, 0, CLIP_L / 2],       # on its end, -Y up
         "clamp": [1, 0, 0, 0, 0, 0, 1, 0, 0, -1, 0, FREE / 2],
         "jaw": [0, 0, 1, 0, 0, 1, 0, 0, -1, 0, 0, JAW_X]}             # on its outer face
COLOR = {"clip": "#33373d", "clamp": "#33373d", "jaw": "#c8452f"}


def run(script, name, *args):
    p = OUT / f"{name}.json"
    p.write_text(json.dumps(script, indent=1), encoding="utf-8")
    r = subprocess.run([CLI, "run", str(p), *args], capture_output=True, text=True, encoding="utf-8", cwd=OUT)
    if r.returncode:
        print(r.stdout[-3000:], r.stderr[-3000:])
        sys.exit(r.returncode)
    return r.stdout, r.stderr


def screw_stack():
    """Screw tip and thread engagement: (length, head diameter, nut height). A flat head sinks (CS_D - head) / 2."""
    for name, length, head, nut in (("M6x12", 12.0, 12.0, 5.0), ('1/4"-20 x 1/2"', 12.7, 12.5, 5.56)):
        tip = length + (CS_D - head) / 2
        grip, room = min(tip - ROOF - FLOOR, nut), ROOF + BASE - tip
        print(f"{name}: {grip:.1f} of {nut} mm nut engaged, tip {room:.1f} mm below the box")
        assert grip >= 3.5 and room >= 0.5, name


def main():
    OUT.mkdir(exist_ok=True)
    screw_stack()
    for name, (cmds, volume) in {"clip": clip(), "clamp": clamp(), "jaw": jaw()}.items():
        cmds.append({"command": "appearance.assign", "params": {"bodies": [f"{name.capitalize()}Part"], "color": COLOR[name]}})
        out, err = run({"commands": cmds}, name, "--save", str(HERE / f"{name}.sc"), "--out", str(HERE / f"{name}.step"))
        m = json.loads(out)
        print(f"{name}: expected {volume:.0f} mm3, measured", json.dumps(m)[:420], err[-400:])
        run({"commands": [{"command": "file.insert_step", "params": {
            "path": str(HERE / f"{name}.step"), "name": name, "link": False, "matrix": PRINT[name]}}]},
            f"{name}_print", "--chord", "0.02", "--out", str(HERE / f"{name}.3mf"))

    move = lambda y: [1, 0, 0, 0, 0, 1, 0, y, 0, 0, 1, 0]
    insert = lambda path, name, m: {"command": "file.insert_step", "params": {
        "path": str(path), "name": name, "link": False, "matrix": m}}
    rail = [(-RAIL_W / 2, ZR), (RAIL_W / 2, ZR), (RAIL_W / 2 - RAIL_T * TAN, ZR - RAIL_T), (-RAIL_W / 2 + RAIL_T * TAN, ZR - RAIL_T)]
    asm = extrude("Rail", [(x, z, 0) for x, z in rail], 220.0) + [
        {"command": "appearance.assign", "params": {"bodies": ["RailPart"], "color": "#3f6fb0"}},
        insert(ENC / "1455L1201_traced.step", "Tube", move(-60)),
        insert(FRONTS / "front_rca.step", "Front", move(-60)),
        insert(FRONTS / "back.step", "Back", [-1, 0, 0, 0, 0, -1, 0, 60, 0, 0, 1, 0]),
        insert(HERE / "clip.step", "ClipFront", move(-CLIP_Y)), insert(HERE / "clip.step", "ClipBack", move(CLIP_Y)),
        insert(HERE / "clamp.step", "ClampBody", move(0)), insert(HERE / "jaw.step", "JawBar", move(0))]
    run({"commands": asm}, "mount_assembly", "--save", str(OUT / "mount_assembly.sc"), "--out", str(OUT / "mount_assembly.step"))
    print("assembly written")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
