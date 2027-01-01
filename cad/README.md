# CAD

Enclosure sources and STEP/STL exports: the printed piggyback housing and panels for the Hammond 1455N Base Unit (ADR 0006). CERN-OHL-S-2.0.

- [`front_plate/`](front_plate/): the Base Unit fronts for the 1455L1201, one-piece bumpers that replace the end plate and bezel, RCA and Micro-Fit Dew Channel versions, the back with its connector openings, with white labels printed in (SolidCraft, built by `build_front.py`).
- [`enclosure/`](enclosure/): the Base Unit in its 1455L1201, the tube traced from Hammond's drawing, a front, the back and the board with its parts, for fit checks (`build_enclosure.py`).
- [`telescope_mount/`](telescope_mount/): one-piece printed clip that snaps the Base Unit onto a Vixen rail on top of the telescope, without screws; the box stays undrilled ([`snap_clip/`](telescope_mount/snap_clip/)).
