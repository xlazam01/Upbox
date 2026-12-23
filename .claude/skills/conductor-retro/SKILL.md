---
name: conductor-retro
description: Closes a stretch of conductor work and improves the conductor, its agents and the area guides from what went wrong - failed verdicts, red CI, bugs found after a merge, corrections by the user - and checks whether earlier lessons helped. The conductor runs it after every 5 merged pull requests; also use when the user says "conductor retro", "what did the conductor learn", or "improve the orchestration". For a single session outside the conductor use session-retro.
---

# Conductor retro

The aim is that the same problem does not come back. The result is one small pull request, or the finding that nothing needs to change.

## 1. Facts

```
python .claude/skills/conductor/conductor.py retro --since <date of the last retro in LESSONS.md>
```

Then read only what those facts point at: the reports with `fail`, the logs of repeated CI failures, and each `fix` pull request together with the one that introduced the bug. For what the user corrected or repeated, run the statistics script of the `session-retro` skill on the conductor and builder sessions. Its approval rules are replaced by step 5 here.

## 2. Did the earlier lessons help?

For each row of [LESSONS.md](LESSONS.md) with the state `watch`, count its signal again in the new facts:

- did not come back, and there was a chance for it: `helped`
- came back: `failed`. Replace the change with a stronger one (step 4); do not add a second rule next to it
- no chance to show: stays `watch`. After three retros: `unproven`, and propose to remove the change

## 3. Choose what to fix

A problem counts when it happened twice, or once with damage: a bug on main, a wrong verdict, work lost, hardware at risk. At most three changes per retro, the most expensive problems first. List the rest in the pull request without a change.

Ask of each: who could have caught it earliest? The issue text, the builder, CI, the reviewer, or the tester.

## 4. Choose the strongest change that fits

1. A test or CI check that fails. Rules get forgotten, checks do not.
2. A change to `conductor.py` or a tool.
3. A line in `fw/CLAUDE.md` or `sw/CLAUDE.md`, or in the agent or skill that was in the best place.

Change or remove a line before you add one. A new line gives the rule and its reason with the issue number. Every file stays short enough to be read in full: over 80 lines, something has to go.

If you change `spec-reviewer` or `acceptance-tester`, run it on every case of [CASES.md](CASES.md), without telling it the expected result. A change that loses a case is not proposed. A bug that an agent missed becomes a new case.

## 5. Hand it over

Open one pull request from a branch of its own, with the edits and a new row in `LESSONS.md` for each. Say for each edit what happened, how often, and which signal will show whether it helped. MartinLaza merges it; until then the old rules hold.

Never in a retro: widen what the conductor may merge, weaken a check or the merge gate, drop a verdict, or raise the limit of open pull requests. If the facts speak for one of these, write it as a question to MartinLaza.

No problem that counts: add only the date line to `LESSONS.md` in the next pull request, and say so.
