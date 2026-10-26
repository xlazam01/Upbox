# Mockup parts sourcing (Base Unit mechanical mockup)

Status: research only, no design change · Read 2026-10-26 · Connector choices from [`CONN-connector-list.md`](../requirements/CONN-connector-list.md) and [`hw/connectors/connectors.toml`](../../hw/connectors/connectors.toml)

Purpose: buy the real connectors, mating plugs, enclosure and standoffs for a 3D-printed Base Unit mockup (99 x 118 mm board in a Hammond 1455L1201), in at most two orders, to check slot fit, end-plate cut-outs and plug-to-plug collisions.

How this was read: TME, SOS electronic and GM electronic (GME) were browsed as an anonymous visitor (necessary cookies only, no login, nothing added to a cart). Prices are those shown on 2026-10-26 for the Czech shop. **TME and SOS show prices without VAT; GME shows prices with 21 % VAT.** "Qty-1 price" is the highest tier, which is what 1–5 pieces cost. Stock moves daily; re-check before ordering.

Confidence marks: **H** = read on the supplier page; **M** = read on the page, but the equivalence or a dimension comes from a distributor listing or footprint comparison and not a datasheet drawing; **L** = not verified.

## Recommended split: TME + GME

TME carries almost everything, including all Molex Micro-Fit parts, the enclosure and the standoffs. GME is added only for an XT60H-F plug that is in stock now (TME has it on backorder until January 2027). SOS was checked but has no Micro-Fit headers, no XT60 and no tact switch, so it does not save an order; it is cheaper only for the enclosure (see the per-part table).

### Basket 1: TME (tme.eu/cz), prices without VAT

| # | Part (role) | TME symbol | Manufacturer part found | Qty | Qty-1 price CZK | Line CZK | Stock (2026-10-26) | Note |
|---|---|---|---|---|---|---|---|---|
| 1 | 12 V input, board | XT60PW-M | Amass XT60PW-M | 1 | 22.89 | 22.89 | **0**; 10 381 expected 26-11-2026 | exact part, backorder |
| 2 | Power Outputs, board | MX-43045-0200 | Molex 43045-0200 | 3 | 15.06 | 45.19 | 6 629 | exact |
| 3 | Stepper Channels, board | MX-43045-0600 | Molex 43045-0600 | 2 | 32.54 | 65.08 | 5 461 | exact, "angled 90°" |
| 4 | Flat Panel Port, board | MX-43045-0400 | Molex 43045-0400 | 1 | 17.62 | 17.62 | 2 173 | exact, "angled 90°" |
| 5 | USB-C, board | USB4105-GF-A | GCT USB4105-GF-A | 1 | 15.70 | 15.70 | 27 203 | **equivalent**, see per-part table |
| 6 | Ambient Sensor 2.5 mm TRRS, board | SJ142534SMTTR | Same Sky SJ1-42534-SMT-TR | 1 | 27.83 | 27.83 | 1 000 | **equivalent**, outline differs |
| 7 | Right-angle tact switch, board | SKRTLAE010 | Alps SKRTLAE010 | 1 | 6.72 | 6.72 | 8 889 | exact |
| 8 | Dew Channels RCA, board | FC68371 | Cliff FC68371 | 2 | 31.07 | 62.13 | 816 | **equivalent**, outline differs |
| 9 | Dew Probes 3.5 mm, board | SJ43514SMTTR | Same Sky SJ-43514-SMT-TR | 2 | 28.92 | 57.84 | 500 | **equivalent**, outline differs |
| 10 | Board-to-board socket 2x20, 8.5 mm | ZL262-40DG | Connfly DS1023-2*20S21 | 2 (min. order) | 9.91 | 19.83 | 20 798 | equivalent, same body class |
| 11 | Fan Output, board | B4B-PH-K-S | JST B4B-PH-K-S (LF)(SN) | 1 | 5.06 | 5.06 | 54 980 | exact |
| 12 | JST PH 5-pin, board | B5B-PH-K-S | JST B5B-PH-K-S (LF)(SN) | 1 | 4.14 | 4.14 | 5 413 | exact |
| 13 | Micro-Fit 2-pin housing | MX-43025-0200 | Molex 43025-0200 | 3 | 4.33 | 13.00 | 16 691 | exact |
| 14 | Micro-Fit 6-pin housing | MX-43025-0600 | Molex 43025-0600 | 2 | 5.59 | 11.18 | 29 769 | exact |
| 15 | Micro-Fit 4-pin housing | MX-43025-0400 | Molex 43025-0400 | 1 | 5.59 | 5.59 | 40 559 | exact |
| 16 | RCA plug, metal, Ø13.8 mm | ACPR-BLK | Amphenol ACPR-BLK | 2 | 84.20 | 168.40 | 1 961 | body Ø13.8 mm (M) |
| 17 | 3.5 mm stereo plug, metal | NYS231L | REAN NYS231L | 2 | 30.66 | 61.32 | 89 | body Ø not found (L) |
| 18 | 2.5 mm 4-pole plug | JC-135 | Ninigi JC-135 | 1 | 50.44 | 50.44 | 706 | 4-way, straight |
| 19 | Enclosure | HM-1455L1201 | Hammond 1455L1201 | 1 | 399.09 | 399.09 | 403 | exact, natural finish |
| 20 | M3 x 11 mm F-F hex standoff | TFF-M3X11/DR113 | Dremec 113X11 (brass) | 10 (multiple of 10) | 3.94 | 39.42 | 6 610 | need 2 |
| | **Subtotal, required parts** | | | | | **1 098.47** | | |
| 21 | optional: Micro-Fit crimp terminals | MX-43030-0007 | Molex 43030-0007 (loose) | 22 | 2.24 | 49.19 | 74 692 | 6 + 12 + 4 cavities |
| 22 | optional: 2x20 header for the stack | ZL202-40G | Connfly DS1021-2*20SF11-B | 10 (multiple of 10) | 8.91 | 89.14 | 8 330 | equivalent, see per-part table |
| | **Subtotal with optionals** | | | | | **1 236.80** | | |

