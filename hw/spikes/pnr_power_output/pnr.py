"""Placement and routing spike (#105): place, pour, autoroute and check the Power Output block test.

Run with KiCad's own Python (it needs pcbnew):

    "C:/Program Files/KiCad/10.0/bin/python.exe" hw/spikes/pnr_power_output/pnr.py

Steps: copy the block-test schematic here, write the project with the net classes and fab rules
from layout.toml, place the parts (fixed connectors, then each block instance relative to its
anchor), add planes, the OUT pours and thermal vias, autoroute the rest with Freerouting
(Specctra DSN/SES), pour GND on the outer layers, then run DRC with schematic parity, the
project checks and the renders. Outputs land in this folder and in out/.
"""

import fnmatch
import json
import math
import os
import shutil
import subprocess
import sys
import time
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(HW, "tools", "pcbgen"))

import pcbgen  # noqa: E402
import pcbnew  # noqa: E402
from pcbgen import mm, to_mm, vec  # noqa: E402

NAME = "power_output_test"
SRC = os.path.join(HW, "blocktest", "power_output")
OUT = os.path.join(HERE, "out")
KICAD_CLI = pcbgen.KICAD_CLI
# Freerouting 1.9.0 jar on Java 17: the 2.5.0 native Windows CLI crashes on loading a board (GraalVM
# serialization error) and 2.x jars need Java 21.
FREEROUTING = os.environ.get("FREEROUTING", "C:/Users/marti/tools/freerouting-1.9.0/freerouting-1.9.0.jar")

# A Python with PyMuPDF rasterises the layer PDFs (KiCad's Python has no PDF or SVG renderer).
RASTER_PY = os.environ.get("RASTER_PY", "C:/Users/marti/AppData/Local/Programs/Python/Python312/python.exe")
RASTER = ("import fitz, sys; p = fitz.open(sys.argv[1])[0]; c = [float(v) * 72 / 25.4 for v in sys.argv[4:8]]; "
          "p.get_pixmap(dpi=int(sys.argv[3]), clip=fitz.Rect(*c)).save(sys.argv[2])")

# The BTS7008's NC pins sit in the OUT pin row at 0.20 mm pad gaps, below the 0.3 mm 12 V clearance.
DRU = """(version 1)
(rule "NC pads in a 12 V pin row"
  (constraint clearance (min 0.15mm))
  (condition "A.NetName == 'unconnected-*' || B.NetName == 'unconnected-*'"))
"""


def write_project(cfg):
    """The project file: base_unit's KiCad 10 project as template, with this spike's net classes and rules."""
    with open(os.path.join(HW, "base_unit", "base_unit.kicad_pro"), encoding="utf-8") as f:
        pro = json.load(f)
    with open(os.path.join(SRC, f"{NAME}.kicad_pro"), encoding="utf-8") as f:
        pro["erc"] = json.load(f)["erc"]  # the block test's ERC settings: CI runs ERC on this project too
    pro["meta"]["filename"] = f"{NAME}.kicad_pro"
    pro.pop("sheets", None)
    pro.pop("boards", None)
    r = cfg["rules"]
    rules = pro["board"]["design_settings"]["rules"]
    rules.update(min_clearance=r["min_clearance"], min_track_width=r["min_track"],
                 min_via_diameter=r["min_via"][0], min_through_hole_diameter=r["min_via"][1],
                 min_copper_edge_clearance=r["copper_edge"],
                 min_resolved_spokes=1)  # every plane-net pad has its own via; the outer pour is extra
    ns = pro["net_settings"]
    default = ns["classes"][0]
    default.update(clearance=r["min_clearance"], track_width=0.2, via_diameter=r["via"][0], via_drill=r["via"][1])
    ns["classes"] = [default] + [dict(default, name=c["name"], clearance=c["clearance"], track_width=c["track"],
                                      priority=i) for i, c in enumerate(cfg["netclass"])]
    ns["netclass_patterns"] = [{"netclass": c["name"], "pattern": c["pattern"]} for c in cfg["netclass"]]
    with open(os.path.join(HERE, f"{NAME}.kicad_pro"), "w", encoding="utf-8") as f:
        json.dump(pro, f, indent=2)
    with open(os.path.join(HERE, f"{NAME}.kicad_dru"), "w", encoding="utf-8") as f:
        f.write(DRU)


