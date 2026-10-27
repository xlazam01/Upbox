"""Export schematic and PCB snapshots for the presentation.

python docs/presentation/make_assets.py SNAPSHOT [--pcb PATH]

Writes docs/presentation/snapshots/SNAPSHOT/ (name it YYYY-MM-DD-<gate or milestone>, see log.md).

Schematic sheets come from this checkout's hw/base_unit. The board is still on the open baseline PR (#101),
so --pcb points at a checkout of that branch. Needs kicad-cli (KiCad 10) and PyMuPDF for the PNGs."""
import argparse
import pathlib
import shutil
import subprocess

import pymupdf as fitz

ROOT = pathlib.Path(__file__).resolve().parents[2]
SNAPSHOTS = pathlib.Path(__file__).resolve().parent / "snapshots"
KICAD = shutil.which("kicad-cli") or r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"


def run(*args):
    subprocess.run([KICAD, *map(str, args)], check=True, capture_output=True)


def pdf_to_png(pdf, out_dir, dpi):
    doc = fitz.open(pdf)
    for i, page in enumerate(doc):
        page.get_pixmap(dpi=dpi).save(out_dir / f"{pdf.stem}-{i + 1:02d}.png")
    return len(doc)


def schematic(sch, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf = out_dir / f"{sch.stem}.pdf"
    run("sch", "export", "pdf", "-o", pdf, sch)
    print(f"{sch.name}: {pdf_to_png(pdf, out_dir, 200)} pages")


def board(pcb, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, extra in [("top", ["--side", "top"]), ("bottom", ["--side", "bottom"]),
                        ("iso", ["--side", "top", "--rotate", "-45,0,30", "--perspective", "--zoom", 0.7])]:
        run("pcb", "render", "-o", out_dir / f"render_{name}.png", "--quality", "high",
            "--width", 2400, "--height", 1800, "--background", "transparent", *extra, pcb)
    layers = "Edge.Cuts,F.Fab,F.Courtyard,F.SilkS,User.Drawings,User.Comments"
    pdf = out_dir / "outline_fab.pdf"
    run("pcb", "export", "pdf", "-o", pdf, "--layers", layers, "--mode-single", "--black-and-white", pcb)
    pdf_to_png(pdf, out_dir, 300)
    print(f"{pcb.name}: renders and outline")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("snapshot")
    ap.add_argument("--pcb", type=pathlib.Path)
    a = ap.parse_args()
    OUT = SNAPSHOTS / a.snapshot
    schematic(ROOT / "hw/base_unit/base_unit.kicad_sch", OUT / "schematic")
    schematic(ROOT / "hw/blocktest/power_output/power_output_test.kicad_sch", OUT / "blocktest_power_output")
    if a.pcb:
        board(a.pcb, OUT / "pcb")
