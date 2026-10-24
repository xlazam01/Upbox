"""Generate atopile atomic-part folders (parts/<id>/) from the KiCad 10 standard library.

atopile's hosted part API (components.atopileapi.com) does not resolve, so the
parts are declared by hand: footprint + symbol copied from the KiCad stdlib,
LCSC number attached with the `has_part_picked` trait.
"""
import re
import shutil
from pathlib import Path

K = Path("C:/Program Files/KiCad/10.0/share/kicad")
SYM = K / "symbols"
FP = K / "footprints"
OUT = Path(__file__).parent / "parts"

# id, prefix, symbol file, footprint file, mfr, mpn, lcsc, [(signal, pin)]
R2 = [("p1", "1"), ("p2", "2")]
D2 = [("k", "1"), ("a", "2")]
parts = [
    ("R_4k7_0402", "R", SYM / "Device.kicad_symdir/R.kicad_sym", FP / "Resistor_SMD.pretty/R_0402_1005Metric.kicad_mod", "UNI-ROYAL", "0402WGF4701TCE", "C25900", R2),
    ("R_1k2_0402", "R", SYM / "Device.kicad_symdir/R.kicad_sym", FP / "Resistor_SMD.pretty/R_0402_1005Metric.kicad_mod", "UNI-ROYAL", "0402WGF1201TCE", "C25862", R2),
    ("R_47_0402", "R", SYM / "Device.kicad_symdir/R.kicad_sym", FP / "Resistor_SMD.pretty/R_0402_1005Metric.kicad_mod", "UNI-ROYAL", "0402WGF470JTCE", "TBD", R2),
    ("R_47k_0402", "R", SYM / "Device.kicad_symdir/R.kicad_sym", FP / "Resistor_SMD.pretty/R_0402_1005Metric.kicad_mod", "UNI-ROYAL", "0402WGF4702TCE", "C25792", R2),
    ("C_220p_0402", "C", SYM / "Device.kicad_symdir/C.kicad_sym", FP / "Capacitor_SMD.pretty/C_0402_1005Metric.kicad_mod", "Samsung", "CL05C221JB5NNNC", "TBD", R2),
    ("C_100n_50V_0805", "C", SYM / "Device.kicad_symdir/C.kicad_sym", FP / "Capacitor_SMD.pretty/C_0805_2012Metric.kicad_mod", "Samsung", "CL21B104KBCNNNC", "C49678", R2),
    ("C_47n_50V_0805", "C", SYM / "Device.kicad_symdir/C.kicad_sym", FP / "Capacitor_SMD.pretty/C_0805_2012Metric.kicad_mod", "Samsung", "CL21B473KBFNNNE", "TBD", R2),
    ("C_10n_50V_0805", "C", SYM / "Device.kicad_symdir/C.kicad_sym", FP / "Capacitor_SMD.pretty/C_0805_2012Metric.kicad_mod", "Samsung", "CL21B103KBANNNC", "C1710", R2),
    ("DZ_3V6_SOD323", "D", SYM / "Device.kicad_symdir/D_Zener.kicad_sym", FP / "Diode_SMD.pretty/D_SOD-323.kicad_mod", "ST", "BZX384-C3V6", "TBD", D2),
    ("BTS7008_1EPP", "U", SYM / "Power_Management.kicad_symdir/BTS7004-1EPP.kicad_sym", FP / "Package_SO.pretty/Infineon_PG-TSDSO-14-22.kicad_mod", "Infineon", "BTS7008-1EPP", "C534828",
     [("GND", "1"), ("IN", "2"), ("DEN", "3"), ("IS", "4"), ("OUT", "8"), ("VS", "15")]),
    ("MicroFit_1x02", "J", SYM / "Connector_Generic.kicad_symdir/Conn_01x02.kicad_sym", FP / "Connector_Molex.pretty/Molex_Micro-Fit_3.0_43650-0200_1x02_P3.00mm_Horizontal.kicad_mod", "Molex", "43650-0200", "TBD", [("p1", "1"), ("p2", "2")]),
    ("Hdr_1x02", "J", SYM / "Connector_Generic.kicad_symdir/Conn_01x02.kicad_sym", FP / "Connector_PinHeader_2.54mm.pretty/PinHeader_1x02_P2.54mm_Vertical.kicad_mod", "Generic", "PinHeader_1x02", "TBD", [("p1", "1"), ("p2", "2")]),
    ("Hdr_1x07", "J", SYM / "Connector_Generic.kicad_symdir/Conn_01x07.kicad_sym", FP / "Connector_PinHeader_2.54mm.pretty/PinHeader_1x07_P2.54mm_Vertical.kicad_mod", "Generic", "PinHeader_1x07", "TBD", [(f"p{i}", str(i)) for i in range(1, 8)]),
]

# BTS7008 has 15 pins; unused pins must still be declared so the footprint pads map.
BTS_NC = ["5", "6", "7", "11"]
BTS_OUT_EXTRA = ["9", "10", "12", "13", "14"]

if OUT.exists():
    shutil.rmtree(OUT)
for ident, prefix, sym, fp, mfr, mpn, lcsc, pins in parts:
    d = OUT / ident
    d.mkdir(parents=True)
    symtxt = sym.read_text(encoding="utf-8")
    symname = re.search(r'\(symbol "([^"]+)"', symtxt).group(1)
    if ident == "BTS7008_1EPP":  # SCH-PRT-01 option 2: rename the 7004 symbol
        symtxt = symtxt.replace("BTS7004-1EPP", "BTS7008-1EPP")
        symname = "BTS7008-1EPP"
    (d / f"{symname}.kicad_sym").write_text(symtxt, encoding="utf-8")
    shutil.copy(fp, d / fp.name)
    lines = [
        "#pragma experiment(\"TRAITS\")",
        "import is_atomic_part",
        "import has_part_picked",
        "import has_designator_prefix",
        "",
        f"component {ident}_package:",
        f'    trait is_atomic_part<manufacturer="{mfr}", partnumber="{mpn}", footprint="{fp.name}", symbol="{symname}.kicad_sym">',
    ]
    if True:  # designators are only assigned to parts that carry has_part_picked
        lines.append(f'    trait has_part_picked::by_supplier<supplier_id="lcsc", supplier_partno="{lcsc}", manufacturer="{mfr}", partno="{mpn}">')
    lines.append(f'    trait has_designator_prefix<prefix="{prefix}">')
    for sig, pin in pins:
        lines.append(f"    signal {sig} ~ pin {pin}")
    if ident == "BTS7008_1EPP":
        for p in BTS_NC:
            lines.append(f"    pin {p}")
        # EP / pin 15 = VS; OUT pins 8-10,12-14 are one net
        for p in BTS_OUT_EXTRA:
            lines.append(f"    OUT ~ pin {p}")
    (d / f"{ident}.ato").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("generated", len(parts), "parts")
