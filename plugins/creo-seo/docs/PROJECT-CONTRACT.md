# Creo SEO project contract

Status: schema 1, implemented in `plugins/creo-seo`, engine 2.7.0 (see the status
section of the implementation plan, `docs/seo-geo/IMPLEMENTATION-PLAN.md` in the
Creo repository). Part of the SEO + GEO plan (`docs/SEO-GEO-PLAN.md` in the Creo
repository). Everything added in 2.1.0 is optional: a 2.0 contract stays valid and
nothing has to be migrated.

The contract is the only thing the Creo SEO engine knows about a product. It
is one file in the product's application repository, plus the files and
commands that file points to. The engine holds everything that is common to
all sites; the contract holds values; the project keeps its own facts, history
and decisions as prose at paths the contract names.

The design follows three precedents: a narrow engine-defined interface with
adapters that declare what they support (provider and language-server models),
one validated manifest per repository with a version number (shareable configs
and their validators), and a fixed set of named commands per repository so
shared tooling can call any of them the same way.

## 1. File, location and discovery

- File: `.creo/seo.toml` in the application repository. TOML, because the
  Python standard library parses it, so validation needs no dependency.
- The engine looks for it in this order and stops at the first hit: a path
  given as an argument; `.creo/seo.toml` in the session's working directory;
  the `contract` path in `.creo/pointer.toml` in the working directory.
- The pointer file exists for sessions that start in a parent or orchestrator
  folder. It holds one line: `contract = "<relative path to seo.toml>"`.
- The engine never searches parent directories.
- Every path in the contract is relative to the directory that contains
  `.creo/`. The engine does not use the platform's project-directory variable
  to resolve project files, because in desktop worktree sessions that variable
  points at the main checkout and not at the branch being edited.
- The contract names environment variables. It never holds a secret value.

## 2. Example

```toml
schema = 1
engine = ">=2.1, <3.0"             # this example uses keys added in 2.1

[site]
name = "example"
url = "https://www.example.com"
hosts = ["www.example.com", "app.example.com", "api.example.com"]
closed_hosts = ["api.example.com"] # kept closed to crawlers on purpose
stage = "recovery"                 # prelaunch | launch | growth | recovery
locales = ["en", "de"]
default_locale = "en"
modules = ["programmatic", "locales", "edge", "assistant-surface", "offsite"]

[repo]
base_branch = "dev"                # task branches are cut from here
integrate = "pr"                   # pr | command. With "command", repo.commands.land replaces the pull request
pr_target = "dev"
release_branch = "main"            # never pushed; released only after the owner's approval
branch_pattern = "seo/week-{date}"
pr_title = "[SEO-WEEKLY] {summary}"
commit_attribution = false         # project rule: no AI attribution lines
doc_commit = "docs(seo): week {date}"

[repo.commands]
worktree_new = "scripts/worktree.sh new {branch}"
worktree_reuse = "scripts/worktree.sh checkout {branch}"
local_up = "scripts/dev.sh up"
local_url = "http://localhost:3000"   # the only loopback address the engine's fetch accepts
local_down = "scripts/dev.sh down"
verify = "npm run verify"
# land = "bin/land {branch}"       # only with integrate = "command"
# merge = "scripts/merge.sh {pr} {commit}"   # fix run only, after the owner's approval
# release = "scripts/release.sh {commit}"    # fix run only, after its own approval

[paths]
plan = "docs/seo/PLAN.md"            # the operating plan (recurring)
action_plan = "docs/seo/ACTION-PLAN.md"  # the one-time action plan
history = "docs/seo/HISTORY.md"
as_built = "docs/seo/README.md"
run_record = "docs/seo/runs/weekly.csv"
runs_dir = "docs/seo/runs"
facts = "docs/seo/facts.md"
local_rules = "docs/seo/rules.md"
approvals = "docs/seo/approvals.toml"
ledgers_dir = "docs/seo/ledgers"
prompt_panel = "docs/seo/geo/prompts.toml"
drafts_dir = "docs/seo/drafts"
upstream_outbox = "docs/seo/upstream"
# product_context = ["docs/product/positioning.md"]  # optional, read-only; product documents the project already keeps

[[families]]
id = "records"
kind = "record"                    # record | listing | hub | content | tool | static
pattern = "^/records/[^/]+$"
sitemap = "/sitemap-records-{n}.xml"
locales = ["en"]
conversion_page = false
min_listed = 100                   # optional: fail when the sitemaps list fewer URLs of the family
hold_weeks = 4                     # may only lengthen the policy value

[[families]]
id = "guides"
kind = "content"
pattern = "^/(de/)?guides/"
sitemap = "/sitemap-pages.xml"
conversion_page = true

[sources.search_performance]
provider = "google-search-console"
access = "browser"                 # api | mcp | browser | csv | command | stats | none
property = "sc-domain:example.com"
brand_terms = ["example"]          # optional; splits branded from other queries

[sources.search_ai_performance]
provider = "google-search-console"
access = "browser"                 # api | browser | none

[sources.index_totals]
provider = "google-search-console"
access = "browser"

[sources.url_inspection]
provider = "google-search-console"
access = "api"
credentials_env = "GSC_KEY_FILE"
sample_per_family = 200

[sources.sitemaps_status]
access = "browser"                 # api | browser | none

[sources.bing_performance]
provider = "bing-webmaster"
access = "browser"
site = "https://www.example.com/"

[sources.bing_ai_performance]
access = "browser"                 # browser | csv | none

[sources.links]
access = "browser"                 # api | browser | none

[sources.analytics]
access = "stats"                   # stats | command | mcp | api | none

[sources.assistant_usage]
access = "command"                 # stats | command | none

[sources.algorithm_updates]
access = "none"                    # optional; the only value: the status feed is built in

[sources.outcomes]
access = "command"                 # or "stats" once the panel endpoint exists

[sources.crawler_logs]
access = "command"

[sources.indexnow]                 # optional
access = "api"
key_env = "INDEXNOW_KEY"           # the name of the variable, never the key
# key_location = "https://www.example.com/indexnow-key.txt"

[sources.ai_panel]                 # optional
access = "browser"                 # browser | provider | none; "provider" also needs command

[sources.web_vitals]               # optional; field data
access = "api"
key_env = "CRUX_API_KEY"

[sources.edge_config]              # what the CDN or edge is set to do; read, never changed
access = "export"                  # mcp | export | browser | none
provider = "example CDN"           # free text, never interpreted

[sources.market_links]             # third-party estimates; also market_keywords,
access = "mcp"                     # market_ranks, market_ai, market_crawl
metered = true                     # false: every read of it is free, so the daily run may
provider = "example-service"       # names the recipe file, when the engine has one

[market]                           # with no such service: service = "none" and nothing else
competitors = ["rival-one.example", "rival-two.example"]   # at most 5 hosts
units_per_month = 100000           # optional cap on the service's metered units
ai_checks_per_month = 150          # optional cap; AI-visibility checks are metered apart
rows_per_list = 250                # optional, the default

[adapters]
family_counts = "node scripts/seo/family-counts.mjs"
index_policy = "node scripts/seo/index-policy.mjs"
live_check = "npm run seo:check --silent"
outcomes = "scripts/seo/outcomes.sh"
crawler_summary = "python3 scripts/seo/crawler-summary.py"
changed_urls = "node scripts/seo/changed-urls.mjs"
assistant_usage = "python3 scripts/seo/assistant-usage.py"
# analytics = "scripts/seo/analytics.sh"   # optional; same rows as the funnel report

[stats]
spec = 1
endpoint = "https://admin.example.com/api/growth-stats/v1"
token_env = "GROWTH_STATS_TOKEN"

[funnel]
primary = "signup"
steps = [
  { id = "visit" },
  { id = "signup", event = "signed_up", source = "database" },
  { id = "activation", event = "first_search", window_days = 7 },
  { id = "trial", event = "trial_started" },
  { id = "paid", event = "first_payment" },
]

[policy]
changes_per_run = 1                # default; fixed at 1 in stage recovery. More only on different families
hold_weeks = 4
template_batch_first = 100
template_batch_next = 100
template_stop_below_indexed = 0.5
noindex_lookback_days = 90
request_indexing_per_run = 5
request_indexing_repeat_days = 30  # may only be raised
paid_api = "ask"                   # ask | never | capped
read_only_until_plan = true        # nothing outside the repository changes before stage 4 is done
domain_review = ["agents/domain-expert"]   # who must agree before a family rule changes
no_fetch_file = "config/no-fetch.txt"      # domains the engine must never request
verdict_min_effect = 0.10          # smallest move a verdict counts when no weekly swing is known
fixes_per_batch = 10               # may only be lower than the default
fix_scope = "family"               # family | site
fix_settle_days = 14               # may only be higher than the default

[cadence]
daily = true
weekly_day = "mon"                 # mon .. sun
panel_days = 28
audit_days = 28

[policy.ai_crawlers]                # the owner's choice; there is no default
training = "block"                 # allow | block
search = "allow"
user_triggered = "allow"

[[checks.disabled]]
id = "CNT-06"
reason = "no year-stamped pages on this site"
date = 2026-12-30

[alarms]
indexed_drop_week = 0.15
sitemap_move = 0.10
ai_sessions_drop = 0.30
ai_zero_click_min_impressions = 500   # weekly list: pages shown in AI features and never clicked
crawler_5xx_share = 0.01
conversions_drop = 0.30

[schedule]
runner = "desktop"                 # desktop | actions | cloud
cron = "0 9 * * 1"
task = "example-seo-weekly"
paused = false                     # true stops every run; then paused_reason and paused_date are required
# paused_reason = "waiting for a ranking update to end"
# paused_date = 2026-12-30
```

