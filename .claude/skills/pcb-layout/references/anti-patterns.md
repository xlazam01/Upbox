<!-- Split from the PCB placement and routing rules (MartinLaza, 2026-10-28), Section 7. Tags and tiers: ../SKILL.md. -->

## 7. Anti-patterns (one line each)

- Placing decoupling caps after routing other things; a cap next to its own via but far from the pin.
- Vias in a switcher hot loop or between a bypass cap and its IC pin.
- Input capacitor placed after (or farther than) the inductor and output cap.
- FB trace under the inductor/diode, or parallel to a power trace.
- Mirrored SW copper island on the opposite layer.
- Splitting or slotting the ground plane under fast signals or switcher loops.
- A signal crossing a plane gap with no stitching or capacitor.
- Vias or foreign signals on crystal nets or beneath the crystal.
- Copper, vias or components inside an antenna keepout; module centered with cutouts all around.
- Using 50 ohm or 90 ohm widths without confirming against the actual JLC stackup.
- Sense resistors with unequal or shared returns (TMC2209).
- Thermal relief spokes on an exposed pad; mask over thermal vias; unfilled via-in-pad.
- Different pad connections on two ends of a 0402 (tombstoning).
- Relying on solder mask as HV insulation; using IPC-2221 functional tables for mains.
- Mixing IPC-2221 and IPC-2152 current numbers; using a trace-width table without stating oz and rise.
- Trusting hand-typed coordinates; not re-reading the file after an edit.
- Claiming DRC clean without running it (and without refilling zones).
- Editing the .kicad_pcb while KiCad has it open.
- Changing the schematic (pin swaps) without asking.
- Scoring variants with different scripts or unnormalized metrics.
- Treating default weights or [INFERENCE] numbers as validated.
- Autorouting power and critical nets; trusting Freerouting's own DRC.
- Proposing blind/buried vias or via-in-pad on a 2-4 layer prototype tier.
- Optimizing board area before Tier 1 loops pass.
- Ignoring the datasheet layout section because this file did not mention it.
