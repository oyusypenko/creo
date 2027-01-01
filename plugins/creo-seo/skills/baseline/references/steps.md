# Baseline steps

`CLI` stands for `python3 "<plugin root>/scripts/creo_seo.py"`, written out in
full with the path SKILL.md shows. `D` is the run date of `baseline start`.
Do the steps in this order. A step already `not_read` at start needs nothing.
Where a command exits 3, note the reason; when a step ends with no output at
all, mark it `not_read` with that reason. `done` is refused (exit 1) when the
step has none of its output files: the message names what to run.

Mark each step: `CLI baseline step <step> --status done --today D`.

A site that is closed or audited on a local run needs `--base <local url>` on
`site verify`, `site crawl`, `families counts`, `families policy`, `audit run`,
`geo access` and `geo integrity`, and `--url <local url>` on `site robots` and
`site sitemaps`. The steps below show the live form.

## contract

Recorded by `baseline start`. A failed `doctor` check is a finding to report.
Empty role files and missing ports arrive in the register by themselves at
`baseline collect`. Never call a role written because its file exists.

## harness

`CLI migrate harness --save --today D`. It lists the project's own SEO skills,
scripts, workflows and schedules with a verdict (`replace`, `adapter`, `keep`,
`review`). Nothing is moved or deleted. Read the `review` items yourself.

## codebase

Ask the `creo-seo:seo-explorer` agent: routes and page families, templates,
robots and sitemap sources, canonical and noindex rules, redirects, structured
data, tracking and conversion events. Give it the project folder and the
questions; check what it reports before using it. Each problem it (or you) saw
becomes

```bash
CLI baseline add-finding --today D --step codebase --kind code --level fail --message "<what is wrong>" --evidence "<file:line>" [--family <id>] [--catalog <ID>]
```

`--kind` is the kind of work (code, edge, console, schedule, content, offsite,
tracking, harness, decision). `--level` fail or warn becomes an action item; info
does not. Use `catalog show <ID>` before naming a catalog id. A finding with no
problem is not added. Mark the step done when the reading is complete, also when
it found nothing.

## site

```bash
CLI site verify --save --today D
CLI site robots --save --today D
CLI site sitemaps --save --today D
CLI site crawl --save --today D
```

Exit 1 is findings. Nothing answering: `not_read`.

## families

1. `CLI families counts --today D`, `CLI families policy --today D` (exit 3
   without an `index_policy` adapter: unavailable), and with
   `url_inspection` declared `CLI families coverage --today D`.
2. With several families, start one `creo-seo:seo-auditor` per family in
   parallel (project folder, family id, engine path, date); each runs
   `audit run --family <id>`. Run it yourself for one that failed:
   `CLI audit run --family <id> --today D`.
3. `CLI audit run --merge --today D`. With one family or none:
   `CLI audit run --today D` instead. Any later `audit run` without `--family`
   or `--checks` replaces the merged file, so run none.

## search_google

`CLI data plan` shows who reads each capability. For each declared Google
capability (search_performance, search_ai_performance, index_totals,
url_inspection, sitemaps_status, links):

- script or adapter: `CLI data pull <capability> --run-date D`
- export file: put it where the message says, then `data pull` with `--file`
- browser or connected server: follow
  `${CLAUDE_PLUGIN_ROOT}/reference/console-recipes/README.md` and the console's
  recipe (read only), write the record to `<run folder>/records/`, then
  `CLI data ingest <capability> --file <record> --run-date D`
- cannot be read (signed out, no browser): ingest a failed record anyway (the
  minimal record is in `${CLAUDE_PLUGIN_ROOT}/skills/weekly/references/measure.md`)
  so the reason is stored.

A browser record's `date_range` is `{"from": ..., "to": ...}` or null. A
console screen that shows a defect (a sitemap error, a page indexing reason)
is added with `add-finding --step search_google`, evidence naming the stored
reading file.

## search_bing

The same for `bing_performance` and `bing_ai_performance`, step `search_bing`.

## geo_access

