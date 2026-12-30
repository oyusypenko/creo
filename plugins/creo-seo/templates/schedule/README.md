# Schedule templates

Print one with the contract path filled in:

    creo_seo.py setup schedule-template --runner desktop|actions

The command prints text. It installs and enables nothing.

| File | Runner | What runs |
|---|---|---|
| `desktop-task.md` | Desktop scheduled task | The weekly workflow. The prompt is only the unattended-run line, the invocation and the contract path, so the rules live in the plugin and a stored prompt cannot go stale |
| `actions-weekly.yml` | GitHub Actions | `doctor` and `site verify` only: no model, no commit, no pull request |

Record the choice in the contract's `[schedule]` section. To stop runs without
deleting the schedule set `schedule.paused = true` with `paused_reason` and
`paused_date`.
