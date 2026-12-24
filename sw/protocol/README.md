# Protocol libraries

Libraries that speak the UpBox host protocol (line-based ASCII over USB CDC). They are MIT-licensed so they can sit inside both the GPL-3 firmware and the GPL-2 UpBox INDI Driver, and so third parties can talk to an UpBox without licence friction (ADR 0003).

- `cpp/`: the C++ library shared by the firmware and the UpBox INDI Driver. So far the command framing and the error codes; a PlatformIO library (`library.json`).
- `dotnet/`: the .NET library shared by the UpBox ASCOM Driver and the Control App (`netstandard2.0`, ADR 0016). `RigProfile` reads, checks, compares and writes the [Rig Profile files](../../docs/PROFILES.md), and `LoadProfileAsync` loads one into the box completely or not at all. `IBoxSession` is a connection to a box: `BoxSession` opens the port itself, `DriverSession` works through the ASCOM driver. `FirmwareFile` checks a firmware `.bin` before an update. `CommandInfo` names every command, puts its answer into words and tells which commands a user should confirm: a new command or field of the protocol belongs there too, and a test compares it with PROTOCOL.
- `testdata/`: the test vector of the profile CRC, for the firmware and every library.

Run the .NET tests with `dotnet test` in `sw/`. The ones against the [simulator](../../fw/sim/README.md) are skipped unless the environment variable `UPBOX_SIM` holds the path of the program, and the ones on the built firmware files unless `UPBOX_FIRMWARE` holds the path of `fw/.pio/build`.