def zone(board, net, layer, pts, priority=0, name=""):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNetCode(board.FindNet(net).GetNetCode())
    z.SetAssignedPriority(priority)
    z.SetZoneName(name or net)
    z.SetMinThickness(mm(0.2))
    z.SetThermalReliefGap(mm(0.3))
    z.SetThermalReliefSpokeWidth(mm(0.4))
    poly = z.Outline()
    poly.NewOutline()
    for x, y in pts:
        poly.Append(mm(x), mm(y))
    board.Add(z)
    return z


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def via(board, net, at, size):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(vec(*at))
    v.SetWidth(mm(size[0]))
    v.SetDrill(mm(size[1]))
    v.SetNetCode(board.FindNet(net).GetNetCode())
    v.SetLocked(True)
    board.Add(v)


def place(cfg):
    """Board, footprints with nets, fixed parts, block instances, planes, pours and thermal vias."""
    comps, nets = pcbgen.read_netlist(os.path.join(HERE, f"{NAME}.kicad_sch"))
    b = cfg["board"]
    ox, oy = b["origin"]
    pcb = os.path.join(HERE, f"{NAME}.kicad_pcb")
    board = pcbnew.NewBoard(pcb)
    board.SetCopperLayerCount(4)
    board.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
    board.SetLayerType(pcbnew.In2_Cu, pcbnew.LT_POWER)
    board.GetDesignSettings().SetBoardThickness(mm(b["thickness"]))
    pcbgen.add_outline(board, b["width"], b["length"], b["corner_radius"], ox, oy)
    netinfo = {}
    fps = {ref: pcbgen.make_footprint(board, ref, c, nets, netinfo) for ref, c in sorted(comps.items())}

    def put(fp, x, y, rot):
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(vec(ox + x, oy + y))

    # references of the SMD parts go to the fab layer: at 0402 there is no room for them on the silkscreen
    for fp in fps.values():
        if fp.GetReference()[0] in "RCDU":
            fp.Reference().SetLayer(pcbnew.F_Fab)

    for e in cfg["part"]:
        put(fps[e["ref"]], *e["at"], e.get("rotation", 0))
        fps[e["ref"]].SetLocked(True)

    edge = b["width"] - 0.5
    for blk in cfg["block"].values():
        for inst in blk["instances"]:
            by_role = {comps[r]["fields"].get("Role"): fps[r] for r in fps if comps[r]["sheet"] == inst["sheet"]}
            ax, ay = inst["at"]
            put(by_role[blk["anchor"]], ax, ay, 0)
            for p in blk["place"]:
                put(by_role[p["role"]], ax + p["at"][0], ay + p["at"][1], p["rotation"])
            u = by_role[blk["anchor"]]
            out = u.FindPadByNumber("8").GetNetname()
            x0, y0, x1, y1 = blk["out_zone"]["rect"]
            z = zone(board, out, pcbnew.F_Cu, rect(ox + ax + x0, oy + ay + y0, min(ox + ax + x1, ox + edge),
                                                    oy + ay + y1), priority=2, name=out)
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)  # current path: solid, no thermal spokes
            vs = u.FindPadByNumber("15").GetNetname()
            for cx in blk["thermal_vias"]["cols"]:
                for cy in blk["thermal_vias"]["rows"]:
                    via(board, vs, (ox + ax + cx, oy + ay + cy), cfg["rules"]["via"])
            x0, y0, x1, y1 = blk["vs_island"]
            zone(board, vs, pcbnew.B_Cu, rect(ox + ax + x0, oy + ay + y0, ox + ax + x1, oy + ay + y1), priority=2,
                 name=f"{vs} island {inst['sheet'].strip('/')}")
            x0, y0, x1, y1 = blk["vs_top"]
            z = zone(board, vs, pcbnew.F_Cu, rect(ox + ax + x0, oy + ay + y0, ox + ax + x1, oy + ay + y1),
                     priority=3, name=f"{vs} bridge {inst['sheet'].strip('/')}")
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)

    whole = rect(ox, oy, ox + b["width"], oy + b["length"])
    zone(board, "GND", pcbnew.In1_Cu, whole, name="GND plane")
    zone(board, "+12V_IN", pcbnew.In2_Cu, whole, name="+12V plane")
    print(f"{len(fps)} footprints, {len(netinfo)} nets")
    return board, comps