- Shipping (TME CZ standard, PPL, up to 20 kg): **140 CZK without VAT** (169.40 with VAT). The TME transport page states no free-shipping threshold. Cash on delivery adds 35 CZK.
- **Total, required parts + shipping: 1 238.47 CZK without VAT = 1 498.55 CZK with VAT** (about EUR 60 at 25 CZK/EUR).
- **Total with both optionals + shipping: 1 376.80 CZK without VAT = 1 665.93 CZK with VAT** (about EUR 67).
- Timing: everything is in stock except the XT60PW-M (TME expects 10 381 pcs on 26-11-2026). Either wait and ship once, or order now and take the XT60PW-M as a separate later delivery.

### Basket 2: GM electronic (gme.cz), prices with VAT

| # | Part (role) | GME code | Part found | Qty | Price CZK incl. VAT | Stock | Note |
|---|---|---|---|---|---|---|---|
| 1 | XT60H-F mating plug (female with shroud) | 811-400 | "Konektor XT60 s krytkou, F/M pár" (unbranded, XT60, 30 A, 500 V) | 1 pair | 39.00 | 461 | the pair also gives a male plug; brand not stated (M) |

- Shipping: PPL ParcelShop 69 CZK, Zásilkovna 79 CZK, PPL to the door 135 CZK (free above 2 000 CZK), store pickup in Praha/Brno/Ostrava 30 CZK (free above 200 CZK). All with VAT.
- **Total: 108 CZK with VAT** (39 + 69 ParcelShop), about EUR 4.3.

**Both baskets: about 1 607 CZK with VAT (about EUR 64)** for the required parts, or about 1 774 CZK with VAT with the optionals.

If the user prefers one order: put the XT60H-F on the TME order too (TME symbol XT60H-F, Amass, 21.72 CZK without VAT, 0 in stock, 45 694 expected 05-01-2027). That drops GME but delays the order to January 2027.

## Per-part findings

Links go to the supplier search or product page. "n/f" = not found in that shop's search.

### Board side

