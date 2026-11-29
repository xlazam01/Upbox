"""Copy the generated Base Unit schematic into the hand board project, so hw/base_unit_hand opens as one KiCad
project (schematic + hand-routed board): cross-probing, Update PCB from Schematic, DRC with schematic parity.

    python hw/tools/tidy/hand_schematic.py           # copy (hw/base_unit/build.py runs it after every build)
    python hw/tools/tidy/hand_schematic.py --check   # exit 1 when the copy differs from hw/base_unit

The copies are generated files like their source: change hw/blocks or hw/base_unit/build.py, never the sheets in
hw/base_unit_hand. What the copy changes:
  - the root sheet base_unit.kicad_sch becomes base_unit_unlocked.kicad_sch (KiCad pairs files by project name)
  - symbol instances name the project: (project "base_unit" -> (project "base_unit_unlocked"
  - the schematic settings of the project file (ERC severities and exclusions, schematic setup, text variables,
    sheet list) are taken from base_unit.kicad_pro; the board setup of the hand project is kept.
Pure Python, no KiCad needed (the schematic-generator CI job runs it inside the build).
"""
import argparse
import json
import pathlib
import sys

HW = pathlib.Path(__file__).resolve().parents[2]
SRC, DST = HW / "base_unit", HW / "base_unit_hand"
SRC_NAME, DST_NAME = "base_unit", "base_unit_unlocked"
PRO_KEYS = ("erc", "schematic", "text_variables", "sheets")


def wanted():
    """{path in DST: text} for every file the copy owns."""
    out = {}
    for f in sorted(SRC.glob("*.kicad_sch")):
        name = DST_NAME + ".kicad_sch" if f.stem == SRC_NAME else f.name
        text = f.read_text(encoding="utf-8")
        out[DST / name] = text.replace(f'(project "{SRC_NAME}"', f'(project "{DST_NAME}"')
    src_pro = json.loads((SRC / f"{SRC_NAME}.kicad_pro").read_text(encoding="utf-8"))
    dst_path = DST / f"{DST_NAME}.kicad_pro"
    dst_pro = json.loads(dst_path.read_text(encoding="utf-8"))
    for k in PRO_KEYS:
        if k in src_pro:
            dst_pro[k] = src_pro[k]
    out[dst_path] = json.dumps(dst_pro, indent=2) + "\n"      # KiCad's own layout (2-space, LF, newline at end)
    return out


def read(p):
    return p.read_text(encoding="utf-8") if p.exists() else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="only compare, exit 1 when stale")
    a = ap.parse_args()
    files = wanted()
    stale = sorted(p.name for p, t in files.items() if read(p) != t)
    extra = sorted(p.name for p in DST.glob("*.kicad_sch") if p not in files)
    if a.check:
        if stale or extra:
            print("hw/base_unit_hand schematic differs from hw/base_unit: run python hw/tools/tidy/hand_schematic.py")
            for n in stale:
                print("  stale  ", n)
            for n in extra:
                print("  extra  ", n)
            return 1
        print(f"hw/base_unit_hand schematic is current ({len(files) - 1} sheets)")
        return 0
    sync(files, stale, extra)
    return 0


def sync(files=None, stale=None, extra=None):
    """Write the copy; returns nothing, prints one line."""
    if files is None:
        files = wanted()
        stale = sorted(p.name for p, t in files.items() if read(p) != t)
        extra = sorted(p.name for p in DST.glob("*.kicad_sch") if p not in files)
    for n in extra:
        (DST / n).unlink()
    for p, t in files.items():
        if read(p) != t:
            p.write_text(t, encoding="utf-8", newline="\n")
    print(f"hw/base_unit_hand: {len(stale)} file(s) written, {len(extra)} removed, {len(files) - 1} sheets")


if __name__ == "__main__":
    sys.exit(main())
