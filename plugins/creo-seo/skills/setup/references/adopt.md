# Adopt an existing project

The contract maps the project's files where they are. Nothing moves.

## 1. Read the proposal

`setup adopt` (already run) prints the proposed contract, the mapped roles with
other candidates, roles with no file, duplicates of the engine, free-text
go-aheads, values to confirm, missing values and errors. With an older layout,
`migrate propose` shows the same contract as a diff:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" migrate propose
```

Open each mapped file and check that it is what the role means: `plan` the live
queue and routine (the operating plan), `action_plan` a one-time list of fixes,
`history` dated changes, `as_built` how indexing works today, `facts`
claims with sources, `local_rules` project rules and ruled-out actions. A wrong
guess is fixed in the contract, not by renaming the file. The explorer agent
(`creo-seo:seo-explorer`) can confirm the page family proposals against the
routes.

## 2. Ask

Show the mapping and every "to confirm" value: stage above all (files cannot
tell it), URL, hosts, branch, search access. Unattended: stop here.

## 3. Write

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" setup adopt --write --stage <stage> --url <url> --name <name> --base-branch <branch>
```

Add `--pointer-to <subfolder>/.creo/seo.toml` when the site's code is in a
subfolder of the session folder. Give only options the person confirmed.

- Exit 0: contract (and pointer) created, nothing else.
- Exit 1: refused, a contract already exists or the path leaves the folder.
- Exit 2: values are missing or the contract would be invalid; supply them.

## 4. After writing

Edit the contract with what was confirmed:

- uncomment the page families the person accepted, add modules
- `[adapters]`: list a found script only after it prints the port's JSON
  envelope (`doctor --probe` checks); wrapping an older script is project work
- wrong or unmapped paths

For roles with no file (plan, history, facts, rules, approvals, ledgers, run
record and so on), list them and ask before writing. On a yes to all of them,
add `--create-missing` to the write command of section 3: it creates the files
from the templates, maps them in the contract and overwrites nothing. It needs
`--write`, and it acts only while no contract exists (exit 1 otherwise), so
decide before writing. If the person wants only some, create those from
`${CLAUDE_PLUGIN_ROOT}/templates/` and map them by hand. A run table the engine
cannot use is left as it is and reported; a new run record is a separate file.

## 5. Report, do not act

**Duplicates.** List each with its reason as candidates the project may delete
once the engine has run successfully. The engine deletes nothing, and so does
setup. A project hook, CI job or skill stays until the owner removes it.

**Go-aheads.** Quote each with file and line. Setup does not write approvals:
the owner converts the ones they still mean into records in the approvals file.
Show the record shape, with the action chosen from this list, and leave the
file untouched:

```toml
[[approval]]
id = "A-YYYY-MM-DD-1"
date = YYYY-MM-DD
by = "owner"
action = "console.sitemap.submit"
limit = "once per sitemap per day"
conditions = "only sitemaps listed in the sitemap index"
source = "<file and line where the owner said it>"
```

Actions: `console.sitemap.submit`, `console.sitemap.delete_stale`,
`console.request_indexing`, `console.validate_fix`,
`console.bing.submit_url`, `console.bing.recheck`, `indexnow.ping`,
`panel.run`, `paid.api_call`. A broad "go ahead" matches none of them. A line
asking for something on the never list cannot become an approval.

The project's own skills, scripts and workflows are listed with a verdict by
`migrate harness` (SKILL.md, step 4). A contract written before the action and operating plans
has no `action_plan`, `[sources.edge_config]` or `[cadence]`: add them after the
person says yes (`references/fresh.md`, section 5).

## 6. Local rules

If the mapped rules file lacks the four headings (facts to know before judging
a number; measured or ruled out here; domain rules and who approves; overrides
of engine advice), say so and offer them as additions for the owner to approve.
