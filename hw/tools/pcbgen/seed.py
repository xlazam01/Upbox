"""Seed placement for the blocks that have no [placement] table yet (#116, #117 starting point).

    "C:/Program Files/KiCad/10.0/bin/python.exe" hw/tools/pcbgen/seed.py hw/base_unit [--write]

For each [[block]] without an `at`, tightest block first, on a scratch copy of the board: the block's biggest IC
goes as near the block's `anchor` point (or the middle of its first rect) as its rects allow, then every other part
goes next to the pad of a placed part it shares a signal net with, that pad facing it, clear of every courtyard and
inside the block's rects. A sheet with several instances is generated on its first instance; the others get the
`at` and rotation (0 or 180) that fit their own rects best. Prints the result; `--write` adds the [placement.<stem>]
tables (with a `near` row per passive at an IC pin) and the blocks' `at` to board.toml.

The tables are seeds. The pcb-layout datasheet step and placement review still apply to each block.
"""
import argparse
import math
import os
import re
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(__file__))
import config  # noqa: E402
import pcbgen  # noqa: E402

GAP = 0.05        # courtyard to courtyard (courtyards carry their own margin)
STEP = 0.5        # search grid
REACH = 12.0      # how far from its target a part may go
BIG_NET = 10      # nets with more pads than this (rails) don't pull parts


def fmm(v):
    return v / 1e6


class Board:
    def __init__(self, project_dir):
        self.dir = project_dir
        # the project's name, as pcbgen finds it (a block test's project is <dir>_test)
        self.name = next(f[:-len(".kicad_pro")] for f in os.listdir(project_dir) if f.endswith(".kicad_pro"))
        self.cfg = config.load(project_dir)
        self.board = pcbnew.LoadBoard(os.path.join(project_dir, self.name + ".kicad_pcb"))
        self.ox, self.oy = self.cfg["board"]["origin"]
        self.fps = {f.GetReference(): f for f in self.board.GetFootprints()}
        self.comps, _ = pcbgen.read_netlist(os.path.join(project_dir, self.name + ".kicad_sch"))
        self.fixed = {p["ref"] for p in self.cfg.get("part", [])} | {h["ref"] for h in self.cfg.get("hole", [])}
        pads = {}
        for f in self.fps.values():
            for p in f.Pads():
                pads[p.GetNetname()] = pads.get(p.GetNetname(), 0) + 1
        planes = {p["net"] for p in self.cfg.get("plane", [])} | set(self.cfg.get("fanout", {}).get("nets", []))
        self.weak = {n for n, k in pads.items() if k > BIG_NET or n in planes or not n or n.startswith("unconnected")}
        self.rails = {n for n in self.weak if n and n not in planes and not n.startswith("unconnected")}
        w, l = self.cfg["board"]["width"], self.cfg["board"]["length"]
        self.edge = (0.0, 0.0, w, l)
        self.boxes = []  # placed courtyards in the board frame: fixed parts and placed blocks
        for f in self.fps.values():
            b = self.box(f)
            if b[0] < w + 1:
                self.boxes.append(b)

    def box(self, f):
        c = f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd)
        bb = c.BBox() if c.OutlineCount() else f.GetBoundingBox(False)
        return (fmm(bb.GetLeft()) - self.ox, fmm(bb.GetTop()) - self.oy,
                fmm(bb.GetRight()) - self.ox, fmm(bb.GetBottom()) - self.oy)

    def pose(self, f, x, y, rot):
        f.SetOrientationDegrees(rot % 360)
        f.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x + self.ox), pcbnew.FromMM(y + self.oy)))

    def pad_xy(self, p):
        q = p.GetPosition()
        return fmm(q.x) - self.ox, fmm(q.y) - self.oy


def overlaps(a, boxes):
    return any(a[0] < b[2] + GAP and b[0] < a[2] + GAP and a[1] < b[3] + GAP and b[1] < a[3] + GAP for b in boxes)


def inside(a, rects, slack=0.0):
    """Every corner of box `a` in one of the rects (a box may span two touching rects)."""
    corners = [(a[0], a[1]), (a[2], a[1]), (a[0], a[3]), (a[2], a[3]), ((a[0] + a[2]) / 2, (a[1] + a[3]) / 2)]
    return all(any(r[0] - slack <= x <= r[2] + slack and r[1] - slack <= y <= r[3] + slack for r in rects)
               for x, y in corners)


def area(f, B):
    b = B.box(f)
    return (b[2] - b[0]) * (b[3] - b[1])


