"""Floorplan R3 spike: where does the MCU want to sit, for each place the link J14 could go?

    python scan.py board.json

Moves the MCU block over a 5 mm grid (collisions ignored) with the MCU and J14 pinouts free, and prints the
signal ratsnest length per position. Also prints the best point for the 12 V star (weighted by I^2).
"""
import json
import sys

from plan import LOADS, I_LINK, Plan, centre

J14 = {
    "right (today)": {},
    "left, vertical": {"J14": {"to": [35.2, 60.0]}},
    "IO row, horizontal": {"J14": {"to": [58.0, 47.5], "rot": 90}},
    "mid-front, horizontal": {"J14": {"to": [50.0, 84.0], "rot": 90}},
}
XS = list(range(35, 90, 5))
YS = list(range(30, 95, 5))


def main():
    data = json.load(open(sys.argv[1]))
    for name, mv in J14.items():
        grid = {}
        for y in YS:
            for x in XS:
                moves = dict(mv, MCU_1={"to": [x, y]})
                nets, _ = Plan(data, {"moves": moves, "free": ["U801", "J14"]}).terminals()
                grid[(x, y)] = sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for pts in nets.values() for a, b in Plan.mst(pts))
        best = sorted(grid, key=grid.get)[:3]
        print(f"\nJ14 {name}: best MCU centres " + ", ".join(f"({x}, {y}) {grid[(x, y)]:.0f} mm" for x, y in best))
        print("   y\\x " + " ".join(f"{x:5d}" for x in XS))
        for y in YS:
            print(f"  {y:4d} " + " ".join(f"{grid[(x, y)]:5.0f}" for x in XS))
    p = Plan(data, {})
    pts = [(centre(p.parts[r]["box"]), i * i) for r, i in LOADS.items()]
    for label, extra in (("Base Unit loads only", []), ("with the link at 10.8 A, J14 today", [(centre(p.parts["J14"]["box"]), I_LINK ** 2)])):
        ws = pts + extra
        half = sum(w for _, w in ws) / 2
        med = []
        for k in (0, 1):
            acc = 0
            for c, w in sorted(ws, key=lambda t: t[0][k]):
                acc += w
                if acc >= half:
                    med.append(c[k])
                    break
        print(f"12 V star, least sum(I^2 L), {label}: ({med[0]:.0f}, {med[1]:.0f}); bulk capacitor today at "
              f"({centre(p.parts['C207']['box'])[0]:.0f}, {centre(p.parts['C207']['box'])[1]:.0f})")


if __name__ == "__main__":
    main()
