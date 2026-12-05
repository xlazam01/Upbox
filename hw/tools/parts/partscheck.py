"""SCH-PRT-02 / ADR 0005 against hw/parts.toml: every part in a KiCad netlist names an approved LCSC part, with
the matching MPN and a footprint of the approved package. Prints the setup-fee parts of the board: Extended
only, since Basic and Preferred pay no fee, and DNP parts are not assembled.

    python hw/tools/parts/partscheck.py <netlist.xml> [...]

Exit code 1 on any violation. The netlist is `kicad-cli sch export netlist --format kicadxml`."""
import pathlib
import sys
import tomllib
import xml.etree.ElementTree as ET

PARTS_FILE = pathlib.Path(__file__).resolve().parents[2] / "parts.toml"


def load_parts(path=PARTS_FILE):
    with open(path, "rb") as f:
        return tomllib.load(f)["parts"]


def check(netlist, parts):
    """Returns (violations, fee_parts) for one netlist file."""
    bad, fee = [], set()
    for c in ET.parse(netlist).getroot().find("components"):
        ref = c.get("ref")
        if ref.startswith("#") or any(q.get("name") == "exclude_from_bom" for q in c.iter("property")):
            continue  # power symbols, and board copper with no BOM line (test pads, #175)
        fields = {f.get("name"): (f.text or "") for f in c.iter("field")}
        fp = c.findtext("footprint") or ""
        lcsc = fields.get("LCSC", "")
        p = parts.get(lcsc)
        if p is None:
            bad.append(f"{ref}: LCSC '{lcsc}' is not in parts.toml")
            continue
        if fields.get("MPN") != p["mpn"]:
            bad.append(f"{ref}: MPN '{fields.get('MPN')}' does not match {lcsc} ({p['mpn']})")
        if p["package"] not in fp:
            bad.append(f"{ref}: footprint '{fp}' is not package {p['package']} of {lcsc}")
        dnp = any(q.get("name") == "dnp" for q in c.iter("property"))  # footprint only: not assembled, no fee
        if p["class"] == "extended" and not dnp:  # Basic and Preferred pay no setup fee
            fee.add(lcsc)
    return bad, fee


def main(argv):
    parts = load_parts()
    failed = False
    for n in argv:
        bad, fee = check(n, parts)
        for b in bad:
            print(f"SCH-PRT-02  {n}  {b}")
        print(f"{n}: {len(bad)} violation(s); setup-fee parts: {', '.join(sorted(fee)) or 'none'}")
        failed |= bool(bad)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
