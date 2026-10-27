# Base Unit in a Hammond 1455L, Extension Module in a printed piggyback

The full v1 connector set needs about 280 mm of panel edge, but a 100 mm-wide board in an aluminium extrusion only gets two ~95 mm end panels. UpBox is therefore split. The Base Unit board (about 100 × 118 mm) slides into the slots of a **Hammond 1455L1201**, a U-channel extrusion whose bottom plate slides out; the aluminium sinks the Base Unit's heat through its top wall. A **3D-printed, taller replacement for that sliding plate** (the belly) houses the optional Extension Module board, facing the Base Unit's bare bottom side, with printed end panels in one piece with it. A Base-only build closes the channel with a flat printed plate instead. The base works alone (MCU, input, Host Output, two 3 A Power Outputs, two Dew Channels with probes, Ambient Sensor, Flat Panel Port, two Stepper Channels, USB-C). The extension adds the second 6 A Power Output, Dew Channels 3-4 and Stepper Channel 3, and carries every spare MCU pin for extras. The boards join over a 2×20 2.54 mm pin link (ADR 0011). A fully printed case remains the DIY alternative.

_Amended 2026-10-27 by [#125](https://github.com/xlazam01/Upbox/issues/125): the Base Unit's 5 A output (J6) was the camera output; it is now the **Host Output**, because a 3 A output cannot run a thin client. The camera moves to a 3 A Power Output. No circuit change._

_Amended 2026-10-25 by [Confirm the enclosure](https://github.com/xlazam01/Upbox/issues/41#issuecomment-6401913292): 1455N → 1455L1201 (the smallest 100 mm profile that clears the Base Unit's parts); mounting moved to the belly side; board link per ADR 0011 instead of an XT30UPB pair._

_Amended 2026-10-26 by [Choose the DFU plunger switch](https://github.com/xlazam01/Upbox/issues/78): the DFU plunger moves from the back panel's upper row to a pinhole on the front panel, at board level; the back panel's upper row keeps the LED light pipes._

_Amended 2026-10-27 by [Decide whether the DFU plunger can be removed](https://github.com/xlazam01/Upbox/issues/102): no DFU button and no pinhole; updates start from the host over USB._

## Considered Options

- **One board, connectors on all four sides (like the earlier ~8 × 8 cm box) in a die-cast Hammond 1590XX**: closest to the existing box, but every builder hand-drills cast walls.
- **1590DD die-cast with two boards side by side**: both boards in one plane, but again hand-drilled walls and no PCB guides.
- **Two 1455 boxes joined by a cable**: no drilling, but two boxes to mount on the rig.
- **1455N (49.7 mm inside) instead of 1455L (27.4 mm)**: the extra height buys nothing once the Extension sits in the belly.
- **1455L801 / 1455J801 (smaller)**: too little board area and end-plate width, and markedly hotter.

## Consequences

- The Base Unit board is about 118 mm long, outside JLCPCB's 100 × 100 mm tier, so its connectors sit right behind both end plates.
- The Base Unit's bottom side carries nothing but the board-link socket, so it is single-sided SMT and the Extension can sit close below it.
- End plates are 1.6 mm JLCPCB FR4 panels (printed plates as an option). The back panel needs two rows: power, stepper and USB-C connectors below, LED light pipes above. The Host Output and both 3 A outputs use the right-angle dual-row 2-circuit Micro-Fit 3.0 to fit.
- The 1/4"-20 + M6 mounting pattern is in the printed belly or plate (heat-set inserts); the aluminium top stays undrilled as the heat wall.
- Plug forces on the Extension go into its board and standoffs; the printed panels only locate the connectors.
- The Extension Module's heat has no aluminium path inside the printed belly.
- Rigs without motors or extra outputs can build the Base Unit only.
