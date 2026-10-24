"""SKiDL spike: UpBox Power Output block (issue #18).

Run: venv/Scripts/python build.py   (writes out/ with .kicad_sch files + netlist)
"""
import os
import sys

KC = "C:/Program Files/KiCad/10.0"
for v in ("KICAD_SYMBOL_DIR", "KICAD6_SYMBOL_DIR", "KICAD7_SYMBOL_DIR",
          "KICAD8_SYMBOL_DIR", "KICAD9_SYMBOL_DIR", "KICAD10_SYMBOL_DIR"):
    os.environ[v] = KC + "/share/kicad/symbols"

from skidl import *  # noqa: E402

set_default_tool(KICAD10)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")

VIN = Net("+12V_IN")   # system-wide nets, shared across sheets
GND = Net("GND")
VIN.drive = POWER
GND.drive = POWER


def R(ref, val, lcsc="TBD"):
    return Part("Device", "R", ref=ref, value=val,
                footprint="Resistor_SMD:R_0402_1005Metric", fields={"LCSC": lcsc})


def C(ref, val, pkg="0402", lcsc="TBD"):
    fp = {"0402": "C_0402_1005Metric", "0805": "C_0805_2012Metric"}[pkg]
    return Part("Device", "C", ref=ref, value=val,
                footprint="Capacitor_SMD:" + fp, fields={"LCSC": lcsc})


@subcircuit
def power_output(inp, den, sense, out):
    """One BTS7008-1EPP channel (DS Rev 1.11 Fig 37 p50, Table 22 p51)."""
    u1 = Part("Power_Management", "BTS7004-1EPP", ref="U1", value="BTS7008-1EPP",
              footprint="Package_SO:Infineon_PG-TSDSO-14-22",
              fields={"MPN": "BTS7008-1EPP", "LCSC": "C534828"})
    rin, rden = R("RIN", "4.7k", "C25900"), R("RDEN", "4.7k", "C25900")
    ris, rsense, radc = R("RIS_PROT", "4.7k", "C25900"), R("RSENSE", "1.2k", "C25862"), R("RADC", "4.7k", "C25900")
    dz1 = Part("Device", "D_Zener", ref="DZ1", value="3.6V",
               footprint="Diode_SMD:D_SOD-523", fields={"LCSC": "C8056"})
    csense = C("CSENSE", "220pF", lcsc="C1603")
    cvs = C("CVS", "100nF 50V X7R", "0805", "C28323")
    cvsgnd = C("CVSGND", "47nF 50V", "0805", "C1779")
    rgnd = R("RGND", "47R", "C25103")
    cout = C("COUT", "10nF 50V", "0805", "C1710")
    rpd = R("RPD", "47k", "C25792")

    is_f, gnd_u = Net("IS_F"), Net("GND_U")
    u1_in, u1_den, u1_is = Net("U1_IN"), Net("U1_DEN"), Net("U1_IS")

    inp += rin[1]; rin[2] += u1["IN"]
    den += rden[1]; rden[2] += u1["DEN"]
    u1["IS"] += ris[1]; ris[2] += is_f
    is_f += rsense[1], dz1["K"], csense[1], radc[1]
    for p in (rsense[2], dz1["A"], csense[2]):
        p += GND
    radc[2] += sense
    vin = VIN
    vin += u1[15], cvs[1], cvsgnd[1]
    cvs[2] += GND; cvsgnd[2] += GND
    u1["GND"] += rgnd[1]; rgnd[2] += GND
    out += u1[8, 9, 10, 12, 13, 14], cout[1], rpd[1]
    cout[2] += GND; rpd[2] += GND
    u1[5, 6, 7, 11] += NC


def conn(ref, n, fp):
    return Part("Connector_Generic", f"Conn_01x{n:02d}", ref=ref, footprint=fp,
                fields={"LCSC": "TBD"})


MF = "Connector_Molex:Molex_Micro-Fit_3.0_43650-0200_1x02_P3.00mm_Vertical"
j1 = conn("J1", 2, MF)
j2 = conn("J2", 2, MF)
j3 = conn("J3", 2, MF)
j4 = conn("J4", 7, "Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical")

po1_in, po1_den, po1_sense, po1_out = (Net(n) for n in ("PO1_IN", "PO1_DEN", "PO1_SENSE", "PO1_OUT"))
po2_in, po2_den, po2_sense, po2_out = (Net(n) for n in ("PO2_IN", "PO2_DEN", "PO2_SENSE", "PO2_OUT"))

j3[1] += VIN; j3[2] += GND
j4[1] += po1_in; j4[2] += po1_den; j4[3] += po1_sense
j4[4] += po2_in; j4[5] += po2_den; j4[6] += po2_sense; j4[7] += GND
j1[1] += po1_out; j1[2] += GND
j2[1] += po2_out; j2[2] += GND

po1_in_l, po1_den_l = po1_in, po1_den
# Instance names Power_Output_1/2: the subcircuit "name" is the function name, the
# per-call suffix is added by SKiDL; see EVALUATION.md.
power_output(po1_in, po1_den, po1_sense, po1_out)
power_output(po2_in, po2_den, po2_sense, po2_out)

if __name__ == "__main__":
    ERC()
    generate_netlist(file_=os.path.join(OUT, "upbox_spike.net"))
    generate_schematic(filepath=OUT, top_name="upbox_spike", title="UpBox spike", retries=20, auto_stub=True)
    print("done")
