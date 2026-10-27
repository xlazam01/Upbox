"""Timeline data and chart for the presentation, from data/issues.json, data/prs.json and git history.

python docs/presentation/make_timeline.py SNAPSHOT   (refresh the JSON first with gh, see data/README.md)"""
import collections
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
DATA = HERE / "data"
OUT = HERE / "snapshots" / sys.argv[1]
OUT.mkdir(parents=True, exist_ok=True)
issues = json.loads((DATA / "issues.json").read_text())
prs = json.loads((DATA / "prs.json").read_text())
log = subprocess.run(["git", "log", "origin/main", "--no-merges", "--format=%ad", "--date=short"],
                     capture_output=True, text=True, check=True).stdout.split()

days = collections.defaultdict(lambda: collections.Counter())
for d in log:
    days[d]["commits"] += 1
for i in issues:
    days[i["createdAt"][:10]]["issues_opened"] += 1
    if i["closedAt"]:
        days[i["closedAt"][:10]]["issues_closed"] += 1
for p in prs:
    if p["mergedAt"]:
        days[p["mergedAt"][:10]]["prs_merged"] += 1
        days[p["mergedAt"][:10]]["lines_added"] += p["additions"]

cols = ["commits", "issues_opened", "issues_closed", "prs_merged", "lines_added"]
rows = sorted(d for d in days if d >= "2026-10-01")
with open(OUT / "timeline.csv", "w") as f:
    f.write("date," + ",".join(cols) + "\n")
    for d in rows:
        f.write(d + "," + ",".join(str(days[d][c]) for c in cols) + "\n")

# grouped bars per day: commits, issues closed, PRs merged
series = [("commits", "Commits", "#2a6fdb"), ("issues_closed", "Issues closed", "#e0952b"),
          ("prs_merged", "PRs merged", "#2f9e6e")]
W, H, L, B, T = 900, 420, 60, 60, 40
top = max(days[d][k] for d in rows for k, _, _ in series)
gw = (W - L - 20) / len(rows)
bw = gw / (len(series) + 1)
y = lambda v: H - B - (H - B - T) * v / top
svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="Segoe UI, sans-serif">',
       f'<rect width="{W}" height="{H}" fill="white"/>',
       f'<text x="{L}" y="24" font-size="18" font-weight="600">UpBox activity per day</text>']
for v in range(0, top + 1, 10):
    svg.append(f'<line x1="{L}" x2="{W - 20}" y1="{y(v)}" y2="{y(v)}" stroke="#ddd"/>'
               f'<text x="{L - 8}" y="{y(v) + 4}" font-size="12" text-anchor="end" fill="#666">{v}</text>')
for n, d in enumerate(rows):
    x0 = L + n * gw + bw / 2
    for k, (key, _, col) in enumerate(series):
        v = days[d][key]
        svg.append(f'<rect x="{x0 + k * bw:.1f}" y="{y(v):.1f}" width="{bw - 2:.1f}" height="{y(0) - y(v):.1f}" fill="{col}"/>'
                   f'<text x="{x0 + k * bw + bw / 2 - 1:.1f}" y="{y(v) - 4:.1f}" font-size="11" text-anchor="middle">{v}</text>')
    svg.append(f'<text x="{L + n * gw + gw / 2:.1f}" y="{H - B + 20}" font-size="13" text-anchor="middle">{d[5:]}</text>')
for k, (_, label, col) in enumerate(series):
    svg.append(f'<rect x="{L + k * 150}" y="{H - 22}" width="12" height="12" fill="{col}"/>'
               f'<text x="{L + k * 150 + 18}" y="{H - 12}" font-size="13">{label}</text>')
svg.append("</svg>")
(OUT / "timeline.svg").write_text("\n".join(svg))
print(open(OUT / "timeline.csv").read())
