# Protocol libraries

Libraries that speak the UpBox host protocol (line-based ASCII over USB CDC). They are MIT-licensed so they can sit inside both the GPL-3 firmware and the GPL-2 UpBox INDI Driver, and so third parties can talk to an UpBox without licence friction (ADR 0003).

- `cpp/`: the C++ library shared by the firmware and the UpBox INDI Driver. Added with the first protocol slice.
- `dotnet/`: the .NET library shared by the UpBox Server and the Control App.
