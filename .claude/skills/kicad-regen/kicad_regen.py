"""Check whether UpBox's generated KiCad files are stale, show what regenerating would change, and apply it.

Run with KiCad 10's Python (it needs pcbnew, numpy and wx):

    "C:/Program Files/KiCad/10.0/bin/python.exe" .claude/skills/kicad-regen/kicad_regen.py check --work DIR
    "C:/Program Files/KiCad/10.0/bin/python.exe" .claude/skills/kicad-regen/kicad_regen.py apply DIR

check copies hw/ to DIR/after, runs every build.py and pcbgen there, and compares the outputs with hw/: schematic
and project files byte for byte (schgen is deterministic), boards by content (footprints, nets, outline, zones,
drawings), so pcbgen's UUID churn does not count. It writes DIR/report.md, DIR/report.html, before/after/diff PNGs
of the changed schematic pages and board, and DIR/state.json for apply. apply copies the stale outputs into hw/,
skipping any file KiCad has open (~<file>.lck), and refuses if a generator input changed since the check.
"""

import argparse
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
HW = REPO / "hw"
EXTRA_INPUTS = ("fw/pinmap", "docs/requirements")  # read by hw/blocks (board_pins.toml) and schgen (sheet requirement
#                                                     tables), copied beside hw/ for the build
KICAD_CLI = os.environ.get("KICAD_CLI", str(Path(sys.executable).parent / "kicad-cli.exe"))
EDGE = os.environ.get("EDGE", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
SKIP = shutil.ignore_patterns("datasheets", "*-backups", ".history", "__pycache__", ".pytest_cache", "*.lck",
                              "*.kicad_prl")
OUTPUT_GLOBS = ("*.kicad_sch", "*.kicad_pro", "sym-lib-table", "fp-lib-table", "*.kicad_pcb")
BOARD_LAYERS = "Edge.Cuts,F.Fab,B.Fab,F.Courtyard,B.Courtyard,User.1"
RENDER_WIDTH = 2400


def run(cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)
    if r.returncode:
        raise SystemExit(f"failed: {' '.join(map(str, cmd))}\n{r.stdout}\n{r.stderr}")
    return r.stdout


def projects(root):
    """Generated project dirs, relative to hw/: every dir with a build.py, outside the tools."""
    return sorted(p.parent.relative_to(root) for p in root.rglob("build.py") if "tools" not in p.parts)


def outputs(d):
    return {p.name for g in OUTPUT_GLOBS for p in d.glob(g)}


def input_hash():
    """Hash of every file under hw/ and EXTRA_INPUTS that is not a generated output: apply refuses if it changed
    since check."""
    h = hashlib.sha256()
    root = REPO
    for p in sorted(q for d in ("hw",) + EXTRA_INPUTS for q in (REPO / d).rglob("*")):
        rel = p.relative_to(root)
        if (p.is_file() and not any(p.match(g) for g in OUTPUT_GLOBS + ("*.lck", "*.kicad_prl"))
                and not {"datasheets", ".history", "__pycache__", ".pytest_cache"} & set(rel.parts)
                and not any(part.endswith("-backups") for part in rel.parts)):
            h.update(str(rel).encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


# --- boards -----------------------------------------------------------------------------------------------------

def board_facts(path):
    wx_app()   # before pcbnew: an App made after it re-adds pcbnew's image handlers and warns about each
    import pcbnew
    b = pcbnew.LoadBoard(str(path))
    mm = pcbnew.ToMM
    fps = {}
    for fp in b.GetFootprints():
        pos = fp.GetPosition()
        fps[fp.GetReference()] = {
            "fpid": fp.GetFPIDAsString(), "value": fp.GetValue(),
            "x": round(mm(pos.x), 3), "y": round(mm(pos.y), 3), "rot": round(fp.GetOrientationDegrees(), 2),
            "side": "bottom" if fp.IsFlipped() else "top", "locked": fp.IsLocked(),
            "nets": {p.GetNumber(): p.GetNetname() for p in fp.Pads()},
            "models": [f"{m.m_Filename} {m.m_Offset.x:g},{m.m_Offset.y:g},{m.m_Offset.z:g} "
                       f"{m.m_Rotation.x:g},{m.m_Rotation.y:g},{m.m_Rotation.z:g}" for m in fp.Models()],
        }
    bb = b.GetBoardEdgesBoundingBox()
    outline = [round(mm(v), 3) for v in (bb.GetX(), bb.GetY(), bb.GetRight(), bb.GetBottom())]
    zones = sorted(
        f"{z.GetZoneName() or '-'} {'keepout' if z.GetIsRuleArea() else 'zone'} "
        f"{','.join(b.GetLayerName(l) for l in z.GetLayerSet().Seq())} "
        + " ".join(f"({mm(z.Outline().CVertex(i).x):.3f},{mm(z.Outline().CVertex(i).y):.3f})"
                   for i in range(z.Outline().TotalVertices()))
        for z in b.Zones())
    layers = {}
    for d in b.GetDrawings():
        s = d.GetBoundingBox()
        layers.setdefault(b.GetLayerName(d.GetLayer()), []).append(
            f"{d.GetClass()} {mm(s.GetX()):.3f} {mm(s.GetY()):.3f} {mm(s.GetWidth()):.3f} {mm(s.GetHeight()):.3f}")
    drawings = {k: hashlib.sha1("\n".join(sorted(v)).encode()).hexdigest() for k, v in layers.items()}
    design = {"copper_layers": b.GetCopperLayerCount(),
              "thickness": round(mm(b.GetDesignSettings().GetBoardThickness()), 3)}
    return {"fps": fps, "outline": outline, "zones": zones, "drawings": drawings, "design": design}


def on_board(fp, outline):
    return outline[0] <= fp["x"] <= outline[2] and outline[1] <= fp["y"] <= outline[3]


def board_diff(a, b):
    """Text lines for what changed from board a (hw/) to board b (regenerated); empty if nothing did."""
    out, hand = [], []
    for ref in sorted(set(a["fps"]) - set(b["fps"])):
        out.append(f"- removed {ref} ({a['fps'][ref]['fpid']})")
    for ref in sorted(set(b["fps"]) - set(a["fps"])):
        out.append(f"- added {ref} ({b['fps'][ref]['fpid']}) at ({b['fps'][ref]['x']}, {b['fps'][ref]['y']})")
    for ref in sorted(set(a["fps"]) & set(b["fps"]), key=lambda r: (re.sub(r"\d", "", r), len(r), r)):
        fa, fb, bits = a["fps"][ref], b["fps"][ref], []
        dx, dy = round(fb["x"] - fa["x"], 3), round(fb["y"] - fa["y"], 3)
        if dx or dy:
            bits.append(f"moved Δx {dx:+g} Δy {dy:+g} mm to ({fb['x']}, {fb['y']})")
            if on_board(fa, a["outline"]) and not on_board(fb, b["outline"]):
                hand.append(ref)
        if fa["rot"] != fb["rot"]:
            bits.append(f"rotation {fa['rot']:g}° → {fb['rot']:g}°")
        for k in ("side", "fpid", "value", "locked"):
            if fa[k] != fb[k]:
                bits.append(f"{k} {fa[k]} → {fb[k]}")
        if fa["models"] != fb["models"]:
            bits.append(f"3D model {'; '.join(fa['models']) or '∅'} → {'; '.join(fb['models']) or '∅'}")
        pads = sorted(set(fa["nets"]) | set(fb["nets"]))
        nets = [f"{p}: {fa['nets'].get(p, '∅')} → {fb['nets'].get(p, '∅')}" for p in pads
                if fa["nets"].get(p) != fb["nets"].get(p)]
        if nets:
            bits.append("nets " + "; ".join(nets))
        if bits:
            out.append(f"- {ref}: " + ", ".join(bits))
    if a["outline"] != b["outline"]:
        out.append(f"- outline bbox {a['outline']} → {b['outline']}")
    if a["design"] != b["design"]:
        out.append(f"- board setup {a['design']} → {b['design']}")
    if a["zones"] != b["zones"]:
        gone, new = set(a["zones"]) - set(b["zones"]), set(b["zones"]) - set(a["zones"])
        out += [f"- zone removed: {z}" for z in sorted(gone)] + [f"- zone added: {z}" for z in sorted(new)]
    for layer in sorted(set(a["drawings"]) | set(b["drawings"])):
        if a["drawings"].get(layer) != b["drawings"].get(layer):
            out.append(f"- drawings on {layer} changed")
    return out, hand


# --- schematics -------------------------------------------------------------------------------------------------

def netlist(root_sch, out):
    run([KICAD_CLI, "sch", "export", "netlist", "--format", "kicadxml", "-o", out, root_sch])
    x = ET.parse(out).getroot()
    comps = {}
    for c in x.find("components"):
        fields = {f.get("name"): f.text or "" for f in c.iter("field")}
        sheet = c.find("sheetpath").get("names") if c.find("sheetpath") is not None else ""
        comps[c.get("ref")] = {"value": c.findtext("value", ""), "footprint": c.findtext("footprint", ""),
                               "sheet": sheet, **{k: v for k, v in fields.items() if k not in ("Footprint",)}}
    nets = {n.get("name"): sorted(f"{p.get('ref')}.{p.get('pin')}" for p in n.iter("node"))
            for n in x.find("nets")}
    return comps, nets


def netlist_diff(a, b):
    (ca, na), (cb, nb) = a, b
    out = []
    for ref in sorted(set(ca) - set(cb)):
        out.append(f"- removed {ref} {ca[ref]['value']} ({ca[ref]['sheet']})")
    for ref in sorted(set(cb) - set(ca)):
        out.append(f"- added {ref} {cb[ref]['value']} {cb[ref]['footprint']} ({cb[ref]['sheet']})")
    for ref in sorted(set(ca) & set(cb)):
        ch = [f"{k} {ca[ref].get(k, '∅')!r} → {cb[ref].get(k, '∅')!r}"
              for k in sorted(set(ca[ref]) | set(cb[ref])) if ca[ref].get(k) != cb[ref].get(k)]
        if ch:
            out.append(f"- {ref}: " + ", ".join(ch))
    for name in sorted(set(na) - set(nb)):
        out.append(f"- net removed {name}")
    for name in sorted(set(nb) - set(na)):
        out.append(f"- net added {name}: {' '.join(nb[name][:12])}{' …' if len(nb[name]) > 12 else ''}")
    for name in sorted(set(na) & set(nb)):
        if na[name] != nb[name]:
            gone, new = sorted(set(na[name]) - set(nb[name])), sorted(set(nb[name]) - set(na[name]))
            out.append(f"- net {name}: " + " ".join([f"-{p}" for p in gone] + [f"+{p}" for p in new]))
    return out


# --- images -----------------------------------------------------------------------------------------------------

def svg_body(path):
    return re.sub(r"<title>.*?</title>", "", path.read_text(encoding="utf-8"), count=1)


def rasterize(svg, png):
    m = re.search(r'width="([\d.]+)mm" height="([\d.]+)mm"', svg.read_text(encoding="utf-8")[:2000])
    w, h = (float(m.group(1)), float(m.group(2))) if m else (420.0, 297.0)
    page = svg.with_suffix(".html")
    page.write_text(f'<html><body style="margin:0;background:#fff"><img src="{svg.name}" '
                    f'style="width:100%;display:block"></body></html>', encoding="utf-8")
    run([EDGE, "--headless", "--disable-gpu", "--hide-scrollbars", f"--screenshot={png}",
         f"--window-size={RENDER_WIDTH},{round(RENDER_WIDTH * h / w)}", page.resolve().as_uri()])
    page.unlink()


def wx_app():
    import wx
    global _APP
    if "_APP" not in globals():
        wx.Log.EnableLogging(False)
        _APP = wx.App(False)
    return wx


def load_png(path):
    wx = wx_app()
    im = wx.Image(str(path))
    return np.frombuffer(bytes(im.GetData()), np.uint8).reshape(im.GetHeight(), im.GetWidth(), 3).copy()


def save_png(arr, path):
    wx = wx_app()
    h, w, _ = arr.shape
    im = wx.Image(w, h)
    im.SetData(np.ascontiguousarray(arr, np.uint8).tobytes())
    im.SaveFile(str(path), wx.BITMAP_TYPE_PNG)


def ink(a):
    bg = np.median(a.reshape(-1, 3), axis=0)
    return np.abs(a.astype(int) - bg).max(axis=2) > 40


def grow(mask, n):
    m = mask.copy()
    for _ in range(n):
        m[1:] |= m[:-1]; m[:-1] |= m[1:]; m[:, 1:] |= m[:, :-1]; m[:, :-1] |= m[:, 1:]
    return m


def bbox(mask, pad, shape):
    ys, xs = np.nonzero(mask)
    if not len(ys):
        return 0, 0, shape[1], shape[0]
    return (max(xs.min() - pad, 0), max(ys.min() - pad, 0), min(xs.max() + pad, shape[1]),
            min(ys.max() + pad, shape[0]))


def diff_images(before_png, after_png, stem):
    """Crop before/after to their content and write <stem>-diff.png: the after page ghosted grey, removed ink red,
    added ink green, changed colour orange. Returns the written paths, or None if the pixels are equal."""
    a = load_png(before_png) if before_png else None
    b = load_png(after_png) if after_png else None
    a = a if a is not None else np.full_like(b, 255)
    b = b if b is not None else np.full_like(a, 255)
    if a.shape != b.shape:
        h, w = max(a.shape[0], b.shape[0]), max(a.shape[1], b.shape[1])
        a, b = (np.pad(x, ((0, h - x.shape[0]), (0, w - x.shape[1]), (0, 0)), constant_values=255) for x in (a, b))
    changed = np.abs(a.astype(int) - b.astype(int)).max(axis=2) > 40
    if not changed.any():
        return None
    ia, ib = ink(a), ink(b)
    out = np.full_like(b, 255)
    out[ia | ib] = (205, 205, 205)
    hot = grow(changed, 2)
    out[hot & ia & ~ib] = (220, 30, 30)
    out[hot & ib & ~ia] = (20, 160, 40)
    out[hot & ia & ib] = (240, 140, 0)
    x0, y0, x1, y1 = bbox(ia | ib, 30, b.shape)
    paths = {}
    for name, img in (("before", a), ("after", b), ("diff", out)):
        paths[name] = Path(f"{stem}-{name}.png")
        save_png(img[y0:y1, x0:x1], paths[name])
    zx0, zy0, zx1, zy1 = bbox(changed, 120, b.shape)
    if (zx1 - zx0) * (zy1 - zy0) < 0.4 * (x1 - x0) * (y1 - y0):
        paths["zoom"] = Path(f"{stem}-zoom.png")
        save_png(np.concatenate([a[zy0:zy1, zx0:zx1], np.full((zy1 - zy0, 8, 3), 128, np.uint8),
                                 out[zy0:zy1, zx0:zx1], np.full((zy1 - zy0, 8, 3), 128, np.uint8),
                                 b[zy0:zy1, zx0:zx1]], axis=1), paths["zoom"])
    return paths


def render_pairs(before_dir, after_dir, img_dir, label):
    """Diff images for every exported SVG page whose content differs; the date in the <title> is ignored."""
    found = []
    for name in sorted({p.name for p in before_dir.glob("*.svg")} | {p.name for p in after_dir.glob("*.svg")}):
        sa, sb = before_dir / name, after_dir / name
        if sa.exists() and sb.exists() and svg_body(sa) == svg_body(sb):
            continue
        pa = sa.with_suffix(".png") if sa.exists() else None
        pb = sb.with_suffix(".png") if sb.exists() else None
        for s, p in ((sa, pa), (sb, pb)):
            if p:
                rasterize(s, p)
        paths = diff_images(pa, pb, img_dir / f"{label}-{Path(name).stem}")
        if paths:
            found.append((Path(name).stem, paths))
    return found


# --- check ------------------------------------------------------------------------------------------------------

def check(work):
    after = work / "after" / "hw"
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(HW, after, ignore=SKIP)
    for d in EXTRA_INPUTS:
        shutil.copytree(REPO / d, after.parent / d, ignore=SKIP)
    report, stale, images, warn = [], [], [], []
    hand = []

    pins = subprocess.run([sys.executable, REPO / "fw" / "pinmap" / "pinmap.py", "--check"], capture_output=True,
                          text=True, cwd=REPO)
    if pins.returncode:
        warn.append("hw/pins/mcu_pins.json is out of date with fw/pinmap/UpBox.ioc: run `python fw/pinmap/pinmap.py`"
                    " first; this check uses the json as it is.\n  " + (pins.stdout + pins.stderr).strip()[-400:])

    for rel in projects(after):
        run([sys.executable, after / rel / "build.py"], cwd=after / rel)
    for toml in sorted(after.rglob("board.toml")):
        run([sys.executable, after / "tools" / "pcbgen" / "pcbgen.py", toml.parent, "--place"], cwd=after.parent)

    for rel in projects(after):
        src, dst = HW / rel, after / rel
        names = outputs(src) | outputs(dst)
        changed_sch, sect = False, []
        for name in sorted(names):
            fa, fb, relpath = src / name, dst / name, f"hw/{rel.as_posix()}/{name}"
            if not fb.exists():
                stale.append({"path": relpath, "op": "remove"})
                sect.append(f"- {name}: no longer generated (apply removes it)")
            elif not fa.exists():
                stale.append({"path": relpath, "op": "write"})
                sect.append(f"- {name}: new")
                changed_sch |= name.endswith(".kicad_sch")
            elif name.endswith(".kicad_pcb"):
                lines, h = board_diff(board_facts(fa), board_facts(fb))
                if lines:
                    stale.append({"path": relpath, "op": "write"})
                    hand += h
                    sect.append(f"- {name}: board content differs")
                    sect += ["  " + l for l in lines[:60]] + (
                        [f"  … {len(lines) - 60} more lines"] if len(lines) > 60 else [])
                    images += board_images(fa, fb, work, rel)
            elif fa.read_bytes() != fb.read_bytes():
                head = subprocess.run(["git", "show", f"HEAD:{relpath}"], capture_output=True, cwd=REPO).stdout
                outside = head == fb.read_bytes()
                stale.append({"path": relpath, "op": "write", "outside": outside})
                sect.append(f"- {name}: differs" + (
                    "; the regenerated file equals HEAD, so hw/ was edited outside the generator (KiCad saves"
                    " the open project's .kicad_pro, or a hand edit); apply puts the generated one back"
                    if outside else ""))
                changed_sch |= name.endswith(".kicad_sch")
        if changed_sch:
            root = dst / (next(dst.glob("*.kicad_pro")).stem + ".kicad_sch")
            nl = work / "netlist"
            nl.mkdir(exist_ok=True)
            old_root = src / root.name
            lines = netlist_diff(netlist(old_root, nl / f"{rel.name}-before.xml"),
                                 netlist(root, nl / f"{rel.name}-after.xml")) if old_root.exists() else []
            sect += ["  netlist:"] + (["  " + l for l in lines[:60]] if lines else ["  - no netlist change"]) + (
                [f"  … {len(lines) - 60} more lines"] if len(lines) > 60 else [])
            images += sch_images(old_root, root, work, rel)
        if sect:
            report += [f"### hw/{rel.as_posix()}"] + sect + [""]

    if hand:
        warn.append("placement at risk: the current board has "
                    f"{', '.join(sorted(hand))} on the board, but pcbgen --place puts them off board; apply resets them")
    real = [x for x in stale if not x.get("outside")]
    state = "STALE" if real else "up to date with its inputs, outputs edited outside the generator" if stale         else "up to date"
    head = [f"# KiCad regen check: {state}", ""]
    head += [f"WARNING: {w}" for w in warn] + ([""] if warn else [])
    head += [f"{len(stale)} stale output(s):"] + [f"- {s['path']} ({s['op']}{', edited outside' if s.get('outside') else ''})" for s in stale] + [""] if stale else []
    text = "\n".join(head + report)
    if images:
        text += "\n## Images\n" + "\n".join(f"- {label}: " + ", ".join(str(p) for p in paths.values())
                                            for label, paths in images) + "\n"
    (work / "report.md").write_text(text, encoding="utf-8")
    write_html(work / "report.html", head + report, images)
    (work / "state.json").write_text(json.dumps({"inputs": input_hash(), "stale": stale}, indent=1),
                                     encoding="utf-8")
    print(text)
    print(f"report: {work / 'report.html'}")
    return 1 if stale else 0


def sch_images(before_root, after_root, work, rel):
    base = work / "img" / rel.name
    bd, ad = base / "sch-before", base / "sch-after"
    for root, d in ((before_root, bd), (after_root, ad)):
        d.mkdir(parents=True, exist_ok=True)
        if root.exists():
            run([KICAD_CLI, "sch", "export", "svg", "-e", "-o", d, root])
    return [(f"{rel.as_posix()} sheet {s}", p) for s, p in render_pairs(bd, ad, base, "sch")]


def board_images(before, after, work, rel):
    base = work / "img" / rel.name
    bd, ad = base / "pcb-before", base / "pcb-after"
    for pcb, d in ((before, bd), (after, ad)):
        d.mkdir(parents=True, exist_ok=True)
        run([KICAD_CLI, "pcb", "export", "svg", "--mode-single", "--exclude-drawing-sheet", "-l", BOARD_LAYERS,
             "-o", d / "board.svg", pcb])
    return [(f"{rel.as_posix()} board", p) for _, p in render_pairs(bd, ad, base, "pcb")]


def write_html(path, lines, images):
    body = "\n".join(html.escape(l) for l in lines)
    figs = []
    for label, paths in images:
        rel = {k: os.path.relpath(v, path.parent).replace(os.sep, "/") for k, v in paths.items()}
        zoom = f'<p>zoom (before | diff | after)</p><img src="{rel["zoom"]}">' if "zoom" in rel else ""
        figs.append(f'<section><h2>{html.escape(label)}</h2>{zoom}<p>diff: <b style="color:#14a028">added</b> '
                    f'<b style="color:#dc1e1e">removed</b> <b style="color:#f08c00">changed</b></p>'
                    f'<img src="{rel["diff"]}"><div class="pair"><figure><figcaption>before</figcaption>'
                    f'<img src="{rel["before"]}"></figure><figure><figcaption>after</figcaption>'
                    f'<img src="{rel["after"]}"></figure></div></section>')
    path.write_text(
        "<!doctype html><html><head><meta charset='utf-8'><title>KiCad regen check</title><style>"
        "body{font:14px system-ui,sans-serif;margin:16px;background:#fff;color:#111}"
        "pre{white-space:pre-wrap;background:#f4f4f4;padding:12px}img{max-width:100%;border:1px solid #ccc}"
        ".pair{display:flex;gap:12px}.pair figure{flex:1;margin:0}</style></head><body>"
        f"<pre>{body}</pre>{''.join(figs)}</body></html>", encoding="utf-8")


# --- apply ------------------------------------------------------------------------------------------------------

def apply(work):
    state = json.loads((work / "state.json").read_text(encoding="utf-8"))
    if input_hash() != state["inputs"]:
        raise SystemExit("a generator input under hw/ changed since the check: run check again")
    done, skipped = [], []
    for s in state["stale"]:
        dst = REPO / s["path"]
        lock = dst.parent / f"~{dst.name}.lck"
        if lock.exists():
            skipped.append(f"{s['path']} (open in KiCad: {lock.name}; close it and re-run)")
            continue
        if s["op"] == "remove":
            dst.unlink()
        else:
            shutil.copyfile(work / "after" / s["path"], dst)
        done.append(f"{s['path']} ({s['op']})")
    print("applied:\n" + "\n".join(f"- {d}" for d in done) if done else "applied nothing")
    if skipped:
        print("skipped:\n" + "\n".join(f"- {d}" for d in skipped))
    return 1 if skipped else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--work", type=Path, default=Path(tempfile.gettempdir()) / "kicad-regen")
    a = sub.add_parser("apply")
    a.add_argument("work", type=Path)
    args = ap.parse_args()
    sys.exit(check(args.work.resolve()) if args.cmd == "check" else apply(args.work.resolve()))


if __name__ == "__main__":
    main()
