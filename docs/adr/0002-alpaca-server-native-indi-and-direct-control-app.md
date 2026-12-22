# Alpaca server, native INDI driver, and a Control App that opens the port itself

_Amended 2026-12-22 by [ADR 0016](0016-ascom-com-driver-first-shared-by-all-programs.md): ASCOM support is a classic COM driver first, and Alpaca comes after v1. On Windows the Control App goes through that driver, so it works while NINA is connected. The native INDI driver stays as described here._

Three Host programs reach an UpBox over the same serial protocol, and only one holds the port at a time. ASCOM support is the UpBox Server, an Alpaca server with no classic COM driver (COM-only clients use the Chooser's Dynamic COM Drivers). INDI support is a native C++ driver that talks to the box directly, aimed at indi core. The Control App is a separate desktop program that opens the serial port itself rather than going through the UpBox Server, because a single, direct connection path keeps it simple; the cost is that it cannot run while NINA or INDI holds the port.

## Considered Options

- **Classic COM Local Server**: ASCOM calls COM historic and recommends Alpaca for new devices; COM also gives no way to share the port across functions.
- **INDI driver as a client of the UpBox Server**: would force Raspberry Pi users to run a .NET server under INDI.
- **Control App as the UpBox Server's web UI, or as its Alpaca client**: avoids port exclusivity, but gives the app two connection paths or ties it to the server; rejected for simplicity.

## Consequences

- The serial protocol must cope with a client connecting cold at any time, since the port changes hands between programs.
- Two protocol libraries: C++ shared by firmware and the INDI driver (must be permissively licensed to sit in both), .NET shared by the UpBox Server and the Control App.
