# Telescope mounting options for the Base Unit (2026-12-25)

**Status: first choice made by MartinLaza on 2026-12-25: A1 (Vixen only), with a snap-on form of B3 (box untouched, no screws,
no holes). Printed clip: [`cad/telescope_mount/`](../../cad/telescope_mount/). The other rows are still open.**
The first draft had a clamp fixed to the clips with M6 or 1/4"-20 screws. A one-piece clip without screws replaced it on
2027-01-01. The questions and priorities below are from before that choice.

How to use it: change, add or strike rows, and fill in **Prio** (1 = design first, 2 = later, 0 = drop).
The 3D design starts from the rows with 1.

## Short answer

Commercial boxes nearly all work the same way: **a few small screws in the bottom or sides of the box hold a
bracket, and the bracket grips a dovetail that is already on the telescope.** The same box then fits different rigs
by changing the bracket. Velcro or gel tape is the common no-hardware alternative.

That matches the direction already chosen in #14: one fixed interface on the box, plus one printed adapter per rail type.

## Already decided

From #14, #41 and ADR 0006:

- The mounting pattern is on the **belly side** (bottom): 1/4"-20 + M6, heat-set inserts in a printed part.
- On a Base-only build that part is a **flat printed plate** in place of Hammond's sliding aluminium plate.
- The aluminium top stays undrilled, as the heat wall.
- One **printed adapter per rail or mount type** bolts to the belly.
- Pier or tripod mounting is documented only, with a warning about cables at the meridian flip.

## How commercial boxes do it

| Product | On the box | Grips | Source |
|---|---|---|---|
| Pegasus Ultimate Powerbox v3, Universal Clamp | 4 × M3, bottom | Vixen or Losmandy 3", one clamp for both | [1] |
| Pegasus smaller boxes (PPB Advance Gen2/3, Micro, UCH 2), same clamp | 2 × M3, bottom | as above | [1] |
| Pegasus UPB v2 brackets | a pair of brackets, one per side | edges of a Vixen or Losmandy plate | [1] |
| Pegasus PPB Advance brackets | a pair, 4 × M3×6 in side threads; 2 × M4×30 with spacers and nuts pull them together | dovetail between the two brackets | [2] |
| Pegasus Shoe | 2 × M3×8 | not stated on the page; by its name, a finder shoe | [1] |
| BuckeyeStargazer (3D printed, sold for Pegasus, Wanderer, SVBONY) | bracket with M3×10 | **interchangeable foot**: Vixen, Losmandy or Arca clamp; Vixen or Arca bar; finder foot 20 or 50 mm | [3] |
| WandererBox, DB-1 foot | foot has 1 × M6 and 2 × M4 threads | finder shoe | [4], search extract only |
| ZWO ASIAIR Plus | foot on the box, replaceable with a clamp ("Dove Air") using the same screws | finder shoe, or a Vixen plate | [5] |
| PrimaLuceLab EAGLE (23 × 12 × 4 cm, 1.25 kg) | M6, bottom | clamp on the scope's top dovetail; it can also sit between the main rings and guide-scope rings | [6], [7] |
| nrStellar stacked mount | holds the power box and a mini PC | one finder shoe | [8], search extract only |
| DIY: aluminium plate on top of the rings | Velcro | M6 into the rings; plate added about 680 g | [9] |
| DIY: gel tape | adhesive only | any smooth surface; used with two Pegasus boxes | [10] |

## Options for UpBox

### A. What the box attaches to

