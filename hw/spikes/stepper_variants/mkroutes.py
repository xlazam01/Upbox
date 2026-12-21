"""Write a Stepper Channel 2 variant TOML: a hand-written head plus the [[route]] overrides it needs.

    python mkroutes.py <head.toml> <out.toml> [--mirror-st1 AX AY] [--coils file.toml]

board.toml's [[route]] tables are in the board frame, so they do not follow a block that moves. For a variant that
moves Stepper Channel 2 this drops its four coil routes and cuts the legs and vias of the board-wide `+3V3 trunk`
and `GND stitch` routes that lie in the channel's window (netroute.py regenerates them once a variant is applied).
`--mirror-st1 AX AY`: add Stepper Channel 1's coil and logic-lane routes turned 180 degrees about the two drivers,
for a Channel 2 driver at (AX, AY) whose neighbourhood is Channel 1's turned. board.toml is only read.
"""
import os
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.join(HERE, "..", "..", "base_unit", "board.toml")
WINDOW = (61.5, 78.0, 84.4, 105.5)   # Stepper Channel 2's rects, board frame
LANE_END = 39.9                      # Channel 1's lane ends at y 41.6; the turned one stops just past the caps


def inside(p):
    return WINDOW[0] <= p[0] <= WINDOW[2] and WINDOW[1] <= p[1] <= WINDOW[3]


def fmt_route(name, net, legs, vias, via=None, width=None):
    out = ["[[route]]", f'name = "{name}"', f'net = "{net}"', "legs = ["]
    for leg in legs:
        path = ", ".join(f"[{x:.3f}, {y:.3f}]" for x, y in leg["path"])
        extra = "".join(f', {k} = {v}' for k, v in (("width", leg.get("width", width)),) if v is not None)
        if "layer" in leg:
            extra += f', layer = "{leg["layer"]}"'
        out.append(f"  {{ path = [{path}]{extra} }},")
    out.append("]")
    out.append("vias = [" + ", ".join(f"[{x:.3f}, {y:.3f}]" for x, y in vias) + "]")
    if via:
        out.append(f"via = [{via[0]}, {via[1]}]")
    return "\n".join(out) + "\n"


def main():
    head, dst = sys.argv[1], sys.argv[2]
    with open(BOARD, "rb") as f:
        cfg = tomllib.load(f)
    routes = {r["name"]: r for r in cfg["route"]}
    parts = [open(head, encoding="utf-8").read().rstrip() + "\n",
             "\n# --- written by mkroutes.py: board-frame routes that do not follow the block ---\n"]
    for name in routes:
        if name.startswith("/STEPPER2_"):
            parts.append(f'[[route]]\nname = "{name}"\ndrop = true\n')
    for name in ("+3V3 trunk", "GND stitch"):
        r = routes[name]
        legs = [leg for leg in r["legs"] if not any(inside(p) for p in leg["path"])]
        vias = [v for v in r.get("vias", []) if not inside(v)]
        parts.append(f"# {name}: {len(r['legs']) - len(legs)} legs and {len(r.get('vias', [])) - len(vias)} vias "
                     f"in the channel's window left out\n" + fmt_route(name, r["net"], legs, vias, r.get("via"), r.get("width")))
    if "--mirror-st1" in sys.argv:
        i = sys.argv.index("--mirror-st1")
        ax, ay = float(sys.argv[i + 1]), float(sys.argv[i + 2])
        st1 = next(b for b in cfg["block"] if b["sheet"] == "Stepper_Channel_1")["at"]
        sx, sy = st1[0] + ax, st1[1] + ay

        def turn(p):
            return [sx - p[0], sy - p[1]]

        for name, r in routes.items():
            if name.startswith("/STEPPER1_"):
                new, net = name.replace("STEPPER1", "STEPPER2"), r["net"].replace("STEPPER1", "STEPPER2")
            elif name.startswith("ST1 "):
                new, net = name.replace("ST1", "ST2"), r["net"].replace("1", "2") if r["net"] != "/TMC_UART" else r["net"]
            else:
                continue
            legs = []
            for leg in r["legs"]:
                path = [list(p) for p in leg["path"]]
                if name.startswith("ST1 "):
                    path[-1][1] = min(path[-1][1], LANE_END)
                legs.append(dict(leg, path=[turn(p) for p in path]))
            parts.append(fmt_route(new, net, legs, [turn(v) for v in r.get("vias", [])], r.get("via"), r.get("width")))
    if "--coils" in sys.argv:
        parts.append(open(sys.argv[sys.argv.index("--coils") + 1], encoding="utf-8").read())
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(parts))
    print("wrote", dst)


if __name__ == "__main__":
    main()