## 3. Sections

| Section | Required | Meaning |
|---|---|---|
| `schema` | Yes | Contract schema number. The engine refuses a number it does not know |
| `engine` | Recommended | Range of engine versions the contract was written for. The platform has no per-repository version lock, so this range is how a repository notices that the installed engine is too old or too new |
| `[site]` | Yes | Identity, hosts, stage, locales, and the modules this product switches on. `hosts` is also the base of the allowlist for the engine's fetch script |
| `[repo]` | Yes | Branches, naming patterns, commit rules, and the commands for worktrees, local runs and verification |
| `[paths]` | Yes | Roles mapped to the project's files. An existing layout is mapped as it is |
| `[[families]]` | For module `programmatic`; recommended always | Page families: the unit of measurement, change and hold period |
| `[sources.*]` | At least one search source, except in stage `prelaunch` | How each capability is provided |
| `[adapters]` | No | Project commands behind engine ports |
| `[market]` | No | Competitors and the units cap of the market data service (section 4) |
| `[stats]` | No | The statistics panel endpoint, per the [panel specification](STATS-PANEL-SPEC.md) |
| `[funnel]` | For outcome reporting | Ordered conversion steps and the primary one |
| `[policy]` | No | Limits that tighten engine defaults, and the project's no-fetch list |
| `[[checks.disabled]]` | No | Catalog checks switched off for this site, each with a reason and a date. A project can switch a check off; it cannot replace a workflow step |
| `[alarms]` | No | Threshold overrides for alarms and for the weekly lists |
| `[cadence]` | No | How often each routine is due (section 16) |
| `[schedule]` | No | The recurring run, and the `paused` flag that stops it without deleting the schedule |

Every key the schema knows. A key outside this list is a warning, not an
error. `*` marks a key required when its table is present.

| Table | Keys |
|---|---|
| top level | `schema`*, `engine` |
| `[site]` | `name`*, `url`*, `hosts`*, `closed_hosts`, `stage`*, `locales`, `default_locale`, `modules` |
| `[repo]` | `base_branch`*, `integrate`, `pr_target`, `release_branch`, `branch_pattern`, `pr_title`, `commit_attribution`, `doc_commit` |
| `[repo.commands]` | `worktree_new`, `worktree_reuse`, `local_up`, `local_url` (a loopback URL), `local_down`, `verify`, `land` (required with `integrate = "command"`), `merge`, `release` |
| `[paths]` | `plan`, `action_plan`, `history`, `as_built`, `run_record`, `runs_dir`, `facts`, `local_rules`, `approvals`, `ledgers_dir`, `prompt_panel`, `drafts_dir`, `upstream_outbox`, `product_context` (one path or a list) |
| `[[families]]` | `id`*, `kind`*, `pattern`, `sitemap`, `locales`, `conversion_page`, `min_listed`, `hold_weeks` |
| `[sources.<capability>]` | `access`*, `provider`, `property`, `site`, `credentials_env`, `sample_per_family`, `brand_terms`; `ai_panel` also `command` |
| `[sources.indexnow]` | `access`*, `key_env`, `key_location` |
| `[sources.web_vitals]` | `access`*, `key_env` |
| `[adapters]` | `family_counts`, `index_policy`, `live_check`, `outcomes`, `crawler_summary`, `assistant_usage`, `changed_urls`, `analytics`, `market_links`, `market_keywords`, `market_ranks`, `market_ai`, `market_crawl`, `market_serp`, `market_usage` |
| `[market]` | `service` (only `"none"`, not beside a declared market source), `competitors` (at most 5 other hosts), `units_per_month`, `ai_checks_per_month`, `rows_per_list` |
| `[stats]` | `spec`*, `endpoint`*, `token_env`* |
| `[funnel]` | `primary`* (the id of one step), `steps`*, each with `id`*, `event`, `source`, `window_days` |
| `[policy]` | `read_only_until_plan`, `changes_per_run`, `hold_weeks`, `template_batch_first`, `template_batch_next`, `template_stop_below_indexed`, `noindex_lookback_days`, `request_indexing_per_run`, `request_indexing_repeat_days`, `paid_api`, `domain_review`, `no_fetch_file`, `verdict_min_effect`, `fixes_per_batch`, `fix_scope`, `fix_settle_days` |
| `[policy.ai_crawlers]` | `training`, `search`, `user_triggered`, each `allow` or `block` |
| `[[checks.disabled]]` | `id`*, `reason`*, `date`* |
| `[alarms]` | `indexed_drop_week`, `sitemap_move`, `ai_sessions_drop`, `ai_zero_click_min_impressions`, `crawler_5xx_share`, `conversions_drop` |
| `[cadence]` | `daily`, `weekly_day` (`mon` to `sun`), `panel_days`, `audit_days`, `baseline_days` |
| `[schedule]` | `runner`, `cron`, `audit_cron`, `task`, `paused`, `paused_reason`, `paused_date` |

