# Presentation data

Last refreshed on 2026-11-04 from GitHub (`xlazam01/Upbox`) and git. Refresh with:

```bash
gh issue list --state all --limit 400 --json number,title,state,createdAt,closedAt,labels,milestone > docs/presentation/data/issues.json
gh pr list --state all --limit 400 --json number,title,state,createdAt,mergedAt,additions,deletions,headRefName > docs/presentation/data/prs.json
python docs/presentation/make_timeline.py <snapshot>
```
