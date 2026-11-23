"""Before/after plot of dump.py JSON files (run with a python that has matplotlib).
  python -I plot.py BEFORE.json AFTER.json OUT.png [--title T]
Segments present in only one of the two are drawn bold (red before, green after).
"""
import sys, json, argparse
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Circle

ap = argparse.ArgumentParser()
ap.add_argument("before"); ap.add_argument("after"); ap.add_argument("out"); ap.add_argument("--title", default="")
a = ap.parse_args()
B, A = json.load(open(a.before)), json.load(open(a.after))
key = lambda t: (t[0], tuple(sorted([(round(t[1], 3), round(t[2], 3)), (round(t[3], 3), round(t[4], 3))])))
kb, ka = {key(t) for t in B["tracks"]}, {key(t) for t in A["tracks"]}
COL = {"F.Cu": "#c83434", "B.Cu": "#3b6fd1", "In1.Cu": "#c9a227", "In2.Cu": "#2f9e6b"}
x1, y1, x2, y2 = A["region"]
fig, axs = plt.subplots(1, 2, figsize=(16, 16 * (y2 - y1) / (2 * (x2 - x1)) + 1), dpi=110)
for ax, D, mine, other, hl, name in ((axs[0], B, kb, ka, "#ff2020", "before"), (axs[1], A, ka, kb, "#10c010", "after")):
    for L, pts, ref, net in D["pads"]:
        if L == "F.Cu":
            ax.add_patch(Polygon(pts, closed=True, fc="#d9b38c", ec="#8a6a40", lw=0.4, zorder=1))
    for L, pts, net in D.get("zones", []):
        ax.add_patch(Polygon(pts, closed=True, fc=COL[L], ec="black", lw=0.6, alpha=0.75, zorder=3))
    for L in ("B.Cu", "In2.Cu", "In1.Cu", "F.Cu"):
        for t in D["tracks"]:
            if t[0] != L:
                continue
            changed = key(t) not in other
            ax.plot([t[1], t[3]], [t[2], t[4]], color=hl if changed else COL[L], lw=max(t[5] * 9, 0.8) * (1.6 if changed else 1),
                    alpha=1 if changed else (0.85 if L == "F.Cu" else 0.45), solid_capstyle="round", zorder=4 if changed else 2)
    for x, y, dia, drill, net in D["vias"]:
        ax.add_patch(Circle((x, y), dia / 2, fc="#888", ec="#333", lw=0.3, zorder=5))
        ax.add_patch(Circle((x, y), drill / 2, fc="white", lw=0, zorder=6))
    for L, pts, ref, net in D["pads"]:
        if L == "F.Cu":
            cx = sum(p[0] for p in pts) / len(pts); cy = sum(p[1] for p in pts) / len(pts)
    ax.set_xlim(x1, x2); ax.set_ylim(y2, y1); ax.set_aspect("equal")
    ax.set_title(f"{name}  (F.Cu red, B.Cu blue, changed bold)", fontsize=10)
    ax.grid(True, lw=0.2, alpha=0.4)
fig.suptitle(a.title, fontsize=12)
fig.tight_layout()
fig.savefig(a.out)
print("wrote", a.out)
