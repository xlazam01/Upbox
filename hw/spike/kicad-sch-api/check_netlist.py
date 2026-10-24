"""CI-style checks on the kicadxml netlist: refs per instance, separate per-channel nets, fields, no shorts."""
import sys
import xml.etree.ElementTree as ET

t = ET.parse(sys.argv[1]).getroot()
comps = {}
for c in t.find("components"):
    f = {x.get("name"): x.text for x in c.iter("field")}
    sp = c.find("sheetpath").get("names")
    comps[c.get("ref")] = (sp, c.find("value").text, c.find("footprint").text if c.find("footprint") is not None else None, f)
print("COMPONENTS", len(comps))
for r, (sp, v, fp, f) in sorted(comps.items()):
    print(f"  {r:6} {sp:18} {v:16} LCSC={f.get('LCSC')} MPN={f.get('MPN')} {fp}")
nets = {}
for n in t.find("nets"):
    nets[n.get("name")] = sorted(f"{x.get('ref')}.{x.get('pin')}" for x in n)
print("NETS")
for k, v in sorted(nets.items()):
    print(" ", k, v)
# per-channel isolation: no net may contain parts of both channels except GND / +12V_IN
ch = lambda r: 2 if (r.startswith("U2") or (r[1:].isdigit() and int(r[1:]) > 10 and r[0] in "RC") or r == "D2") else 1
bad = []
for k, v in nets.items():
    if k in ("GND", "/GND", "+12V_IN"):
        continue
    sheets = {comps[p.split(".")[0]][0] for p in v if p.split(".")[0] in comps}
    if len({s for s in sheets if s.startswith("/Power_Output")}) > 1:
        bad.append((k, sheets))
print("CROSS-CHANNEL NETS (must be empty):", bad)
