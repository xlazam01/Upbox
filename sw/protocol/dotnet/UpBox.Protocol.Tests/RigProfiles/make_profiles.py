# SPDX-License-Identifier: MIT
"""Writes the files the Rig Profile tests compare with, from docs/PROFILES.md section 2 alone.

A second implementation in Python, so the .NET library is not tested against itself. `fw/tools/upbox.py profile` is
compared with the same files (fw/sim/tests/test_profile_files.py), so both programs write the same bytes (#381).

  python make_profiles.py

settings.txt holds the `:53` answers of all settings. It is a snapshot of the firmware's table: the test vector must
not move when a default changes, so it is only made anew with --settings.
"""
import json
import pathlib
import re
import sys
import zlib

HERE = pathlib.Path(__file__).resolve().parent
TABLE = HERE.parents[4] / "fw/lib/upbox_control/src/upbox/settings_table.inc"
ROW = re.compile(r'^UPBOX_SETTING\(\w+, "([^"]+)", \d+, k(\w)\w+, k(\w)\w+, (-?\d+), (-?\d+), (-?\d+)\)', re.M)

EXAMPLE = {"dew.1.name": "Main scope", "dew.1.offset": 30, "mot.1.max": 60000, "mot.1.name": "Esprit focuser",
           "mot.1.run_ma": 800, "po.2.boot": 1, "po.2.name": "Camera", "po.2.protect": 1}
HOST = {"sky_angle_offset": -12.5, "zeta": {"list": [1, "two", None, True, [], {}], "empty": {}}, "alpha": "Čáp \"x\" \\ /"}

NUMBERS = """"host": {
    "b": 1.50,
    "a": [
      1E+3,
      -0,
      123456789012345678901234567890,
      0.1000000000000000055511151231257827
    ]
  }"""


def write(name, data):
    (HERE / name).write_bytes(data.encode("utf-8"))


def profile(name, revision, notes, settings, host):
    return json.dumps({"format": "upbox-profile", "format_version": 1, "name": name, "revision": revision, "notes": notes,
                       "settings": dict(sorted(settings.items())), "host": host}, indent=2, ensure_ascii=False) + "\n"


def main():
    if "--settings" in sys.argv:
        rows = ROW.findall(TABLE.read_text(encoding="utf-8"))
        write("settings.txt", "".join(
            f"{key},{scope},{kind.lower()},{low},{high},{'' if kind == 'T' else default}\n"
            for key, scope, kind, low, high, default in rows))
    rows = [line.split(",") for line in (HERE / "settings.txt").read_text(encoding="utf-8").splitlines()]
    defaults = {r[0]: r[5] if r[2] == "t" else int(r[5]) for r in rows if r[1] == "P"}
    example = {**defaults, **EXAMPLE}

    write("example.upbox.json", profile("Esprit 100", 3, "Camera on output 2, mount on output 3.", example, {}))
    write("texts.upbox.json", profile("Shed 2", 12, "Příliš žluťoučký kůň 🔭\n\ttab \"quoted\" back\\slash /\x01\x7f\u2028", example, HOST))
    # numbers keep their spelling, which json.dumps would change
    write("numbers.upbox.json", profile("Numbers", 1, "", {"po.2.boot": 1, "led.on": 0}, {}).replace('"host": {}', NUMBERS))
    write("crc.txt", "".join(f"{name} {zlib.crc32(''.join(f'{k}={v}' + chr(10) for k, v in sorted(s.items())).encode()):08X}\n"
                             for name, s in (("defaults", defaults), ("example", example))))


main()
