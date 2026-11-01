"""Floorplan prototype (#113): pack each block's footprints into a rectangle on a copy of the board.

    python floorplan.py <board.kicad_pcb> <options.toml> <option> <out_dir>

Board frame as board.toml: origin = back-left corner, x across, y back -> front.
Prints per-block fill and 12 V copper headroom, ratsnest length, and writes
<out_dir>/<option>.kicad_pcb with block rectangles + labels on User.2.
"""
import math, os, sys, tomllib
from collections import defaultdict
import pcbnew

OX, OY = 37.5, 36.3
GAP = 0.4          # courtyard to courtyard
STEP = 0.5
COPPER = {"Input_Protection_1": 645 + 600, "Power_Output_1": 300, "Power_Output_2": 300,
          "Power_Output_3": 300, "Power_Output_4": 300, "Power_Output_5": 300}
HOT = {"Input_Protection_1", "Power_Output_1", "Power_Output_2", "Power_Output_3", "Power_Output_4",
       "Power_Output_5", "Stepper_Channel_1", "Stepper_Channel_2", "Servo_Rail_1", "Light_Output_1"}


def mm(v): return pcbnew.FromMM(v)
def to(v): return pcbnew.ToMM(v)


def cbox(fp):
    cy = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
    b = cy.BBox() if cy.OutlineCount() else fp.GetBoundingBox(False)
    return [to(b.GetLeft()) - OX, to(b.GetTop()) - OY, to(b.GetRight()) - OX, to(b.GetBottom()) - OY]


def hit(a, boxes):
    return any(a[0] < b[2] + GAP and b[0] < a[2] + GAP and a[1] < b[3] + GAP and b[1] < a[3] + GAP for b in boxes)


def move_to(fp, x, y):
    b = cbox(fp)
    p = fp.GetPosition()
    fp.SetPosition(pcbnew.VECTOR2I(p.x + mm(x - b[0]), p.y + mm(y - b[1])))


def pack(fps, rect, obstacles, start):
    """First fit, biggest first, scanning from the rect corner nearest `start`."""
    x0, y0, x1, y1 = rect
    xs = [x0 + i * STEP for i in range(int((x1 - x0) / STEP) + 1)]
    ys = [y0 + i * STEP for i in range(int((y1 - y0) / STEP) + 1)]
    if start[0] > (x0 + x1) / 2: xs.reverse()
    if start[1] > (y0 + y1) / 2: ys.reverse()
    left = []
    for fp in sorted(fps, key=lambda f: -((cbox(f)[2] - cbox(f)[0]) * (cbox(f)[3] - cbox(f)[1]))):
      done = False
      for turn in (0, 90):
        if done: break
        if turn: fp.SetOrientationDegrees(fp.GetOrientationDegrees() + 90)
        b = cbox(fp); w, h = b[2] - b[0], b[3] - b[1]
        for y in ys:
            for x in xs:
                cx, cy = (x if xs[0] < xs[-1] else x - w), (y if ys[0] < ys[-1] else y - h)
                cand = [cx, cy, cx + w, cy + h]
                if cand[0] < x0 or cand[2] > x1 or cand[1] < y0 or cand[3] > y1: continue
                if not hit(cand, obstacles):
                    move_to(fp, cx, cy); obstacles.append(cbox(fp)); done = True; break
            if done: break
      if not done:
        fp.SetOrientationDegrees(fp.GetOrientationDegrees() - 90); left.append(fp)
    return left


def mst(points):
    if len(points) < 2: return 0.0
    seen, rest, tot = [points[0]], points[1:], 0.0
    while rest:
        d, i = min((min(math.dist(r, s) for s in seen), i) for i, r in enumerate(rest))
        tot += d; seen.append(rest.pop(i))
    return tot


