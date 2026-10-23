# Aluminium DIY enclosures for UpBox (base unit + extension module)

Research for issue #17. Date of research: 2026-10-24. No existing research-notes convention was found in the repo, so this lives in `docs/research/`.

Legend: **[P]** = primary source (manufacturer drawing/datasheet). **[D]** = distributor listing (price/stock, snapshot, may be stale). **[S]** = secondary (forum, aggregator, generic retailer). **[calc]** = my own arithmetic or estimate, not a sourced fact.

## Requirements used

From issue #17 and the #14 progress comment: one row of connectors needs about 121 mm on the "front" and about 160 mm on the "back" (about 280 mm total); the PCB is 2-layer, 1.6 mm, 1 oz, at most 100 x 100 mm (JLCPCB cheap tier); dissipation about 4-6 W; the base needs a 1/4"-20 + M6 mounting pattern; the owner's current box is about 80 x 80 mm with connectors on all four sides.

## Findings per family

### Hammond 1455 extrusions (slide-in PCB, two end plates)

Dimensions below are read from Hammond's own drawings [P]: [1455N1601](https://www.hammfg.com/files/parts/pdf/1455N1601.pdf), [1455N2201](https://www.hammfg.com/files/parts/pdf/1455N2201.pdf), [1455T1601](https://www.hammfg.com/files/parts/pdf/1455T1601.pdf), [1455Q1602](https://www.hammfg.com/files/parts/pdf/1455Q1602.pdf).

- **1455N** (`N1601` 160 mm long, `N2201` 220 mm long; also `N1201` 120 mm). The drawing is titled "designed for 100 mm wide PC board". Outside 103.0 x 53.0 mm. Inside cavity about 100.0 wide x 49.7 high (49.62 on N1601). Internal PCB slots with 1.5 mm and 2.0 mm "TYP" features at the bottom and top, so the board height position is selectable. Body is extruded 6063 aluminium, with polycarbonate bezels.
  - End plate: 95.0 x 53.09 x 1.5 mm, 4 holes with 45.47 mm vertical spacing, #6 Taptite screws. The open bezel window is 97.1 x 48.7 mm. Optional flange end plates `1455NF` exist.
  - A 100 mm board fits exactly. The extrusion length is the board's sliding length: N1601 gives 160 mm, so a 100 x 100 board leaves 60 mm spare. N2201 gives 220 mm, enough for two 100 mm boards end to end with 20 mm for a joiner.
  - Hammond says the enclosures "can be factory modified (milling, drilling, printing)" and offers STEP/IGES solid models on request (mjm@hammondmfg.com) [P].
