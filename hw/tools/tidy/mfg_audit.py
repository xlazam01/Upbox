"""Manufacturing audit of a board before a JLC order (review 2026-12-01). Read-only: it never saves the board.

    "C:/Program Files/KiCad/10.0/bin/python.exe" hw/tools/tidy/mfg_audit.py hw/base_unit_hand/base_unit_unlocked.kicad_pcb

Prints, section by section: outline and stack, vias against JLC's free via sizes, track widths, PTH/NPTH drills and
the smallest annular rings, parts within 3 mm of (or past) the edge, fiducials, mounting holes, test points,
DNP / BOM exclusions / parts without an LCSC field, zone minimum widths, the through-hole parts, and polarized
parts with no front silkscreen mark. It reports; it does not judge: compare with the last review in docs/reviews.
"""
import collections
import sys

import pcbnew

sys.stdout.reconfigure(encoding="utf-8")
mm = pcbnew.ToMM
EDGE_NEAR = 3.0  # mm: closer than this to the outline and the part needs edge rails to be assembled


def jlc_free_via(drill, pad):
    """JLC charges extra below 0.3 mm drill / 0.4 mm pad, unless 0.2 mm drill with a 0.45 mm pad (4-layer)."""
    return (drill >= 0.3 and pad >= 0.4) or (drill >= 0.2 and pad >= 0.45)


def section(title):
    print(f"\n## {title}")


def outline(b):
    section("Outline and stack")
    bb = b.GetBoardEdgesBoundingBox()
    edges = [d for d in b.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts]
    print(f"bbox origin ({mm(bb.GetX()):.2f}, {mm(bb.GetY()):.2f}) size {mm(bb.GetWidth()):.2f} x {mm(bb.GetHeight()):.2f} mm")
    print("edge items", dict(collections.Counter(d.GetShapeStr() for d in edges)))
    for fp in b.GetFootprints():
        if any(g.GetLayer() == pcbnew.Edge_Cuts for g in fp.GraphicalItems()):
            print("  Edge.Cuts inside footprint", fp.GetReference())
    print(f"copper layers {b.GetCopperLayerCount()}, thickness {mm(b.GetDesignSettings().GetBoardThickness()):.2f} mm")
    return bb


def vias_tracks(b):
    section("Vias and tracks")
    sizes, small = collections.Counter(), []
    widths = collections.defaultdict(lambda: 99.0)
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            d, w = round(mm(t.GetDrillValue()), 3), round(mm(t.GetWidth(pcbnew.F_Cu)), 3)
            sizes[(d, w)] += 1
            if not jlc_free_via(d, w):
                small.append((d, w, t.GetNetname(), round(mm(t.GetPosition().x), 2), round(mm(t.GetPosition().y), 2)))
        elif t.GetClass() in ("PCB_TRACK", "PCB_ARC"):
            ln = b.GetLayerName(t.GetLayer())
            widths[ln] = min(widths[ln], round(mm(t.GetWidth()), 3))
    print("vias (drill, pad): count", dict(sorted(sizes.items())))
    print(f"vias with a JLC surcharge: {len(small)}", small[:10])
    print("narrowest track per layer", dict(widths))


def holes(b):
    section("Drills")
    pth, npth, rings = collections.Counter(), collections.Counter(), []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            at = p.GetAttribute()
            if at not in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                continue
            dx, dy = round(mm(p.GetDrillSize().x), 2), round(mm(p.GetDrillSize().y), 2)
            if at == pcbnew.PAD_ATTRIB_NPTH:
                npth[(fp.GetReference(), dx, dy)] += 1
                continue
            pth[(dx, dy)] += 1
            sx, sy = mm(p.GetSize(pcbnew.F_Cu).x), mm(p.GetSize(pcbnew.F_Cu).y)
            rings.append((round(min(sx - dx, sy - dy) / 2, 3), fp.GetReference(), p.GetNumber()))
    print("PTH drills (x, y): count", dict(sorted(pth.items())))
    print("NPTH (ref, x, y): count", dict(sorted(npth.items())))
    print("smallest PTH annular rings (mm, ref, pad)", sorted(rings)[:8])