def draw(board, rect, label):
    s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_RECT)
    s.SetStart(pcbnew.VECTOR2I(mm(rect[0] + OX), mm(rect[1] + OY)))
    s.SetEnd(pcbnew.VECTOR2I(mm(rect[2] + OX), mm(rect[3] + OY)))
    s.SetLayer(pcbnew.User_2); s.SetWidth(mm(0.25)); board.Add(s)
    t = pcbnew.PCB_TEXT(board)
    t.SetText(label); t.SetLayer(pcbnew.User_2)
    t.SetPosition(pcbnew.VECTOR2I(mm((rect[0] + rect[2]) / 2 + OX), mm((rect[1] + rect[3]) / 2 + OY)))
    t.SetTextSize(pcbnew.VECTOR2I(mm(1.6), mm(1.6))); t.SetTextThickness(mm(0.25)); board.Add(t)


def main():
    src, opts, name, out = sys.argv[1:5]
    spec = tomllib.load(open(opts, "rb"))[name]
    board = pcbnew.LoadBoard(src)
    groups = defaultdict(list)
    obstacles = []
    for fp in board.GetFootprints():
        s = fp.GetSheetname()
        if fp.GetReference() in spec.get("move", {}):   # before the sheet: a block's fixed connector may move too
            move_to(fp, *spec["move"][fp.GetReference()]); obstacles.append(cbox(fp))
        elif fp.GetReference() in spec.get("fixed", []): obstacles.append(cbox(fp))   # board.toml [[part]]
        elif s: groups[s].append(fp)
        elif fp.GetReference() in spec.get("extra", {}): groups[spec["extra"][fp.GetReference()]].append(fp)
        elif cbox(fp)[0] < 99: obstacles.append(cbox(fp))   # fixed parts on the board
    # R2: blocks the option doesn't pack stay where the board has them, as obstacles; reserved areas too
    if spec.get("others") == "obstacles":
        for blk, fps_ in groups.items():
            if blk not in spec["blocks"]:
                obstacles += [cbox(f) for f in fps_ if cbox(f)[0] < 99]
    obstacles += [list(r) for r in spec.get("reserve", {}).values()]
    rows, left_all = [], []
    for blk, r in spec["blocks"].items():
        rects = r if isinstance(r[0], list) else [r]
        fps = groups.pop(blk)
        parts = sum((cbox(f)[2] - cbox(f)[0]) * (cbox(f)[3] - cbox(f)[1]) for f in fps)
        area = sum((q[2] - q[0]) * (q[3] - q[1]) for q in rects)
        anchor = spec.get("anchor", {}).get(blk, [(rects[0][0] + rects[0][2]) / 2, (rects[0][1] + rects[0][3]) / 2])
        left = fps
        for q in rects:
            left = pack(left, q, obstacles, anchor)
        for i, q in enumerate(rects):
            draw(board, q, blk.replace("_1", "").replace("_", " ") if i == 0 else "")
        rows.append((blk, len(fps), parts, area, len(left)))
        left_all += [f.GetReference() for f in left]
    nets = defaultdict(list)
    for fp in board.GetFootprints():
        for p in fp.Pads():
            n = p.GetNetname()
            if n and n not in ("GND",):
                q = p.GetPosition(); nets[n].append((to(q.x) - OX, to(q.y) - OY))
    rat = sum(mst(v) for k, v in nets.items() if not k.startswith(("+12V", "+3V3", "unconnected")))
    print(f"== {name}: {spec.get('title','')}")
    print(f"{'block':22s} {'n':>3s} {'parts':>6s} {'rect':>6s} {'fill':>5s} {'Cu need':>7s} {'Cu free':>7s} left")
    for blk, n, parts, area, nl in rows:
        need = COPPER.get(blk, 0)
        print(f"{blk:22s} {n:3d} {parts:6.0f} {area:6.0f} {parts/area:5.0%} {need:7d} {area-parts:7.0f} {nl or ''}")
    print("unassigned blocks:", list(groups))
    print("not fitted:", left_all)
    print(f"ratsnest (signals, MST) {rat:.0f} mm")
    os.makedirs(out, exist_ok=True)
    board.Save(os.path.join(out, f"{name}.kicad_pcb"))


main()
