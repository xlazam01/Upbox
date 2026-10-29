<!-- Split from the PCB placement and routing rules (MartinLaza, 2026-10-28), Section 5.8. Tags and tiers: ../../SKILL.md. -->

### 5.8 High voltage, creepage and clearance (including EL-driver style boost stages)

**Rules**
- HV-01 T0 [CITED] IPC-2221B is a functional-insulation table, not a safety standard. For mains-connected or user-touchable circuits use IEC creepage/clearance (pollution degree, CTI, impulse category). IEC 60664-1, 62368-1, 60950 tables were not retrieved. [VERIFY]
- HV-02 T0 [CITED] IPC-2221B Table 6-1 minimum spacing in mm (peak DC or AC voltage). Secondary reproduction (Philip McGaw; columns corroborated by Altium); values depend on revision (B vs C), coating, altitude. [VERIFY] against the standard or Altium's calculator before quoting.

| V | B1 internal | B2 ext uncoated < 3050 m | B3 ext uncoated > 3050 m | B4 ext permanent polymer coating | A5 ext conformal coat | A6 comp. lead uncoated | A7 comp. lead coated |
|---|---|---|---|---|---|---|---|
| 0-15 | 0.05 | 0.1 | 0.1 | 0.05 | 0.13 | 0.13 | 0.13 |
| 16-30 | 0.05 | 0.1 | 0.1 | 0.05 | 0.13 | 0.25 | 0.13 |
| 31-50 | 0.1 | 0.6 | 0.6 | 0.13 | 0.13 | 0.4 | 0.13 |
| 51-100 | 0.1 | 0.6 | 1.5 | 0.13 | 0.13 | 0.5 | 0.13 |
| 101-150 | 0.2 | 0.6 | 3.2 | 0.4 | 0.4 | 0.8 | 0.4 |
| 151-170 | 0.2 | 1.25 | 3.2 | 0.4 | 0.4 | 0.8 | 0.4 |
| 171-250 | 0.2 | 1.25 | 6.4 | 0.4 | 0.4 | 0.8 | 0.4 |
| 251-300 | 0.2 | 2.5 | 12.5 | 0.4 | 0.4 | 0.8 | 0.8 |
| 301-500 | 0.25 | 2.5 | 12.5 | 0.8 | 0.8 | 1.5 | 0.8 |
| > 500 | V*0.0025 | V*0.005 | V*0.025 | V*0.00305 | V*0.00305 | V*0.00305 | V*0.00305 |

- HV-03 T0 [CITED] B4 = permanent polymer coating in Rev B, solder mask in Rev C (Rev C renumbers). Conformal coating reduces spacing only when permanent and qualified. (Philip McGaw; Altium)
- HV-04 T0 [CITED] IPC-9592B (power conversion): < 15 V 0.13 mm; 15 to < 30 V 0.25 mm; 30 to < 100 V 0.1 + 0.01*Vpk mm; >= 100 V 0.6 + 0.005*Vpk mm. Creepage per IPC-2221B depends on RMS working voltage, pollution degree 1-3, material group (CTI per IEC 60112). (Altium)
- HV-05 T0 [CITED] BS EN 60335-1 creepage, functional insulation, pollution degree 2 (mm; Group I / II / IIIa-IIIb): 50 V 0.56/0.8/1.1; 125 V 0.71/1.0/1.4; 250 V 1.0/1.4/2.0; 400 V 1.6/2.2/3.2; 500 V 2.0/2.8/4.0. Standard FR4 is Group IIIa (CTI 175-400). Pollution degree 3 clearance 0.8 mm; PCB track clearance 0.2 mm at PD1/PD2. This is an appliance standard (IEC 60335-1), not 60664-1: do not present as such. (Philip McGaw)
- HV-06 T0 [CITED] Clearance vs rated impulse voltage (60335-1 Table 16): 330/500/800/1500 V 0.5 mm; 2500 V 1.5 mm; 4000 V 3.0 mm; 6000 V 5.5 mm; 8000 V 8.0 mm; 10000 V 11.0 mm. (Philip McGaw)
- HV-07 T0 [CITED] KiCad rule example: HV class clearance 2.0 mm. Example only. (KiCad mirror)
- HV-08 T0 [INFERENCE] EL output ~+-110 V (110 V peak, 220 Vpp): IPC row 101-150 V, B2 = 0.6 mm minimum. Practical hobby practice: 2-3 mm between HV pads/traces and LV logic or touchable pads. Reasoning from the table, not a sourced rule.

