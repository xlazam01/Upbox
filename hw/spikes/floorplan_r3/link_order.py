"""Floorplan R3 spike: order the link signals along J14 as their MCU pins lie beside it.

    python link_order.py board.json candidates.toml <candidate> [--write]

Keeps the #40 pattern of board_pins.toml [link] (12 V block at the pin 1 end, GND rows, 3.3 V pins) and only
permutes which signal takes which signal pin: pin 1 is the end at the bulk capacitor, so a higher pin number is
further along J14, and the signals take the pins in the order of their MCU pads along that axis.
"""
import json
import pathlib
import re
import sys
import tomllib

from plan import Plan, centre

HERE = pathlib.Path(__file__).resolve().parent
TOML = HERE.parents[2] / "fw" / "pinmap" / "board_pins.toml"
POWER = ("+12V_EXT", "+3V3", "GND")


def main():
    data = json.load(open(sys.argv[1]))
    p = Plan(data, tomllib.load(open(sys.argv[2], "rb"))[sys.argv[3]])
    j = p.parts["J14"]["box"]
    axis = 1 if j[3] - j[1] > j[2] - j[0] else 0
    pad = {q["net"].lstrip("/"): centre(q["box"])[axis] for q in p.pads if q["ref"] == "U801"}
    link = {int(k): v for k, v in tomllib.load(open(TOML, "rb"))["link"].items() if k.isdigit()}
    slots = [n for n in sorted(link) if link[n] not in POWER]
    order = sorted((link[n] for n in slots), key=lambda s: pad[s])
    new = dict(zip(slots, order))
    for n in slots:
        print(f"  {n:2d} {new[n]:20s}" + ("" if new[n] == link[n] else f" was {link[n]}"))
    if "--write" in sys.argv:
        text = TOML.read_text(encoding="utf-8")
        for n in slots:
            text = re.sub(rf'(?m)^{n} = "{link[n]}"', f'{n} = "{new[n]}"', text)
        TOML.write_text(text, encoding="utf-8", newline="\n")
        print("wrote", TOML)


if __name__ == "__main__":
    main()
