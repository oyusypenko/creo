# Schedule

Setup records the choice and prints a template. It installs, enables and
creates nothing; the owner creates the scheduled task or workflow.

## Ask which runner

| Runner | Fits | Limits |
|---|---|---|
| `desktop` (desktop scheduled task) | Consoles are read in a signed-in browser; local databases or servers | Runs only while the app is open and the computer awake |
| `actions` (GitHub Actions) | Team-visible checks with no machine on | The shipped template calls no model: it runs `doctor` and `site verify` with read permission only. It has no connectors and no signed-in browser |
| `cloud` (cloud scheduled task) | Owners who rely on connectors | Every connected connector, write tools included, unless removed; the plugin must be available to the account; no template is shipped, and whether all of its skills load there is untested |

## Mark the run as unattended

An unattended run is marked so the engine refuses a session permission
(`--owner-said`). The desktop prompt tells the run to start with
`weekly start --unattended`, which stores the mark in the run's plan; the
Actions file, which calls no weekly run, sets `CREO_SEO_UNATTENDED=1` for the
whole job. Keep one of the two in any runner the owner writes.

## Print the template

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" setup schedule-template --runner desktop
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" setup schedule-template --runner actions
```

The desktop prompt holds only the workflow name and contract path, so a stored
prompt cannot go stale. The Actions file needs `CREO_SEO_REF` set to a reviewed
tag or commit, and runtimes for the adapter commands. Show the text and say
where the owner puts it (header of the Actions file;
`~/.claude/scheduled-tasks/<task>/SKILL.md` for desktop).

## Record it

```toml
[schedule]
runner = "desktop"
cron = "0 9 * * 1"
task = "example-seo-weekly"
paused = false
```

To stop runs without removing the schedule: `paused = true` with
`paused_reason` and `paused_date`. A weekly run needs conformance C1; say when
it is not reached yet. An unattended run cannot answer questions: what needs
the owner lands in the report.
