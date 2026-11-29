"""Copy value-only schematic changes onto the hand-routed board (run with KiCad's python).

  python sync_values.py NETLIST.xml BOARD [--dry]

NETLIST.xml is `kicad-cli sch export netlist --format kicadxml` of hw/base_unit/base_unit.kicad_sch. For every
footprint whose reference is in the netlist, the Value and the LCSC / MPN fields are set to the schematic's.
Nothing else is touched: a part whose footprint differs from the netlist's is reported and left alone (that is
a layout change, not a value change). The board is saved into a temp folder and copied back only after the save
(a save beside BOARD under another name would leave a stray project file there).
"""
import os
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET

import pcbnew

FIELDS = ("LCSC", "MPN")


def main(netlist, path, dry):
    sch = {}
    for c in ET.parse(netlist).getroot().find("components"):
        fields = {f.get("name"): (f.text or "") for f in c.iter("field")}
        sch[c.get("ref")] = (c.findtext("value") or "", (c.findtext("footprint") or "").split(":")[-1], fields)
    board = pcbnew.LoadBoard(path)
    changed = 0
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if ref not in sch:
            continue
        value, fpname, fields = sch[ref]
        if str(fp.GetFPID().GetLibItemName()) != fpname:
            print(f"  {ref}: footprint differs ({fp.GetFPID().GetLibItemName()} vs {fpname}), left alone")
            continue
        if fp.GetValue() != value:
            print(f"  {ref}: value {fp.GetValue()} -> {value}")
            fp.SetValue(value)
            changed += 1
        for name in FIELDS:
            if name in fields and fp.HasField(name) and fp.GetFieldText(name) != fields[name]:
                print(f"  {ref}: {name} {fp.GetFieldText(name)} -> {fields[name]}")
                fp.SetField(name, fields[name])
                changed += 1
    print(f"{changed} field(s) changed")
    if changed and not dry:
        with tempfile.TemporaryDirectory() as work:
            tmp = os.path.join(work, os.path.basename(path))
            pcbnew.SaveBoard(tmp, board)
            shutil.copyfile(tmp, path)
        print("saved", path)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], "--dry" in sys.argv)
