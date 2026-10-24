"""UpBox spike: Power Output channel x2 in circuit-synth."""
from circuit_synth import Component, Net, circuit

R = "Device:R"
C = "Device:C"
R04 = "Resistor_SMD:R_0402_1005Metric"
C04 = "Capacitor_SMD:C_0402_1005Metric"
C08 = "Capacitor_SMD:C_0805_2012Metric"
BTS = "Power_Management:BTS7004-1EPP"  # symbol reused; renamed only in value/MPN


def r(val, fp, lcsc, mpn="TBD"):
    return Component(symbol=R, ref="R", value=val, footprint=fp, LCSC=lcsc, MPN=mpn)


def cap(val, fp, lcsc, mpn="TBD"):
    return Component(symbol=C, ref="C", value=val, footprint=fp, LCSC=lcsc, MPN=mpn)


@circuit(name="power_output")
def power_output(IN, DEN, SENSE, OUT, V12, GND):
    u1 = Component(symbol=BTS, ref="U", value="BTS7008-1EPP",
                   footprint="Package_SO:Infineon_PG-TSDSO-14-32",
                   MPN="BTS7008-1EPP", LCSC="C534828")
    rin = r("4.7k", R04, "TBD")
    rden = r("4.7k", R04, "TBD")
    ris = r("4.7k", R04, "TBD")
    rsense = r("1.2k", R04, "TBD")
    radc = r("4.7k", R04, "TBD")
    rgnd = r("47", R04, "TBD")
    rpd = r("47k", R04, "TBD")
    dz1 = Component(symbol="Device:D_Zener", ref="D", value="3.6V",
                    footprint="Diode_SMD:D_SOD-323", LCSC="TBD", MPN="TBD")
    csense = cap("220p", C04, "TBD")
    cvs = cap("100n 50V X7R", C08, "TBD")
    cvsgnd = cap("47n 50V", C08, "TBD")
    cout = cap("10n 50V", C08, "TBD")
    is_f = Net("IS_F")
    is_raw = Net("IS_RAW")
    gnd_u = Net("GND_U")
    in_u = Net("IN_U")
    den_u = Net("DEN_U")
    rin[1] += IN
    rin[2] += in_u
    u1[2] += in_u
    rden[1] += DEN
    rden[2] += den_u
    u1[3] += den_u
    u1[4] += is_raw
    ris[1] += is_raw
    ris[2] += is_f
    rsense[1] += is_f
    rsense[2] += GND
    dz1[1] += GND
    dz1[2] += is_f
    csense[1] += is_f
    csense[2] += GND
    radc[1] += is_f
    radc[2] += SENSE
    u1[15] += V12
    cvs[1] += V12
    cvs[2] += GND
    cvsgnd[1] += V12
    cvsgnd[2] += GND
    u1[1] += gnd_u
    rgnd[1] += gnd_u
    rgnd[2] += GND
    for p in (8, 9, 10, 12, 13, 14):
        u1[p] += OUT
    cout[1] += OUT
    cout[2] += GND
    rpd[1] += OUT
    rpd[2] += GND


@circuit(name="upbox_spike")
def top():
    v12, gnd = Net("+12V_IN"), Net("GND")
    names = ("PO1_IN", "PO1_DEN", "PO1_SENSE", "PO2_IN", "PO2_DEN", "PO2_SENSE")
    pins = {n: Net(n) for n in names}
    po1_out, po2_out = Net("PO1_OUT"), Net("PO2_OUT")
    fp2 = "Connector_Molex:Molex_Micro-Fit_3.0_43650-0200_1x02_P3.00mm_Vertical"

    def J(sym, fp):
        return Component(symbol=sym, ref="J", footprint=fp, LCSC="TBD", MPN="TBD")

    j1 = J("Connector_Generic:Conn_01x02", fp2)
    j2 = J("Connector_Generic:Conn_01x02", fp2)
    j3 = J("Connector_Generic:Conn_01x02", fp2)
    j4 = J("Connector_Generic:Conn_01x07",
           "Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical")
    j1[1] += po1_out
    j1[2] += gnd
    j2[1] += po2_out
    j2[2] += gnd
    j3[1] += v12
    j3[2] += gnd
    for i, n in enumerate(names, 1):
        j4[i] += pins[n]
    j4[7] += gnd
    power_output(pins["PO1_IN"], pins["PO1_DEN"], pins["PO1_SENSE"], po1_out, v12, gnd)
    power_output(pins["PO2_IN"], pins["PO2_DEN"], pins["PO2_SENSE"], po2_out, v12, gnd)


if __name__ == "__main__":
    c = top()
    print(c.generate_kicad_project("upbox_spike", generate_pcb=False, force_regenerate=True))
