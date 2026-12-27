#!/usr/bin/env python3
"""Facts and the merge gate for the conductor skill (#264). Needs git and gh.

  conductor.py status                    open pull requests, free areas, next issues, red background checks
  conductor.py gate N                    why pull request N may or may not be merged by the conductor
  conductor.py verdict N spec|acceptance pass|fail|needs-bench --commit HASH --report FILE
                                         posts a reviewer's report, tied to the change it looked at
  conductor.py merge N                   the gate again, then the merge of exactly that commit
  conductor.py wait N [N ...]            ends when the CI of one of them has ended; run it in the background
  conductor.py retro --since YYYY-MM-DD  what went wrong on the way of each merged pull request (conductor-retro)
"""
import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

REPO = "xlazam01/Upbox"
OWNER = REPO.split("/")[0]
KINDS = ("spec", "acceptance")
RESULTS = ("pass", "fail", "needs-bench")
MAX_OPEN = 4

# The only paths the conductor merges. Everything else is MartinLaza's: hardware, CAD, requirements, the protocol
# and the profile format, gates, CI, and the conductor's own rules.
OURS = re.compile(r"^(sw/|fw/(bringup|lib|sim|src|test|tools)/|fw/platformio\.ini$)")
NOT_OURS = re.compile(r"(^|/)(CLAUDE\.md|AGENTS\.md|LICENSE)$|(^|/)\.(claude|github)/")

AREAS = (  # first match wins; the prefix of the issue title
    ("firmware", r"^(Firmware|Simulator)\b"),
    ("host", r"^(\.NET library|ASCOM driver|NINA|Command line|ConformU)\b"),
    ("app", r"^Control App\b"),
    ("indi", r"^(INDI driver|Ekos|C\+\+ host side)\b"),
)
MARK = re.compile(r"<!-- upbox-review kind=(\S+) result=(\S+) commit=(\S+) change=(\S+) -->")
GOOD = {"SUCCESS", "SKIPPED", "NEUTRAL"}


def run(*cmd, data=None):
    p = subprocess.run(cmd, capture_output=True, input=data)
    if p.returncode:
        sys.exit(f"{' '.join(cmd[:4])} failed: {p.stderr.decode('utf-8', 'replace').strip()}")
    return p.stdout


def gh(*args):
    return json.loads(run("gh", *args))


def area_of(title):
    return next((a for a, pattern in AREAS if re.search(pattern, title)), "other")


def areas_of_files(files):
    """Every area a pull request occupies: a second builder there would edit the same files. Guides are not work there."""
    files = [f for f in files if not NOT_OURS.search(f)]
    places = (("firmware", ("fw/",)), ("host", ("sw/protocol/dotnet/", "sw/ascom-driver/")),
              ("app", ("sw/control-app/",)), ("indi", ("sw/indi-driver/",)))
    return [area for area, starts in places if any(f.startswith(starts) for f in files)] or ["other"]


def fetch(number):
    run("git", "fetch", "-q", "origin", "main", f"+refs/pull/{number}/head:refs/upbox-review/{number}")


def change_id(commit):
    """Names the change itself, so a verdict stays valid when only main is merged into the branch."""
    diff = run("git", "diff", "--no-ext-diff", "--no-color", "--full-index", "--binary", f"origin/main...{commit}")
    out = run("git", "patch-id", "--verbatim", data=diff).split()
    return out[0].decode() if out else "empty"


def verdicts(comments):
    """The newest verdict of each kind. Anyone can comment on a public repository, so only the owner's count."""
    found = {}
    for c in comments:
        if (c.get("author") or {}).get("login") != OWNER:
            continue
        m = MARK.match(c["body"])
        if m:
            found[m[1]] = {"result": m[2], "commit": m[3], "change": m[4]}
    return found


def verdict_history(comments):
    """All verdicts of each kind in order, such as {'spec': ['fail', 'pass']}."""
    found = {}
    for c in comments:
        m = MARK.match(c["body"])
        if m and (c.get("author") or {}).get("login") == OWNER:
            found.setdefault(m[1], []).append(m[2])
    return found


