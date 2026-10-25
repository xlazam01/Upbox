# Base Unit in a Hammond 1455N, Extension Module in a printed piggyback

The full v1 connector set needs about 280 mm of panel edge, but a JLCPCB cheap-tier board (≤ 100 mm wide, 2 layers, 1 oz) in an aluminium extrusion only gets two ~95 mm end panels. UpBox is therefore split. The Base Unit board sits in the slots of a Hammond 1455N extrusion, which sinks its heat. A 3D-printed, taller replacement for the extrusion's sliding belly plate, plus printed front and back panels, houses an optional Extension Module board stacked above it. The base works alone (MCU, input, camera output, two 3 A Power Outputs, two Dew Channels with probes, Ambient Sensor, Flat Panel Port, two Stepper Channels, USB-C). The extension adds the second 6 A Power Output, Dew Channels 3-4 and Stepper Channel 3, and carries every spare MCU pin for extras. The boards join with a vertical XT30UPB pair for 12 V (taken after the base's hot-swap protection) and a tall 2.54 mm socket and header for signals, all hand-solderable. _Superseded by ADR 0011: 12 V crosses on paralleled pins of a single 2×20 2.54 mm pair; the XT30UPB pair is dropped._ A fully printed case remains the DIY alternative.

## Considered Options

- **One board, connectors on all four sides (like the earlier ~8 × 8 cm box) in a die-cast Hammond 1590XX**: closest to the existing box, but every builder hand-drills cast walls.
- **1590DD die-cast with two boards side by side**: both boards in the cheap tier, but again hand-drilled walls and no PCB guides.
- **Two 1455N boxes joined by a cable**: no drilling, but two boxes to mount on the rig.

## Consequences

- The mated XT30UPB board-to-board height is not dimensioned by Amass (male 10.7 mm and female 9.4 mm above PCB; estimated 13.5-14.5 mm mated). It must be measured on a real pair before the PCBs are committed, and the standoffs and signal header chosen to match. _No longer applies: ADR 0011 drops the XT30UPB and fixes an 11 mm gap._
- Printed panels must hold connectors against plug forces (thick walls, screw bosses).
- Rigs without motors or extra outputs can build the Base Unit only.