```bash
CLI geo access --run-date D
CLI geo integrity --run-date D
CLI geo surface --run-date D
```

`geo surface` needs the module `assistant-surface` (exit 3 otherwise). The
`creo-seo:geo-analyst` agent may run and read these.

## geo_panel

Needs a prompt panel (`paths.prompt_panel` and `sources.ai_panel`). With a
provider: `${CLAUDE_PLUGIN_ROOT}/skills/geo/references/panel.md`. By hand in
chat assistants: `${CLAUDE_SKILL_DIR}/references/chat-assistants.md`. No panel
file or no browser: `not_read` with the reason. Finish with
`CLI panel report --run-date D`.

## offsite

`CLI geo listings --run-date D` (tracker plus domains cited by panel answers).
Without a tracker or answers, say so; `not_read` if it wrote nothing.

## market

The second source of this baseline, beside the search consoles; standing and
checks in `${CLAUDE_PLUGIN_ROOT}/reference/market-data.md`. Pending with a
`market_*` capability declared. Not read with the reason "undecided": ask the
owner whether there is such a service and have the contract say it; unattended,
report it. The numbers are third-party estimates.
`CLI market plan --routine baseline --run-date D` gives the order: usage, the
site's own project, totals, linking domains without spam, domains gained and
lost, dead inbound targets, most-linked pages, competitor lists,
ranked searches, competing sites when none is named, AI citations and cited
pages, tracked searches and crawl (not read while there is no project), the
search console connected to the service (all queries, clicks by day), usage
again, crawler visits. Read every one: a step left out is named by `market check`.
It names the recipe; exit 1 means the units cap is used up (still do the free
reads; mark the step `not_read` with that reason when there are none). Read only, never a tool that changes
the account. Write each record to `<run folder>/records/`, then:

```bash
CLI data ingest market_links --file <record.json> --run-date D
CLI market check --run-date D
CLI market families --run-date D
```

One `data ingest` per capability read (`market_links`, `market_keywords`,
`market_ranks`, `market_ai`, `market_crawl`), and `search_performance` with
`--variant queries` and `--variant daily`. An open hint such as "not declared"
goes to the owner with the line to add. `market check` exits 1 with
findings; with no project yet it adds the item "set up the market data service".
`lists/crawl-second-opinion.json` is not a finding: confirm a sample with an
engine command before adding one. Link outreach, the spam share, a refused
crawler and the index-policy decision are the owner's; a dead or unusable linked
page is a code fix. Competitor suggestions go to the owner; write them to the
contract only on a yes. Skipping the step takes the owner's reason.

## edge

Only when `sources.edge_config` is declared. Follow
`${CLAUDE_PLUGIN_ROOT}/reference/console-recipes/edge-config.md` (change
nothing), write the record, then:

```bash
CLI data ingest edge_config --file <record.json> --run-date D
CLI audit run --checks edge --today D
```

`--checks edge` writes only `checks/edge.json`, leaving the merged audit alone.
Not readable (no access, sign-in page): record nothing, `not_read`.

## tracking

With `outcomes`, `analytics` or `[stats]`: `CLI stats check`, then what the
level allows (`CLI stats read funnel --save --run-date D`,
`CLI data pull outcomes --run-date D`). See
`${CLAUDE_PLUGIN_ROOT}/skills/strategy/references/funnel-and-panel.md`. A
missing conversion event you saw in the code is an `add-finding --step tracking
--kind tracking`.

## analysis

Run what the declared sources allow:

```bash
CLI analyze loss --run-date D
CLI analyze exposure --run-date D
CLI analyze ai-reads --run-date D
CLI analyze converting-pages --run-date D
CLI research query-map --run-date D
```

Exit 3, or status `not_read` in the output, means that list was not read. The
lists are evidence, not defects: add a finding only for a confirmed problem.
Exclude the days of machine traffic first (`CLI data exclude-days`); take changes
in clicks and impressions from `analyze loss`, which leaves them out, and name
the figure with them beside it. `analyze opportunity` belongs to the strategy
workflow.
