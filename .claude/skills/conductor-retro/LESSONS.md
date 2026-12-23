# Lessons

Last retro: 2026-12-23 (start of the record; facts before this date were gathered by hand)

`signal` is what the next retro counts. States: `watch`, `helped`, `failed`, `unproven`.

| Date | What happened | Change | Signal | State |
|---|---|---|---|---|
| 2026-12-23 | A 32-bit overflow made every current read 14 % of the real value; only the load test showed it (#322) | Largest intermediate value is checked by `spec-reviewer` and required in `fw/CLAUDE.md` | overflow or unit bug found after the review | watch |
| 2026-12-23 | Both agents checked out `main` instead of the pull request (#447) | They check out `headRefOid`; the verdict must name the head commit | report refused for a wrong commit | watch |
| 2026-10-29 | A pull request was merged without looking at its CI and broke main for three others (#184) | Required checks on `main`, and the merge gate | red CI on main after a merge | watch |
