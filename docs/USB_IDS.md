# USB identifiers

| Mode | VID:PID | Product string | Status |
|---|---|---|---|
| Firmware (now) | **1209:0001** | `UpBox` | the shared pid.codes **test** PID: for development, not for release |
| Firmware (planned) | 1209:**2182** | `UpBox` | requested on 2026-12-23: <https://github.com/pidcodes/pidcodes.github.com/pull/1493>. Firmware and Host software change once it is merged ([#403](https://github.com/xlazam01/Upbox/issues/403)) |
| DFU bootloader | 0483:DF11 | `STM32 BOOTLOADER` | the STM32 ROM bootloader, entered with `:31#` |

- VID `0x1209` belongs to [pid.codes](https://pid.codes), which gives PIDs to open-source hardware. The sister devices are OpenWheel (`0x2180`) and AstroUniBoard (`0x2181`).
- The serial number is the MCU unique ID, the same 12 hex digits identify (`:32#`) returns.
- A Host never accepts a box by VID and PID alone, because other devices use the test PID too. It sends `:32#` and accepts only `UPBOX` ([PROTOCOL](PROTOCOL.md), sections 1 and 9).
- Set in `fw/src/platform/usbd_desc.c` (`USBD_VID`, `USBD_PID`).
- After the change, Host software accepts both `0x2182` and `0x0001`, so boxes with older firmware are still found.
