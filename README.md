# UpBox

UpBox is an open-source, buildable-by-others controller box that powers and drives the accessories of one astronomy rig over a single USB link to the host. Terms are defined in [`GLOSSARY.md`](GLOSSARY.md); decisions are recorded in [`docs/adr/`](docs/adr/).

## Repository layout

| Directory | Contents |
|---|---|
| [`docs/`](docs/) | ADRs, requirements, research notes |
| [`hw/`](hw/) | Schematic generator and KiCad hardware design (ADR 0008) |
| [`cad/`](cad/) | Enclosure CAD sources and STEP/STL exports |
| [`fw/`](fw/) | Firmware: STM32Cube HAL/LL on the STM32G0B1, PlatformIO (ADR 0001) |
| [`sw/`](sw/) | Host software: UpBox ASCOM Driver, Control App, UpBox INDI Driver and the protocol libraries (ADR 0002, ADR 0016) |

## Licences

Each directory carries its own `LICENSE` file and source files carry SPDX headers (ADR 0003).

| Part | Licence |
|---|---|
| Hardware (`hw/`) and CAD (`cad/`) | CERN-OHL-S-2.0 |
| Firmware (`fw/`) | GPL-3.0-or-later |
| UpBox ASCOM Driver and Control App (`sw/`) | GPL-3.0-or-later |
| UpBox INDI Driver (`sw/indi-driver/`) | GPL-2.0-or-later |
| C++ and .NET protocol libraries (`sw/protocol/`) | MIT |
| Documentation (`docs/`) | CC-BY-SA-4.0 |

## Building

- Firmware: `pio run -d fw` builds the target, `pio test -d fw -e native` runs the host-side unit tests.
- Host software: `dotnet build sw/UpBox.sln`, `dotnet test sw/UpBox.sln` (.NET 8 SDK).