The role `plan` is the **operating plan** (recurring: goal, strategy, routine,
experiment queue, what is needed from the owner). The role `action_plan` is the
one-time **action plan**. Section 12 explains both.

A `[policy]` value can only make the engine stricter where the direction
matters. A value outside its direction is replaced by the default and reported.
The defaults and directions are in `reference/defaults.toml`; `resolve` prints
the effective `policy`, `alarms` and `cadence`.

| Key | Default | A contract may |
|---|---|---|
| `hold_weeks` | 4 | only raise it |
| `noindex_lookback_days` | 90 | only raise it |
| `fix_settle_days` | 14 | only raise it |
| `request_indexing_per_run` | 5 | only lower it |
| `request_indexing_repeat_days` | 30 | only raise it (a lower value is a contract error, not replaced) |
| `template_batch_first`, `template_batch_next` | 100 | only lower them |
| `fixes_per_batch` | 10 | only lower it |
| `fix_rounds` | 3 | only lower it |
| `changes_per_run` | 1 | go above 1 only in stage `growth` |
| `fix_scope` | `family` | set `family` or `site` |
| `read_only_until_plan` | false | set true or false (section 12, "Read-only start") |
| `template_stop_below_indexed`, `paid_api`, `verdict_min_effect` | 0.5, `ask`, 0.10 | set any valid value |
| `[cadence]` `daily`, `weekly_day`, `panel_days`, `audit_days` | true, `mon`, 28, 28 | set any valid value |

`audit_days` is the cadence of the re-audit. A contract that sets
`baseline_days` (the older key) and no `audit_days` keeps that number.
`repo.commands.merge` must take `{commit}` and merge only when the head is that commit;
`merge` and `release` may use `{pr}`, `{commit}` and `{branch}`;
they run without a shell, only from a fix run, and a command that forces, skips
checks or uses administrator rights is refused.

While `[policy.ai_crawlers]` is absent, checks report that the owner has not
chosen, and `geo robots` exits 4 unless `--training` is given.

`site.closed_hosts` names hosts the owner keeps closed to crawlers: an API, a
tool server, a private application. Each is one of `hosts`, never the host of
`url`. A robots.txt that blocks crawlers there is no fault, whatever
`[policy.ai_crawlers]` says about the site. Without the key, a second host whose
root answers 401, 404, 405, 410 or with data instead of a page, and which no
sitemap lists, is treated the same way.

Modules select which engine checks and catalog entries apply: `programmatic`,
`locales`, `gated-content`, `edge` (CDN or worker in front of the site),
`assistant-surface` (the product's own MCP server or API), `offsite`,
`claims` (regulated or health-type claims), `prelaunch`.

## 4. Capabilities and access modes

A capability that the contract does not declare is unsupported. `doctor`
prints the matrix. A workflow step that needs an unsupported capability is
reported as unavailable with the reason.

| Capability | What the engine reads | Access modes |
|---|---|---|
| `search_performance` | Clicks, impressions, CTR, position by page and date; branded split | api, mcp, browser, csv |
| `search_ai_performance` | Clicks and impressions in generative-AI search features, by page and date; no query and no position | api, browser |
| `index_totals` | Indexed and not-indexed totals, reasons, per sitemap | browser, csv |
| `url_inspection` | Index state of sampled URLs | api, browser |
| `sitemaps_status` | Submitted sitemaps and their errors | api, browser |
| `bing_performance` | Clicks, impressions, indexed count | api, browser, csv |
| `bing_ai_performance` | Citations, cited pages, grounding queries, citation share | browser, csv |
| `links` | Linking domains | api, browser |
| `crawler_logs` | Bot hits by bot, purpose, verification and status | command, mcp |
| `analytics` | Sessions and visitors by channel and landing page | stats, command, mcp, api |
| `outcomes` | Funnel steps by channel, page family and week | stats, command, csv |
| `assistant_usage` | Calls, errors and accounts on the product's assistant surface | stats, command |
| `ai_panel` | Sampled answers for the prompt panel | browser, provider |
| `algorithm_updates` | Search status feed | built in |
| `edge_config` | What the CDN or edge in front of the site is set to do: bot rules, AI crawler setting, managed robots.txt, cache, redirects, challenges, HTML rewriting | mcp, export, browser |
| `market_links` | A data service's estimates: authority, linking domains, new and lost, spam flags, inbound links to failing pages, competitors, link gap | mcp, export, browser, command |
| `market_keywords` | Its estimates of searches and visits, competitors' top pages, keyword gap | mcp, export, browser, command |
| `market_ranks` | Positions of tracked searches, ranking URL, AI answer shown and cited | mcp, export, browser, command |
| `market_ai` | AI-assistant answers citing the site and competitors, cited pages | mcp, export, browser, command |
| `market_crawl` | The service's own crawl: reached or not, pages, issue counts | mcp, export, browser, command |
| `market_serp` | Research of one target search: volume, questions, results, AI sources; one reading per search | mcp, export, browser, command |
| `indexnow` | Changed-URL pings (a write, under approval) | api |
| `web_vitals` | Core Web Vitals field data | api |

The engine has no client for any edge provider. For `edge_config` the workflow
writes a record (schema `schemas/readings/edge_config.schema.json`, recipe
`reference/console-recipes/edge-config.md`) and stores it with
`data ingest edge_config --file RECORD.json`; `data pull edge_config` exits 3 and
points to the recipe. `audit run` then runs the edge check (also alone:
`--checks edge`) when the capability is declared or the module `edge` is on; the
catalog ids `EDG-01` to `EDG-03` are attached only with the module `edge`. A part
missing from the record is `not_read`, never a pass.

**Market data.** Every contract says whether there is such a service: a
`[sources.market_*]` entry (access `none` is an answer) or `[market] service =
"none"`. Neither is undecided: `doctor` warns (`market.undecided`), stage 2 of
`ops path` names it and `baseline start` says it. The service is a full source
of the baseline and the audit ([market data](../reference/market-data.md)): a
finding the engine's own fetch measured may be `fail`, one that rests on an
estimate is at most `warn`. `market check` also runs the checks that join the
readings with the engine's own reads (TRU-06, TRU-07, IDX-11, IDX-12) and
writes `lists/page-problems.json`, `lists/family-presence.json` and
`lists/crawl-second-opinion.json`; `market families` prints the family table;
`market plan --routine audit` reuses readings up to 35 days old. `market_serp` is read on demand; `policy.market_difficulty_margin`
(default 20) and `policy.market_lost_link_authority` (default 30) set the two
thresholds. The `market_*` capabilities are a third-party SEO data
service. The workflow writes a record (`schemas/market-record.schema.json`,
recipe `reference/console-recipes/<provider>.md`) and stores it with
`data ingest market_links --file RECORD.json`. Every reading is an estimate: it
reaches no run record, verdict, gate, panel figure or alarm, and is never added
to the site's own traffic. `market plan`, `market check` (writes
`checks/market.json` and `lists/keyword-gap.json`, `lists/link-gap.json`,
`lists/broken-inbound.json`; a missing reading is `not_read`) and `market
report` work on the stored readings. `[market].competitors` is the only list of
other sites that may be recorded. An inbound target counts as broken only when
the engine's own fetch answers 404 or 410 (at most 50 a run). `market check`
compares tracked searches with the list under "Target searches" of the plan
file.

