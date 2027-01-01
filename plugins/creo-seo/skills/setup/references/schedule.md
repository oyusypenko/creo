# Schedule

One scheduled job: the **daily** one. It runs `/creo-seo:daily`, which starts
with `ops due` and runs whatever is due (weekly, prompt panel, and last the
re-audit), so no separate weekly job is needed. Create it only after the person's yes; an
unattended setup creates nothing.

## The re-audit: same job or its own

The re-audit (`/creo-seo:baseline-recheck`, every `cadence.audit_days`) is long.
Propose its own job, and say what each choice does: without `schedule.audit_cron`
the daily job starts it on its due day as the last routine; with it, the daily
run only reports it when late. On a yes, print it like the daily one
(`setup schedule-template --runner desktop --kind recheck`), create it only
after the yes, and record `audit_cron = "0 6 1 * *"` under `[schedule]`. The
Actions variant runs only `doctor` and `audit run`: it is not a whole re-audit.

## Ask which runner

| Runner | Fits | Limits |
|---|---|---|
| `desktop` (desktop scheduled task) | Consoles are read in a signed-in browser; local databases or servers | Runs only while the app is open and the computer awake |
| `actions` (GitHub Actions) | Team-visible checks with no machine on | The shipped daily template calls no model: it runs `doctor`, `ops due`, `daily start` and `daily check` with read permission only. It has no connectors and no signed-in browser, and records nothing |
| `cloud` (cloud scheduled task) | Owners who rely on connectors | Every connected connector, write tools included, unless removed; the plugin must be available to the account; no template is shipped, and whether all of its skills load there is untested |

## Create it

1. With a scheduling tool in this session (a desktop scheduled task tool) and
   the person's yes for this exact task (name, time, prompt), create one daily
   task whose prompt is the printed template, unchanged. Show it first.
2. Otherwise print the template and say where the owner puts it (header of the
   Actions file; `~/.claude/scheduled-tasks/<task>/SKILL.md` for desktop).
3. Never add a second job for the weekly run, and never change the project's CI
   without the person's yes.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" setup schedule-template --runner desktop
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" setup schedule-template --runner actions
```

`--kind weekly` prints a weekly-only variant for an owner who wants no daily
watch. The desktop prompt holds only the workflow name and contract path, so a
stored prompt cannot go stale. The Actions file needs `CREO_SEO_REF` set to a
reviewed tag or commit, and runtimes for the adapter commands.

## Mark the run as unattended

An unattended run is marked so the engine refuses a session permission
(`--owner-said`). The desktop prompt tells the run to start with
`daily start --unattended` (and `weekly start --unattended` for a weekly run);
the Actions file sets `CREO_SEO_UNATTENDED=1` for the whole job. Keep one of the
two in any runner the owner writes.

## Record it

```toml
[schedule]
runner = "desktop"
cron = "0 9 * * *"
task = "example-seo-daily"
paused = false

[cadence]
weekly_day = "mon"      # the day the weekly run is due
audit_days = 28         # days between re-audits
```

To stop runs without removing the schedule: `paused = true` with
`paused_reason` and `paused_date`. A weekly run needs conformance C1; say when
it is not reached yet. An unattended run cannot answer questions: what needs
the owner lands in the report.
