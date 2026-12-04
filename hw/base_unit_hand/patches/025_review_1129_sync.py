"""Review 2026-11-29: bring the hand-routed board in line with the changed schematics (run with KiCad's python).

  python 025_review_1129_sync.py BOARD WORKDIR   (history: ran once on 2026-11-29, do not rerun)

1. The node of the old servo clamp keeps its copper under its new name (Net-(D903-K) -> Net-(Q901-S)).
2. pcbgen.sync(): D903 goes, the new parts come, every pad gets its netlist net (J1 swaps + and -).
3. The new parts land near where they belong, on the nearest spot free of other parts, vias and tracks. They are
   only put down: placement and wiring are done by hand afterwards.
4. H2 and H3 move 0.5 mm to the right; their keep-outs become circles of 4.0 mm radius on all four copper layers.
The board is saved into WORKDIR and copied back only after the save, then refilled with
`kicad-cli pcb drc --refill-zones --save-board` by the caller.
"""
import math
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools", "pcbgen"))   # moved from hw/tools/tidy (#262)
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools", "tidy"))
import pcbnew  # noqa: E402
import pcbgen  # noqa: E402
from handlib import body, free_spot  # noqa: E402

RENAME = {"Net-(D903-K)": "Net-(Q901-S)"}
# reference -> (x, y, rotation): the spot to aim for
TARGET = {
    "R405": (120.5, 44.7, 0), "R406": (120.5, 40.5, 0),             # J3 series resistors, MCU side of U401
    "C209": (95.0, 88.0, 0), "C210": (104.0, 88.0, 0), "C211": (122.0, 56.0, 0),   # +12V_IN to GND, return path
    "C307": (94.3, 99.95, 90),                                      # VBUS_SENSE filter at U801 pin 5
    "TP303": (119.0, 47.5, 0), "R310": (115.5, 49.5, 0), "C308": (115.5, 51.5, 0),   # case bond, behind the back plate
    "U903": (127.6, 115.6, 0), "C911": (127.6, 112.6, 0), "R918": (124.0, 113.6, 0),   # servo bus buffer
    "R917": (126.0, 118.0, 0), "Q901": (129.6, 119.5, 0), "R919": (126.6, 137.6, 0),   # receive path, pass FET, RD
}
HOLES = {"H2": 0.5, "H3": 0.5}
R_KEEP = 4.0


def mm(v):
    return pcbnew.ToMM(v)


def circle(cx, cy, r, n=48):
    return [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def main(path, work):
    board = pcbnew.LoadBoard(path)

    for old, new in RENAME.items():
        src = board.FindNet(old)
        if src is None:
            print(f"  {old}: not on the board, skipped")
            continue
        dst = pcbgen.board_net(board, new, {})
        n = 0
        for it in list(board.GetTracks()) + list(board.Zones()):
            if it.GetNetCode() == src.GetNetCode():
                it.SetNet(dst)
                n += 1
        print(f"  {old} -> {new}: {n} copper items")

    hw = os.path.join(HERE, "..", "..")
    comps, nets = pcbgen.read_netlist(os.path.join(hw, "base_unit", "base_unit.kicad_sch"))
    fps, new = pcbgen.sync(board, comps, nets, os.path.join(hw, "base_unit"))
    print(f"  new parts: {', '.join(new)}")
    assert set(new) == set(TARGET), (sorted(set(new) ^ set(TARGET)))

    # holes first: the new parts must clear the grown keep-outs
    for ref, dx in HOLES.items():
        fp = next(f for f in board.GetFootprints() if f.GetReference() == ref)
        p = fp.GetPosition()
        zones = [z for z in board.Zones() if z.GetIsRuleArea() and z.GetZoneName() == f"{ref} standoff"]
        if abs(mm(p.x) - 117.0) < 0.01:                              # not moved yet
            fp.SetPosition(pcbnew.VECTOR2I(p.x + pcbnew.FromMM(dx), p.y))
        p = fp.GetPosition()
        keep, extra = zones[0], zones[1:]
        ls = pcbnew.LSET()
        for lay in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
            ls.AddLayer(lay)
        keep.SetLayerSet(ls)
        o = keep.Outline()
        o.RemoveAllContours()
        o.NewOutline()
        for x, y in circle(mm(p.x), mm(p.y), R_KEEP):
            o.Append(pcbnew.FromMM(x), pcbnew.FromMM(y))
        keep.HatchBorder()
        for z in extra:
            board.Delete(z)
        print(f"  {ref} at ({mm(p.x):.2f}, {mm(p.y):.2f}), keep-out r {R_KEEP} mm on F.Cu, In1.Cu, In2.Cu, B.Cu")

    taken = [body(f) for f in board.GetFootprints() if f.GetReference() not in TARGET]
    for ref in ("H2", "H3"):
        fp = next(f for f in board.GetFootprints() if f.GetReference() == ref)
        p = fp.GetPosition()
        taken.append((mm(p.x) - R_KEEP, mm(p.y) - R_KEEP, mm(p.x) + R_KEEP, mm(p.y) + R_KEEP))
    for ref, (x, y, rot) in TARGET.items():
        fp = fps[ref]
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
        spot = free_spot(board, fp, x, y, taken)
        if spot is None:
            print(f"  {ref}: no free spot within reach of ({x}, {y}); left at the target")
            spot = (0, x, y)
        fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(spot[1]), pcbnew.FromMM(spot[2])))
        taken.append(body(fp))
        print(f"  {ref} {fp.GetValue()} at ({spot[1]:.2f}, {spot[2]:.2f}) rot {rot}, {spot[0]:.2f} mm from the target")

    os.makedirs(work, exist_ok=True)
    tmp = os.path.join(work, os.path.basename(path))
    pcbnew.SaveBoard(tmp, board)
    shutil.copyfile(tmp, path)
    print("saved", path)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
