# Power Output: layout constraints

`[placement.power_output_top]` (PO1–3), `[placement.power_output_4]` (Dew Channel 1, J9) and `[placement.power_output_5]` (Dew Channel 2, J10) in `hw/base_unit/board.toml`. PO4 and PO5 are laid out here, and PO1–3 since #116 O1b. Status values as in [input_protection.md](input_protection.md).

## Documents

| Part | Role | Document | Layout guidance |
|---|---|---|---|
| BTS7008-1EPP | U1 | Infineon datasheet Rev 1.11 (2024-07-29), §4.4 | Thermal only: Fig 5–8 PCB setups, Fig 9 Zth, Fig 10 Rth against cooling area (1s0p) |
| RCJ-04x RCA jack | J9, J10 | Same Sky RCJ-04 rev 1.07 (10/15/2026), linked in `docs/research/front-jacks-same-sky.md` | Footprint only: slotted pins 4.0 and 8.5 mm behind the face, two front studs in NPTH slots, a 10 mm body. No current rating |
| Micro-Fit 2×1 option | J17, J18 (DNP) | Molex 43045-0200, KiCad footprint | Overlaps the RCA (#188): only one is fitted per channel |

## What the BTS7008 thermal data says

- **What the copper areas in Fig 10 (1s0p) assume:** 70 µm (2 oz) copper (Fig 5). On that:
  - footprint only: 121 K/W;
  - 100 mm²: about 96 K/W;
  - 200 mm²: about 70 K/W;
  - 300 mm²: about 51 K/W;
  - 400 mm² and more: about 43 K/W.
- **The 2s2p case** (two inner planes with exposed-pad vias, Fig 6 and 8) settles at **about 33 K/W** (Fig 9).
- On this board VS is `+12V_IN`, which is the whole In2 plane. Exposed-pad vias into it are the 2s2p path. The top-layer area is the 1s0p path, on 1 oz instead of 2 oz.

## Constraints (PO4)

| ID | Tier | Constraint (source) | Status |
|---|---|---|---|
| PO-L1 | T1 | #80 rule 2 as restated in #116 ([thermal-path.md](../design/thermal-path.md)): RthJA ≤ 70 K/W per switch, met by ≥ 8 exposed-pad vias into the unbroken In2 +12V plane and top VS copper around the package | ok, all five: 8 vias (2 × 4, 0.3 mm), In2 solid under both switches, VS strip and wings on top, B.Cu island. Replaces D1 |
| PO-L2 | T1 | OUT from the OUT pins (8–10, 12–14) to the load connector, sized for the channel (3 A class, 3.3 A carrier; the sheet's 6 A, PO-01) | ok: F.Cu pour 6.3 mm wide from the OUT pins straight down to J9 pin 1 (pad covered), 10.7 mm from U1's centre (U1 2.2 mm up for the Micro-Fit option, #188). A side piece 4.4 mm across (filled, board y 107.6–112.0) feeds the Micro-Fit option's pin 1, 3.5 mm right of J9, towards its Dew Probe J4: review item, `--check` measures the straight run to J9.1. IPC-2221 needs 1.56 mm at 3.3 A, about 3.6 mm at 6 A |
| PO-L3 | T1 | CVS and CVSGND at VS and GND, small loop (block test #105) | check: CVS.1 → U1.15 ≤ 4, CVSGND.2 → U1.1 ≤ 4 |
| PO-L4 | T1 | Control and sense parts at their pins: IN, DEN, IS, the GND resistor (block test) | check: RIN, RDEN, RGND, RSENSE, RIS_PROT at ≤ 2.5–3.5 mm, facing |
| PO-L5 | T2 | Nothing in the OUT path to the connector | ok: H2 moved from (11.5, 92) to (30.5, 99), out of PO4's rect (MartinLaza, 2026-10-29), then to (23.7, 99) for Dew Probe 1 (#194) |
| PO-L6 | T2 | PO5 as PO4 (#116) | ok: PO4's table turned the same way at J10 (U1 at (41.5, 98.3)); the strip and left wing stop at board x 34.5, clear of Dew Probe 1 (x 27.5–34). Checks PO-L2 to PO-L4 pass for U1501 with the same distances |

## Deviations

D1 approved by MartinLaza on PR #182, 2026-10-29. Superseded in #116 by the restated #80 rule 2, which PO4 meets; kept for the record.

- **D1: PO4 has 128 mm² of top VS copper, not 300 mm² (PO-L1).**
  - **Why:** the rect leaves room for a strip between the pin rows and two wings beside the package, nothing more.
  - **The heat path:** 8 exposed-pad vias into the In2 +12V plane (the datasheet's 2s2p case, about 33 K/W) plus a 51 mm² B.Cu island.
  - **The bound** [INFERENCE]: count only the top copper and add a margin for 1 oz, about 95 K/W. At 50 °C ambient:
    - 3.3 A dissipates 0.175 W (R_on hot 16.1 mΩ, #80), so Tj is about 67 °C;
    - the sheet's 6 A dissipates 0.58 W, so Tj is about 105 °C;
    - both are under the 120 °C limit (PO-10).
- **Earlier estimate corrected:** the R1 floorplan proposal (#113) put PO1–3's 248 mm² at "about 55 K/W". Fig 10 reads about 60 K/W at 250 mm² on 2 oz, so the #80 recheck in #116 should use the plane path, not top area alone.

## PO1–3 (#116 O1b)

Approved by MartinLaza on PR #184, 2026-10-29: option O1b of `hw/spikes/floorplan_113/PO_options.png`.

- **Connectors** (Micro-Fit 2×1, fixed): J6 (PO1, Host 5 A) at x 26.6, J7 (PO2) at 36.6, J8 (PO3) at 46.6. Pin 1 (OUT) is at y 8.1, the far pin; pin 2 (GND) at y 11.1.
- **Layout:** `[placement.power_output_top]`, PO4's table packed to 9.7 mm across for the 10 mm pitch, turned so the OUT pins face up. U1 at y 19.6, centred 0.15 mm left of pin 1.
- **OUT pour:** 6.3 mm wide from the OUT pins to y 6.6, past pin 1. Where it passes the GND pin it splits into two legs of 1.9 mm, 3.8 mm together against the 3.6 mm IPC-2221 needs at 6 A (PO-L2).
- **Thermal (PO-L1):** 8 EP vias into In2, the B.Cu island and the VS strip; the three strips join into one +12V band. No wings.
- **What moved for it:**
  - H3 went from (26.5, 16) (#178 P3) to (58.5, 21), under J11. Screwdriver access and the Extension supports are to be checked on the #100 dummy.
  - Input Protection gave up `[21, 13, 32, 28]` under J6, which held no parts.
  - The VIN_RAW spine lost its spare pour there: J1 → bulk is now 72.2 mm at 60 oz·mm (was 65.6), PB-10 0.1354 W of 0.14 W, PB-08 design case 50.20 °C of 50.5.
- **Freed for #117:** x 32–51.5, y 29–44 and x 51.5–65, y 13–29 (less H3's keep-out).
