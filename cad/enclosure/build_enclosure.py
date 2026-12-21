"""Build the Base Unit enclosure model: Hammond 1455L1201 tube and bottom plate, the fronts, and the board.

Usage:  python -I cad/enclosure/build_enclosure.py [--variant rca|molex] [--no-board]

Writes, next to this file:
- 1455L1201_traced.step: the tube shell and bottom plate alone (small, committed);
- out/enclosure_<variant>.sc / .step: the whole assembly with the board (big: out/ is not committed);
- enclosure_<variant>.png / enclosure_<variant>_cut.png: renders.

Frame (as cad/front_plate): X across, Z up, origin at the tube's centre; Y along the tube, Y = 0 at the front
tube end, Y = 120 at the back one. The front is the builder's view from -Y.

Parts
- Tube shell and bottom plate: the section traced from Hammond's drawing (1455L1201_section.json, made by
  trace_section.py), extruded 120.00 (drawing: 120.00 ± 0.50). The drawing is good to about ±0.1 mm; Hammond's
  STEP (hammfg.com, part page, "Download 3D CAD") would be exact.
- Front: cad/front_plate/front_<variant>.step, as built.
- Back: the same bumper with screw holes only (build_front.py's "blank"), turned to face +Y. A PLACEHOLDER until
  the back panel is designed: the board's back connectors run into it.
- Board: hw/base_unit_hand (the layout of record), exported by kicad-cli with its parts (DNP parts left out, so the
  RCA build; --variant molex only changes the front). Board centred on the tube, front edge 1.0 inside the tube end
  (board.toml panel gap), top face 7.24 above the inside bottom.
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FRONTS = ROOT / "cad" / "front_plate"
OUT = HERE / "out"
CLI = r"C:/Program Files/SolidCraft/solidcraft-cli.exe"
KICAD_CLI = r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
BOARD_PCB = ROOT / "hw" / "base_unit_hand" / "base_unit_unlocked.kicad_pcb"

LENGTH = 120.0
BOARD_CENTRE_KICAD = (87.0, 95.3)   # hand board centre in KiCad coordinates (board.toml frame + (37.5, 36.3))
BOARD_TOP = 7.24 - 27.36 / 2         # -6.44, as build_front.py
BOARD_STEP_TOP = 1.51                # board top face in kicad-cli's STEP (board bottom at Z = 0)
BOARD_Y = 1.0 + 59.0                 # STEP Y -59 (front edge) lands 1.0 inside the front tube end

sys.path.insert(0, str(FRONTS))
import build_front  # noqa: E402


def run(script, name, *extra):
    p = OUT / f"{name}.json"
    p.write_text(json.dumps(script), encoding="utf-8")
    r = subprocess.run([CLI, "run", str(p), *extra], capture_output=True, text=True, encoding="utf-8", cwd=OUT)
    if r.returncode:
        print(r.stdout[-3000:], r.stderr[-3000:])
        sys.exit(r.returncode)
    return r.stdout


def section_steps():
    sec = json.loads((HERE / "1455L1201_section.json").read_text(encoding="utf-8"))
    cmds = []
    for i, (part, body) in enumerate((("shell", "Tube"), ("bottom_plate", "BottomPlate"))):
        # plane normal -Y: sketch (x, y) = world (X, Z); a negative extrude runs along +Y into the box
        cmds += [
            {"command": "sketch.create", "params": {"name": f"{body}Section", "plane": {
                "origin": [0, 0, 0], "x_dir": [1, 0, 0], "y_dir": [0, 0, 1]}}},
            {"command": "sketch.line", "params": {"points": sec[part]["points"], "closed": True}},
            {"command": "sketch.finish", "params": {}},
            {"command": "solid.extrude", "params": {"name": body, "sketch": f"{body}Section", "distance": LENGTH,
                                                    "direction": "negative", "operation": "new"}},
            {"command": "body.rename", "params": {"body": f"Body{i + 1}", "name": body}},
        ]
    return cmds, sec


def main():
    variant = "molex" if "--variant" in sys.argv and sys.argv[sys.argv.index("--variant") + 1] == "molex" else "rca"
    with_board = "--no-board" not in sys.argv
    OUT.mkdir(exist_ok=True)

    # 1. tube and bottom plate alone
    tube, sec = section_steps()
    tube.append({"command": "appearance.assign", "params": {"bodies": ["Tube", "BottomPlate"], "color": "#b8bcc2"}})
    run({"commands": tube}, "tube", "--out", str(HERE / "1455L1201_traced.step"))
    exp = {p: sec[p]["area_mm2"] * LENGTH for p in ("shell", "bottom_plate")}
    print("tube volume expected", {k: round(v) for k, v in exp.items()})

    # 2. the blank back bumper
    blank = build_front.build("blank")
    run(blank, "back_blank", "--out", str(OUT / "back_blank.step"))

    # 3. the board
    board = OUT / "board.step"
    if with_board:
        # project models are fetched, not committed (hw/lib/UpBox.3dshapes/fetch.py): a missing one is a missing part
        import re
        pcb = BOARD_PCB.read_text(encoding="utf-8")
        missing = sorted({m for m in re.findall(r'\(model "\$\{KIPRJMOD\}/([^"]+)"', pcb)
                          if not (BOARD_PCB.parent / m).exists()})
        if missing:
            print("WARNING: 3D models missing, parts left out of the board:", *missing, sep="\n  ")
        r = subprocess.run([KICAD_CLI, "pcb", "export", "step", "--force", "--subst-models", "--no-dnp",
                            "--user-origin", f"{BOARD_CENTRE_KICAD[0]}x{BOARD_CENTRE_KICAD[1]}mm",
                            "-o", str(board), str(BOARD_PCB)], capture_output=True, text=True)
        if r.returncode:
            print(r.stdout[-2000:], r.stderr[-2000:])
            sys.exit(r.returncode)

    # 4. the assembly
    asm, _ = section_steps()
    asm += [
        {"command": "appearance.assign", "params": {"bodies": ["Tube", "BottomPlate"], "color": "#b8bcc2"}},
        {"command": "file.insert_step", "params": {"path": str(FRONTS / f"front_{variant}.step"),
                                                   "name": "Front", "link": False}},
        # the back bumper turned half a turn about Z, its tube end on Y = 120
        {"command": "file.insert_step", "params": {"path": str(OUT / "back_blank.step"), "name": "Back",
                                                   "link": False,
                                                   "matrix": [-1, 0, 0, 0, 0, -1, 0, LENGTH, 0, 0, 1, 0]}},
    ]
    if with_board:
        asm.append({"command": "file.insert_step", "params": {
            "path": str(board), "name": "Board", "link": False,
            "matrix": [1, 0, 0, 0, 0, 1, 0, BOARD_Y, 0, 0, 1, round(BOARD_TOP - BOARD_STEP_TOP, 4)]}})
    out = OUT / f"enclosure_{variant}"
    print(run({"commands": asm}, f"enclosure_{variant}", "--save", f"{out}.sc", "--out", f"{out}.step")[-1500:])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
