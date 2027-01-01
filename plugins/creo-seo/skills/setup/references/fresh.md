# Fresh setup

For a project with no SEO files of its own.

## 1. Detect

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" setup detect
```

Prints JSON read from project files only: stack, hosts, locales, base branch,
routes, proposed page families, sitemap, robots and structured-data sources,
conversion points, analytics, hosting, scheduled workflows, assistant surface,
suggested modules, notes. Each item has an evidence path. Exit 2: the folder
does not exist.

## 2. Confirm against the code

Give the `creo-seo:seo-explorer` agent the proposal and ask it to confirm or
correct: which routes are public and indexable and how they group into page
families (and which pattern each URL shape matches); production hosts
(framework defaults, staging and third-party hosts are not them); locales and
how they appear in URLs; conversion points; which modules apply
(`programmatic` template pages from data, `locales`, `gated-content`, `edge` a
CDN or worker in front, `assistant-surface` own MCP server or public API,
`offsite`, `claims` regulated or health-type claims, `prelaunch`). Give it the
project folder and the JSON. Its answer is evidence to show, not a decision.
If no agent can be started, check the same points yourself.

## 3. Ask

Show one table: value, proposal, evidence, "to confirm". Include:

- site name, canonical URL, every host; which hosts stay closed to crawlers on
  purpose, such as an API or a private application (`site.closed_hosts`)
- stage: `prelaunch` (not public), `launch` (first months), `growth`,
  `recovery` (traffic or indexing was lost). Files cannot tell this.
- locales and modules
- page families: id, kind (record, listing, hub, content, tool, static),
  pattern, sitemap, whether it is a conversion page
- base branch, release branch, pull request or a project landing command
- the docs folder (default `docs/seo`)
- how search performance is read (see `data-sources.md`), except in
  `prelaunch`
- existing positioning or audience documents to read as product context

Ask with a question to the person and wait. Unattended: stop here.

## Merge and release commands

Propose `repo.commands.merge` (used only by `/creo-seo:baseline-ship-fixes`,
after the owner approves that commit), with placeholders `{pr}`, `{commit}` and
`{branch}`. It must take `{commit}` and merge only when the head is that commit,
so that a later push cannot be merged by it: the engine refuses one without it,
and one that only queues the merge. Propose `repo.commands.release` only when the live site
is released by a separate step. Never a command that forces, skips checks or
uses administrator rights: the engine refuses it. Without a merge command the
owner merges by hand.

## 4. Write

Put the confirmed values in a JSON file outside the project (a temporary
folder), then run setup on it.

```json
{
  "name": "example", "url": "https://www.example.com",
  "hosts": ["www.example.com"], "stage": "launch",
  "locales": ["en"], "modules": ["programmatic"],
  "families": [{"id": "records", "kind": "record",
    "pattern": "^/records/[^/]+$", "sitemap": "/sitemap.xml"}],
  "base_branch": "main", "release_branch": "main", "integrate": "pr",
  "docs_folder": "docs/seo",
  "search_access": "browser", "search_property": "sc-domain:example.com"
}
```

Required: `name`, `url`, `hosts`, `stage`. Also accepted: `land_command`, and
in a family `locales`, `conversion_page`, `hold_weeks`. Any other key is
refused.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" setup write --answers <file>
```

- Exit 0: it lists the files it created (contract, operating plan, action
  plan, history, as-built, facts, local rules, approvals, ledgers, run record).
- Exit 1: a file already exists. Nothing was written. Do not delete it; switch
  to adopt mode or ask for another `docs_folder`.
- Exit 2: the answers do not form a valid contract; fix what it names.

## 5. Fill what the answers cannot hold

With confirmed values only, edit the contract: `product_context`,
`prompt_panel`, `drafts_dir`, `upstream_outbox` (create each folder or file
you map, from `${CLAUDE_PLUGIN_ROOT}/templates/`), `[repo.commands]` (`verify`,
`local_up`, `local_url`, `local_down`, worktree commands) from the project's
own scripts, and `[repo].commit_attribution` as the project's rules say.

Keys of the action and operating plans, all optional (the template shows them commented):

```toml
[paths]
action_plan = "docs/seo/ACTION-PLAN.md"   # the one-time fixes; `plan` is the operating plan

[policy]
fixes_per_batch = 10        # may only be lowered
fix_scope = "family"        # one batch, one page family; "site" for any
fix_settle_days = 14        # no experiment on a family this long after a fix

[cadence]
daily = true
weekly_day = "mon"
panel_days = 28
audit_days = 28
```

A missing `[cadence]` means these defaults. Without `action_plan` there is no
action plan. Then continue with data sources in `SKILL.md`.