def fanout(board, cfg):
    """A via per SMD pad of the plane nets, next to the pad and clear of every other pad and via,
    with a short track: the plane connections are placed, not left to the autorouter."""
    r = cfg["rules"]
    size, width = r["min_via"], 0.3
    rad = size[0] / 2
    clear = {c["pattern"]: c["clearance"] for c in cfg["netclass"]}
    keep = [(to_mm(b.GetLeft()), to_mm(b.GetTop()), to_mm(b.GetRight()), to_mm(b.GetBottom()))
            for z in board.Zones() if z.GetAssignedPriority() == 2 and z.GetFirstLayer() == pcbnew.F_Cu
            for b in [z.GetBoundingBox()]]
    edge = board.GetBoardEdgesBoundingBox()
    ex0, ey0, ex1, ey1 = (to_mm(edge.GetLeft()), to_mm(edge.GetTop()), to_mm(edge.GetRight()), to_mm(edge.GetBottom()))
    pads = [(fp, p) for fp in board.GetFootprints() for p in fp.Pads() if p.IsOnLayer(pcbnew.F_Cu)]
    vias = [(to_mm(v.GetPosition().x), to_mm(v.GetPosition().y), v.GetNetname())
            for v in board.GetTracks() if v.GetClass() == "PCB_VIA"]

    def boxes(net):
        for _, p in pads:
            b = p.GetBoundingBox()
            gap = max(clear.get(net, r["min_clearance"]), clear.get(p.GetNetname(), r["min_clearance"]))
            yield p, (to_mm(b.GetLeft()) - gap, to_mm(b.GetTop()) - gap, to_mm(b.GetRight()) + gap,
                      to_mm(b.GetBottom()) + gap)

    def free(x, y, pad, net):
        if not (ex0 + 0.5 < x < ex1 - 0.5 and ey0 + 0.5 < y < ey1 - 0.5):
            return False
        if any(k[0] - rad < x < k[2] + rad and k[1] - rad < y < k[3] + rad for k in keep):
            return False
        if any(math.hypot(x - vx, y - vy) < size[0] + 0.25 for vx, vy, _ in vias):
            return False
        px, py = to_mm(pad.GetPosition().x), to_mm(pad.GetPosition().y)
        for p, (x0, y0, x1, y1) in boxes(net):
            if p is pad:
                if x0 - rad < x < x1 + rad and y0 - rad < y < y1 + rad and math.hypot(x - px, y - py) < rad + 0.3:
                    return False
                continue
            for t in (0.25, 0.5, 0.75, 1.0):  # the via and the track to it
                sx, sy, w = px + (x - px) * t, py + (y - py) * t, rad if t == 1.0 else width / 2
                if (p.GetNetname() != net or p.GetParent() is not pad.GetParent() or t == 1.0) \
                        and x0 - w < sx < x1 + w and y0 - w < sy < y1 + w:
                    return False
        return True

    placed = 0
    for fp, pad in pads:
        net = pad.GetNetname()
        if net not in cfg["fanout"]["nets"] or pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
            continue
        if any(pad.HitTest(pcbnew.VECTOR2I(mm(vx), mm(vy))) for vx, vy, n in vias if n == net):
            continue  # thermal vias already in the pad
        px, py = to_mm(pad.GetPosition().x), to_mm(pad.GetPosition().y)
        ox, oy = px - to_mm(fp.GetPosition().x), py - to_mm(fp.GetPosition().y)
        n = math.hypot(ox, oy) or 1.0
        base = math.atan2(oy / n, ox / n)
        half = to_mm(max(pad.GetBoundingBox().GetWidth(), pad.GetBoundingBox().GetHeight())) / 2
        spot = None
        for d in (half + rad + 0.25, half + rad + 0.6, half + rad + 1.0):
            for turn in (0, 90, -90, 45, -45, 135, -135, 180):
                a = base + math.radians(turn)
                x, y = px + d * math.cos(a), py + d * math.sin(a)
                if free(x, y, pad, net):
                    spot = (x, y)
                    break
            if spot:
                break
        if not spot:
            print(f"  fan-out: no room for a via at {fp.GetReference()}.{pad.GetNumber()} ({net})")
            continue
        via(board, net, spot, size)
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(pad.GetPosition())
        t.SetEnd(vec(*spot))
        t.SetWidth(mm(width))
        t.SetLayer(pcbnew.F_Cu)
        t.SetNetCode(board.FindNet(net).GetNetCode())
        t.SetLocked(True)
        board.Add(t)
        vias.append((*spot, net))
        placed += 1
    print(f"fan-out: {placed} vias")