Where `search_performance` is read by browser, connector or export, `market plan`
also asks for the console figures the service holds: `data ingest
search_performance --variant queries` and `--variant daily`, with `method =
"connector"`; they are measured, not estimates.

`metered` (default true) says whether reads cost the service's units.
`market plan --routine baseline` lists every declared capability, `weekly` the
links, tracked searches, AI citations and crawl state, `daily` only the
unmetered ones. A `market_usage` record (limits, used, reset date; optionally
crawl credits, tracked searches, AI checks, whether a project exists, is
verified and has the search console connected) is ingested the same way; `market plan` and `doctor` use it before
the sum of stored `units_used` and say which. Own and competitor lists
(`linking_domain`, `ranked`, `top_page`) let the engine compute the link gap
and keyword gap; a ready-made `link_gap` or `gap` list is used when given.
With access `command`, `adapters.<capability>` prints an envelope holding the
record's fields, under the same refusals. `ops due` adds routine `market`
weekly.

`access = "none" is accepted by every source. `algorithm_updates` needs no
source and accepts only `none`. `indexnow` and `web_vitals` are settings
tables rather than readings.

Access modes:

- `api`: the engine's own client, with credentials from an environment variable.
- `mcp`: a connected server found by capability, used for interactive reads. The
  reading is labelled `access: "mcp"`; browser readings are labelled
  `access: "browser"`.
- `browser`: a signed-in browser session. The reading is labelled as such, and a sign-in page yields `not_read`.
- `csv`: a file the owner drops into `runs_dir`.
- `provider`: for `ai_panel` only, a paid provider called through the command the
  source names (`panel run` needs it), under the paid-API rules.
- `command`: a project adapter that prints the port's JSON.
- `export`: for `edge_config`, a configuration file or export the owner gives.
- `stats`: the statistics panel endpoint.
- `none`: declared absent, so the engine does not probe for it.

## 5. Ports: the adapter interface

A port is a named question the engine asks. A project answers it with a
command listed under `[adapters]`. The engine calls
`<command> --from <date> --to <date>` (plus port arguments) and reads one JSON
document from standard output. Exit code 0 means an answer, 3 means the port
is unavailable right now, anything else is an error.

The outcomes adapter is called as `<command> --from <date> --to <date>` and
prints the envelope below with the rows of the panel's `funnel` report.
`stats read` first passes the report name and `--grain` and `--by`, and falls
back to the plain form when the adapter exits 2.

| Port | Question | Row fields |
|---|---|---|
| `family_counts` | How many URLs does each family list and intend to index? | `family`, `locale`, `listed`, `intended_index`, `intended_noindex` |
| `index_policy` | What should the index state of these URLs be? Takes `--urls <file>` | `url`, `family`, `intended` (index, noindex, redirect, gone), `canonical`, `in_sitemap`, `rule` |
| `live_check` | Does the project's own smoke test of the live site pass? | `check`, `status`, `detail` |
| `outcomes` | Funnel steps by week, channel and family | As in the panel specification, `funnel` query |
| `crawler_summary` | Which bots were served, and how? | `bot`, `purpose`, `verification`, `status_class`, `hits` |
| `assistant_usage` | How is the assistant surface used? | `day`, `calls`, `errors`, `accounts`, `signups_after_connect` |
| `changed_urls` | Which indexable URLs changed since a date? | `url`, `family`, `lastmod` |
| `analytics` | Sessions by week and channel, without funnel steps | As the `funnel` query |

Two optional files next to the `local_rules` file are read by `site verify`,
one entry per line, `#` for comments: `canaries.txt` (URLs or paths that must
answer 200 and be indexable) and `expected-redirects.txt`
(`from -> to [status]`).

Envelope, the same for every port and for browser and CSV readings the engine
records itself:

```json
{
  "port": "family_counts",
  "spec": 1,
  "status": "ok",
  "reason": null,
  "source": "sitemap index + database count",
  "access": "command",
  "generated_at": "2027-01-04T09:12:00Z",
  "data_through": "2027-01-03",
  "window": { "from": "2026-12-28", "to": "2027-01-03" },
  "caveats": ["blog family counted from sitemap only"],
  "rows": []
}
```

`status` is `ok`, `partial` or `unavailable`.

### Value states

Every number the engine stores has a state. A missing number is never zero.

| State | Meaning | In the run record |
|---|---|---|
| `measured` | Read from the source of record for the full window | The value |
| `sampled` | From a sample; carries the sample size | The value, with `n` in the evidence file |
| `estimated` | Derived, with the method stated | The value, flagged in notes |
| `not_read` | The source exists and the read failed (signed out, quota, timeout) | Empty cell, reason in `not_read` |
| `unavailable` | The product has no such source | Empty cell |

Browser and CSV reads carry two extra caveats the engine adds itself: exports
stop at 1,000 rows, and a console value shown as "not available" can appear as
zero in an export, so a zero from these routes is recorded as `not_read`
unless a second reading confirms it. One exception: where a console displays an
explicit no-issues statement for manual actions or security issues, the
browser-read record names the metric in `explicit_none` and it is stored as 0.

## 6. Run record

One CSV row per weekly run at the `run_record` path. Standard columns come
first and keep their names across products, so the portfolio view can read
any of them. Module columns follow. Project columns carry the prefix `x_`.
Columns are only ever added at the end of their group.

| Group | Columns |
|---|---|
| Run | `run_date`, `engine_version`, `stage`, `google_data_date`, `bing_data_date`, `run_state` (`full`, `measure_only`, `paused`) |
| Google | `google_clicks_7d`, `google_impressions_7d`, `google_ai_clicks_7d`, `google_ai_impressions_7d`, `google_indexed`, `google_manual_actions`, `google_security_issues` |
| Bing | `bing_clicks_7d`, `bing_impressions_7d`, `bing_indexed`, `bing_ai_citations_7d` |
| Outcomes | `sessions_ai_7d`, `sessions_organic_7d`, `conversions_7d`, `conversions_ai_7d`, `conversions_organic_7d` |
| Trust | `linking_domains`, `listings_live` |
| Change | `alarms`, `change`, `change_state`, `last_change_verdict`, `change_id` (the id in the changes ledger) |
| Quality | `not_read` (list of `column:reason`), `notes` |
| Module `programmatic` | `listed.<family>`, `indexed_sample.<family>` |
| Module `assistant-surface` | `assistant_calls_7d`, `assistant_error_share` |
| Module `offsite` / GEO panel | `panel_mention_rate`, `panel_n`, `panel_version` |

