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
- CU-27 T1 [INFERENCE] Stitch outer GND pours to L2 at 5.5 mm pitch (decided 2026-10-30; lambda/20 ~ 1.4 GHz at er,eff 3.5), plus an edge row inside each outer GND pour within ~1 mm of its edge. Spines keep their own 3 mm pitch. No vendor note for the lambda rule was found. (docs/research/copper-polish.md S1, S2)

**Via rules (thermal)**
- CU-30 T2 Thermal-via parameters and conflicts: Section 3.6. Rules:
  - Via grid under the pad, directly connected to planes, no thermal relief [CITED TI].
  - Tented/plugged/filled to avoid solder wicking [CITED LCSC; HV860]; wicking risk low at 0.2 mm, moderate at 0.3, high at 0.4 [CITED NextPCB].
  - Windowpane paste coverage 50-75% of the EPAD (65% with standard vias, 70-75% with encroached vias); aperture pitch 1.0-1.5 mm, web 0.2-0.3 mm; void limit 25% (IPC-A-610). [CITED LCSC]
  - Via-in-pad only if filled and capped (JLC 0.15-0.55 mm); otherwise move the via >= 0.25 mm off the pad [CITED].
  - Prefer 0.3 mm vias with tenting or a paste grid [INFERENCE]; 0.2-0.25 mm unverified.
  - Base Unit exception (decided 2026-10-30): exposed-pad thermal vias stay open (untented) at 0.3 mm drill, which TI SLMA002H §2.4 finds acceptable for wicking (<= 0.33 mm, 1 oz). Paste windows miss the vias. The TI notes conflict on covering (C18).
  - Count: barrel copper ~1 % of the land area (TI SLMA002H); with 0.3 mm / 18 um barrels N ~ 0.56 x land area in mm2 (a 9.6 mm2 QFN pad: 6, so 3 x 3) [CITED + INFERENCE].
- CU-31 T2 [CONVENTION] Blind/buried vias are not available/economic on 2-4 layer prototype tiers: do not propose them.
- CU-32 T2 [CITED] Teardrops on every track-to-via and track-to-pad joint where the track is < 90 % of the pad's smaller size: KiCad 10 defaults, best length 50 % (max 1.0 mm), best width 100 % (max 2.0 mm), straight edges, none on pads in a zone of their own net. They are zones: refill after adding. (KiCad 10 manual; teardrop_parameters.h @ 10.0)

**Copper polish (after routing)**: pictures in `docs/research/img/copper-polish/` (Fig. 1-6), sources and arithmetic in `docs/research/copper-polish.md`.
- CU-40 T2 [INFERENCE] Pour for plane nets, nets > ~2 A where an IPC-width track won't fit, heat spreading, and many same-net pads in one area; a track for point-to-point connections and every signal. (P1)
- CU-41 T1 [INFERENCE] No pour section on a carrier net narrower than its carrier width: move the obstacle (via the foreign track down before the pour), else replace the neck with a track sized for the current. A GND neck < 0.5 mm with copper beyond it gets a stitching via beyond it. (P2)
- CU-42 T2 [CITED] Zone minimum width 0.2 mm (pcbgen; KiCad default 0.25); no strip narrower survives the fill. `min_connection` 0.15 mm turns on DRC `connection_width` for the rest. (P3, K1, K3)
- CU-43 T2 [INFERENCE] No pour corner < 45 degrees; tracks at 0/45/90 keep pour edges at 45/135. KiCad flags wedges < 20 degrees with a base > 0.08 mm as `copper_sliver` (advanced config, not Board Setup) [CITED]. (P4, K2)
- CU-44 T2 [CITED] Island removal Always, set explicitly on every zone (KiCad default Always, 10 mm2). (P5, K6)
- CU-45 T3 [CONVENTION] Drawn pour outlines take ~0.5 mm fillets at their corners (decided 2026-10-30); the same net-class gap all round, no zone-local clearance (#201). (P6, K7)
- CU-46 T1 [INFERENCE] A pour ends outside a fine-pitch pin row; a pad-width track leaves the pin straight out past the toe before widening. Use per-pad connection overrides, not a lower zone clearance. (P7)
- CU-47 T1 [CITED] Solid connection for every current pad (12 V spine, switch and connector pins, exposed pads, FET tabs, their vias): 4 x 0.25 mm spokes on 1 oz carry ~2.4 A at 10 K [INFERENCE]. 12 V input THT pins solid, preheat when hand soldering (decided). (R1, R3; TI SLMA004B)
- CU-48 T2 [CITED] Small passives and signal pins in a pour: thermal relief, same on both pads, spokes >= 0.2 mm, gap >= 0.2 mm, at least 2 spokes. (R2; Eurocircuits)
- CU-49 T2 [INFERENCE] An outer pour finger longer than the 5.5 mm stitch pitch gets a via at its free end and one per pitch; a finger that can't take one is listed for review, not deleted (decided). (S3)

**Typical mistakes**
- Floating copper islands, slivers < 0.25 mm, necks narrower than the carrier width, unstitched pour fingers.
- Unsymmetrical pour connection on 0402 pads (tombstoning).
- Exposed pad with thermal relief spokes; mask over thermal vias.
- Pour under antenna keepout.

**Review checklist**
- [ ] Zones refilled; islands removed; edge setback >= 0.5 mm.
- [ ] Spoke/gap parameters set; solid connection for thermal pads.
- [ ] Stitching at perimeter and reference changes; fingers > 5.5 mm stitched.
- [ ] Teardrops added and refilled; no `copper_sliver` or `connection_width` violations.
- [ ] Both outer layers poured on 2-layer; balance reviewed.
