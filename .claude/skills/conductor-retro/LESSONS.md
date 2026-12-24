# Lessons

Last retro: 2026-12-23, after #455 (the second one that day; the record started with #447)

`signal` is what the next retro counts. States: `watch`, `helped`, `failed`, `unproven`.

| Date | What happened | Change | Signal | State |
|---|---|---|---|---|
| 2026-12-23 | A 32-bit overflow made every current read 14 % of the real value; only the load test showed it (#322) | Largest intermediate value is checked by `spec-reviewer` and required in `fw/CLAUDE.md` | overflow or unit bug found after the review | helped |
| 2026-12-23 | Both agents checked out `main` instead of the pull request (#447) | They check out `headRefOid`; the verdict must name the head commit | report refused for a wrong commit | helped |
| 2026-10-29 | A pull request was merged without looking at its CI and broke main for three others (#184) | Required checks on `main`, and the merge gate | red CI on main after a merge | failed (#451), see the next row |
| 2026-12-23 | A Control App test from #451 searched for a control before the layout and passed only when the timing was right. It was green until it turned main red after a later merge; the merge gate cannot see that (#453) | Rule in `sw/CLAUDE.md`: lay out first, wait with `Rig.Until` | Control App test that fails without a change of the app | watch |
| 2026-12-23 | Twice in #455 old state switched an output on by itself: a retry setting turned on later, and losses of 12 V counted long ago. The spec review found both | Rule in `fw/CLAUDE.md`: what to clear and what to keep, a test with an old value, and the random test | `fail` because an output came on by itself | watch |
| 2026-12-23 | A bench run of #455 was void because the spec review of that commit failed after it, and the user confirmed the wiring in the builder's session and again in the conductor's | Conductor: bench only after a spec `pass` and both verdicts for the current change; bench requests go through the conductor | bench run repeated for a review finding | watch |
| 2026-12-24 | The conductor stood still overnight: two of four open pull requests waited only for MartinLaza but filled the limit, and nothing woke it when CI of #462 ended. Builders also asked about Auto-fix that the app had blocked | `status` does not count what waits only for MartinLaza; a timer while something is unfinished; builders do not ask about Auto-fix | hours without progress while an issue or a review could have run | watch |