`conversions_*` counts the funnel's primary step. Search Console and Bing
figures use the data date, not the run date, because both lag by days. A
paused run writes a row with `run_state = paused` and the reason in `notes`;
a run whose change phase was stopped writes `measure_only`. Predictions,
controls and observed values stay in the changes ledger and are not repeated
here. A fix batch adds no column; `weekly record` and `weekly status` report it
in their output.

### Alarms

The measure phase evaluates these from the new row, the previous measured row
and the stored readings. Each is `open`, `clear` or `unknown`; a value that is
missing or was not read gives `unknown`, which neither opens nor clears.

| Alarm | Opens when | Threshold (`[alarms]`, default) |
|---|---|---|
| `indexed_drop_week` | `google_indexed` fell by more than the threshold | `indexed_drop_week`, 0.15 |
| `sitemap_move` | a `listed.<family>` count moved, either way, by more | `sitemap_move`, 0.10 |
| `ai_sessions_drop` | `sessions_ai_7d` fell by more | `ai_sessions_drop`, 0.30 |
| `conversions_drop` | `conversions_7d` fell by more; `unknown` without the `outcomes` capability | `conversions_drop`, 0.30 |
| `crawler_5xx_share` | more bot hits than the share answered 5xx | `crawler_5xx_share`, 0.01 |
| `manual_action` | the console shows a manual action | any |
| `security_issue` | the console shows a security issue | any |
| `live_check_failed` | the project's `live_check` reports a failed check | any |

`ai_zero_click_min_impressions` (500) is not an alarm: it filters a weekly
list. While an alarm is open, only a change that addresses it is allowed.

## 7. Approvals

Under a read-only start (section 12) approvals come after stage 4 of the path.

Standing owner approvals live in the `approvals` file as records. Free-text
go-aheads in a plan document are converted to records when a project is
adopted. A broad "go ahead" is not an approval.

```toml
[[approval]]
id = "A-2026-12-16-1"
date = 2026-12-16
by = "owner"
action = "console.sitemap.submit"
limit = "once per sitemap per day"
conditions = "only sitemaps listed in the sitemap index"
max_per_day = 3                    # optional: max_per_run, max_per_day, max_per_month
expires = 2027-06-30               # optional
supersedes = []                    # optional
source = "plan, 'Standing owner go-aheads', 2026-12-16"
```

`id`, `date`, `by`, `action`, `limit`, `conditions` and `source` are required;
`conditions` may be empty. A record with an unknown field, a wrong type, a
duplicate id or an action outside the table below never matches, and neither
does one that is future-dated, expired or superseded. `approvals list` shows
the problems.

**What scripts enforce and what a reader checks.** `limit` and `conditions`
are free text for the reader and for the agent that acts; no script interprets
them. The `max_per_run`, `max_per_day` and `max_per_month` fields and the
built-in caps below are counted in the console-actions ledger. An approval can
only tighten a cap; when several records match, the smallest number wins.

| Grantable action | Without an approval | Built-in cap |
|---|---|---|
| `console.sitemap.submit` | Ask | once per target per day |
| `console.sitemap.delete_stale` (the entry answers 404 and is absent from the sitemap index; a live sitemap is never deleted) | Ask | once per target per day |
| `console.request_indexing` (hand-written pages only) | Ask | `policy.request_indexing_per_run` per run; once per target per `policy.request_indexing_repeat_days` (30 days) |
| `console.validate_fix` (cause verified fixed on five examples; never on quality or noindex groups) | Ask | once per target per 28 days |
| `console.bing.submit_url` | Ask | 10 per day; once per target per day |
| `console.bing.recheck` | Ask | once per target per 28 days |
| `indexnow.ping` (changed URLs only) | Ask | once per URL per day |
| `market.project.create` | Ask | once a month; once per target per 28 days |
| `market.keywords.track`, `market.competitors.set` | Ask | once a day; once per target per 7 days |
| `market.crawl.schedule` (the target names `max_pages=` and `speed=`) | Ask | once a month; once per target per 28 days |
| `market.ai_report.create` | Ask | once a month; once per target per 28 days |
| `market.ai_prompts.set` | Ask | once a day; once per target per 7 days |
| `panel.run` (prompt panel in a signed-in browser) | Allowed | once a month |
| `paid.api_call` | As `policy.paid_api` says | the approval's own `max_per_month` |

`policy.paid_api`: `never` refuses every paid call; `ask` (the default) needs
the owner's yes in a session for each run (`panel run --limit N --owner-said`
covers at most N calls of that run), and a standing record does not replace it;
`capped` allows calls under an approval record that carries `max_per_month`.

Decisions are exit codes: 0 allowed, 1 refused, 4 needs the owner's approval.

A command that sends or records an external action accepts only the current UTC
date or the day before as its date (a run that crosses midnight). The rule: the
date of an external action is the real date; a chosen date would reset a cap,
pass a repeat window or revive an expired approval.

**One-time permission in a session.** Where a decision would be 4, the owner
may say yes to that one named action in an interactive session, and the agent
passes the words with `console do|record --owner-said "<words>"` or
`indexnow ping --owner-said "<words>"` (for the paid calls of one provider panel
run: `panel plan|run --owner-said "<words>"`). It is refused in an unattended run, it
never applies to a refusal (code 1: a floor action or a reached cap), and the
ledger line records `approval: "session"` with the quoted words in `note`.
An unattended run is marked by `weekly start --unattended`, `daily start
--unattended` or `baseline start --unattended` (kept in that run's state file,
and it withholds `--owner-said` for six hours from that start) or by the
environment variable `CREO_SEO_UNATTENDED=1`. The same rule covers `actionplan
accept`.

The engine floor cannot be granted by any approval or permission: merging or
releasing, pushing a protected branch, migrations and production writes, URL
removals, property, user or verification changes, lowering a crawl rate,
entering a credential or signing in, sending or submitting outreach and
listings, deleting a live sitemap, Indexing API calls for pages without
eligible structured data, deleting a project, report or tracked data in a market data service,
connecting it to another account or verifying ownership
through DNS, and any change of CDN, DNS or firewall configuration
(`floor.edge_config_write`: the plan describes the exact setting and the owner
applies it).

A config file does not enforce anything by itself. Caps and approvals are
checked by engine scripts before an action and again by the optional guard
hook. The project's own hooks and gates stay authoritative; where two rules
differ, the stricter one applies.

## 8. Ledgers

Append-only JSON Lines in `ledgers_dir`. A line that cannot be read stops the
caller: caps and holds cannot be checked against a partly unknown ledger.