def parts(b, bb):
    section("Parts")
    x0, y0 = mm(bb.GetX()), mm(bb.GetY())
    x1, y1 = x0 + mm(bb.GetWidth()), y0 + mm(bb.GetHeight())
    sides, smd_back, fid, mh, tp, near, dnp, nobom, nolcsc, tht, nomark = (
        collections.Counter(), [], [], [], [], [], [], [], [], [], [])
    for fp in sorted(b.GetFootprints(), key=lambda f: f.GetReference()):
        r, lib = fp.GetReference(), str(fp.GetFPID().GetLibItemName())
        front = fp.GetLayer() == pcbnew.F_Cu
        pos = (round(mm(fp.GetPosition().x), 2), round(mm(fp.GetPosition().y), 2))
        sides[fp.GetLayerName()] += 1
        pads = list(fp.Pads())
        if not front and any(p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD for p in pads):
            smd_back.append(r)
        if "iducial" in lib:
            fid.append((r, *pos))
        if "MountingHole" in lib or r.startswith("H"):
            mh.append((r, lib, *pos))
        if r.startswith("TP") or "TestPoint" in lib:
            tp.append(r)
        cb = fp.GetCourtyard(pcbnew.F_CrtYd if front else pcbnew.B_CrtYd).BBox()
        if cb.GetWidth() > 0:
            d = min(mm(cb.GetX()) - x0, mm(cb.GetY()) - y0, x1 - mm(cb.GetRight()), y1 - mm(cb.GetBottom()))
            if d < EDGE_NEAR:
                near.append((round(d, 2), r))
        fields = {f.GetName(): f.GetText() for f in fp.GetFields()}
        if fp.IsDNP():
            dnp.append(r)
        if fp.IsExcludedFromBOM():
            nobom.append(r)
        elif not (fields.get("LCSC") or fields.get("LCSC Part")) and not r.startswith(("H", "TP", "LOGO", "G")):
            nolcsc.append(r)
        if any(p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH for p in pads) and not r.startswith(("TP", "H")):
            tht.append((r, sum(p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH for p in pads)))
        polar = r.startswith(("D", "U", "Q", "Y")) or any(k in lib for k in ("CP_", "Elec", "LED"))
        silk = pcbnew.F_SilkS if front else pcbnew.B_SilkS
        if polar and not any(g.GetLayer() == silk and g.GetClass() != "PCB_TEXT" for g in fp.GraphicalItems()):
            nomark.append(r)
    print("parts per side", dict(sides), "| SMD parts on the back:", smd_back or "none")
    print("fiducials", fid or "none (order with edge rails; JLC adds panel fiducials)")
    print("mounting holes", mh)
    print(f"test points {len(tp)}:", tp)
    print(f"courtyard within {EDGE_NEAR} mm of the outline (negative = past it):", sorted(near))
    print("DNP", dnp, "| excluded from BOM", nobom, "| no LCSC field", nolcsc)
    print(f"through-hole parts (ref, PTH pads), {sum(n for _, n in tht)} joints:", tht)
    print("polarized parts with no silkscreen mark:", nomark or "none")


def zones(b):
    section("Zones")
    zt = collections.Counter((b.GetLayerName(z.GetFirstLayer()), round(mm(z.GetMinThickness()), 3))
                             for z in b.Zones() if not z.GetIsRuleArea())
    print("(layer, min width): zones", dict(sorted(zt.items())))


def main(path):
    b = pcbnew.LoadBoard(path)
    print(f"# Manufacturing audit: {path}")
    bb = outline(b)
    vias_tracks(b)
    holes(b)
    parts(b, bb)
    zones(b)


if __name__ == "__main__":
    main(sys.argv[1])