def autoroute(board):
    """Freerouting over Specctra: export DSN, route headless, import the session."""
    os.makedirs(OUT, exist_ok=True)
    dsn, ses = os.path.join(OUT, f"{NAME}.dsn"), os.path.join(OUT, f"{NAME}.ses")
    for f in (dsn, ses):
        if os.path.exists(f):
            os.remove(f)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    if not pcbnew.ExportSpecctraDSN(board, dsn):
        raise SystemExit("DSN export failed")
    t = time.time()
    r = subprocess.run(["java", "-jar", FREEROUTING, "-de", dsn, "-do", ses, "-mp", "30", "-l", "en"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       stdin=subprocess.DEVNULL, timeout=600, cwd=OUT)
    with open(os.path.join(OUT, "freerouting.log"), "w", encoding="utf-8") as f:
        f.write(r.stdout + r.stderr)
    if not os.path.exists(ses):
        raise SystemExit(f"Freerouting wrote no session (exit {r.returncode}), see out/freerouting.log")
    if not pcbnew.ImportSpecctraSES(board, ses):
        raise SystemExit("SES import failed")
    print(f"autorouted in {time.time() - t:.0f} s")


def pour_outer(board, cfg):
    b = cfg["board"]
    ox, oy = b["origin"]
    whole = rect(ox, oy, ox + b["width"], oy + b["length"])
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        zone(board, "GND", layer, whole, name="GND pour")
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())


def ipc2221_width(current, outer, oz, rise=10.0):
    """IPC-2221 track width (mm) for a current at a temperature rise; outer or inner layer."""
    k = 0.048 if outer else 0.024
    area_mil2 = (current / (k * rise ** 0.44)) ** (1 / 0.725)
    return area_mil2 / (1.378 * oz) * 0.0254


def checks(board, comps, cfg):
    """Project checks as code: track width against net-class current, part-to-pin distances."""
    fails, lines = 0, []
    classes = cfg["netclass"]
    worst = {}
    for t in board.GetTracks():
        if t.GetClass() != "PCB_TRACK":
            continue
        net = t.GetNetname()
        c = next((c for c in classes if fnmatch.fnmatch(net, c["pattern"])), None)
        if c is None:
            continue
        w = to_mm(t.GetWidth())
        if net not in worst or w < worst[net][0]:
            worst[net] = (w, t.GetLayerName(), c)
    for net, (w, layer, c) in sorted(worst.items()):
        if "carrier" in c:
            continue
        outer = layer in ("F.Cu", "B.Cu")
        need = ipc2221_width(c["current"], outer, 1.0 if outer else 0.5)
        ok = w >= need
        fails += not ok
        lines.append(f"{'ok  ' if ok else 'FAIL'} track {net}: narrowest {w:.2f} mm on {layer}, "
                     f"IPC-2221 needs {need:.2f} mm for {c['current']} A at 10 K")
    # current carriers: the zone must hold every pad of its net that sources or sinks the current
    nets_pads = {}
    for fp in board.GetFootprints():
        for p in fp.Pads():
            nets_pads.setdefault(p.GetNetname(), []).append((fp.GetReference(), p))
    for c in (c for c in classes if "carrier" in c):
        k = c["carrier"]
        need = ipc2221_width(c["current"], k["outer"], 1.0 if k["outer"] else 0.5)
        ok = k["width"] >= need
        fails += not ok
        lines.append(f"{'ok  ' if ok else 'FAIL'} carrier {c['name']}: {k['width']} mm wide "
                     f"{'outer 1 oz' if k['outer'] else 'inner 0.5 oz'}, IPC-2221 needs {need:.2f} mm "
                     f"for {c['current']} A at 10 K")
        for z in board.Zones():
            if not fnmatch.fnmatch(z.GetZoneName(), k["zone"]):
                continue
            layer = z.GetFirstLayer()
            pads = [(r, p) for r, p in nets_pads.get(z.GetNetname(), []) if p.IsOnLayer(layer) and r[0] in "UJ"]
            # tolerance = pad radius: a THT pad's centre is its drill hole, which the fill leaves open
            missing = [f"{r}.{p.GetNumber()}" for r, p in pads
                       if not z.HitTestFilledArea(layer, p.GetPosition(), p.GetBoundingRadius())]
            fails += bool(missing)
            lines.append(f"{'FAIL' if missing else 'ok  '} carrier zone {z.GetZoneName()} holds "
                         f"{len(pads) - len(missing)}/{len(pads)} switch and connector pads"
                         + (f", missing {' '.join(missing)}" if missing else ""))
    for blk in cfg["block"].values():
        for inst in blk["instances"]:
            refs = {comps[r]["fields"].get("Role"): r for r in comps if comps[r]["sheet"] == inst["sheet"]}
            u = board.FindFootprintByReference(refs[blk["anchor"]])
            for n in blk["near"]:
                fp = board.FindFootprintByReference(refs[n["role"]])
                a, z = fp.FindPadByNumber(n["pad"]).GetPosition(), u.FindPadByNumber(n["to"]).GetPosition()
                d = to_mm(int(math.hypot(a.x - z.x, a.y - z.y)))
                ok = d <= n["max"]
                fails += not ok
                lines.append(f"{'ok  ' if ok else 'FAIL'} near {fp.GetReference()}.{n['pad']} to "
                             f"{u.GetReference()}.{n['to']}: {d:.2f} mm (max {n['max']})")
    return fails, lines