**EL driver (Microchip HV860)**
- HV-10 T1 [CITED] 12-lead 3x3 mm WQFN, 0.5 mm pitch, exposed pad; no layout section in the datasheet; thermal vias filled or tented to avoid solder loss. (HV860 datasheet)
- HV-11 T1 [CITED] Output ~+-110 V across VA/VB; VCS typically 110 V (90-120); VDD 2.5-4.5 V (abs max 6 V); 220 uH inductor (~5.5 ohm DCR); CS cap ~3.3 nF rated 200 V; diode >= 200 V; switching 40-200 kHz; EL frequency 150-500 Hz; lamp 0-20 nF (~5 in2); REL 2 Mohm, RSW 1 Mohm, RREG 3.3 Mohm (from figures, inferred by the fetch); PWM dimming 20-100 kHz. VREG 60 pF internal: RREG*60 pF ~ 1/12 of EL period reduces audible noise. (HV860 datasheet)
- HV-12 T1 [INFERENCE] HV nodes: VA/VB, CS, LX and the 200 V diode. Keep the FB divider's HV megohm leg away from other copper; keep other HV copper off the IC's LV side; consider cleaning and coating (HV860 pins are 0.5 mm pitch, below 0.6 mm; the chip is designed for it).
- HV-13 T2 [CONVENTION] Place the EL inductor and switch node away from sensors and the antenna.

**Placement rules (HV)**
- HV-20 T0 [CONVENTION] HV region on one side of the board with a clear boundary; connectors for HV output on the edge; LV logic and touchable pads outside HV clearance.
- HV-21 T0 [CONVENTION] Silkscreen HV warning; keep solder mask from being counted as insulation (mask is not credited unless the table column says so).

**Orientation rules (HV)**
- HV-30 T3 [CONVENTION] Orient HV components so HV pads face away from LV neighbors; no HV pad adjacent to an LV pad within the clearance.

**Routing rules (HV)**
- HV-40 T0 [CONVENTION] Round pads and traces, no acute corners; in each HV net rule set class HV with clearance from HV-02..HV-08 (KiCad netclass + custom rule HV-07 style) [CITED example, VERIFY syntax].
- HV-41 T0 [CONVENTION] Mill slots (~1 mm width) between HV and LV where creepage is short. Slots add creepage path; clearance unaffected. IEC 60664-1 min slot width 1 mm (PD2) recalled from memory [VERIFY]. JLC non-plated slot width >= 1.0 mm (Section 3.1).
- HV-42 T0 [CITED] JLC: plated slots width >= 0.5 mm 2-layer; rectangular holes need rounded corners.

**Via rules (HV)**
- HV-50 T0 [CONVENTION] Do not place HV-net vias within clearance of LV copper on any layer, including inner planes; inner-layer clearance applies in the same way [INFERENCE].

**Safety**
- HV-60 T0 [INFERENCE] 110 V peak EL circuit fed from battery/3.3 V/5 V has low available current. Anything mains-powered needs IEC-class spacing and a certified isolated module. Judgment, not a source.

**Typical mistakes**
- Using mask as insulation; 0.2 mm clearance because "DRC passes".
- HV trace passing under or beside LV pins on the same layer.
- HV diode and inductor close to the sensor or antenna.
- Missing slot; flux residue between HV pads.

**Review checklist**
- [ ] Working voltage (peak/RMS) stated; applicable table chosen with source and revision.
- [ ] Netclass clearances loaded; DRC with the HV rule run.
- [ ] Creepage path checked across slots, edges, connectors manually (DRC may not).
- [ ] HV warning silk; cleaning/coating decision.
