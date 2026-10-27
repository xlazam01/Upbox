# Right-angle fan header J16 at an end plate (#104)

Question: will a right-angle JST PH 1x4 (variant of J16, today the vertical B4B-PH-K-S, C131334) fit at the Base Unit board edge, with its mating face at the lower row of an end plate of the 1455L1201, so the fan cable plugs in from outside?

Status: research, not a decision. Date 2026-10-27. Board facts are from `hw/base_unit/board.toml` on `origin/feat/pcb-baseline-draft` (DRAFT values). Tags: **[JST]** JST ePH catalogue (jst-mfg.com/product/pdf/eng/ePH.pdf, pages 1 and 3, read from the drawings), **[KiCad]** footprint `Connector_JST:JST_PH_S4B-PH-K_1x04_P2.00mm_Horizontal` (KiCad 10.0), **[JLC]** JLCPCB parts API as used by `hw/tools/parts/jlc_stock.py`, queried 2026-10-27, **[board]** board.toml, **[#92]** the Hammond drawing results on issue #92, **[I]** inferred, **[?]** not found in a primary source.

## Answer

**It does not fit.** On the back plate no gap between the existing plug envelopes is wider than 3.4 mm; the header body is 9.9 mm wide and the PHR-4 plug 9.8 mm. On the front plate the free stretch is 88.7 to 96.5 mm (7.8 mm), and the through-hole tails of pin 4 must also stay out of the x >= 94 bottom keep-out, which pushes the usable right edge to about 95.3 mm (6.6 mm free). The header fits on the front only if J12 and J13 move left by a combined 4.7 to 5.2 mm and the webs between cut-outs shrink to 1.5 to 2.0 mm (the existing ones are about 2.6 mm). That leaves no margin and rearranges two connectors that were just placed by hand. Recommendation: keep the vertical J16 and the grommet in the front plate (REQ-FN as written). If an outside plug is wanted later, re-open it together with the #79 layout gate and a narrower header (a different series, not researched here).

## Part

| Item | Value | Source |
|---|---|---|
| Right-angle part | S4B-PH-K-S(LF)(SN), 1x4, 2.0 mm, through-hole, side entry | [JST] p3 |
| LCSC / class / stock / price | C157926, Extended, 34 088 in stock, 0.070 USD at 1 piece | [JLC] |
| Vertical part today | C131334 B4B-PH-K-S(LF)(SN), Extended, 162 772 in stock | [JLC] |
| Same-class swap | both are Extended, so replacing C131334 with C157926 adds no unique-part fee | [JLC], per-box cost rule |
| Other right-angle PH-compatible 1x4 | CJT A2001WR-S-4P C225235 (SMD, Extended, 9 277), Yuandi/Zhongdi WAFER-PH2.0-4PWT-W1-P C22448400 / C22448711 (SMD, Extended, 99 / 629). No other through-hole right-angle PH in the search results. SMD solder joints take the cable pull worse than through-hole tails. | [JLC] |
| Plug housing | PHR-4 C111514, Extended, 67 670 in stock (crimp SPH-002T-P0.5S not checked at JLC) | [JLC] |
| Rating | 2 A per contact, 100 V, 0.8 to 1.6 mm board, wire AWG 32 to 24 | [JST] p1 |

Header dimensions, side entry 4 circuits [JST] p1 and p3, [KiCad]:

- Body width B = 9.9 mm (pin pitch 2.0, pins 1 to 4 at 0, 2, 4, 6 mm; body from -1.95 to +7.95).
- Body depth 7.6 mm: 6.25 mm from the pin row to the mating face, 1.35 mm behind the pin row.
- Body height above the board surface 4.8 mm. Mating axis about 2.4 mm above the board top [I] (plug 4.5 mm high inside a 4.8 mm shroud).
- Pin tails 3.4 mm long; hole 0.7 +0.1 mm [JST], footprint pad 1.2 x 1.75 mm, drill 0.75 mm [KiCad]. Courtyard 10.9 x 8.6 mm.
- Overhang: how far the body sticks out is a layout choice. With the pin row 6.25 mm from the plate's inner face, the face touches the plate and the body overhangs the board edge by 1.0 mm (the gap [board]), as the other connectors do.

Plug PHR-4 [JST] p3: 9.8 mm wide (B), 6.0 mm over the contacts (A), 4.5 mm high, 6.85 mm long. Wire AWG 32 to 24 [JST] p1.

## Plate cut-out

Panels are 1.6 mm FR4 (CONN-connector-list; the plate drawing in #92 says 1.50 mm for Hammond's own plate), 102.87 x 30.48 mm. The plug goes through the plate into a header whose face touches the plate's inner side.

- Cut-out: plug 9.8 x 4.5 mm plus about 0.3 mm per side, so 10.4 x 5.1 mm, with a routed corner radius of at least 0.5 mm [I].
- Height: centre 7.24 + 2.4 = 9.64 mm above the inside bottom [board] [I]; the plate bottom edge is (30.48 - 27.36) / 2 = 1.56 mm lower [#92], so 11.2 mm above the plate's bottom edge, spanning 8.6 to 13.8 mm. The plate's lower mounting holes sit at about 4.0 mm (Ø4.19, x = 2.0 and 97.0 mm in board coordinates [#92]); the cut-out stays 2.4 mm above them.
- Plug rear end: the plug (6.85 mm) enters a header cavity whose depth the JST catalogue does not give [?]. With the face at the plate's inner side the plug rear ends about at the plate's outer face, give or take 1 mm [I]. That is little to grip; check with a sample.

## Where it could go

Plug envelope: 9.8 wide, 4.5 high, axis 2.4 above board top, so 7.39 to 11.89 mm above the inside bottom. Every existing envelope in that band spans it (XT60 and Micro-Fit envelopes are 8.6 to 11.5 mm high), so the plug cannot sit above or below another connector; it needs its own x range.

**Back plate (y = 0).** Free gaps between envelopes [board]: 20.28 to 23.14 (2.9 mm), 29.74 to 33.14 (3.4), 39.73 to 43.13 (3.4), 49.73 to 53.12 (3.4), 65.72 to 68.2 (2.5), and nothing after the status LEDs (76.6 to 83.9) and USB-C (83.48 to 95.83). The widest is 3.4 mm, against 9.9. Does not fit.

**Front plate (y = 118).** Envelopes end at 88.7 (J13). The right limit comes from two constraints:

1. Above the board, parts must stay inside the rib tips, x <= 97.0 (rib tip to rib tip 95.00 on a 99.0 board [#92]); copper stops at 96.5 [board].
2. Pin 4's tail (3.4 mm below the board) must not land on the ledge keep-out for bottom-side parts, x >= 94 [board]. With a 1.2 mm pad, pin 4 sits at x <= 93.4, so the header origin is at x <= 87.4 and the body ends at 95.35.

Result: at x = 87.4, y = 112.75 (face at y = 119.0, footprint rotation 0, face toward +y) the envelope spans 85.5 to 95.3. J13's envelope would have to end at 83.5 (2.0 mm web) instead of 88.7, a 5.2 mm shift, or 4.7 mm with a 1.5 mm web. The gaps that can give: J12/J13 4.3 mm, J5/J12 4.16 mm, J9 to the left rib 0.28 mm. With a 2.0 mm web only 4.74 mm is available (short by 0.46 mm); with 1.5 mm webs 5.74 mm (fits by about 1 mm). All other gaps are about 2.6 mm already.

So the candidate (header origin x = 87.4, y = 112.75) exists but at the cost of moving J12, J13 and probably J5 by 4 to 5 mm and accepting 1.5 mm webs in a 1.6 mm FR4 plate. Not recommended. A footprint-only check (no overlap of the 10.9 x 8.6 courtyard with J13's body, ESD parts or traces) has not been done, and the J13 move may disturb the hand-placed routing.

## Plug retention

The PH plug has no positive lock: the plug's contacts and housing hold it by friction [I; the JST catalogue pages read give no retention or withdrawal force [?]]. For an outside cable that is a weak point: a snagged fan cable pulls the plug out and stops the fan, which the stall alarm (FN-08) reports but does not cure. What the panel route adds: the plate captures the plug sideways and vertically, so a sideways tug does not lever the header off the board. Axial pulls rely on friction only. Mitigations: tie the cable to the fan shroud or clip within 30 mm of the plug, or choose a locking family; Micro-Fit 2x2 plugs lock, but they are 24 AWG-class crimps, not the PC-fan wire, and need a different header width (9.6 mm, same problem).

## Seal versus grommet

REQ-FN's goal is a sealed box (no vent, no dust or dew inside). Neither route is IP-rated.

- Cut-out: 10.4 x 5.1 mm = 53 mm2 open at the 0.3 mm clearance gaps around the plug, and the full 53 mm2 when no fan is fitted ("fan fitted" defaults off, FN-08). A dummy PHR-4 housing (C111514, cents) would blank it; the plug is not sealed to the plate either way.
- Grommet or notch (today): a round hole of about 4 to 6 mm in the front plate, filled by the cable (a rubber grommet or glue-in cable gland closes the gap fully); with no fan fitted a blind grommet closes it. About 22 mm of the plate is free today for this [REQ-FN]. A cable through a grommet seals better and needs no cut-out larger than the cable.
- Maintenance: the cut-out route lets the user plug and unplug the fan without opening the box; the grommet route needs the end plate off to pull a fan or cable out, as the crimp plug sits inside.

A bigger factor: the notch or grommet also takes the cable strain on the plate, while the plug-through route takes it on a friction fit. For sealing and strain, the grommet wins; for convenience the panel connector wins.

## Recommendation

1. Keep the vertical B4B-PH-K-S (C131334) and the grommet or notch in the front plate (#83, REQ-FN as decided).
2. Do not place a right-angle S4B-PH-K-S (C157926) on either plate with the current arrangement: back plate has no gap above 3.4 mm; front needs 5.2 mm of J12/J13 shifts.
3. If the plug-from-outside feature is wanted, reconsider at the #79 layout gate: it needs about 11 mm of the front plate (10.4 mm cut-out plus webs), the J12/J13 gaps tightened, and a retention measure for the cable. A narrower header is the cleaner route; that would need its own check (not researched here).

## Open points

- Header cavity depth and the plug's protrusion are not in the JST catalogue pages read; the 3D model or a sample settles it.
- Mating axis height (2.4 mm) is inferred from the 4.8 mm body height.
- Plug retention force is not given in the JST catalogue pages read.
- The Hammond plate is 1.50 mm [#92]; the connector list says 1.6 mm FR4 panels. Cut-out sizes hold for either.
