# Schedule templates

Print one with the contract path filled in:

    creo_seo.py setup schedule-template --runner desktop|actions [--kind daily|weekly]

The command prints text. It installs and enables nothing. The default kind is
`daily`: one scheduled job that starts with `ops due` and runs whatever is due,
so no separate weekly job is needed.

| File | Runner, kind | What runs |
|---|---|---|
| `desktop-task.md` | desktop, daily | The daily workflow, every day. The prompt is only the unattended-run line, the invocation and the contract path, so the rules live in the plugin and a stored prompt cannot go stale |
| `actions-daily.yml` | actions, daily | `doctor`, `ops due`, `daily start` and `daily check`: no model, no commit, no pull request |
| `desktop-task-weekly.md` | desktop, weekly | The weekly workflow only |
| `actions-weekly.yml` | actions, weekly | `doctor` and `site verify` only: no model, no commit, no pull request |

Record the choice in the contract's `[schedule]` section. To stop runs without
deleting the schedule set `schedule.paused = true` with `paused_reason` and
`paused_date`.
