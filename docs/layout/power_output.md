# Power Output: layout constraints

`[placement.power_output]` (PO1–3, still the `seed.py` table), `[placement.power_output_4]` (Dew Channel 1, J9) and `[placement.power_output_5]` (Dew Channel 2, J10) in `hw/base_unit/board.toml`. PO4 and PO5 are laid out here; PO1–3 are still open in #116. Status values as in [input_protection.md](input_protection.md).

## Documents

| Part | Role | Document | Layout guidance |
|---|---|---|---|
| BTS7008-1EPP | U1 | Infineon datasheet Rev 1.11 (2024-07-29), §4.4 | Thermal only: Fig 5–8 PCB setups, Fig 9 Zth, Fig 10 Rth against cooling area (1s0p) |
| AV-5 RCA jack | J9, J10 | BOOMELE AVK3.662.0005 (2006), one drawing | Footprint only: two slotted pins 3.9 and 4.4 mm apart, a 10 mm body. No current rating; the BOM gives none either |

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
| PO-L1 | T1 | #80 rule 2 as restated in #116 ([thermal-path.md](../design/thermal-path.md)): RthJA ≤ 70 K/W per switch, met by ≥ 8 exposed-pad vias into the unbroken In2 +12V plane and top VS copper around the package | ok, PO4 and PO5: 8 vias (2 × 4, 0.3 mm), In2 solid under both switches, VS strip and wings on top, B.Cu island. Replaces D1 |
| PO-L2 | T1 | OUT from the OUT pins (8–10, 12–14) to the load connector, sized for the channel (3 A class, 3.3 A carrier; the sheet's 6 A, PO-01) | ok: F.Cu pour 6.3 mm wide from the OUT pins straight down to J9 pin 1 (pad covered), 8 mm from U1's centre (was 19 mm before the block slid down to J9, MartinLaza 2026-10-29). IPC-2221 needs 1.56 mm at 3.3 A, about 3.6 mm at 6 A |
| PO-L3 | T1 | CVS and CVSGND at VS and GND, small loop (block test #105) | check: CVS.1 → U1.15 ≤ 4, CVSGND.2 → U1.1 ≤ 4 |
| PO-L4 | T1 | Control and sense parts at their pins: IN, DEN, IS, the GND resistor (block test) | check: RIN, RDEN, RGND, RSENSE, RIS_PROT at ≤ 2.5–3.5 mm, facing |
| PO-L5 | T2 | Nothing in the OUT path to the connector | ok: H2 moved from (11.5, 92) to (30.5, 99), out of PO4's rect (MartinLaza, 2026-10-29) |
| PO-L6 | T2 | PO5 as PO4 (#116) | ok: PO4's table turned the same way at J10 (U1 at (41.5, 100.5)); the strip and left wing stop at board x 34.5, clear of H2's keep-out (x 27–34). Checks PO-L2 to PO-L4 pass for U1501 with the same distances |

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

## PO1–3: open (#116)

The top-edge outputs can't be turned straight to their connectors yet; this needs a decision.

- **Connectors** (Micro-Fit 2×1, fixed): J6 (PO1, Host 5 A) at x 26.6, J7 (PO2) at 36.6, J8 (PO3) at 46.6. Pin 1 (OUT) is at y 8.1, the far pin; pin 2 (GND) at y 11.1 sits between it and the switch.
- **Switches** (R1 rects): x 37.5, 48.5 and 59.5, each about 11 mm right of its connector.
- **J6's column is taken:** H3 (keep-out x 23–30, y 12.5–19.5, #178) and the Input Protection copper (x 23.5–32, y 20–28) sit under J6.
- **Width:** PO4's parts need about 11 mm across, against a 10 mm connector pitch, so three switches can't sit side by side under three connectors without a tighter layout.