| Part (UpBox ref) | TME | SOS | GME | Other | Equivalent and why | Conf. |
|---|---|---|---|---|---|---|
| Amass XT60PW-M, C98732 | [XT60PW-M](https://www.tme.eu/cz/en/katalog/?queryPhrase=XT60PW-M): 22.89 CZK, MOQ 1, **0 stock**, 10 381 due 26-11-2026 | n/f (search "XT60") | n/f (only cable plugs) | DigiKey: n/f. Mouser: search page did not load (L) | No in-stock equivalent found. TME stocks [XT60PW-F](https://www.tme.eu/cz/en/katalog/?queryPhrase=XT60PW) (female, 10 226 pcs, 22.89 CZK), same PW family, but its outline was **not** compared with the -M; use it only as a stand-in for the panel cut-out after checking the Amass drawing | H (stock), L (PW-F outline) |
| Molex 43045-0200, C122431 | [MX-43045-0200](https://www.tme.eu/cz/en/details/mx-43045-0200/): 15.06 CZK, MOQ 1, 6 629 pcs | n/f (Micro-Fit headers absent) | not searched | — | exact | H |
| Molex 43045-0600, C127367 | [MX-43045-0600](https://www.tme.eu/cz/en/details/mx-43045-0600/): 32.54 CZK, MOQ 1, 5 461 pcs, angled 90° | n/f | not searched | — | exact | H |
| Molex 43045-0400, C122413 | [MX-43045-0400](https://www.tme.eu/cz/en/details/mx-43045-0400/): 17.62 CZK, MOQ 1, 2 173 pcs (+271 321 external, 03-11-2026), angled 90° | n/f | not searched | — | exact | H |
| HRO TYPE-C-31-M-12, C165948 | n/f; [USB4105-GF-A](https://www.tme.eu/cz/en/katalog/?queryPhrase=USB4105-GF-A): 15.70 CZK, MOQ 1, 27 203 pcs | [USB4105-GF-A](https://www.soselectronic.com/en-cz/search/products?query=USB4105), ord. no. 362006: 26.03 CZK at 2+, 780 pcs | n/f (has Adam Tech USB-C31-S-RA-EH2-SMT-BK, code 832-497, 51 CZK incl. VAT, 66 pcs, different body) | — | GCT USB4105-GF-A: 16-pin USB 2.0 horizontal SMD receptacle with through-hole shell stakes, the same class and receptacle opening as the HRO part (LCSC: 16P, SMD right angle, 7.35 mm long). A KiCad-derived library builds the HRO footprint from the GCT USB4105 footprint, but no datasheet-to-datasheet comparison was found: check the shell-stake positions and the overhang past the board edge before relying on it for the cut-out | M |
| XUNPU PJ-242 2.5 mm TRRS, C49284719 | n/f; [SJ1-42534-SMT-TR](https://www.tme.eu/cz/en/katalog/?queryPhrase=SJ1-42534): 27.83 CZK, MOQ 1, 1 000 pcs | n/f | n/f (only 3-pole THT 2.5 mm jacks, e.g. K3625 809-026) | DigiKey [SJ1-42534-SMT-TR](https://www.digikey.cz/en/products/result?keywords=2.5mm%20jack%204%20conductor%20surface%20mount): 33.92 CZK, 53 019 pcs | Same Sky SJ1-42534-SMT: 2.5 mm, 4-conductor (TRRS), SMD right angle, no switch: the same plug and pole count. **Outline differs**: the PJ-242 is 12.1 x 5.0 x 3.2 mm (LCSC); no body dimensions were found for the SJ1-42534, so the jack position, the mouth height above the board and the footprint must be taken from the Same Sky drawing. Good enough to test plug clearance, not to confirm the PJ-242 cut-out | M |
| Alps SKRTLAE010, C110293 | [SKRTLAE010](https://www.tme.eu/cz/en/katalog/?queryPhrase=SKRTLAE010): 6.72 CZK, MOQ 1, 8 889 pcs | n/f | not searched | — | exact | H |
| BOOMELE AV-5 RCA, C18080 | n/f; [FC68371](https://www.tme.eu/cz/en/details/fc68371/rca-connectors/cliff/): 31.07 CZK, MOQ 1, 816 pcs. Other in-stock right-angle THT RCA jacks: Keystone 936/937/938/971/972/973 (54–77 CZK), Ninigi CC-132-B (50.22 CZK) | not searched | right-angle PCB RCA jacks from 4.90 CZK incl. VAT, e.g. [RS-101F black, 808-164](https://www.gme.cz/vysledky-vyhledavani?q=cinch%20zasuvka%20do%20DPS) (metal body, 1 421 pcs, 5.50 CZK), RS-162 yellow 808-155 (11 CZK) | — | Any right-angle THT RCA jack gives the same plug interface. **Outline differs and was not compared**: the AV-5 project footprint has a 10.0 x 10.1 mm body and an Ø8.4 mm barrel 9.3 mm long, with 2 pins 3.9 mm apart. TME/GME list no body dimensions; pick by the datasheet drawing (Cliff FC68371 datasheet on TME) and draw the mockup holes for the chosen part | L |
| SHOU HAN PJ-320D 3.5 mm, C431535 | n/f; [SJ-43514-SMT-TR](https://www.tme.eu/cz/en/katalog/?queryPhrase=SJ-43514-SMT): 28.92 CZK, MOQ 1, 500 pcs (4-pole). 3-pole alternative [SJ-3524-SMT-TR](https://www.tme.eu/cz/en/katalog/?queryPhrase=SJ-3524-SMT): 18.44 CZK, 516 pcs | not searched | n/f (search "jack 3,5 SMD" returned no jacks) | — | Same Sky SJ-43514-SMT: 3.5 mm, 4-conductor, SMD horizontal, the same pole count as the PJ-320D wiring (#38). **Outline differs**: PJ-320D is 12.1 x 6.1 x 5.0 mm (LCSC); the SJ-43514 dimensions were not found in listings, so take them from the Same Sky drawing | M |
| 2x20 socket 8.5 mm, HanElectricity 2541FV-2x20P-B, C25503128 | [ZL262-40DG](https://www.tme.eu/cz/en/details/zl262-40dg/pin-headers/connfly/ds1023-2-20s21/) = Connfly DS1023-2*20S21: 9.91 CZK, 20 798 pcs; the qty-1 cart total is 19.83 CZK (2 pcs), so treat the MOQ as 2 | not searched | not searched | — | Same: 2x20, 2.54 mm, straight THT, **height 8.5 mm**, 3 A, gold, lead 3.2 mm (LCSC part: 8.5 mm, tail 3 mm). Same body class; outline is the standard 2x20 female header | H |
| JST B4B-PH-K-S, C131334 | [B4B-PH-K-S](https://www.tme.eu/cz/en/katalog/?queryPhrase=B4B-PH-K-S) (LF)(SN): 5.06 CZK, MOQ 1, 54 980 pcs | n/f | not searched | — | exact | H |
| JST B5B-PH-K-S, C157993 | [B5B-PH-K-S](https://www.tme.eu/cz/en/katalog/?queryPhrase=B5B-PH-K-S) (LF)(SN): 4.14 CZK, MOQ 1, 5 413 pcs | n/f | not searched | — | exact | H |
| optional 2x20 long-pin header, Hong Cheng HC-PZ254-12.5L-2x20PZ, C42163093 | n/f; [ZL202-40G](https://www.tme.eu/cz/en/katalog/?queryPhrase=ZL202-40G) = Connfly DS1021-2*20SF11-B: 8.91 CZK, multiple of 10 (89.14 CZK), 8 330 pcs | not searched | not searched | — | The LCSC part is 2.5 mm insulator + 7 mm mating pin + 3 mm tail; the 11 mm stack is 8.5 mm socket + 2.5 mm insulator. A standard 2x20 header also has a 2.5 mm insulator, so the stack height is the same; its mating pin is shorter (the Connfly "SF11" length was not read), which only changes the insertion depth. Fine for a mockup | M |

### Mating side

| Part | TME | SOS | GME | Equivalent and why | Conf. |
|---|---|---|---|---|---|
| Amass XT60H-F | [XT60H-F](https://www.tme.eu/cz/en/katalog/?queryPhrase=XT60H-F): 21.72 CZK, **0 stock**, 45 694 due 05-01-2027. KLS L-KLS1-XT60H-F-C: 7.89 CZK, 0 stock, due 17-02-2027 | n/f | [811-400 XT60 s krytkou F/M pár](https://www.gme.cz/v/1519246/konektor-xt60-s-krytkou-f-m-par): 39 CZK incl. VAT, 461 pcs, MOQ 1 | GME's pair is XT60 with a cover ("s krytkou", the H-type sheath), 30 A / 500 V, but the brand is not stated: same plug body for the collision check | M |
| Molex 43025-0200 x3 | [MX-43025-0200](https://www.tme.eu/cz/en/katalog/?queryPhrase=43025-0200): 4.33 CZK, MOQ 1, 16 691 pcs | [115686](https://www.soselectronic.com/en-cz/search/products?query=Micro-Fit): 7.13 CZK at 10+, 270 pcs | not searched | exact | H |
| Molex 43025-0600 x2 | [MX-43025-0600](https://www.tme.eu/cz/en/details/mx-43025-0600/): 5.59 CZK, MOQ 1, 29 769 pcs | n/f | not searched | exact | H |
| Molex 43025-0400 x1 | [MX-43025-0400](https://www.tme.eu/cz/en/details/mx-43025-0400/): 5.59 CZK, MOQ 1, 40 559 pcs | ord. no. 45455, on request | not searched | exact | H |
| optional Molex 43030-0007 | [MX-43030-0007](https://www.tme.eu/cz/en/katalog/?queryPhrase=43030-0007): 2.24 CZK, MOQ 1, 74 692 pcs | 45458: 2.51 CZK at 20+, 340 pcs | not searched | exact. 22 needed to fill every cavity; empty housings are enough for a fit check | H |
| Large metal RCA plug ~Ø14, x2 | [ACPR-BLK](https://www.tme.eu/cz/en/katalog/?queryPhrase=RCA%20plug%20male%20straight%20soldering&onlyInStock=1): 84.20 CZK, 1 961 pcs (other ACPR colours 79–111 CZK). REAN NYS373-x: 48–65 CZK | not searched | metal RCA plugs 29–59 CZK incl. VAT, e.g. [CSGM B 808-015](https://www.gme.cz/v/1501213/csgm-b-zlata-cerny-pruh-rca-vidlice) (59 CZK, 221 pcs), [K29362 black 808-008](https://www.gme.cz/v/1501242/k29362-cerna-rca-vidlice) (41 CZK, 46 pcs); no diameters stated | Amphenol ACPR: zinc-alloy body, **external Ø13.8 mm** per Farnell/element14 listings, the closest to the Ø14 worst case. REAN NYS373 is Ø12.3 mm (Bürklin / Adam Hall), so it under-tests clearance | M |
| Large straight metal 3.5 mm stereo plug ~Ø10, x2 | [NYS231L](https://www.tme.eu/cz/en/katalog/?queryPhrase=NYS231): 30.66 CZK, 89 pcs; NYS231 31.88 CZK, 1 172 pcs; Cliff FC68124M (4-way, metal) 151.11 CZK, 124 pcs | not searched | not searched | REAN NYS231 is a metal-shell 3-pole plug; "L" is the large cable outlet (up to 6.4 mm cable). No body diameter was found, so measure it on arrival; if it is well under Ø10, the Cliff FC68124M is the other metal option | L |
| 2.5 mm 4-pole TRRS plug, x1 | [JC-135](https://www.tme.eu/cz/en/katalog/?queryPhrase=Jack%202.5mm%20plug%20male&onlyInStock=1) (Ninigi): 50.44 CZK, 706 pcs, "ways: 4", straight | not searched | n/f | 4-way 2.5 mm cable plug; body size not stated | M |
| USB-C cable with a large overmold | — | — | — | Not sourced; use any cable at hand plus the bulkiest one available. Overmolds on retail cables are typically about 8–12.5 mm wide and 5.5–7 mm thick; the USB Type-C specification's recommended maximum overmold is about 12.35 x 6.5 mm (from memory, not re-read). A rugged or braided cable with a strain-relief sleeve is the worst case to test; a right-angle USB-C plug is worth trying too | L |

### Mechanical

| Part | TME | SOS | GME | Note | Conf. |
|---|---|---|---|---|---|
| Hammond 1455L1201 (with end plates) | [HM-1455L1201](https://www.tme.eu/cz/en/katalog/?queryPhrase=1455L1201): 399.09 CZK, MOQ 1, 403 pcs (black 1455L1201BK 461.15 CZK, 22 pcs) | [ord. no. 58254](https://www.soselectronic.com/en-cz/search/products?query=1455L1201): **333.52 CZK** at 1+, 7 pcs (+1 555 in 5–15 days); BK 383.15 CZK | [622-981](https://www.gme.cz/vysledky-vyhledavani?q=1455L1201): 599 CZK incl. VAT (495 CZK net), 3 pcs | Exact part at all three. The 1455 kit includes both end panels. SOS is 65.57 CZK cheaper than TME, which does not cover a third shipment, so no generic alternative was looked for | H |
| M3 x 11 mm female-female hex standoff, x2 | [TFF-M3X11/DR113](https://www.tme.eu/cz/en/katalog/?queryPhrase=spacer%20sleeve%20M3%2011mm%20hexagonal%20internal%20internal) (Dremec 113X11, brass): 3.94 CZK, multiple of 10 (39.42 CZK), 6 610 pcs. DR114 (brass, other hex size) 5.69 CZK, 112 pcs | not searched | not searched | TME's description reads "screwed spacer sleeve; 11 mm; internal thread M3; hexagonal"; TFF = female-female. Check the hex size against the board's keep-out | H |

### Shipping and terms read

- TME CZ: standard delivery (PPL) up to 20 kg 140 CZK without VAT, 1–2 working days; no free-shipping threshold stated ([TME transport page](https://www.tme.eu/cz/en/how-to-buy/7328/zpusob-a-poplatky-za-dopravu-53/)).
- GME: ParcelShop 69 CZK, Zásilkovna 79 CZK, PPL door 135 CZK (free above 2 000 CZK B2C), store pickup 30 CZK (free above 200 CZK) ([GME Doprava a platba](https://www.gme.cz/clanek/59/doprava-a-platba)).
- SOS: shipping not read (not part of the recommended split).
- DigiKey CZ: free delivery above 1 800 CZK (banner on the search page).

## Gaps

1. **XT60PW-M**: no stock at TME, SOS, GME or DigiKey; Mouser's search could not be read. TME expects 10 381 pcs on 26-11-2026. LCSC (C98732) has it but is outside the asked supplier list. This is the input connector on the back panel, so its cut-out is worth checking with the real part.
2. **No exact source** in TME/SOS/GME for TYPE-C-31-M-12, PJ-242, PJ-320D, BOOMELE AV-5, the HanElectricity 2x20 socket and the Hong Cheng long-pin header. All six are LCSC-only Chinese parts. The equivalents above are fine for plug-clearance checks, but the PJ-242, PJ-320D and RCA equivalents have **different outlines**, so they do not validate the exact cut-outs of the parts on the board. For a cut-out check with the real parts, one LCSC order of C165948, C49284719, C431535, C18080 (and C98732) would close that gap.
3. **Plug diameters**: only the Amphenol ACPR (Ø13.8 mm) and REAN NYS373 (Ø12.3 mm) diameters were found. The NYS231L 3.5 mm plug and the JC-135 2.5 mm plug bodies are unverified; measure them on arrival.
4. **GME XT60 pair**: brand not stated; "s krytkou" was read as the XT60H sheath.
5. **USB4105-GF-A vs TYPE-C-31-M-12**: footprint compatibility is suggested by a third-party library, not confirmed by drawings.
6. Prices are qty-1 tiers read on 2026-10-26; the EUR figures use an approximate 25 CZK/EUR.