| File | One line per | Fields |
|---|---|---|
| `action-items.jsonl` | Action-plan item, again on every change | `id` (`AP-n`), `at`, `kind`, `title`, `family`, `findings`, `catalog_ids`, `key`, `evidence`, `effect`, `verify`, `order`, `batch`, `state`, `owner_action`, `note`, `source_run`, `change_id`, `reason` |
| `daily.jsonl` | Run date of the daily run | `date`, `at`, `state` (ok, attention, paused), `watches`, `attention`, `due`, `unattended`, `note` |
| `console-actions.jsonl` | External action | `at`, `action`, `target`, `result`, `approval` (a record id or `session`), `run_date`, `note` |
| `changes.jsonl` | Change, again on every update | `id`, `opened`, `family`, `statement`, `metric`, `baseline`, `predicted` (`direction` up, down or hold; `low` and `high` only when the baseline can carry a range), `grade_on`, `grade_on_chosen`, `control` (URLs, `rest-of-family` or `none`), `control_baseline`, `evidence` (controlled, before-after, check), `pr`, `live`, `hold_until`, `addresses` (the alarm), `note`, `verdict` (worked, no effect, worse, inconclusive; verified or failed for a fix), `verdict_date`, `observed`, `control_observed`, `confounders`, `class`, `families`, `items`, `check`, `threshold`, `threshold_source` (`swing` or `verdict_min_effect`), `passed`, `owner_decision`, `state`, `withdrawn_reason`, `withdrawn_date` |

The actions ledger is what prevents a repeat within the window: an action is
allowed once per target per window, for example an indexing request for one URL
once per 30 days unless `policy.request_indexing_repeat_days` raises it. After
the window the same target is allowed again. A refused action may be logged with result `refused`; it
counts towards no cap. The changes ledger is what the diagnose phase reads to
judge the last change and to apply the hold period per family.

The files are append-only: an update, a verdict or a withdrawal is a new line
with the same `id` (the same `date` in the daily ledger), and the latest line is
the current one.

### Change states

The rules below are for experiments, the default class. Fixes are in section 15.

| State | When |
|---|---|
| proposed | opened; no pull request, not live |
| in review | a pull request is recorded (`changes update --pr`) |
| live | a live date is recorded (`changes update --live`) |
| judged | a verdict is recorded (`changes grade`) |
| withdrawn | dropped without a verdict (`changes withdraw --reason`) |

Only `withdrawn` is stored, as `state`; the other states follow from the
fields.

- A change is not opened without `statement`, `metric`, the direction in `predicted`, a grading date and this run's `weekly gate`.
- A change that is not live holds its family and is not graded, except with evidence `check`.
- The hold counts from the live date (from the day it was opened until then). A family may lengthen `policy.hold_weeks`, never shorten it.
- `grade_on` defaults to the end of the hold and moves with it. A date the author chose (`grade_on_chosen`) is kept, but is not earlier than 7 days after the change is live, except with evidence `check`. No verdict is given before `grade_on`, or within 7 days after a ranking update the grader names.
- A withdrawn change has no verdict; it still counts towards the changes of the day it was opened.
- The same fix failing twice (two `no effect` or `worse` verdicts in a row for one family and metric) stops further tries until the owner decides (`changes decide`). In stage `recovery`, two ranking updates ending with no `worked` verdict return the decision to the owner too.

The verdict compares equal windows and records its evidence level:
`controlled` sets the change against its control; `before-after` can say
"worked" or "worse" only when the move exceeds the family's normal weekly
swing (without a known swing it is "inconclusive", except for a predicted
`hold`), and a confounder makes it "inconclusive"; `check` is used in stage
`prelaunch` and for changes with no search number, where the audit item or
count passes or fails. When no swing is passed, `policy.verdict_min_effect` is
the smallest move a verdict counts. `doctor` reports how many
judged changes did what was expected, by evidence level. Fixes are counted
apart, as verified or failed.

## 9. Local rules

The `local_rules` file is prose with four fixed headings, so the engine can
find each part:

1. **Facts to know before judging a number.** Things about this site's data that would mislead a reader, each dated.
2. **Measured or ruled out here.** Actions not to propose again, each with the date, the evidence and the catalog entry if one exists.
3. **Domain rules and who approves.** Rules of the product's subject area, and the agent or person that must agree before a family rule changes.
4. **Overrides of engine advice.** Each names the engine rule it replaces and why.

A local rule wins over engine advice. It cannot lift the engine floor. A
measured result is added under heading 2 only when at least two graded rows of
the changes ledger support it, cited by id.

The `facts` file has two parts: confirmed claims, each with a source, and
**To confirm**, where the engine lists business facts it met but could not
trace to a source. Nothing under "To confirm" is used in a page or stated as
fact in a report.

The optional `product_context` role points at one or more product documents
the engine only reads (audience, positioning, competitors, voice). No path is
assumed; `setup` lists what it finds.

## 10. Versions, checks and conformance

- `schema` changes only when a contract written for the old number would be misread. Within a number, fields are only added, and an unknown field is a warning, not an error.
- A breaking change ships with a migration: `migrate status` lists what applies and `migrate propose` prints the diff, writing only with `--apply`.
- Every workflow starts with the engine's resolver script. It finds the contract, validates it, compares `schema` and `engine` with the installed version, and prints the effective values and the list of files it loaded. On a broken contract it prints a diagnosis and the workflow stops; it does not fail in a way that hides the reason.
- `doctor` checks: the file parses and matches the schema; every mapped path exists; every adapter command resolves and, with `--probe`, returns a valid envelope; the run record's standard columns are present; the approvals file and the ledgers parse; the installed engine supports the contract's schema. It also reports the pause state, changes past their grading date without a verdict, and how many judged changes did what was expected. With an action plan it also
checks that the plan file exists, the items ledger validates and the rendered
block is current (`actionplan render` if not), and reports the phase.
- `doctor` ends with the stage of the path (section 12, "The path") and the next step.
- The weekly run starts with `doctor` and stops if it fails.
- The engine's tests run its scripts against fixture projects, one per site type, so a contract field cannot change meaning unnoticed.

| Level | The project provides | Unlocks |
|---|---|---|
| C0 Declared | A valid contract with site, repo and paths | `doctor`, `audit` |
| C1 Weekly-ready | Run record, plan, approvals, ledgers, facts, one search source (not needed in stage `prelaunch`), `live_check` | The weekly run |
| C2 Family-aware | Families, `family_counts`, `index_policy` | Index governance, staged rollouts |
| C3 Outcome-aware | Funnel, and outcomes from an adapter, a source or a statistics endpoint | Conversion reporting and prioritization |
| C4 Full | `crawler_summary` or `crawler_logs`, the prompt panel file, and `assistant_usage` where the module is on | The full GEO track |

The levels ask that a file exists, not that it says anything. `doctor` judges
`local_rules`, `facts`, `approvals`, `plan` and `prompt_panel` as `missing`,
`template` or `written`, warns for each `template` and adds the count of empty
files to the level line. A `facts` file without a table row, an approvals file
without a record and a panel without a prompt of its own are templates. It
also names each port with no adapter (and no other declared source) together
with what the engine cannot read or judge without it.

