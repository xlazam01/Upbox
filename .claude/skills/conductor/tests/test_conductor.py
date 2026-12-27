"""The merge gate decides without a person, so every reason to refuse has a test."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import conductor as c  # noqa: E402


def mark(kind, result="pass", change="abc", login=c.OWNER):
    return {"author": {"login": login},
            "body": f"<!-- upbox-review kind={kind} result={result} commit=f00 change={change} -->\ntext"}


def pull(**changed):
    pr = {"state": "OPEN", "isDraft": False, "author": {"login": c.OWNER}, "isCrossRepository": False,
          "baseRefName": "main", "files": [{"path": "fw/src/main.cpp"}], "changedFiles": 1, "reviewDecision": "",
          "statusCheckRollup": [{"conclusion": "SUCCESS"}, {"conclusion": "SKIPPED"}], "mergeable": "MERGEABLE",
          "comments": [mark("spec"), mark("acceptance")]}
    if "paths" in changed:
        paths = changed.pop("paths")
        changed.update(files=[{"path": p} for p in paths], changedFiles=len(paths))
    return {**pr, **changed}


def test_a_green_reviewed_software_change_may_be_merged():
    assert c.blockers(pull(), "abc", 0) == []


@pytest.mark.parametrize("changed", [
    {"state": "MERGED"},
    {"isDraft": True},
    {"author": {"login": "someone"}},
    {"isCrossRepository": True},
    {"baseRefName": "feat/other"},
    {"changedFiles": 101},
    {"reviewDecision": "CHANGES_REQUESTED"},
    {"mergeable": "CONFLICTING"},
    {"mergeable": "UNKNOWN"},
    {"statusCheckRollup": []},
    {"statusCheckRollup": [{"conclusion": "SUCCESS"}, {"conclusion": "FAILURE"}]},
    {"statusCheckRollup": [{"conclusion": "SUCCESS"}, {"conclusion": "CANCELLED"}]},
    {"statusCheckRollup": [{"conclusion": "SUCCESS"}, {"conclusion": "", "status": "IN_PROGRESS"}]},
    {"comments": []},
    {"comments": [mark("spec")]},
    {"comments": [mark("spec"), mark("acceptance", "needs-bench")]},
    {"comments": [mark("spec"), mark("acceptance"), mark("spec", "fail")]},
    {"comments": [mark("spec", change="old"), mark("acceptance")]},
    {"comments": [mark("spec", login="someone"), mark("acceptance")]},
])
def test_refuses(changed):
    assert c.blockers(pull(**changed), "abc", 0)


@pytest.mark.parametrize("path", [
    "hw/parts.toml", "cad/a.step", "docs/PROTOCOL.md", "docs/PROFILES.md", "docs/requirements/REQ-FW-firmware.md",
    ".github/workflows/ci.yml", ".claude/skills/conductor/conductor.py", "CLAUDE.md", "fw/CLAUDE.md", "sw/CLAUDE.md",
    "sw/.claude/settings.json", "fw/include/pins.h", "fw/pinmap/pinmap.py", "swx/a.cs", "sw/LICENSE",
])
def test_leaves_other_paths_to_martinlaza(path):
    assert any("MartinLaza merges" in w for w in c.blockers(pull(paths=["sw/a.cs", path]), "abc", 0))


def test_only_what_waits_for_martinlaza_is_not_counted():
    def waits(**changed):
        pr = pull(**changed)
        return c.waits_for_martinlaza(c.blockers(pr, "abc", 1), c.areas_of_files([f["path"] for f in pr["files"]]))
    protocol = ["fw/src/main.cpp", "docs/PROTOCOL.md"]
    assert waits(paths=protocol)
    assert not waits(paths=protocol, comments=[mark("spec", "fail")])
    assert not waits(paths=protocol, statusCheckRollup=[{"conclusion": "FAILURE"}])
    assert waits(paths=["cad/a.step"], comments=[])
    assert not waits(comments=[mark("spec"), mark("acceptance", "needs-bench")])
    assert not waits(statusCheckRollup=[])


def test_refuses_a_branch_behind_main():
    assert c.blockers(pull(), "abc", 1) == ["1 commits behind main"]


def test_a_newer_pass_replaces_a_fail():
    assert c.blockers(pull(comments=[mark("spec", "fail"), mark("spec"), mark("acceptance")]), "abc", 0) == []


def test_a_mark_quoted_inside_a_comment_does_not_count():
    quoted = {"author": {"login": c.OWNER}, "body": "> " + mark("spec")["body"]}
    assert c.verdicts([quoted]) == {}


def test_history_keeps_every_verdict_of_the_owner():
    comments = [mark("spec", "fail"), mark("spec", "fail", login="someone"), mark("acceptance"), mark("spec")]
    assert c.verdict_history(comments) == {"spec": ["fail", "pass"], "acceptance": ["pass"]}


def waited(*looks, limit_h=1):
    """Runs wait() on pull requests 1 and 2 with one answer for each look, and a clock of one minute per pause."""
    left, now = list(looks), [0]

    def look(n):
        answer = left.pop(0) if left else ("a", "pending")
        if answer is None:
            raise SystemExit("no network")
        return answer

    text, code = c.wait([1, 2], limit_h, look=look, sleep=lambda s: now.__setitem__(0, now[0] + s), clock=lambda: now[0])
    return text, code, len(left)


P, G = ("a", "pending"), ("a", "green")


@pytest.mark.parametrize("state", ["green", "red", "conflict", "closed"])
def test_the_wait_ends_with_the_first_result_that_is_seen_twice(state):
    assert waited(P, P, P, ("b", state), P, ("b", state), P) == (f"#2 {state} at b", 0, 1)


def test_the_wait_goes_on_after_a_check_that_came_later_and_after_a_new_push():
    assert waited(G, P, P, P, G, P, ("b", "green"), P, ("b", "green"))[:2] == ("#1 green at b", 0)


def test_the_wait_survives_a_short_loss_of_the_network_but_not_a_long_one():
    assert waited(None, None, G, P, None, P, G)[:2] == ("#1 green at a", 0)
    assert waited(*[None] * 10)[1:] == (1, 0)


def test_the_wait_has_an_end():
    assert waited(limit_h=0.5)[:2] == ("still pending after 0.5 h: #1, #2", 1)


def test_hours():
    assert c.hours("2026-12-23T22:00:00Z", "2026-12-24T01:30:00Z") == 3.5


def issue(number, title="Firmware: x", milestone="Software 1", blocked=(), **changed):
    return {"number": number, "title": title, "author": {"login": c.OWNER},
            "milestone": {"title": milestone} if milestone else None, "assignees": {"totalCount": 0},
            "subIssues": {"totalCount": 0}, "blockedBy": {"nodes": [{"number": 1, "state": s} for s in blocked]}, **changed}


def test_frontier_order_and_exclusions():
    issues = [issue(9, milestone=None), issue(8, milestone="Software 2"), issue(7), issue(5, blocked=["CLOSED"]),
              issue(1, blocked=["CLOSED", "OPEN"]), issue(2, assignees={"totalCount": 1}),
              issue(3, subIssues={"totalCount": 4}), issue(4), issue(6, author={"login": "someone"})]
    assert [i["number"] for i in c.frontier(issues, claimed={4})] == [5, 7, 8, 9]


def test_areas():
    assert c.area_of(".NET library: check a firmware file") == "host"
    assert c.area_of("NINA: Rotator") == "host"
    assert c.area_of("Control App: motor page") == "app"
    assert c.area_of("User guide") == "other"


def test_a_pull_request_occupies_every_area_it_touches():
    assert c.areas_of_files(["fw/src/main.cpp", "docs/PROTOCOL.md"]) == ["firmware"]
    assert c.areas_of_files(["sw/protocol/dotnet/a.cs", ".github/workflows/ci.yml"]) == ["host"]
    assert c.areas_of_files(["sw/control-app/a.cs", "sw/ascom-driver/b.cs"]) == ["host", "app"]
    assert c.areas_of_files(["hw/parts.toml"]) == ["other"]
    assert c.areas_of_files(["fw/CLAUDE.md", "sw/a.cs"]) == ["other"]


def test_named_issues():
    assert c.named_issues({"title": "feat: a (#361)", "body": "Part of #322.\nCloses #5, see #99"}) == {361, 322, 5}
