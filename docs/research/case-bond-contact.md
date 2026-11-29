# Case bond: how the extrusion reaches the board (2026-11-29)

Question from review 2026-11-29, item 1.5: the Hammond 1455L1201 extrusion floats. The board now has RCS 1 MΩ ‖
CCS 100 nF 50 V (10 nF 1 kV until the package audit of 2026-11-29) from the solder pad TP303 `CASE` to GND. This note covers the contact from that pad to the case.

## Answer

- **Board edge in the card slot: no.** Anodised aluminium is an insulator, and the slot gives no contact force.
- **A spring finger assembled by JLCPCB: possible, but it has nothing to press on in this box.**
- **Recommended: a wire from TP303 to a plated screw hole of the back end plate.** The Hammond thread-rolling screw
  cuts its own bare contact into the extrusion.

## The enclosure

- Hammond 1455L1201, clear anodised 6063 (ADR 0006). Board 99.0 mm wide in a 100.00 mm slot-root span, 2.0 mm
  engagement per side; board top 7.24 mm above the inside bottom; inside height 27.36 mm (`hw/base_unit/board.toml`).
- Hammond drawing: slots 2.00 mm wide, ribs 1.50 mm, span 100.00 ± 0.51 mm, four corner screw bosses for #6
  thread-rolling screws, end-plate holes Ø4.19 mm on a 95.00 × 22.48 mm pattern, polycarbonate bezels between end
  plate and extrusion (https://www.hammfg.com/files/parts/pdf/1455L1201.pdf).
- End plates are 1.6 mm FR4 from JLCPCB. The belly is a printed plastic part.

## Options

**A. Exposed copper on the board edge, riding in the slot.**
- Anodic oxide has to be removed or masked for grounding (https://www.finishing.com/30/31.shtml,
  https://www.protocase.com/resources/faq/finishes). Hammond publishes no film thickness.
- The slot is 0.4 mm looser than the board and the span tolerance is ± 0.51 mm, so the contact has no defined force.
- Hammond's own EMC version (1457-EMI) uses a conductive gasket, not the anodised surfaces.
- JLCPCB edge plating needs ENIG and is not offered with Economic assembly
  (https://jlcpcb.com/help/article/pcb-design-instructions-for-edge-plating).
- It would work only with the slot scraped bare in every box.

**B. Spring finger or pogo pin on the board.**
- JLCPCB stocks several as Extended parts, for example Harwin S1791-42R (C3308703, 4 mm free height), TE 2199248-6
  (C3308715, 1.6 mm), a generic 4.3 mm finger (C2826517) and a 12 mm SMD pogo pin (C5221289). Stock figures came
  from a third-party mirror of the JLC library, not the JLC site.
- Nothing is in reach: the top wall is about 18 mm above the board and anodised, the slot rib leaves 0.4 mm, the
  bottom faces the plastic belly, and the end plate stands at right angles 1.0 mm away.

**C. Through the end-plate screw (recommended).**
1. Back end plate (XT60 and USB end): make one upper screw hole plated, with bare rings on both faces, joined to a
   solder pad on the inner face. It is an ordinary PCB feature and costs nothing.
2. Solder 30–40 mm of flexible wire from that pad to TP303 on the board.
3. Drive the #6 thread-rolling screw. No scraping is needed.
4. Check: under 1 Ω from TP303 to a screw head at the front end.

**Fallback without changing the plate:** a #6 / M3.5 ring terminal under the same screw head, wired to TP303.

**Not recommended as the bond:** the USB-C or RCA shells (the USB shell has its own 1 MΩ ‖ 4.7 nF, and the fit in
the cut-out is loose).

## Not verified

- Whether the two lower screw bosses belong to the aluminium body or to the slide-out belly, which this build
  replaces with a printed part. Use an upper screw until that is checked on a real box.
- Whether the build keeps the polycarbonate bezels.
- A countersunk screw in a plain FR4 hole touches only the hole rim: use a pan-head screw or have the hole
  countersunk.
- Contact forces and assembly surcharge of the spring fingers (not needed for option C).
