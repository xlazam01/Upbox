"""Package audit 2026-11-29: swap the shrunk footprints on the hand-routed board in place (run with KiCad's python).

  python package_audit_sync.py BOARD WORKDIR

pcbgen.sync() swaps every footprint whose library id differs from the schematic, at the same position and rotation.
A smaller part's pads sit further in, so a track or via that ended on the old pad gets a short stub to the new pad
centre (same net, layer and width, at most STUB_W_MAX). Reference and value texts keep their place, size and
visibility. A new part (NEW) is put down at its listed place and wired with WIRES. Nothing else moves. The board is saved into WORKDIR and
copied back only after the save; the caller refills with `kicad-cli pcb drc --refill-zones --save-board`.
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools", "pcbgen"))   # moved from hw/tools/tidy (#262)
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools", "tidy"))
import pcbnew  # noqa: E402
import pcbgen  # noqa: E402
from handlib import crosses  # noqa: E402

STUB_W_MAX = 0.5
# swapped part -> (dx, dy) mm: a track or via runs between the old pads, so the smaller part sits off the old centre
SHIFT = {"D1201": (0.0, -0.45), "D1301": (0.0, 0.10), "D1701": (0.0, -0.20)}
# new part -> (x, y, rotation), and the tracks that wire it: (net, width, [(x, y), ...]) on F.Cu
# R920 sits in line with R916, its drain-side pad towards it; +3V3 comes over the top of both from R916.1
NEW = {"R920": (128.55, 114.80, 180)}
WIRES = [("Net-(Q901-D)", 0.2, [(126.0625, 114.80), (127.6375, 114.80)]),
         ("+3V3", 0.2, [(129.4625, 114.80), (129.4625, 113.75), (124.2375, 113.75), (124.2375, 114.80)])]


def mm(v):
    return pcbnew.ToMM(v)


def main(path, work):
    board = pcbnew.LoadBoard(path)
    hw = os.path.join(HERE, "..", "..")
    comps, nets = pcbgen.read_netlist(os.path.join(hw, "base_unit", "base_unit.kicad_sch"))
    by_path = {fp.GetPath().AsString(): fp for fp in board.GetFootprints() if fp.GetPath().AsString()}
    assert set(by_path) <= {c["path"] for c in comps.values()}, "the board has parts the schematic lacks"

    # what will be swapped, and what copper ends on its pads now
    old, texts = {}, {}
    for ref, c in comps.items():
        fp = by_path.get(c["path"])
        if fp is None or pcbgen.lib_id(fp) == c["footprint"]:
            continue
        pads = {}
        for pad in fp.Pads():
            ends, through = [], []
            for t in board.GetTracks():
                if t.GetNetCode() != pad.GetNetCode():
                    continue
                if t.Type() == pcbnew.PCB_VIA_T:
                    if pad.HitTest(t.GetPosition()):
                        ends.append((t.GetPosition(), pcbnew.FromMM(0.25), fp.GetLayer()))
                elif t.GetLayer() == fp.GetLayer():
                    hit = [pt for pt in (t.GetStart(), t.GetEnd()) if pad.HitTest(pt)]
                    for pt in hit:
                        ends.append((pcbnew.VECTOR2I(pt.x, pt.y), t.GetWidth(), t.GetLayer()))
                    bb = pad.GetBoundingBox()
                    if not hit and crosses(t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y,
                                           bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()):
                        through.append((t.GetStart(), t.GetEnd(), t.GetWidth(), t.GetLayer()))   # passes over the pad
            pads[pad.GetNumber()] = (ends, through)
        old[ref] = pads
        texts[ref] = {name: (f.GetPosition(), f.IsVisible(), f.GetTextSize(), f.GetTextThickness(), f.GetTextAngle(),
                             f.GetLayer(), f.IsKeepUpright())
                      for name, f in (("Reference", fp.Reference()), ("Value", fp.Value()))}
    print(f"  to swap: {len(old)}: {', '.join(sorted(old))}")

    fps, new = pcbgen.sync(board, comps, nets, os.path.join(hw, "base_unit"))
    assert set(new) <= set(NEW), new
    for ref in new:
        x, y, rot = NEW[ref]
        fp = fps[ref]
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
        print(f"  new {ref} {fp.GetValue()} at ({x:.2f}, {y:.2f}) rot {rot}")
    if new:
        for net, width, pts in WIRES:
            for a, b in zip(pts, pts[1:]):
                seg = pcbnew.PCB_TRACK(board)
                seg.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(a[0]), pcbnew.FromMM(a[1])))
                seg.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(b[0]), pcbnew.FromMM(b[1])))
                seg.SetWidth(pcbnew.FromMM(width))
                seg.SetLayer(pcbnew.F_Cu)
                seg.SetNet(board.FindNet(net))
                board.Add(seg)
            print(f"  wired {net}: {len(pts) - 1} segment(s)")

    for ref, pads in sorted(old.items()):
        fp = fps[ref]
        if ref in SHIFT:
            dx, dy = SHIFT[ref]
            q = fp.GetPosition()
            fp.SetPosition(pcbnew.VECTOR2I(q.x + pcbnew.FromMM(dx), q.y + pcbnew.FromMM(dy)))
            print(f"  {ref} shifted by ({dx:+.2f}, {dy:+.2f}) mm")
        for name, f in (("Reference", fp.Reference()), ("Value", fp.Value())):   # texts stay where they were put by hand
            pos, vis, size, thick, angle, layer, upright = texts[ref][name]
            f.SetLayer(layer)
            f.SetTextSize(size)
            f.SetTextThickness(thick)
            f.SetTextAngle(angle)
            f.SetKeepUpright(upright)
            f.SetPosition(pos)
            f.SetVisible(vis)
        for pad in fp.Pads():
            n = 0
            ends, through = pads.get(pad.GetNumber(), ([], []))
            c = pad.GetPosition()
            for a, b, width, layer in through:                 # nearest point of a track that ran over the old pad
                dx, dy = b.x - a.x, b.y - a.y
                k = max(0.0, min(1.0, ((c.x - a.x) * dx + (c.y - a.y) * dy) / float(dx * dx + dy * dy)))
                ends = ends + [(pcbnew.VECTOR2I(int(a.x + k * dx), int(a.y + k * dy)), width, layer)]
            for pt, width, layer in ends:
                if pad.HitTest(pt):
                    continue                                   # still on the new pad
                seg = pcbnew.PCB_TRACK(board)
                seg.SetStart(pt)
                seg.SetEnd(pad.GetPosition())
                seg.SetWidth(min(width, pcbnew.FromMM(STUB_W_MAX)))
                seg.SetLayer(layer)
                seg.SetNet(pad.GetNet())
                board.Add(seg)
                n += 1
            if n:
                p = pad.GetPosition()
                print(f"  {ref}.{pad.GetNumber()} {pad.GetNetname()}: {n} stub(s) to ({mm(p.x):.2f}, {mm(p.y):.2f})")

    os.makedirs(work, exist_ok=True)
    tmp = os.path.join(work, os.path.basename(path))
    pcbnew.SaveBoard(tmp, board)
    shutil.copyfile(tmp, path)
    print("saved", path)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