def check_state(checks):
    """'green', 'red' or 'pending'. No checks at all is pending: CI has not started."""
    states = [(c.get("conclusion") or c.get("state") or "PENDING").upper() for c in checks]
    if any(s not in GOOD and s not in ("PENDING", "EXPECTED") for s in states):
        return "red"
    return "green" if states and all(s in GOOD for s in states) else "pending"


def blockers(pr, change, behind):
    """Every reason against a merge by the conductor. Empty means it may merge."""
    why = []
    if pr["state"] != "OPEN":
        return [f"the pull request is {pr['state'].lower()}"]
    if pr["isDraft"]:
        why.append("draft")
    if pr["author"]["login"] != OWNER or pr["isCrossRepository"]:
        why.append("MartinLaza merges: not from this repository's owner")
    if pr["baseRefName"] != "main":
        why.append(f"based on {pr['baseRefName']}, not on main")
    files = [f["path"] for f in pr["files"]]
    if pr["changedFiles"] != len(files):
        why.append("MartinLaza merges: too many files to list")
    theirs = [f for f in files if not OURS.search(f) or NOT_OURS.search(f)]
    if theirs:
        more = f" and {len(theirs) - 3} more" if len(theirs) > 3 else ""
        why.append("MartinLaza merges: " + ", ".join(theirs[:3]) + more)
    if pr["reviewDecision"] == "CHANGES_REQUESTED":
        why.append("changes requested")
    state = check_state(pr["statusCheckRollup"])
    if state != "green":
        why.append(f"CI {state}")
    if pr["mergeable"] != "MERGEABLE":
        why.append(f"mergeable: {pr['mergeable'].lower()}")
    if behind:
        why.append(f"{behind} commits behind main")
    seen = verdicts(pr["comments"])
    for kind in KINDS:
        v = seen.get(kind)
        if not v:
            why.append(f"no {kind} verdict")
        elif v["change"] != change:
            why.append(f"{kind} verdict is for an older change")
        elif v["result"] != "pass":
            why.append(f"{kind} verdict: {v['result']}")
    return why


def waits_for_martinlaza(why, areas):
    """MartinLaza merges it and no builder or review is left, so it does not use up a place under MAX_OPEN.
    One outside every area (hardware, CAD, the conductor's own rules) takes no builder and never uses up a place."""
    left = [w for w in why if not w.startswith("MartinLaza merges") and not w.endswith("commits behind main")]
    return any(w.startswith("MartinLaza merges") for w in why) and (not left or areas == ["other"])


FIELDS = ("number,title,body,state,isDraft,author,isCrossRepository,baseRefName,headRefName,headRefOid,files,"
          "changedFiles,reviewDecision,statusCheckRollup,mergeable,comments")


def examine(number):
    pr = gh("pr", "view", str(number), "-R", REPO, "--json", FIELDS)
    fetch(number)
    behind = int(run("git", "rev-list", "--count", f"{pr['headRefOid']}..origin/main"))
    return pr, blockers(pr, change_id(pr["headRefOid"]), behind)


ISSUES = """query($endCursor:String){repository(owner:"%s",name:"%s"){issues(first:50,after:$endCursor,states:OPEN,
labels:["ready-for-agent"]){pageInfo{hasNextPage endCursor} nodes{number title author{login} milestone{title}
assignees(first:1){totalCount} blockedBy(first:50){nodes{number state}} subIssues{totalCount}}}}}""" % tuple(REPO.split("/"))


def ready_issues():
    pages = run("gh", "api", "graphql", "--paginate", "-f", "query=" + ISSUES, "--jq",
                ".data.repository.issues.nodes[]").decode("utf-8")
    return [json.loads(line) for line in pages.splitlines() if line.strip()]


def frontier(issues, claimed):
    """Issues an agent can start now, in milestone order (no milestone last), then by number."""
    free = [i for i in issues
            if not i["assignees"]["totalCount"] and not i["subIssues"]["totalCount"]
            and (i["author"] or {}).get("login") == OWNER and i["number"] not in claimed
            and not any(b["state"] == "OPEN" for b in i["blockedBy"]["nodes"])]
    return sorted(free, key=lambda i: ((i["milestone"] or {}).get("title") or "~", i["number"]))