def drc(pcb):
    report = os.path.join(OUT, "drc.json")
    subprocess.run([KICAD_CLI, "pcb", "drc", "--schematic-parity", "--severity-all", "--format", "json",
                    "-o", report, pcb], capture_output=True)
    with open(report, encoding="utf-8") as f:
        d = json.load(f)
    counts = {}
    for key in ("violations", "unconnected_items", "schematic_parity"):
        for v in d.get(key, []):
            k = (key, v.get("severity"), v.get("type"))
            counts[k] = counts.get(k, 0) + 1
    return counts


def render(pcb, cfg):
    """Copper views as PNG (layer PDFs cropped to the board) and 3D renders of both sides."""
    b = cfg["board"]
    ox, oy = b["origin"]
    views = {"top": "F.Cu,F.Silkscreen,Edge.Cuts", "bottom": "B.Cu,Edge.Cuts",
             "in1_gnd": "In1.Cu,Edge.Cuts", "in2_12v": "In2.Cu,Edge.Cuts"}
    for name, layers in views.items():
        pdf = os.path.join(OUT, f"{name}.pdf")
        subprocess.run([KICAD_CLI, "pcb", "export", "pdf", "--layers", layers, "--mode-single",
                        "--black-and-white", "-o", pdf, pcb],
                       capture_output=True)
        subprocess.run([RASTER_PY, "-I", "-c", RASTER, pdf, os.path.join(OUT, f"{name}.png"), "600",
                        *map(str, (ox - 1, oy - 1, ox + b["width"] + 1, oy + b["length"] + 1))], capture_output=True)
        if os.path.exists(pdf):
            os.remove(pdf)
    for side in ("top", "bottom"):
        subprocess.run([KICAD_CLI, "pcb", "render", "--side", side, "--width", "1600", "--height", "1200",
                        "--zoom", "1.0", "-o", os.path.join(OUT, f"render_{side}.png"), pcb], capture_output=True)


def main():
    with open(os.path.join(HERE, "layout.toml"), "rb") as f:
        cfg = tomllib.load(f)
    for f in (f"{NAME}.kicad_sch", "power_output.kicad_sch"):
        shutil.copyfile(os.path.join(SRC, f), os.path.join(HERE, f))
    write_project(cfg)
    os.makedirs(OUT, exist_ok=True)
    t = time.time()
    board, comps = place(cfg)
    pcb = os.path.join(HERE, f"{NAME}.kicad_pcb")
    pcbnew.SaveBoard(pcb, board)
    board = pcbnew.LoadBoard(pcb)  # reload so the project's net classes apply to DSN export
    fanout(board, cfg)
    autoroute(board)
    pour_outer(board, cfg)
    pcbnew.SaveBoard(pcb, board)
    fails, lines = checks(board, comps, cfg)
    counts = drc(pcb)
    render(pcb, cfg)
    summary = ["DRC (kicad-cli, schematic parity):"]
    summary += [f"  {n:3} {k[0]} {k[1]} {k[2]}" for k, n in sorted(counts.items())] or ["  clean"]
    summary += ["Project checks:"] + [f"  {s}" for s in lines] + [f"Total time {time.time() - t:.0f} s"]
    with open(os.path.join(OUT, "summary.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(summary) + "\n")
    print("\n".join(summary))
    return 1 if fails or any(k[1] == "error" for k in counts) else 0


if __name__ == "__main__":
    sys.exit(main())
