---
status: accepted
---

# UpBox speaks the OpenWheel family protocol, with settings addressed by key

UpBox uses the serial protocol of its sister devices OpenWheel and AstroUniBoard: `:NN,params#` commands, one reply per command, the common block 20–49 with the same numbers, the same error codes, and the rule that a Host must identify the box before anything else is accepted. This replaces the encoding decided in [#9](https://github.com/xlazam01/Upbox/issues/9) (keyword lines such as `PWR 1 ON` and one `GET STATUS`). The rest of #9 stands: USB CDC, strict request and response, nothing unsolicited, integer units, and outputs that keep their state when the Host goes away. Chosen by MartinLaza on 2026-12-22.

The family gives every setting its own pair of command numbers. UpBox has around a hundred settings, more than two digits can hold, so settings have names instead: one command reads a key, one writes it, one describes it. A Rig Profile is then a list of those keys (ADR 0015), and a new setting needs no new command.

## Considered Options

- **Keyword lines (#9)**: easier to read in a terminal and free of number limits, but UpBox would need its own parser, Host library and test tools.
- **Family protocol with a command pair per setting**: closest to the sister devices, but the numbers run out and every new setting changes the protocol.

## Consequences

- The C# transport, port detection and identify code of the sister drivers, and `dfu_flash.py`, can be reused. The bring-up firmware already answers `:25#`, `:31#` and `:32#`.
- UpBox is the third device of the family. AstroUniBoard's ADR 0001 says a shared library is considered at that point; that decision is still open.
- Error codes stay unique across the family. UpBox adds 18–21, which must be reserved in the other two documents.
- State is read per block in a few short commands instead of one `GET STATUS`.
