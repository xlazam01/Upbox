---
title: For builders and developers
description: Where the protocol, requirements, decisions and sources are.
---

The UpBox is open: hardware, firmware and software are in [one repository](https://github.com/xlazam01/Upbox). Most documents there are still drafts.

## On this site

- [All settings](/Upbox/technical/settings/)
- [All error codes](/Upbox/technical/error-codes/)

## Talking to the box

- [Serial protocol](https://github.com/xlazam01/Upbox/blob/main/docs/PROTOCOL.md): USB serial, commands, answers, status lights
- [Settings and Rig Profiles](https://github.com/xlazam01/Upbox/blob/main/docs/PROFILES.md)

## What it must do, and why

- [Requirements](https://github.com/xlazam01/Upbox/tree/main/docs/requirements), per part of the box, with the [connector list](https://github.com/xlazam01/Upbox/blob/main/docs/requirements/CONN-connector-list.md)
- [Decisions (ADRs)](https://github.com/xlazam01/Upbox/tree/main/docs/adr)
- [Glossary](https://github.com/xlazam01/Upbox/blob/main/GLOSSARY.md)

## Sources

| Part | Start here | Licence |
|---|---|---|
| Hardware: schematic and board | [hw](https://github.com/xlazam01/Upbox/blob/main/hw/README.md) | CERN-OHL-S-2.0 |
| Enclosure | [cad](https://github.com/xlazam01/Upbox/blob/main/cad/README.md) | CERN-OHL-S-2.0 |
| Firmware (STM32G0) | [fw](https://github.com/xlazam01/Upbox/tree/main/fw), with a [simulator](https://github.com/xlazam01/Upbox/blob/main/fw/sim/README.md) | GPL-3.0-or-later |
| Control App | [sw/control-app](https://github.com/xlazam01/Upbox/blob/main/sw/control-app/README.md) | GPL-3.0-or-later |
| ASCOM driver | [sw/ascom-driver](https://github.com/xlazam01/Upbox/blob/main/sw/ascom-driver/README.md) | GPL-3.0-or-later |
| INDI driver | [sw/indi-driver](https://github.com/xlazam01/Upbox/blob/main/sw/indi-driver/README.md) | GPL-2.0-or-later |
| Protocol libraries (C++, .NET) | [sw/protocol](https://github.com/xlazam01/Upbox/blob/main/sw/protocol/README.md) | MIT |
| Documentation, this site | [docs](https://github.com/xlazam01/Upbox/tree/main/docs) | CC-BY-SA-4.0 |