def generate(B, blk, refs):
    """Place one instance's parts on the board copy; returns {ref: (x, y, rot)} or None for parts that didn't fit."""
    rects = blk["rects"]
    want = blk.get("anchor") or [(rects[0][0] + rects[0][2]) / 2, (rects[0][1] + rects[0][3]) / 2]
    parts = [r for r in refs if r not in B.fixed]
    ics = sorted((r for r in parts if r[0] in "UQ"), key=lambda r: -area(B.fps[r], B))
    anchor = ics[0] if ics else max(parts, key=lambda r: area(B.fps[r], B))
    placed, pose = [], {}

    spilled = []

    def try_at(ref, cands, slack=0.0):
        f = B.fps[ref]
        for score, x, y, rot in sorted(cands):
            B.pose(f, x, y, rot)
            b = B.box(f)
            if inside(b, rects, slack) and not overlaps(b, B.boxes):
                B.boxes.append(b)
                pose[ref] = (x, y, rot)
                placed.append(ref)
                return True
        return False

    # the anchor: nearest the block's anchor point, any rotation
    cands = []
    for i in range(-80, 81):
        for j in range(-80, 81):
            x, y = want[0] + i * STEP, want[1] + j * STEP
            if any(r[0] <= x <= r[2] and r[1] <= y <= r[3] for r in rects):
                for rot in (0, 90, 180, 270):
                    cands.append((math.hypot(i, j) + rot / 1000, x, y, rot))
    if not try_at(anchor, cands):
        f = B.fps[anchor]
        B.pose(f, *want, 0)
        b = B.box(f)
        print(f"  {blk['sheet']}: anchor {anchor} {b[2]-b[0]:.1f} x {b[3]-b[1]:.1f} mm fits nowhere in {rects}; "
              f"at the anchor point inside={inside(b, rects)} clear={not overlaps(b, B.boxes)}")
        return pose, [anchor]
    rest = [r for r in parts if r != anchor]
    left = []
    # parts with a signal link to what's placed first, ICs before passives, biggest first
    while rest:
        best = None
        for r in rest:
            links = [(p.GetNetname(), q) for p in B.fps[r].Pads() if p.GetNetname() not in B.weak
                     for o in placed for q in B.fps[o].Pads() if q.GetNetname() == p.GetNetname()]
            if not links:  # a rail (VMOT, +3V3): to an IC pin on it, so a bypass sits at its supply pin
                links = [(p.GetNetname(), q) for p in B.fps[r].Pads() if p.GetNetname() in B.rails
                         for o in placed if o[0] in "UQ" for q in B.fps[o].Pads() if q.GetNetname() == p.GetNetname()]
            key = (not links, -area(B.fps[r], B))  # linked parts first, big before small
            if best is None or key < best[0]:
                best = (key, r, links)
        _, r, links = best
        rest.remove(r)
        f = B.fps[r]
        if links:
            targets = [(net, B.pad_xy(q)) for net, q in links]
        else:  # rails only: next to the anchor
            targets = [(None, B.pad_xy(B.fps[anchor].Pads()[0]))]
        cands = []
        for net, (tx, ty) in targets[:4]:
            for rot in (0, 90, 180, 270):
                B.pose(f, 0, 0, rot)
                own = [B.pad_xy(p) for p in f.Pads() if net is None or p.GetNetname() == net]
                if not own:
                    continue
                px, py = own[0]
                others = [B.pad_xy(p) for p in f.Pads() if net is not None and p.GetNetname() != net]
                for i in range(-int(REACH / STEP), int(REACH / STEP) + 1):
                    for j in range(-int(REACH / STEP), int(REACH / STEP) + 1):
                        x, y = tx - px + i * STEP, ty - py + j * STEP
                        d = math.hypot(x + px - tx, y + py - ty)
                        if d > REACH:
                            continue
                        away = any(math.hypot(x + ox_ - tx, y + oy_ - ty) < d - 0.05 for ox_, oy_ in others)
                        cands.append((d + 5 * away + rot / 1000, x, y, rot))
        if not try_at(r, cands):
            # no room near its pin: anywhere in the block's rects, nearest the pin first
            tx, ty = targets[0][1]
            wide = []
            for q in rects:
                for i in range(int((q[2] - q[0]) / STEP) + 1):
                    for j in range(int((q[3] - q[1]) / STEP) + 1):
                        x, y = q[0] + i * STEP, q[1] + j * STEP
                        for rot in (0, 90, 180, 270):
                            wide.append((math.hypot(x - tx, y - ty) + rot / 1000, x, y, rot))
            if not try_at(r, wide):
                if try_at(r, wide, slack=2.0):
                    spilled.append(r)
                else:
                    left.append(r)
    if spilled:
        left.append(f"(spilled up to 2 mm past the rects: {' '.join(spilled)})")
    # a two-pad part whose other pad is nearer the pin it serves turns 180 degrees: same courtyard, now facing
    for r, (x, y, rot) in list(pose.items()):
        f = B.fps[r]
        if r[0] not in "RCL" or len(f.Pads()) != 2:
            continue
        pads = sorted(f.Pads(), key=lambda p: p.GetNetname() in B.weak)  # the pad the near row checks: signal first
        for k, p in enumerate(pads):
            pins = [B.pad_xy(q) for u in pose if u[0] in "UQ" and u != r for q in B.fps[u].Pads()
                    if q.GetNetname() == p.GetNetname() and (p.GetNetname() not in B.weak or p.GetNetname() in B.rails)]
            if not pins:
                continue
            pin = min(pins, key=lambda q: math.dist(B.pad_xy(p), q))
            if math.dist(B.pad_xy(pads[1 - k]), pin) < math.dist(B.pad_xy(p), pin) - 0.05:
                B.pose(f, x, y, rot + 180)
                pose[r] = (x, y, (rot + 180) % 360)
            break
    return pose, left


