"""Floorplan R3 spike: dump the board as rigid bodies for plan.py (KiCad 10 Python, read-only).

    python extract.py <board.kicad_pcb> <out.json>

Board frame as board.toml: origin = back-left corner, x across, y back -> front.
An entity is a schematic sheet (a block) or, for root-sheet parts, the part itself.
"""
import json
import sys
from collections import Counter, defaultdict

import pcbnew

OX, OY = 37.5, 36.3
PLANES = {"GND", "+12V_IN", "+3V3", ""}


def mm(v):
    return v / 1e6


def box(b):
    return [round(mm(b.GetLeft()) - OX, 3), round(mm(b.GetTop()) - OY, 3),
            round(mm(b.GetRight()) - OX, 3), round(mm(b.GetBottom()) - OY, 3)]


def entity(fp):
    s = fp.GetSheetname().strip("/")
    return s if s else fp.GetReference()


def main(board_path, out_path):
    b = pcbnew.LoadBoard(board_path)
    pads, parts = [], {}
    net_ent = defaultdict(Counter)
    for fp in b.GetFootprints():
        ent = entity(fp)
        cy = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
        cb = box(cy.BBox()) if cy.OutlineCount() else box(fp.GetBoundingBox(False))
        parts[fp.GetReference()] = {"ent": ent, "box": cb, "fp": str(fp.GetFPID().GetLibItemName()),
                                    "bottom": fp.IsFlipped()}
        for p in fp.Pads():
            net = p.GetNetname()
            pb = box(p.GetBoundingBox())
            tht = p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)
            pads.append({"ent": ent, "ref": fp.GetReference(), "num": p.GetNumber(), "net": net,
                         "box": pb, "tht": tht, "bottom": fp.IsFlipped()})
            net_ent[net][ent] += 1
    nets = {}
    for name, ni in b.GetNetsByName().items():
        name = str(name)
        nets[name] = {"class": ni.GetNetClassName(), "plane": name in PLANES or name.startswith("unconnected")}
    # power copper on the outer layers, per island, owned by the entity with most pads on that net
    copper = []
    for z in b.Zones():
        if z.GetIsRuleArea() or z.GetNetname() == "GND":
            continue
        own = net_ent[z.GetNetname()].most_common(1)
        for lay, name in ((pcbnew.F_Cu, "F"), (pcbnew.B_Cu, "B")):
            if not z.IsOnLayer(lay):
                continue
            polys = z.GetFilledPolysList(lay)
            for i in range(polys.OutlineCount()):
                bb = box(polys.Outline(i).BBox())
                if (bb[2] - bb[0]) * (bb[3] - bb[1]) < 2.0:
                    continue
                copper.append({"ent": own[0][0] if own else "board", "net": z.GetNetname(), "layer": name,
                               "box": bb, "area": round(polys.Outline(i).Area() / 1e12, 1)})
    e = b.GetBoardEdgesBoundingBox()
    json.dump({"board": [round(mm(e.GetWidth()), 2), round(mm(e.GetHeight()), 2)], "pads": pads, "parts": parts,
               "nets": nets, "copper": copper}, open(out_path, "w"), indent=0)
    print(f"{len(parts)} parts, {len(pads)} pads, {len(copper)} power copper islands -> {out_path}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
