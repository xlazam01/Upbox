# Mixed licences, one per top-level directory

UpBox uses reciprocal licences by default so that forks of a community box stay open: CERN-OHL-S-2.0 for hardware and CAD, GPL-3.0-or-later for firmware, the UpBox ASCOM Driver and the Control App, and CC BY-SA 4.0 for docs. There are two deliberate exceptions. The UpBox INDI Driver is GPL-2.0-or-later because that is the indi core norm and it is aimed upstream. The C++ and .NET protocol libraries are MIT because the C++ one sits inside both the GPL-3 firmware and the GPL-2 INDI driver, and because third parties (NINA plugins, other apps) should be able to talk to an UpBox without licence friction. Each top-level directory carries its own LICENSE file, source files carry SPDX headers, and the root README has the licence table.

## Considered Options

- **One licence for everything**: impossible, since GPL-3-only firmware code could not be shared with a GPL-2 INDI driver, and a copyleft protocol library would deter third-party integrations.
- **Permissive everywhere (MIT, CERN-OHL-P)**: simplest, but allows closed commercial derivatives of the box.