`doctor` also reports setup states that look fine and are not: a cron that does
not fire every day while `cadence.daily` is true, or misses `weekly_day`
(`schedule.*`); a module without the source it reads (`modules.*`); the
baseline steps that will not be read (`baseline.steps`); browser sources under
a schedule (`schedule.unattended`); dated rows or a written history that the
run record and the changes ledger do not hold (`run.history`,
`changes.history`); an unmapped prompt list (`prompts.unmapped`); and how long
a pause has lasted. The `history` role is judged too, but an empty one is not
reported. The baseline records `run.history` and `changes.history` as
`harness` findings.

## 11. What does not belong in the contract

- Rules that are true for any site. They belong to the engine.
- Secrets, tokens, key paths inside the repository.
- Personal data of any kind.
- Product history and reasoning. They belong in the plan, history and local rules files.
- Copies of engine recipes. If a recipe breaks, it is fixed in the engine.

## 12. Three plans and two phases

A project goes through three plans: the **adoption plan** (stages 1 and 2 of the
path: connect and prepare, changing preparation files only), the **action plan**
(stages 3 to 5: audit, confirm, fix) and the **operating plan** (stages 6 and 7:
strategy, experiments and the routine). The last two keep a file each:

| | Action plan | Operating plan |
|---|---|---|
| Role | `action_plan` | `plan` |
| Built from | A full first audit, the baseline | The strategy workflow and the declared cadence |
| Holds | Items grouped by kind of work, worked in batches | Goal, strategy, routine, experiment queue, needs from the owner |
| Ends | Yes, when every accepted item is verified or dropped | No |
| Engine writes | The block between `<!-- creo:action-plan:start -->` and `<!-- creo:action-plan:end -->` (`actionplan render`) | The block between `<!-- creo:routine:start -->` and `<!-- creo:routine:end -->` (`ops render`) |

Both renders leave the text outside their markers alone, append the block to a
file that has no markers, exit 3 when the role is not mapped, and give the same
bytes for the same input. A plan file with the 2.0 headings keeps working.

A project is **preparing** while an accepted item is neither verified nor dropped
(states `accepted`, `in_progress`, `shipped`, `failed`), and **operating**
otherwise, also when there is no action plan. `ops due`, `doctor`,
`actionplan status` and the portfolio board report the phase.

### The path

`ops path` computes seven stages from the project's files, grouped under the
three plans (`--json`: `plan` on each stage, `plans` with each plan's state, and
`read_only`). A stage is `done`,
`current` (the first not done) or `later`; a later one may be done already.

| # | Id | Done when |
|---|---|---|
| 1 | `connect` | The contract resolves and `doctor` has no failed check |
| 2 | `prepare` | `local_rules` and `facts` are written, every C1 port is declared, and every module gap is answered: a source declared, or declared with access `none` |
| 3 | `baseline` | A finished baseline exists |
| 4 | `action_plan` | A finished baseline exists, no item is `proposed`, and every finding of its register that proposes an item has one (a dropped item counts); with no items the baseline proposed nothing |
| 5 | `fixes` | Stage 4 is done and every accepted item is verified or dropped |
| 6 | `strategy` | The plan file has content of its own between `<!-- creo:strategy:start -->` and `<!-- creo:strategy:end -->` (`ops mark-strategy`, after the owner confirms) |
| 7 | `routine` | Not paused; `schedule.cron` fires every day, or on `weekly_day` when `cadence.daily` is false; the daily ledger or the run record has a line, not a paused one, of the last 8 days (today included) |

A paused contract blocks stages 5 and 7. What cannot be read is not done. With
all seven done the project is operating.

### Read-only start

With `policy.read_only_until_plan = true` the start is on while stage 4 has
never been done. Absent means false, so an earlier contract behaves as before;
`setup write` and `setup adopt` write true. Once the first action plan is
confirmed (a moment after the first finished baseline with every finding
answered and nothing proposed) the key has no effect, also when a later
baseline proposes new items.

While it is on:

- refused with exit 1 and the reason: `changes open`, `changes gate` and
  `weekly gate` (the run is `measure_only`), `console preview`, `console do` and
  `console record`, `indexnow ping`, and `approvals check` and `approvals
  record` for `console.*`, `indexnow.*` and `market.*` actions. `--owner-said` does not lift
  it. `panel.run` and `paid.api_call` read, and are not affected;
- approvals come after stage 4: `doctor` reports an empty approvals file as
  information, not a warning;
- `ops path`, `doctor` (`start.read_only`), the routine block and the state
  files of `baseline start`, `weekly start` and `daily start` say so.

With the key true, `actionplan accept` also needs a finished baseline. To lift
the start: confirm the action plan, or set the key to false.

## 13. Baseline and findings register

A baseline is a run of its own in the run folder `<runs_dir>/<date>/` with the
state file `baseline.json`. Steps, in order: `contract`, `harness`, `codebase`,
`site`, `families`, `search_google`, `search_bing`, `geo_access`, `geo_panel`,
`offsite`, `market`, `edge`, `tracking`, `analysis`. A step whose source is not declared
starts as `not_read` with the reason.

Step `contract` needs no person: every `baseline collect` records a `local_rules`
or `facts` file that is still the template (PRC-07, `harness`), empty approvals
(info, `decision`) and each port the next conformance level needs (PRC-08,
`harness`), one finding per role or port.

- `baseline step STEP --status done|not_read|skipped`: `not_read` and `skipped`
  need `--reason`; `done` needs one of the step's output files (`contract` and
  `codebase` excepted), and a failed reading does not count.
- `baseline add-finding` records what was found by reading. `--evidence` must
  name where it was seen (file and line, URL, or a reading file).
- `migrate harness --save` lists the project's own SEO skills, scripts,
  workflows and scheduled tasks, each with a verdict: `replace`, `adapter`,
  `keep` or `review`. It deletes and moves nothing, and a file the contract names
  is never `replace`.
- `baseline collect` builds `lists/findings.json` (schema
  `schemas/findings-register.schema.json`): the findings of the check files, the
  harness review and the added findings, each once. An id is derived from the
  catalog id or check, the family, the evidence and the message without its
  changing values, so the same problem keeps its id from one baseline to the
  next. A finding is `new` or `persisting`. An earlier finding is listed as
  `resolved` only when what produced it was read again; otherwise it stays in
  `unverified`. A source that was not read changes the step's status and is never
  a finding.
- `baseline finish` exits 1 while a step is `pending`; it collects once more and
  stamps `finished_at`. Only a finished baseline counts as done.

The kind of work of a finding comes from `reference/fix-kinds.toml`: by catalog
id, then catalog family prefix, then check name, then step. `--kind` of an added
finding wins. The kinds are `code`, `edge`, `console`, `schedule`, `content`,
`offsite`, `tracking`, `harness` and `decision`.

