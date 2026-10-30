# Dew Probe: layout constraints

`[placement.dew_probe]` in `hw/base_unit/board.toml`, one table for both instances: Dew_Probe_1 at J4, Dew_Probe_2 at J5. The two PJ-320D jacks sit the same way round, so the blocks differ only in `at`. Status values as in [input_protection.md](input_protection.md).

## Documents

| Part | Role | Document | Layout guidance |
|---|---|---|---|
| USBLC6-2SC6 | UESD | ST Doc ID 11265 Rev 5 (Oct 2011), `hw/datasheets/st-usblc6-2-datasheet.pdf` | Yes: p. 4–5 (Fig. 6, 7: parasitic inductance of the I/O, VBUS and GND tracks), p. 6 (as close as possible to the connector), Fig. 18 (layout with 100 nF at VBUS) |
| 10 kΩ 1 % pull-up, 1 kΩ + 100 nF filter | RPU, RS, CF | Generic 0402 parts | None. The topology is from REQ-SN (`VREF_PROBE → RPU → PROBE → RS → ADC`, CF at the ADC end) |
| PJ-320D 3.5 mm jack | J4, J5 | Fixed part in `[[part]]` | Footprint only. Tip (PROBE) pad faces the board's inside, top left |

## Constraints

| ID | Tier | Constraint (source) | Status |
|---|---|---|---|
| DP-L1 | T1 | The clamp as close as possible to the connector, in the path jack → clamp → circuit (USBLC6 p. 6; pcb-layout protection at the connector) | ok: UESD turned 90° so pin 1 (I/O1) faces J4/J5's tip pad straight below it. UESD.1 is 4.8 mm from the tip pad centre, 3.5 mm pad edge to pad edge. RPU and RS tap PROBE on the far side of pin 1 |
| DP-L2 | T1 | Short I/O, VBUS and GND tracks: each 6 nH adds to the clamp voltage (USBLC6 p. 4–5, Fig. 6, 7) | check + review: GND pin 2 has a solid F.Cu pour to 2 vias into the In1 GND plane (placement review 10, `copper` rows). Routing (#119): take PROBE from the tip pad onto pin 1's pad and on to RPU/RS from there, so no stub hangs off the line |
| DP-L3 | T1 | 100 nF at the VBUS pin (USBLC6 Fig. 18) | **#172:** check CVBUS.1 → UESD.5 ≤ 2.0 (1.48 on both probes), facing: CVBUS (C502, C602) stands above pin 5, +3V3 pad down, GND pad up with 2 vias |
| DP-L4 | T1 | Passives at and facing the node they serve (placement review 1, 2) | check: RPU.2 → UESD.1 ≤ 1.5 (1.29), RS.1 → UESD.1 ≤ 2.0 (1.66), CF.1 → RS.2 ≤ 1.5 (1.04), all facing |
| DP-L5 | T1 | The filter at the ADC end of RS (REQ-SN topology; SN-14 strike step assumes RS between the clamp and CF) | ok: CF sits at RS.2 inside the block. Review below |
| DP-L6 | T1 | Capacitor and TVS pads to the plane through ≥ 2 vias (placement review 10; PW-12) | check: CF.2 gets 2 fan-out vias (C prefix). ok: UESD.2 gets its 2 vias from the block's `copper` rows. The `[fanout] multi` check only knows the C and D prefixes, so it can't count them |
| DP-L7 | T2 | Inside the block rects, clear of H2's keep-out [27, 95.5, 34, 102.5] | ok: Dew_Probe_1 courtyards span x 20.5–26.0, y 98.9–103.1, the ESD pour and its vias end at x 25.65, y 103.9. Dew_Probe_2 spans x 50.0–55.5, the same y |

## Review items (#120)

- **CF at the jack, not at the MCU.** The floorplan puts the whole sheet at the jack (block rects), so ADC runs about 45 mm to the MCU after the filter. The charge-sharing figure (SN-08/SN-09) doesn't depend on where CF is: the trace adds mΩ and nH to a 100 nF reservoir. Noise picked up on that trace is not filtered. Routing (#119) should keep ADC and VREF_PROBE over the unbroken In1 plane and away from the Power Output switches and the Light Output buck (AN-32).
- **ADC and VREF_PROBE leave upwards** from RS.2/CF.1 and RPU.1 at x ≈ 21 (Dew_Probe_1). Between that and the rect's left edge (x 20, PO4's copper beyond it) there is about 1 mm for a track. The column above, x 20–27 up to y 92, is free.

## Schematic findings (the schematic is frozen, G2)

- **S1 (closed by #172):** no 100 nF at UESD's VBUS pin (+3V3). USBLC6 Fig. 18 puts 100 nF there, which gives the clamp's rail diode a low-impedance return. Added as CVBUS (C1525) and checked under DP-L3. On Dew_Probe_2 the cap's GND pad and vias sit just inside Stepper Channel 1's `VMOT bar` outline (y < 97.7), which the pour clears round.
