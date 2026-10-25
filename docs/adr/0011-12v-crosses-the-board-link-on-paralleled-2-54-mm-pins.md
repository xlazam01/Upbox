# 12 V crosses the board-to-board link on paralleled 2.54 mm pins

The Base Unit and the Extension Module join through one 2×20 2.54 mm THT pair, a female socket on the Base Unit (LCSC C25503128, 8.5 mm body) and a long-pin male header on the Extension Module (C42163093), carrying 12 V on 8 paralleled pins as well as every signal. This replaces the vertical XT30UPB pair of ADR 0006. The XT30UPB stands about 13.5-14.5 mm mated (Amass gives no figure), while the only 2×13/2×20 socket and header stack LCSC stocks fixes the gap at 11 mm, so the two could not stack without spacers or a measured sample; one connector pair has one known height and one fewer Extended part per board. 12 A over 8 pins is about 1.5 A per contact against a 3 A rating, and about 1.9 A in the worst sustained case (the 6 A output just under its trip plus Dew Channels 3-4 and Stepper Channel 3), which is less margin than the XT30's 15 A but within rating.

## Considered Options

- **XT30UPB pair plus 2×13 socket and header (ADR 0006)**: most current margin, but the heights don't match without a stacked socket or spacer, and the stack height waits on measuring a real pair.
- **Micro-Fit 3.0 lead plus 2×13 IDC ribbon**: no stack-height matching, but loose cables inside the piggyback on a moving rig, a harness to make, and LCSC stocks only right-angle Micro-Fit headers.
- **12 V through current-carrying M3 standoffs or nuts**: no LCSC-stocked part with a current rating.

## Consequences

- Pin allocation: 8 × 12 V, 12 × GND, 2 × 3.3 V (from the Base Unit rail), 18 signals, 2 reserve. The 12 V pins sit in one block at one end, separated from 3.3 V and signals by GND, so a bent pin or solder bridge cannot put 12 V on logic.
- The link carries at most 12 A. There is no fuse on it; the Base Unit's LM5069 hot-swap, upstream of the link, covers a short on the Extension Module's 12 V bus.
- Keying is mechanical only: M3 × 11 mm female-female standoffs, at least three, in an asymmetric pattern. The headers are plain and unshrouded.
- Base Unit parts under the Extension Module footprint are limited to 9 mm, so bulk electrolytics sit outside it or are low-profile.
- The socket is fitted on every Base Unit, so a Base-only box exposes no live male pins. Fitting or removing the Extension Module is a power-off job; firmware detects it by its I2C devices answering, not by a presence pin.