The reports are markdown files in the run folder: `report.md` (weekly),
`daily-report.md`, `baseline-report.md`, `audit-report.md` and `geo-report.md`.
`report pdf` adds a PDF beside one (and `action-plan.pdf` beside a baseline's),
printed by an installed Chromium-family browser; the environment variable
`CREO_SEO_BROWSER` names one. The copies are never read by the engine.

## 14. Action items

`actionplan propose` reads the register of the latest run that has one (or
`--from-run`) and adds `proposed` items: one per catalog id or check, family and
kind. A finding already covered by an item that is not dropped creates nothing;
the item gains the finding id. The very finding of a dropped item is not proposed
again; a new finding of the same problem is. Info findings create no item. A verified item
whose problem is reported again is listed in the output as `verified_again` and
is not reopened. `actionplan add` writes one by hand; `set` changes its text,
order, batch and state.

`owner_action` marks what only the owner can do: every `edge` and `decision`
item, console work on the never list, and anything added with `--owner-action`.
The engine never starts such an item.

| State | May move to |
|---|---|
| `proposed` | `accepted`, `dropped` |
| `accepted` | `in_progress`, `dropped`, `verified` (owner items only) |
| `in_progress` | `shipped`, `accepted` (a withdrawn fix), `failed` |
| `shipped` | `verified`, `failed` |
| `failed` | `accepted`, `dropped` |
| `verified`, `dropped` | final |

`dropped` and `failed` need a reason. Acceptance needs the owner's words:
`actionplan accept (--all | ID...) --owner-said "<words>"`, refused in an
unattended run; `actionplan set ID --state accepted` on a proposed or failed
item exits 4. Marking an owner item `verified` needs `--note` saying what was checked and
is also refused unattended.

`advice` (`do`, `later`, `drop`) with `advice_reason` is the engine's advice on a
proposed item (`actionplan set ID --recommend drop --because "<why>"`). It decides
nothing: `accept --all` leaves out what is advised `later` or `drop`.

`actionplan next` gives the next fix batch: the accepted, non-owner items with
the lowest `batch` number (items without one come last, by `order`), only those
of the first item's family when `policy.fix_scope` is `family`, cut to
`policy.fixes_per_batch`. Owner items are listed apart as waiting for the owner.

## 15. Two classes of change

An **experiment** (the default, what 2.0 called a change) has a metric, a
predicted direction, a hold period and a verdict (section 8). A **fix** corrects
something plainly broken and is verified by a check that passes or fails:

```
changes open --class fix --item AP-1 [--item AP-2 ...] --family F --statement S --check TEXT [--pr REF] [--live DATE]
```

A fix takes no metric, direction, baseline, control or evidence level. Every item
must be `accepted` and not an owner item (a failed one is accepted again first);
with `fix_scope = "family"` an item of another family is refused. It opens only
inside a fix run.

### The fix run

Fixing is a one-time, owner-started run (`/creo-seo:baseline-ship-fixes`), not
weekly work: `weekly gate --class fix` refuses and names it. Its state is
`ship-fixes.json` in the run folder of the start date, so it resumes.

```
fixes start -> changes open --class fix (per batch) -> fixes verified-local
  -> fixes approve-merge -> fixes merge [-> approve-release -> release]
  -> fixes live -> fixes approve-consoles -> fixes recheck -> fixes finish
```

| Rule | Held by |
|---|---|
| Interactive only; an unattended start or step is refused | every step |
| Refused while the read-only start holds or nothing is accepted | `fixes start` |
| A pause stops routines, not this run | gate, console preconditions of approved actions |
| A family with an unjudged experiment, or an open alarm, blocks its batch only | `changes open` |
| Local check of a committed head; every item passed, failed or live-only | `verified-local` |
| Approval: the owner's words for that pull request and head commit; a new commit voids it | `approve-merge` |
| Merge: approval and local check of the current head, checks passing or none, no forcing command | `merge` |
| A release needs its own approval | `release` |
| Failed items return to accepted; two failures stop an item; at most `fix_rounds` rounds | `live`, `recheck` |
| Waiting for a search engine is never fixed | `live`, `finish` |

A fix is not stopped by a due experiment, `changes_per_run`, holds, the recovery
stop or a pause.

An experiment is stopped by:

- a paused schedule;
- an open pull or landing request of the previous run;
- any change past its grading date;
- the family's hold, or a change of the family that is not live yet;
- a fix live on the family less than `policy.fix_settle_days` ago;
- action items of the family `in_progress` or `shipped`;
- the limit `changes_per_run` (experiments only), or a change of the family already today;
- an open alarm, unless `--addresses` names it;
- the same fix failed twice (owner decision needed);
- in stage `recovery`, two ranking updates ended without a `worked` verdict;
- an unread baseline value for its metric.

A weekly run may open one experiment, on a family without open fixes.
`analyze queue` holds a candidate whose family has open fix items or is inside
the settle window.

The items follow the change: open makes them `in_progress`; a live date
(`changes update --live`) makes them `shipped`; `changes grade --passed --note
"<what was checked>"` makes them `verified`; `--failed` makes them `failed`;
`changes withdraw` returns them to `accepted`. A fix has no hold period and may
be graded from the day it is live; its grading date is seven days after that. A
fix with a live date cannot be withdrawn.

## 16. Routines

The routines are `daily`, `weekly`, `panel` (the AI prompt panel), `baseline`
(once) and `recheck` (the re-audit). One scheduled job, the daily one, runs
`ops due` and then whatever is due. A paused contract has nothing due.

| Routine | Due when |
|---|---|
| `daily` | `cadence.daily` is true and the daily ledger has no line for today |
| `weekly` | today is `cadence.weekly_day` and the run record has no row for today, or the newest row is 8 or more days old (late) |
| `panel` | a panel is configured (`sources.ai_panel`, or the `prompt_panel` role) and the last report with answers is `cadence.panel_days` or more old, or there is none |
| `baseline` | no finished audit exists |
| `recheck` | the last finished audit is `cadence.audit_days` or more old; listed last. With `schedule.audit_cron` it has its own job, and the daily run only reports it when it is 8 days late |

The re-audit (`/creo-seo:baseline-recheck`) is the baseline engine with kind
`recheck`: rows are `new`, `persisting` or `regressed`; a verified item whose
finding came back returns to `accepted` at `baseline finish`, only if the owner
accepted it before. It reads only and accepts nothing.

The daily run watches and reports. It never opens a change, edits site code or
performs a console action; pinging changed URLs is done by the workflow with
`indexnow ping` under a standing approval.

```
daily start [--unattended]  ->  daily check  ->  daily record
```

`daily check` watches conversions (`stats watch`), the deploy check of `site
verify`, ranking updates, experiments past their grading date and live fixes not
yet verified. Each watch is `ok`, `attention`, `not_read` or `unavailable`; one
that cannot run is never `ok`. The command exits 1 when something needs
attention. `daily record` adds one line per date to `daily.jsonl` (`--replace`
records a date again); `daily status` shows the last lines. A paused project is
not requested at all and gets a `paused` line.

`ops due` also gives the phase and the size of the next fix batch. `ops render`
writes the routine table (routine, when, what it does, what it may do without the
owner) from the declared capabilities, valid approvals and cadence. `ops status`
shows the last date of each routine, the phase, action-plan progress and open
alarms.