| ID | Option | Good | Bad | Prio |
|---|---|---|---|---|
| A1 | **Vixen bar**, clamp under the box (usually the bar on top of the rings) | Most common small-refractor rig; slides for balance; quick to remove | Needs a top bar | |
| A2 | **Losmandy 3" bar**, clamp under the box | Wide base, stiffest; common on SCTs and larger scopes | Wide adapter (75 mm bar) | |
| A3 | **Combined Vixen + Losmandy clamp** | One part for A1 and A2, as Pegasus does | More complex print; more height | |
| A4 | **Bolted straight to the tube rings or a top plate**, with slots | Lowest, stiffest, no clamp | Tools to remove; ring threads and spacing differ (M6 or 1/4"-20 on top) | |
| A5 | **Finder shoe foot** | Nearly every scope has a shoe; quick | Narrow foot (about 30 mm) under a 106 × 123 mm box with up to 13 cables pulling; the shoe is often taken by the guide scope | |
| A6 | **Arca-Swiss**, clamp or bar | Quick release; suits small travel rigs | Less common on telescopes | |
| A7 | **Side of a dovetail bar or saddle** (box on edge beside the bar) | Works when the top is taken by a guide scope; close to the mount axis | Side load, balance offset, must clear the mount at every angle | |
| A8 | **Between main rings and guide-scope rings** (EAGLE style) | Very compact stack | The box would carry the guide scope. The printed belly and thin tube are not designed for that | |
| A9 | **Directly on a round tube**: printed cradle + strap | For Newtonians and tubes with no free rail | One radius per tube size; can slip or mark the tube | |
| A10 | **Velcro or gel tape** | No printing; fits anything; a good first test on the rig | Not positive: cables can peel it; heat and cold weaken it | |
| A11 | **Stacked with the Host (mini PC)** on one adapter | Short USB and 12 V leads; one unit to lift off | Tall; must not cover the box's aluminium top, its heat wall | |
| A12 | **Tripod, pier or counterweight bar** | No weight on the scope | Every cable crosses the mount axes. #14 estimated about 50 % more cable and about 10 cables through the axes | |

### B. The fixed interface on the box

| ID | Option | Good | Bad | Prio |
|---|---|---|---|---|
| B1 | **Printed belly plate with inserts** (current decision) | No drilling; adapter pattern is free to choose; the same idea carries over to the Extension belly | Replaces the aluminium bottom plate; strength depends on the print | |
| B2 | **Hammond's aluminium plate, drilled**, adapter bolted through | Keeps the metal bottom; thin | Every builder drills; screw heads or nuts inside must stay clear of the board (7.24 mm from inside bottom to board top, less board and leads) | |
| B3 | **Printed cradle around the tube**, box untouched | No change to the box; easy to retrofit | Covers part of the finned walls; wider; the Extension needs another one | |
| B4 | **Ears on the printed end panels** | No belly part | The panels only locate the connectors today; they and the #6 screws would carry the box | |
| B5 | **Adapter in one piece with the belly plate** (for example a Vixen clamp built in) | Fewest parts, lowest | A new plate for each rail type; open the box to change it | |

## What the 3D design must respect

Known from the repo:

- Tube 103.0 × 30.51 × 120 mm. The end panels are bumpers of 106.13 × 33.63 mm, so they **stand about 1.6 mm below
  the tube's bottom**. An adapter must sit between them (about 108 mm of free length) or be spaced off by more than that.
- Connectors are on both short ends: dew, probes, flat panel and Stepper 2 at the front; camera, mount, USB and 12 V
  at the back. So the box lies **along** the scope with its front towards the sky. Adapters need this orientation first;
  across the scope would be an extra.
- Leave the top and side walls open to air. The heat budget has almost no margin: 50.04 °C calculated in the design
  case against a 50 °C limit, with an accepted exception to 50.5 °C (REQ-PB PB-08).
- Hammond's bottom plate has to slide out, or be replaced, for B1.

Dovetail widths measured by one author on real parts [11]. The author adds that there are no real standards, so clamps need
adjustment and bars a tolerance:

| Type | Nominal | Measured |
|---|---|---|
| Finder (Synta) | 30 mm male | shoes 33.5 to 34 |
| Arca-Swiss | 38 mm | 38.0 to 38.75 |
| Vixen | 44 mm | males 43.15 to 44.24 |
| Losmandy | 75 mm | none measured |

Flank angles and bar thicknesses were **not found** in a source I could read. Measure your own bars before the clamp is drawn.

## Points to settle

1. **Heat with a plastic belly.** The box resistance in the budget (3.4 K/W, from #41) does not say whether it assumes
   the aluminium bottom plate. If it does, B1 makes the box warmer than calculated. #352 (measure the box heat) can
   settle it: measure with the plate that will be used.
2. **1/4"-20 and M6 on the box.** No product above combines the two on its bottom: most use several M3 or M4, the
   EAGLE M6. One central screw also lets the box turn. Two to four M4 or M5 for the adapters, with 1/4"-20 or M6 kept
   as an extra, may be better. This would change a decision from #14 and #41, so it is yours to make.
3. **Weight.** I found no measured weight for the finished box. Weigh it with its cables before sizing a clamp.
4. **Print material.** #14 already says PETG or ASA, not PLA. A dark box in summer sun favours ASA.

## Proposed priority (to argue with)

1. **B1 + A3**, or **A1** alone if you have no Losmandy bars: the mainstream case.
2. **A4**: nearly free, if the adapter pattern includes slots.
3. **A5**, then **A6**: small extra adapters on the same pattern.
4. Document only: **A10**, **A12**. Drop: **A8**, **B4**.

## Questions for you

- Which scopes and rails should the first version fit, and what is on top of the rings today?
- Is the guide scope or an off-axis guider in use? This decides whether the top bar and finder shoe are free.
- Should the first design cover the Base Unit only, or the Extension belly too?
- Should the mini PC ride with the box (A11)?

## Sources

Read directly: [1], [2], [3], [5], [7], [9], [10], [11]. From search extracts only, not opened: [4], [6], [8].

1. Pegasus Astro, mounting accessories: https://pegasusastro.com/products/mounting-accessories/
2. Pegasus Astro, dovetail installation guide (PDF): https://cdn.shopify.com/s/files/1/0652/6245/2965/files/Dovetail-Installation-Guide.pdf
3. First Light Optics, BuckeyeStargazer for Pegasus: https://firstlightoptics.com/adapters/buckeye-stargazer-pegasus-power-box-mounting-solutions.html
   (the Wanderer and SVBONY versions: Agena listings, search extracts only)
4. Khan Scope, WandererBox DB-1: https://khanscope.com/products/wanderer-mini-finder-dovetail-board-for-wandererbox-db-1
5. ZWO Dove Air: https://www.zwoastro.com/product/zwo-dove-air/ (the finder foot: Agena listing, search extract only)
6. Testar, installing the EAGLE: https://www.testar.com.au/pages/installing-eagle-onto-your-scope
7. Galactic Hunter, EAGLE review: https://www.galactic-hunter.com/post/primalucelab-eagle-review
8. Agena, nrStellar stacked mount: https://agenaastro.com/pegasus-powerbox-ultimate-v3-nrstellar-stacked-findershoe-mount-for-asiair-mele-pc.html
9. AstroQuest1, Pocket Powerbox on a plate: https://astroquest1.blogspot.com/2019/06/the-pegasus-astro-pocket-power-box-best.html
10. Cosgrove's Cosmos, gel tape: https://cosgrovescosmos.com/tips-n-techniques/my-secret-to-mounting-telescope-accessories
11. Astropix, dovetail sizes: https://www.astropix.com/wp/dovetail-sizes/

Ring threads (A4), search extracts only: https://firstlightoptics.com/tube-rings/astro-essentials-tube-rings.html (M6 below,
1/4"-20 on top) and the StellaLyra 101 mm rings (3 × M6 top and bottom, 30 mm apart).