- **1455T** (`T1601` 160 long, `T2201` 220 long). Designed for a 160 mm wide board. Outside 165.0 x 51.5 mm, inside cavity 160.5 wide x 47 high, end plate 165 x 51.13 x 1.5 mm [P]. Too wide for a 100 mm board unless the board is carried on a custom tray, because the slots are only in the side walls. Poor fit. Hammond's 160 mm and 186 mm-wide variants (`1455R`, `1455U`) show the same limitation [P: drawings for 1455R2201 and 1455U2201 carry the titles "designed for 160 mm" and "186 mm wide PC board"].
- **1455Q / 1455P** ("120 mm wide PC board", outside 125 mm, inside height 47.5 mm). For a 100 mm board you waste 20 mm but a 100 x 100 board in a 120 mm cavity needs a carrier. Not recommended.
- Price: 1455N1601 about 19.80 EUR ex VAT (SOS Electronic, 17.80 at qty 5), 24.92 EUR ex VAT (RS DE), about 21.28 USD (Octopart aggregate) [D/S]; 1455N2201 about 19.20 EUR ex VAT (SOS page structured data) to 24.18 USD (Octopart) [D/S]; TME lists a 1455N1201 at about 20.34 USD net [D]. Sources: [SOS 1455N2201](https://soselectronic.com/en-mx/products/hammond/1455n2201-59981), [SOS 1455N1601](https://www.soselectronic.com/en-hn/products/hammond/1455n1601-54706), [Bürklin](https://www.buerklin.com/en/aluminium-gehaeuse/p/60h3005), [Octopart 1455N2201](https://octopart.com/part/hammond/1455N2201). Mouser, DigiKey and Farnell carry the 1455 line (distributor listings confirm; their pages block automated fetching, so I did not get their exact prices). I did not find the 1455 at LCSC and did not check the LCSC catalogue directly (the #14 comment also says it is not there).
- How faces are machined: the **end plates** are 1.5 mm aluminium. Either drill/mill them (aluminium, easy with a step drill; rectangular cutouts for XT60, USB-C, Micro-Fit need a file or mill), or replace them with a **1.6 mm FR4 panel ordered from JLCPCB** as a PCB outline (95.0 x 53.1 mm, 4 mounting holes, round cutouts as plated or non-plated holes, rectangular cutouts as routed slots; JLCPCB's general minimum non-plated slot is 1.0 mm per a [KiCad forum quote](https://forum.kicad.info/t/right-way-to-create-non-plated-slots-for-jlcpcb-manufacturing/25178) [S]). 1.6 mm vs 1.5 mm is a 0.1 mm change that the taptite screws and bezel should absorb [calc]. The exact horizontal hole spacing is not dimensioned on the drawing in a way I could read; get the STEP model or measure a physical plate before finalising the panel outline. The long sides are slotted extrusion and cannot carry connectors, so a 1455 offers exactly **2 faces**.
- Thermal [calc]: N1601 outer surface about 0.061 m2, N2201 about 0.08 m2. With natural convection plus radiation (h of about 8-10 W/m2K for anodised aluminium) 5 W gives roughly 8-10 K rise over ambient on N1601, less on N2201. Board edges sit in slots, which is poor thermal contact. Put heat sources (hot-swap FET, BTS7008, TMC2209, buck) on the board's upper face, put the board in the topmost slot, and bridge 1-3 mm to the inside of the top wall with a gap pad. The internal 49.7 mm height gives room for that choice.
- Mounting: self-adhesive rubber feet only. Add flange end plates (`1455NF`), or drill the 2.5 mm-thick walls / fin roots for M6 / 1/4"-20 inserts [P: flange accessories; drilling is possible per Hammond "factory modified" note]. A 1/4"-20 pattern needs rivet-nuts or a 3D-printed adapter clamped around the extrusion [calc].
- DIY-friendliness: high for assembly (slide board in, fasten two end plates). Medium for machining (only two small panels to cut). The board must be accurately 100 mm wide and fit its slots.
- Astro use: I found no confirmed astro power box in a Hammond 1455. Commercial: PegasusAstro's Pocket Powerbox Micro is a CNC-machined aluminium housing, not a stock extrusion [S: [teleskopy.pl](https://teleskopy.pl/Pocket-Powerbox-Micro-(PegasusAstro,-SKU--PEG-PPBMICRO)-teleskopy-12432.html)]. DIY examples on forums use scratch-built 2 mm aluminium cases or small plastic boxes [S: [Stargazers Lounge](https://stargazerslounge.com/topic/140625-mount-hub/), [IceInSpace](https://www.iceinspace.com.au/forum/showthread.php?p=1492329)].

### Hammond 1457 (IP65 extrusion with die-cast end panels)

- 1457N1601: inside face-to-face length 160.0 mm, extrusion 101.0 x 50.1 mm, end panels 108.0 x 58.6 mm die-cast aluminium, black powder coat, gaskets and O-rings; the drawing says "fits 120 mm x 100 mm PCB" [P: [1457N1601](https://www.hammfg.com/files/parts/pdf/1457N1601.pdf)].
- It fits a 100 mm board but only about 54 x 84 mm of recessed panel area is flat (recessed 0.75 mm for labels) [P]. Die-cast panels must be drilled or milled; a JLCPCB panel cannot replace them without losing IP65.
- Price about 43.75 EUR ex VAT (RS NL, out of stock at the time), 81.95 NZD ex GST (RS NZ) [D: [RS NL](https://nl.rs-online.com/web/p/general-purpose-enclosures/1241587)]. Roughly twice the 1455. Only worthwhile if weatherproofing is required; UpBox sits on a mount near other gear so IP65 is a nice-to-have, not a requirement.

### Hammond 1590 die-cast boxes

Drawings [P]: [1590B](https://www.hammfg.com/files/parts/pdf/1590B.pdf), [1590DD](https://www.hammfg.com/files/parts/pdf/1590DD.pdf), [1590XX](https://www.hammfg.com/files/parts/pdf/1590XX.pdf).

| Box | Inside L x W x H (mm) | Fits |
|---|---|---|
| 1590B | 107 x 55 x 27 | too small |
| 1590XX | 139 x 115 x 35 | one 100 x 100 board, all four walls usable |
| 1590DD | 179 x 112 x 32 | 100 x 100 plus about 70 x 100 extension in one plane |

- Walls about 2-2.5 mm, 6-32 UNC corner screws, silicone-gasket variants `1590W*` exist [P].
- All four walls can carry connectors (4 faces), but you drill and file each cutout in cast aluminium yourself (or have Hammond modify it, [P] "factory modified"). Holes for 3.5 mm jacks, RCA and LED light pipes are easy with a step drill; XT60 (16 mm), Micro-Fit blocks and USB-C need rectangular cutouts. No removable panel can be ordered from JLCPCB for them.
- No built-in PCB guides: the board floats on standoffs, which you must tap into the box floor or fix with adhesive standoffs (the cast box has corner bosses only for the lid screws) [P: drawings show lid screws only].
- Thermal [calc]: 1590DD outer area about 0.068 m2 so 5 W gives roughly 8 K over ambient; 1590XX about 0.05 m2 gives roughly 10-12 K. The board can be bolted to the box floor on a thermal pad at its hot edge, a better coupling than slides. Cast aluminium also tolerates direct screws.
- Price: 1590DD about 15.50 GBP ex VAT (Rapid), 15.39 USD (Octopart) [D: [Rapid 30-4687](https://rapidonline.com/30-4687), [Octopart](https://octopart.com/part/hammond/1590DD)]; DigiKey quotes a 4-week manufacturer lead time. 1590XX was not priced. Not at LCSC (not checked).
- Astro: no examples found. The only open-source "Hammond 1590B" project that surfaced is an unrelated PCB-in-box thermostat ([OSH Park](https://oshpark.com/shared_projects/qRlewBCr)) [S].

### Bud Industries EXT series (extrusion, end panels, PCB slots)

From Bud's own [EXT series page](https://www.budind.com/series/general-use-boxes/ext-series-extruded-aluminum-enclosures/) [P]: AL6063, slots for PCBs, all models 3.94" (100 mm) internal depth. `EXT-9167` is 1.81 x 5.24 x 3.94 in outside (46 x 133 x 100 mm) with 1.60 x 4.06 in inside (40.6 x 103 mm). Other models are narrower or lower. Prices not on the page ("check stock"). A 100 mm board fits but only one board and only one 100 mm length, so it cannot take an extension in the same extrusion. Mouser stocks it ([Mouser Bud EXT page](https://www.mouser.in/new/bud-industries/bud-ext-enclosure) [D]). Treat it as the 1455N alternative when you want a wider, shorter shell; the end-plate size was not dimensioned in what I read.

### Takachi

I could not find Takachi extrusion drawings through search. What surfaced: Takachi's MX series are small handheld-style cases and its catalogue says extruded models can be cut to custom lengths in 0.1 or 1.0 mm steps ([directindustry catalogue](https://pdf.directindustry.com/pdf/takachi-electronics-enclosure-co-ltd/mxac-series-custom-sized-aluminium-mobile-enclosure/187747-1145855.html) [S]); RS lists an MXA series with integral card guides for 1.6 mm PCBs [S]. Not evaluated further: availability is mainly through Japan and RS, and no clear drawing for a 100 mm-wide model was found. Marked as a gap.

### Generic AliExpress "aluminium instrument / amplifier enclosures"

I could not open AliExpress listings in this session, so no AliExpress listing was verified. Indirect evidence [S]: generic extruded boxes are sold with PCB slots, two end panels and screws, e.g. 100 x 67 x 26 mm (Adafruit/Pi Hut), 100 x 66 x 43 mm on Daraz, and an "Eightwood" case marketed for 94.8 x 100 mm boards on [Desertcart](https://www.desertcart.ae/products/43626866-box-ewubox003.md). Common formats are 4-piece (extrusion plus two panels) and split-shell (top and bottom halves with front and back plates). Typical machining is the same as Hammond's: the panels are 1.5-3 mm aluminium or can be replaced by FR4 panels. The generic boxes are cheaper (a few USD) but dimensions and slot tolerances vary by seller; verify exact inner width (at least 100 mm) before committing, and note they are not listed at LCSC. Only use as a "buildable alternative" with a spec table that names the dimensions.

## Comparison table

| Family / part | Outside (mm) | Inside usable for board | Faces for connectors | End/face panel | Panel area (one row) | Thermal (5 W) [calc] | Mounting | Price (secondary, ex VAT) |
|---|---|---|---|---|---|---|---|---|
| Hammond 1455N1601 | 160 x 103 x 53 | 100 wide x 49.7 high, 160 long | 2 (ends) | 95 x 53.1 x 1.5 Al; replace with 1.6 mm FR4 | 95 mm per end (190 total) | about 9 K, edge-in-slot contact only | feet, flange panels optional | about 20-25 EUR |
| Hammond 1455N2201 | 220 x 103 x 53 | 100 wide, 220 long (2 boards in line) | 2 (ends) | same | 95 mm per end | about 8 K | same | about 19-24 EUR |
| Hammond 1455T1601 / T2201 | 160 or 220 x 165 x 51.5 | 160.5 wide x 47 high | 2 (ends) | 165 x 51.1 x 1.5 Al | 165 mm per end | about 8-9 K | same | not priced |
| Hammond 1457N1601 (IP65) | 171 x 108 x 58.6 | 120 x 100 PCB, 160 long | 2 (die-cast panels) | 108 x 58.6, drill/mill only | 84 x 54 recessed area | about 9 K | feet | about 44 EUR |
| Hammond 1590XX | 145 x 121 x 39 | 139 x 115 x 35 | 4 walls | drill/mill cast walls | 140 + 116 per pair | about 11 K | tap floor/lugs | not priced |
| Hammond 1590DD | 188 x 120 x 37 | 179 x 112 x 32 | 4 walls | drill/mill cast walls | 179 + 112 per pair | about 8 K | tap floor; flanged variants exist | about 15.5 GBP |
| Bud EXT-9167 | about 133 x 46 x 100 | 103 wide x 40.6 high x 100 long | 2 ends | with panels | about 100 per end | about 12 K (small area) | feet | not on page |
| Takachi | unknown | custom lengths | n/a | n/a | n/a | n/a | n/a | not found |
| AliExpress generic extrusions | various (e.g. 100 x 67 x 26 to 100 x 66 x 43) | check each listing | 2 (ends) | thin Al or FR4 | about 60-100 per end | small area, higher rise | feet | a few USD [S] |

## Base + extension arrangements

All four arrangements below assume the connector set from #14: front about 121 mm and back about 160 mm in single rows. "Fits" is my estimate from the dimensions above, not tested.

1. **Mezzanine in one 1455N extrusion (N1601 or N2201).** Two 100 x 100 boards stacked with about 22-24 mm pitch in the 49.7 mm cavity, joined by a stacking header. Each end plate (95 x 49) then carries **two rows** of connectors (one per board). Front: 121 mm becomes two rows of about 60 mm; back: 160 mm becomes two rows of about 80 mm. **Fits** within a 95 mm row [calc]. Needs connector height of about 14 mm or less above each board (RCA, XT60, Micro-Fit 2 x 3 headers sit within this on typical parts; not checked against the actual footprints). Slot pitch limits the standoff choices. Both boards use only the cheap 100 x 100 tier. The mezzanine is hard to service.
2. **Two boards in a row in 1455N2201 (220 mm).** Base and extension end to end with a header/FFC joiner in the 20 mm gap. Only the two end plates face outward, so one row each is 95 + 95 = 190 mm, below the 280 mm needed. **Does not fit** in a single row. It would work if connectors are on both faces of each board (two-sided assembly), which doubles assembly cost and breaks the unbroken bottom-layer GND rule from #14.
3. **Two 1455N boxes joined by a cable** (e.g. N1601 + N1201). Four end faces of 95 mm each give 380 mm in single rows. **Fits** easily (total connectors 280 mm). Costs two boxes (about 40 EUR) and a cable, and the base/extension split must put power on one box and steppers/sensors on the other; fits the "by destination" layout from #14 well.
4. **One 1590DD with a 100 x 100 base + about 70 x 100 extension side by side.** The two long walls (179 mm each) carry the front (121 mm) and back (160 mm) single rows; the short walls (112 mm) are spare. **Fits with margin** (179 mm vs 160 mm). Costs drilling and filing cast walls; thermal path is good (bolt to floor with pad); the extension board is under 100 x 100 so it stays on the cheap tier. A single-board variant in a **1590XX** (139 x 115 inside) also fits if connectors are spread over all four walls (about 370 mm usable on a 100 mm square) as already found in #14.

The owner's current 80 x 80 mm box (four sides populated) is smaller than any of the above by a wide margin; moving to a 100 x 100 board in any of these gives all the width the #14 floorplan needs.

## Candidates for UpBox

1. **Hammond 1455N1601 + 1455N1201 (or 1455N2201 stand-alone) as two joined or mezzanine boxes.** Dimensions: 160 x 103 x 53 mm outside, cavity 100 x 49.7 x 160 mm, end plate 95 x 53.1 x 1.5 mm (replace with a 1.6 mm JLCPCB FR4 panel). Pros: slide-in assembly, panels from JLCPCB, the 1455N1601 is about 20 EUR, widely stocked. Cons: only two faces per box, so a 280 mm single-row connector set needs either a second box (arrangement 3) or a mezzanine (arrangement 1).
2. **Hammond 1590DD die-cast with a base board (100 x 100) and an extension board (about 70 x 100) side by side.** Dimensions: 188 x 120 x 37 mm outside, 179 x 112 x 32 mm inside. Best connector-area fit and best thermal coupling (bolt to floor). Cons: manual drilling/filing of cast walls, no PCB guides, cost about 15-16 GBP.
3. **Hammond 1590XX for a single 100 x 100 board with connectors on all four walls** (139 x 115 x 35 mm inside; no extension module needed). Same machining caveats as the 1590DD, smaller footprint, cheapest route if one board suffices.

Not recommended: 1455T/Q/P (wrong board width), 1457 (twice the price, die-cast panels), Bud EXT (single 100 mm board, no price data), Takachi (not evaluated), AliExpress generics (unverified).

## Gaps and cautions

- Mouser, DigiKey, Farnell and AliExpress pages block automated fetching; prices are from aggregators and European distributors and are snapshots.
- End-plate hole pattern (horizontal spacing) and slot positions of 1455 are only partly readable from the drawings; request the STEP file from Hammond or measure a physical part before releasing a panel gerber.
- Connector heights were not checked against datasheets; the mezzanine pitch of 22-24 mm is a placeholder.
- Thermal figures are rough natural-convection estimates, not measurements.
- LCSC does not appear to stock these enclosures (not verified).
