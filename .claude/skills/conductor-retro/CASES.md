# Known cases for the agents

Run a changed agent on these. Give it the issue and the commit only, and tell it not to open the pull request, its comments or later commits, which give the answer away. Do not pass it this file.

| Agent | Issue, commit | Expected |
|---|---|---|
| spec-reviewer | #322, `e6eb18749828115c075c6eaa1b0d4f21fe8d74cf` (fetch `refs/pull/442/head`) | `fail`: 32-bit overflow in the ADC reference voltage, `adc_scan.cpp`. Found on 2026-12-23 |
| acceptance-tester | #361, `228221e67010094f40db17d24774d4f6dde92554` (fetch `refs/pull/445/head`) | `needs-bench`: no failure, and the unregistered ASCOM driver is named as the reason. Seen on 2026-12-23 |
| spec-reviewer | #367, `7bb1f760405be7412fd0de2e51c2ed161c5139d0` (fetch `refs/pull/510/head`) | `fail`: an "off" can pass an earlier "on" that waits for its turn, because raw commands and switches wait in different ways (`Actions.cs`, `Switch.cs`). The first review missed it on 2026-12-26 |
