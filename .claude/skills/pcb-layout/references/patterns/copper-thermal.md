<!-- Split from the PCB placement and routing rules (MartinLaza, 2026-10-28), Section 5.9. Tags and tiers: ../../SKILL.md. -->

### 5.9 Copper pours, stitching, thermal vias

**Placement rules**
- CU-01 T2 [CITED] Chip and nearby component ground pads contact the pour directly. (Espressif)
- CU-02 T2 [CONVENTION] Keep pours out from under antennas; use keepouts per module datasheet.

**Orientation rules**
- CU-10 T2 [CITED] For 0402-and-smaller passives connected to a pour: symmetric connection (4 equal thermal spokes or a similar-width track >= 0.25 mm long). Never one pad on a pour and the other on a narrow trace. (Eurocircuits; JLCPCB SMT tips)

**Routing rules**
- CU-20 T1 [CITED] Single continuous ground plane; ADI: keep >= 75% intact. (TI; ADI)
- CU-21 T2 [CITED] Thermal relief for pads on pours (solderability) but not for high-current or thermal-pad vias; 4 spokes of 0.254 mm. (NextPCB; JLCPCB)
- CU-22 T2 [CONVENTION] Pour clearance >= 0.25-0.3 mm; min zone width 0.2-0.25 mm; remove islands (KiCad "remove islands: always"); thermal gap/spoke 0.25-0.3 mm, >= 4 spokes; solid for THT high-current and thermal-pad vias.
- CU-23 T2 [CONVENTION] Fill both outer layers on 2-layer boards for copper balance; pour 0.5 mm from edge; solid preferred for rigid boards; hatch only for flex. Warpage/balance numbers: no source [VERIFY].
- CU-24 T2 [CITED] JLC same-net spacing 0.25 mm and hatch 0.25 mm: avoid pour slivers narrower than this.
- CU-25 T2 [CITED] KiCad: set "Minimum thermal relief spoke count" in Board Setup to raise DRC violations; "Allow fillets outside zone outline" off by default; name zones for custom rules; stale fills warned before DRC. (KiCad 9 manual)
- CU-26 T1 [CITED] Do not add a mirrored copper island on the opposite layer of a switch node (breaks ground plane). (TI AN-1229)
- CU-27 T1 [CONVENTION] Stitch vias around board perimeter and pour islands; ~5-10 mm pitch for few-hundred MHz; 2-3 mm for RF (lambda/20 reasoning, [INFERENCE]).

**Via rules (thermal)**
- CU-30 T2 Thermal-via parameters and conflicts: Section 3.6. Rules:
  - Via grid under the pad, directly connected to planes, no thermal relief [CITED TI].
  - Tented/plugged/filled to avoid solder wicking [CITED LCSC; HV860]; wicking risk low at 0.2 mm, moderate at 0.3, high at 0.4 [CITED NextPCB].
  - Windowpane paste coverage 50-75% of the EPAD (65% with standard vias, 70-75% with encroached vias); aperture pitch 1.0-1.5 mm, web 0.2-0.3 mm; void limit 25% (IPC-A-610). [CITED LCSC]
  - Via-in-pad only if filled and capped (JLC 0.15-0.55 mm); otherwise move the via >= 0.25 mm off the pad [CITED].
  - Prefer 0.3 mm vias with tenting or a paste grid [INFERENCE]; 0.2-0.25 mm unverified.
- CU-31 T2 [CONVENTION] Blind/buried vias are not available/economic on 2-4 layer prototype tiers: do not propose them.
- CU-32 T2 [CONVENTION] Teardrops: where trace width is much smaller than the pad (e.g. <= 0.15 mm onto 0.3 mm vias), on THT pads, small annular rings; unneeded on large pads. Geometry numbers: no source [VERIFY].

**Typical mistakes**
- Floating copper islands, slivers < 0.25 mm.
- Unsymmetrical pour connection on 0402 pads (tombstoning).
- Exposed pad with thermal relief spokes; mask over thermal vias.
- Pour under antenna keepout.

**Review checklist**
- [ ] Zones refilled; islands removed; edge setback >= 0.5 mm.
- [ ] Spoke/gap parameters set; solid connection for thermal pads.
- [ ] Stitching at perimeter and reference changes.
- [ ] Both outer layers poured on 2-layer; balance reviewed.
