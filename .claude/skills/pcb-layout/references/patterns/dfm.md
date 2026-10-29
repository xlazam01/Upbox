<!-- Split from the PCB placement and routing rules (MartinLaza, 2026-10-28), Section 5.10. Tags and tiers: ../../SKILL.md. -->

### 5.10 DFM/DFA for JLCPCB

**Placement rules**
- DFM-01 T2 [CITED] Fiducials 3-4 per board, 1.0 mm dot, 2.0 mm mask opening, >= 3.35 mm from edge; local pair diagonal for fine-pitch QFP/BGA; both sides if double-sided. (Section 3.2)
- DFM-02 T2 [CITED] 5 mm process edges or rails; boards < 70x70 mm get rails; tooling holes per Section 3.2.
- DFM-03 T2 [CITED] Active parts >= 3 mm from board edge (default); MLCC/BGA/crystal >= 3-5 mm from V-groove. See edge conflict in Section 3.2 [VERIFY].
- DFM-04 T2 [CITED] Spacing: Section 3.2 (passives 0.5 mm, ICs 1 mm; hand 1-2 mm).
- DFM-05 T2 [CITED] Test points: Section 3.3.
- DFM-06 T2 [CITED] 0402 and smaller: tombstoning risk; hand-solder min 0603.
- DFM-07 T2 [INFERENCE] Local fiducials only for 0.5 mm-pitch QFP/BGA.
- DFM-08 T2 [CONVENTION] ENIG for fine pitch (<= 0.5 mm QFN/QFP, BGA, flat pads); HASL ok for >= 0.65 mm pitch.
- DFM-09 T2 [CONVENTION] Mounting holes NPTH with copper keepout (Section 3.4).
- DFM-10 T2 [VERIFY] JLC extended-part fee (per unique part) is common practitioner knowledge, not verified; check the parts library page.

**Orientation rules**
- DFM-20 T2 [CITED] Pin-1 dot on ICs; diode cathode bar; tantalum anode bar. BOM, CPL and silkscreen agree; JLC C-code part numbers get priority.
- DFM-21 T2 [CITED] KiCad and JLC use different rotation/pin-1 conventions in CPL: fix after DFM preview or use plugins (Fabrication Toolkit, kicad-jlcpcb-tools); Y negative in the KiCad pos file is normal; set aux origin at board bottom-left.
- DFM-22 T2 [CITED] Both pads of 2-terminal passives identical; U-shape/home-plate stencil apertures for 0402/0201.

**Routing rules**
- DFM-30 T2 [CITED] Tombstoning (Eurocircuits): one track per pad, same width on both pads, uniform width >= 0.25 mm from pad edge before widening; connection to copper areas via similar-width track >= 0.25 mm long; hole/via edge >= 0.25 mm from pad edge; no mask/legend over track between pads (critical for 0603); pad dimensions per IPC standard (oversized pads increase risk).
- DFM-31 T2 [CITED] Trace on asymmetric pads of 0805-and-smaller no wider than 0.3 mm. (NextPCB)
- DFM-32 T2 [CITED] Mask overlap >= 0.076 mm per side on SMD pads; silk 0.1-0.2 mm off exposed pads.
- DFM-33 T3 [CITED] Silkscreen: line >= 0.15 mm, text >= 1.0 mm high, 1:6 ratio, pad-to-silk 0.15 mm.

**Via rules**
- DFM-40 T2 [CITED] Via-in-pad: keep vias off pads with a short trace or use filled-and-capped vias. (JLCPCB SMT tips)
- DFM-41 T2 [VERIFY] Whether JLC tents vias by default and how to specify tenting vs plugging in the order form.

**Typical mistakes**
- CPL rotation errors; mismatched pin-1 in footprint vs library.
- Fiducials missing or too close to the edge.
- Via inside a 0402 pad; wide trace on one pad.
- Silk on pads; text too small.
- Parts too close to the V-score.

**Review checklist**
- [ ] 3-4 fiducials >= 3.35 mm from edge; rails/tooling holes per order.
- [ ] Spacing 0.5 mm passives / 1 mm ICs; edge clearance >= 3 mm.
- [ ] Polarity and pin-1 on silk, BOM, CPL agree; JLC DFM preview checked.
- [ ] Test points on one side, >= 3.2 mm from edge.
- [ ] Finish matches pitch; via option selected.
- [ ] Silk >= 0.15 mm / 1.0 mm text; no silk on pads.
