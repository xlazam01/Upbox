"""What changed between two versions of a board: the first step of reviewing MartinLaza's hand edits.

Prints footprints moved / added / removed, vias added and removed by net, and track length per (net, layer)
that changed by more than `--min-len` mm. Use the committed board as OLD (`git show HEAD:path > old.kicad_pcb`).

KiCad's python:
  python -I board_diff.py OLD.kicad_pcb NEW.kicad_pcb [--min-len 0.5]
"""
import argparse, collections, sys
sys.stdout.reconfigure(encoding="utf-8")
import pcbnew

mm = pcbnew.ToMM


def fps(b):
    return {f.GetReference(): (round(mm(f.GetPosition().x), 2), round(mm(f.GetPosition().y), 2),
                               f.GetOrientationDegrees(), f.GetLayerName()) for f in b.GetFootprints()}


def vias(b):
    return collections.Counter((round(mm(v.GetPosition().x), 2), round(mm(v.GetPosition().y), 2), v.GetNetname())
                               for v in b.GetTracks() if v.GetClass() == "PCB_VIA")


def tracks(b):
    d = collections.defaultdict(float)
    for t in b.GetTracks():
        if t.GetClass() in ("PCB_TRACK", "PCB_ARC"):
            d[(t.GetNetname(), t.GetLayerName())] += mm(t.GetLength())
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("old"); ap.add_argument("new")
    ap.add_argument("--min-len", type=float, default=0.5)
    a = ap.parse_args()
    A, B = pcbnew.LoadBoard(a.old), pcbnew.LoadBoard(a.new)

    fa, fb = fps(A), fps(B)
    for r in sorted(r for r in fb if r in fa and fa[r] != fb[r]):
        print(f"moved   {r:8s} {fa[r]} -> {fb[r]}")
    for r in sorted(set(fb) - set(fa)):
        print(f"added   {r:8s} {fb[r]}")
    for r in sorted(set(fa) - set(fb)):
        print(f"removed {r:8s} {fa[r]}")

    va, vb = vias(A), vias(B)
    for name, d in (("vias added", vb - va), ("vias removed", va - vb)):
        by = collections.Counter(k[2] for k in d.elements())
        print(f"{name}: {sum(by.values())}", dict(by.most_common()))
        if 0 < sum(by.values()) <= 40:
            for k in sorted(d.elements()):
                print("   ", k)

    ta, tb = tracks(A), tracks(B)
    for k in sorted(set(ta) | set(tb)):
        if abs(ta.get(k, 0) - tb.get(k, 0)) > a.min_len:
            print(f"track   {k[0]:24s} {k[1]:6s} {ta.get(k, 0):7.1f} -> {tb.get(k, 0):7.1f} mm")


if __name__ == "__main__":
    main()
