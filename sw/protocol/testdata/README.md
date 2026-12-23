# Test data

The test vector of the Rig Profile CRC ([PROFILES](../../../docs/PROFILES.md) section 2). Every program that computes the CRC tests against these two files: the firmware, `fw/tools/upbox.py` and the .NET library.

| File | Content |
|---|---|
| `example.upbox.json` | A complete profile file, with every `P` key |
| `example.crc` | Its CRC: eight upper-case hex digits and LF |

A test reads `settings`, computes the CRC-32 (zlib) over `key=value` plus LF in ascending key order, and compares. Because the file has every key, no defaults are needed. Some values contradict the defaults of others (`in.trip_ma` and `in.warn_ma`), so a box that checks the rules between settings too early refuses the load. One name contains `"` and `\`, which JSON escapes and the CRC does not.

`python fw/tools/check_settings.py` (CI) checks that the file has exactly the firmware's `P` keys and that the CRC is right. When a setting is added or removed, change the file and put the CRC that the tool prints into `example.crc`.