def named_issues(pr):
    text = pr["title"] + "\n" + pr["body"]
    return {int(n) for n in re.findall(r"(?:Part of|Close[sd]?|Fix(?:e[sd])?|Resolve[sd]?):? #(\d+)", text, re.I)} \
        | {int(n) for n in re.findall(r"#(\d+)", pr["title"])}


def status():
    numbers = [p["number"] for p in gh("pr", "list", "-R", REPO, "--state", "open", "--limit", "100", "--json", "number")]
    busy, claimed = {}, set()
    found = [(n, *examine(n)) for n in sorted(numbers)]
    counted = sum(not waits_for_martinlaza(why, areas_of_files([f["path"] for f in pr["files"]])) for _, pr, why in found)
    print(f"## Open pull requests: {counted} count (start nothing new at {MAX_OPEN} or more), "
          f"{len(found) - counted} wait for MartinLaza\n")
    for n, pr, why in found:
        areas = areas_of_files([f["path"] for f in pr["files"]])
        for area in areas:
            busy.setdefault(area, []).append(n)
        claimed |= named_issues(pr)
        print(f"- #{n} [{', '.join(areas)}] {pr['title']}\n    " + ("READY TO MERGE" if not why else "; ".join(why)))
    print("\n## Next issues, first three of each area\n")
    todo = frontier(ready_issues(), claimed)
    for area in [a for a, _ in AREAS] + ["other"]:
        mine = [i for i in todo if area_of(i["title"]) == area]
        note = f"busy with #{', #'.join(map(str, busy[area]))}" if area in busy and area != "other" else "no open pull request"
        print(f"- {area}: {note}, {len(mine)} ready")
        for i in mine[:3]:
            print(f"    #{i['number']} {i['title']}  ({(i['milestone'] or {}).get('title') or 'no milestone'})")
    print("\n## Newest finished run of each workflow on main\n")
    seen = set()
    for r in gh("run", "list", "-R", REPO, "--branch", "main", "--status", "completed", "--limit", "60", "--json",
                "workflowName,conclusion,createdAt,url"):
        if r["workflowName"] not in seen:
            seen.add(r["workflowName"])
            print(f"- {r['workflowName']}: {r['conclusion']} {r['createdAt'][:10]} {r['url']}")
    if not seen:
        print("- none found")


def look(number):
    """What the wait needs to know: (head commit, 'green', 'red', 'pending', 'conflict' or 'closed')."""
    pr = gh("pr", "view", str(number), "-R", REPO, "--json", "state,headRefOid,mergeable,statusCheckRollup")
    if pr["state"] != "OPEN":
        return pr["headRefOid"], "closed"
    if pr["mergeable"] == "CONFLICTING":  # GitHub starts no CI then, so it would stay pending
        return pr["headRefOid"], "conflict"
    return pr["headRefOid"], check_state(pr["statusCheckRollup"])


def wait(numbers, limit_h, pause=60, look=look, sleep=time.sleep, clock=time.monotonic):
    """Blocks until one of them is no longer pending. The same answer twice in a row for the same commit counts:
    just after a push, a check that starts later is not in the list yet."""
    end, last, failed = clock() + limit_h * 3600, {}, 0
    while clock() < end:
        for n in numbers:
            try:
                now = look(n)
            except SystemExit as e:  # no network for a moment
                failed += 1
                if failed >= 10:
                    return f"stopped, GitHub gave no answer ten times in a row: {e}", 1
                continue
            failed = 0
            if now[1] != "pending" and last.get(n) == now:
                return f"#{n} {now[1]} at {now[0]}", 0
            last[n] = now
        sleep(pause)
    return f"still pending after {limit_h:g} h: " + ", ".join(f"#{n}" for n in numbers), 1


def hours(start, end):
    a, b = (datetime.fromisoformat(t.replace("Z", "+00:00")) for t in (start, end))
    return (b - a).total_seconds() / 3600