def fit_instance(B, blk, rel, rot_choices=(0, 180, 90, 270)):
    """`at` and rotation for another instance of a generated sheet: every part inside its rects, clear. Positions are
    tried outwards from the block's anchor point; the first that fits wins."""
    rects = blk["rects"]
    want = blk.get("anchor") or [(rects[0][0] + rects[0][2]) / 2, (rects[0][1] + rects[0][3]) / 2]
    cands = sorted((math.hypot(i, j), want[0] + i * STEP, want[1] + j * STEP, rot)
                   for i in range(-80, 81) for j in range(-80, 81) for rot in rot_choices)
    for d, ax, ay, rot in cands:
        if not any(r[0] <= ax <= r[2] and r[1] <= ay <= r[3] for r in rects):
            continue
        c, s = round(math.cos(math.radians(rot))), round(math.sin(math.radians(rot)))
        boxes = []
        for ref, (dx, dy, r) in rel.items():
            f = B.fps[ref]
            B.pose(f, ax + dx * c + dy * s, ay - dx * s + dy * c, r + rot)
            b = B.box(f)
            if not inside(b, rects) or overlaps(b, B.boxes + boxes):
                break
            boxes.append(b)
        else:
            return d, ax, ay, rot, boxes
    return None


def role_of(B, ref):
    return B.comps[ref]["fields"].get("Role")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project_dir")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    B = Board(a.project_dir)
    blocks = [b for b in B.cfg.get("block", []) if "at" not in b]
    by_sheet = {}
    for ref, c in B.comps.items():
        by_sheet.setdefault(c["sheet"].strip("/"), []).append(ref)
    # the parts of the blocks being seeded are moving: where the board still has them is no obstacle (a block whose
    # rects changed would otherwise collide with its own, or another moved block's, old place)
    seeding = {r for b in blocks for r in by_sheet.get(b["sheet"], []) if r not in B.fixed}
    B.boxes = [B.box(f) for r, f in B.fps.items() if r not in seeding and B.box(f)[0] < B.edge[2] + 1]
    stem = lambda s: os.path.splitext(os.path.basename(B.comps[by_sheet[s][0]]["sheetfile"]))[0]
    # tightest first: parts area over rect area
    def fill(b):
        refs = [r for r in by_sheet.get(b["sheet"], []) if r in B.fps and r not in B.fixed]
        return -sum(area(B.fps[r], B) for r in refs) / sum((r[2] - r[0]) * (r[3] - r[1]) for r in b["rects"])
    tables, ats, report = {}, {}, []
    # blocks sharing their rects run together, the one with the biggest part first
    shared = {}
    for b in blocks:
        shared.setdefault(str(b["rects"]), []).append(b)
    biggest = lambda b: max((area(B.fps[r], B) for r in by_sheet.get(b["sheet"], []) if r in B.fps and r not in B.fixed),
                            default=0)
    order = sorted(blocks, key=lambda b: (sum(fill(o) for o in shared[str(b["rects"])]), str(b["rects"]), -biggest(b)))
    for blk in order:
        s = blk["sheet"]
        refs = [r for r in by_sheet.get(s, []) if r in B.fps]
        st = stem(s)
        if st in tables:
            rel = tables[st]["rel"]
            got = fit_instance(B, blk, {r2: rel[role_of(B, r2)] for r2 in refs if role_of(B, r2) in rel})
            if got is None:
                st = f"{st}_{s.rsplit('_', 1)[-1]}"   # its own table: the shared one does not fit these rects
                blk["placement"] = st
            else:
                _, ax, ay, rot, boxes = got
                B.boxes += boxes
                ats[s] = (ax, ay, rot)
                report.append(f"{s}: {st} seed at ({ax:.1f}, {ay:.1f}) rotation {rot}")
                continue
        pose, left = generate(B, blk, refs)
        if not pose:
            report.append(f"{s}: nothing placed")
            continue
        anchor = next(iter(pose))
        ax, ay, arot = pose[anchor]
        rel, missing = {}, []
        for r, (x, y, rot) in pose.items():
            role = role_of(B, r)
            if not role:
                missing.append(r)
                continue
            rel[role] = (round(x - ax, 2), round(y - ay, 2), rot)
        near = []
        for r in pose:
            f = B.fps[r]
            if r[0] not in "RCL" or len(f.Pads()) != 2 or not role_of(B, r):
                continue
            for p in sorted(f.Pads(), key=lambda p: p.GetNetname() in B.weak):  # signal pads first, then rails
                if p.GetNetname() in B.weak and p.GetNetname() not in B.rails:
                    continue
                pins = [(u, q) for u in pose if u[0] in "UQ" for q in B.fps[u].Pads() if q.GetNetname() == p.GetNetname()]
                if pins:
                    u, q = min(pins, key=lambda t: math.dist(B.pad_xy(p), B.pad_xy(t[1])))
                    d = math.dist(B.pad_xy(p), B.pad_xy(q))
                    near.append((role_of(B, r), p.GetNumber(), role_of(B, u), q.GetNumber(), math.ceil((d + 0.3) * 2) / 2))
                    break
        tables[st] = {"anchor": role_of(B, anchor), "anchor_rotation": arot, "rel": rel, "near": near}
        ats[s] = (ax, ay, 0)
        report.append(f"{s}: {len(pose)} placed as the {st} seed, anchor {anchor} ({role_of(B, anchor)})"
                      + (f"; did not fit: {' '.join(left)}" if left else "")
                      + (f"; no Role: {' '.join(missing)}" if missing else ""))
    print("\n".join(report))
    if not a.write:
        return
    path = os.path.join(a.project_dir, "board.toml")
    t = open(path, encoding="utf-8").read()
    for s, (ax, ay, rot) in ats.items():
        m = re.search(r'sheet = "' + re.escape(s) + r'"[^\n]*\n(rects = [^\n]*\n)', t)
        own = next((b.get("placement") for b in blocks if b["sheet"] == s and b.get("placement")), None)
        line = (f"at = [{ax:.2f}, {ay:.2f}]" + (f"\nrotation = {rot}" if rot else "")
                + (f'\nplacement = "{own}"' if own else "") + "         # seed (seed.py)\n")
        t = t[:m.end()] + line + t[m.end():]
    out = []
    for st, tb in tables.items():
        out.append(f"\n# {st}: seed placement from hw/tools/pcbgen/seed.py (#116/#117 starting point). The pcb-layout datasheet\n"
                   f"# step and placement review still apply; `near` rows hold what the seed achieved.\n"
                   f"[placement.{st}]\nanchor = \"{tb['anchor']}\"\nanchor_rotation = {tb['anchor_rotation']}\nplace = [")
        for role, (dx, dy, rot) in tb["rel"].items():
            if role != tb["anchor"]:
                out.append(f'  {{ role = "{role}", at = [{dx}, {dy}], rotation = {rot} }},')
        out.append("]\nnear = [")
        for role, pad, to_role, to, mx in tb["near"]:
            to_part = f'to_role = "{to_role}", ' if to_role != tb["anchor"] else ""
            out.append(f'  {{ role = "{role}", pad = "{pad}", {to_part}to = "{to}", max = {mx} }},')
        out.append("]")
    t = t.rstrip("\n") + "\n" + "\n".join(out) + "\n"
    open(path, "w", encoding="utf-8", newline="\n").write(t)
    print(f"wrote {len(tables)} tables and {len(ats)} block positions to {path}")


main()