def retro(since):
    prs = gh("pr", "list", "-R", REPO, "--state", "merged", "--search", f"merged:>={since}", "--limit", "200", "--json",
             "number,title,headRefName,createdAt,mergedAt,files,comments")
    runs = gh("run", "list", "-R", REPO, "--workflow", "CI", "--created", f">={since}", "--limit", "1000", "--json",
              "headBranch,conclusion,event,createdAt,url")
    print(f"## {len(prs)} pull requests merged since {since}\n")
    for p in sorted(prs, key=lambda p: p["mergedAt"]):
        red = sum(r["headBranch"] == p["headRefName"] and r["conclusion"] == "failure" for r in runs)
        seen = verdict_history(p["comments"])
        reviews = ", ".join(f"{k}: {' > '.join(v)}" for k, v in seen.items()) or "no verdicts"
        area = ", ".join(areas_of_files([f["path"] for f in p["files"]]))
        print(f"- #{p['number']} [{area}] {p['title']}\n    open {hours(p['createdAt'], p['mergedAt']):.1f} h, "
              f"red CI runs {red}, {reviews}")
    print("\n## Fixes, look for the change that introduced each bug\n")
    print("\n".join(f"- #{p['number']} {p['title']}" for p in prs if re.match(r"fix\b", p["title"])) or "- none")
    print("\n## Red CI on main\n")
    print("\n".join(f"- {r['createdAt'][:16]} {r['url']}" for r in runs
                    if r["headBranch"] == "main" and r["event"] == "push" and r["conclusion"] == "failure") or "- none")
    if len(prs) == 200 or len(runs) == 1000:
        print("\nIncomplete: the list was cut off. Use a later date.")


def verdict(a):
    pr = gh("pr", "view", str(a.number), "-R", REPO, "--json", "headRefOid,state")
    fetch(a.number)
    commit = run("git", "rev-parse", "--verify", a.commit + "^{commit}").decode().strip()
    if pr["state"] != "OPEN" or commit != pr["headRefOid"]:
        sys.exit(f"not posted: {commit[:8]} is not the head of an open pull request (head {pr['headRefOid'][:8]})")
    report = Path(a.report).read_text(encoding="utf-8").strip()
    first = report.splitlines()[0].strip() if report else ""
    if first != f"VERDICT: {a.result}":
        sys.exit(f"not posted: the report starts with {first!r}, not with 'VERDICT: {a.result}'")
    if commit not in report:
        sys.exit("not posted: the report does not name the full hash of this commit")
    body = (f"<!-- upbox-review kind={a.kind} result={a.result} commit={commit} change={change_id(commit)} -->\n"
            f"**{a.kind} review by an agent: {a.result}**\n\n{report}\n")
    run("gh", "pr", "comment", str(a.number), "-R", REPO, "--body-file", "-", data=body.encode("utf-8"))
    print(f"posted {a.kind}={a.result} on #{a.number}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    for name in ("gate", "merge"):
        sub.add_parser(name).add_argument("number", type=int)
    v = sub.add_parser("verdict")
    v.add_argument("number", type=int)
    v.add_argument("kind", choices=KINDS)
    v.add_argument("result", choices=RESULTS)
    v.add_argument("--commit", required=True)
    v.add_argument("--report", required=True)
    w = sub.add_parser("wait")
    w.add_argument("numbers", type=int, nargs="+")
    w.add_argument("--hours", type=float, default=3)
    sub.add_parser("retro").add_argument("--since", required=True, type=lambda s: datetime.strptime(s, "%Y-%m-%d").strftime("%Y-%m-%d"))
    a = parser.parse_args()
    if a.cmd == "status":
        return status()
    if a.cmd == "wait":
        text, code = wait(a.numbers, a.hours)
        print(text)
        sys.exit(code)
    if a.cmd == "verdict":
        return verdict(a)
    if a.cmd == "retro":
        return retro(a.since)
    pr, why = examine(a.number)
    if why:
        print(f"#{a.number} not mergeable by the conductor:\n- " + "\n- ".join(why))
        sys.exit(1)
    if a.cmd == "gate":
        return print(f"#{a.number} may be merged at {pr['headRefOid']}")
    run("gh", "pr", "merge", str(a.number), "-R", REPO, "--merge", "--match-head-commit", pr["headRefOid"])
    print(f"merged #{a.number} at {pr['headRefOid']}")


if __name__ == "__main__":
    main()
