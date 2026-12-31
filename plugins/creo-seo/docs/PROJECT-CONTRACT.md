# Creo SEO project contract

Status: schema 1, implemented in `plugins/creo-seo` (see the status section of
the implementation plan (`docs/seo-geo/IMPLEMENTATION-PLAN.md` in the Creo repository)). Part of the
SEO + GEO plan (`docs/SEO-GEO-PLAN.md` in the Creo repository).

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
engine = ">=2.0, <3.0"             # engine versions this contract was written for

[site]
name = "example"
url = "https://www.example.com"
hosts = ["www.example.com", "app.example.com", "api.example.com"]
stage = "recovery"                 # prelaunch | launch | growth | recovery
locales = ["en", "de"]
default_locale = "en"
modules = ["programmatic", "locales", "edge", "assistant-surface", "offsite"]

[repo]
base_branch = "dev"                # task branches are cut from here
integrate = "pr"                   # pr | command. With "command", repo.commands.land replaces the pull request
pr_target = "dev"
release_branch = "main"            # the engine never pushes or merges this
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

[paths]
plan = "docs/seo/PLAN.md"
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
paid_api = "ask"                   # ask | never | capped
domain_review = ["agents/domain-expert"]   # who must agree before a family rule changes
no_fetch_file = "config/no-fetch.txt"      # domains the engine must never request
verdict_min_effect = 0.10          # smallest move a verdict counts when no weekly swing is known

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
| `[stats]` | No | The statistics panel endpoint, per the [panel specification](STATS-PANEL-SPEC.md) |
| `[funnel]` | For outcome reporting | Ordered conversion steps and the primary one |
| `[policy]` | No | Limits that tighten engine defaults, and the project's no-fetch list |
| `[[checks.disabled]]` | No | Catalog checks switched off for this site, each with a reason and a date. A project can switch a check off; it cannot replace a workflow step |
| `[alarms]` | No | Threshold overrides for alarms and for the weekly lists |
| `[schedule]` | No | The recurring run, and the `paused` flag that stops it without deleting the schedule |

Every key the schema knows. A key outside this list is a warning, not an
error. `*` marks a key required when its table is present.

| Table | Keys |
|---|---|
| top level | `schema`*, `engine` |
| `[site]` | `name`*, `url`*, `hosts`*, `stage`*, `locales`, `default_locale`, `modules` |
| `[repo]` | `base_branch`*, `integrate`, `pr_target`, `release_branch`, `branch_pattern`, `pr_title`, `commit_attribution`, `doc_commit` |
| `[repo.commands]` | `worktree_new`, `worktree_reuse`, `local_up`, `local_url` (a loopback URL), `local_down`, `verify`, `land` (required with `integrate = "command"`) |
| `[paths]` | `plan`, `history`, `as_built`, `run_record`, `runs_dir`, `facts`, `local_rules`, `approvals`, `ledgers_dir`, `prompt_panel`, `drafts_dir`, `upstream_outbox`, `product_context` (one path or a list) |
| `[[families]]` | `id`*, `kind`*, `pattern`, `sitemap`, `locales`, `conversion_page`, `min_listed`, `hold_weeks` |
| `[sources.<capability>]` | `access`*, `provider`, `property`, `site`, `credentials_env`, `sample_per_family`, `brand_terms`; `ai_panel` also `command` |
| `[sources.indexnow]` | `access`*, `key_env`, `key_location` |
| `[sources.web_vitals]` | `access`*, `key_env` |
| `[adapters]` | `family_counts`, `index_policy`, `live_check`, `outcomes`, `crawler_summary`, `assistant_usage`, `changed_urls`, `analytics` |
| `[stats]` | `spec`*, `endpoint`*, `token_env`* |
| `[funnel]` | `primary`* (the id of one step), `steps`*, each with `id`*, `event`, `source`, `window_days` |
| `[policy]` | `changes_per_run`, `hold_weeks`, `template_batch_first`, `template_batch_next`, `template_stop_below_indexed`, `noindex_lookback_days`, `request_indexing_per_run`, `paid_api`, `domain_review`, `no_fetch_file`, `verdict_min_effect` |
| `[policy.ai_crawlers]` | `training`, `search`, `user_triggered`, each `allow` or `block` |
| `[[checks.disabled]]` | `id`*, `reason`*, `date`* |
| `[alarms]` | `indexed_drop_week`, `sitemap_move`, `ai_sessions_drop`, `ai_zero_click_min_impressions`, `crawler_5xx_share`, `conversions_drop` |
| `[schedule]` | `runner`, `cron`, `task`, `paused`, `paused_reason`, `paused_date` |

A `[policy]` value can only make the engine stricter where the direction
matters: `hold_weeks` and `noindex_lookback_days` may only be larger than the
default, `request_indexing_per_run` and the two batch sizes only smaller, and
`changes_per_run` above 1 is honoured only in stage `growth`. A value outside
its direction is replaced by the default and reported.

While `[policy.ai_crawlers]` is absent, checks report that the owner has not
chosen, and `geo robots` exits 4 unless `--training` is given.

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
| `indexnow` | Changed-URL pings (a write, under approval) | api |
| `web_vitals` | Core Web Vitals field data | api |

`access = "none"` is accepted by every source. `algorithm_updates` needs no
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
here.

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
| `console.request_indexing` (hand-written pages only) | Ask | `policy.request_indexing_per_run` per run; once per target per 30 days |
| `console.validate_fix` (cause verified fixed on five examples; never on quality or noindex groups) | Ask | once per target per 28 days |
| `console.bing.submit_url` | Ask | 10 per day; once per target per day |
| `console.bing.recheck` | Ask | once per target per 28 days |
| `indexnow.ping` (changed URLs only) | Ask | once per URL per day |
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
An unattended run is marked by `weekly start --unattended` (kept in the run's
`plan.json`) or by the environment variable `CREO_SEO_UNATTENDED=1`.

The engine floor cannot be granted by any approval or permission: merging or
releasing, pushing a protected branch, migrations and production writes, URL
removals, property, user or verification changes, lowering a crawl rate,
entering a credential or signing in, sending or submitting outreach and
listings, deleting a live sitemap, and Indexing API calls for pages without
eligible structured data.

A config file does not enforce anything by itself. Caps and approvals are
checked by engine scripts before an action and again by the optional guard
hook. The project's own hooks and gates stay authoritative; where two rules
differ, the stricter one applies.

## 8. Ledgers

Append-only JSON Lines in `ledgers_dir`. A line that cannot be read stops the
caller: caps and holds cannot be checked against a partly unknown ledger.

| File | One line per | Fields |
|---|---|---|
| `console-actions.jsonl` | External action | `at`, `action`, `target`, `result`, `approval` (a record id or `session`), `run_date`, `note` |
| `changes.jsonl` | Change, again on every update | `id`, `opened`, `family`, `statement`, `metric`, `baseline`, `predicted` (`direction` up, down or hold; `low` and `high` only when the baseline can carry a range), `grade_on`, `grade_on_chosen`, `control` (URLs, `rest-of-family` or `none`), `control_baseline`, `evidence` (controlled, before-after, check), `pr`, `live`, `hold_until`, `addresses` (the alarm), `note`, `verdict` (worked, no effect, worse, inconclusive), `verdict_date`, `observed`, `control_observed`, `confounders`, `threshold`, `threshold_source` (`swing` or `verdict_min_effect`), `passed`, `owner_decision`, `state`, `withdrawn_reason`, `withdrawn_date` |

The actions ledger is what prevents a repeat, for example a second indexing
request for one URL. A refused action may be logged with result `refused`; it
counts towards no cap. The changes ledger is what the diagnose phase reads to
judge the last change and to apply the hold period per family.

The files are append-only: an update, a verdict or a withdrawal is a new line
with the same `id`, and the latest line for an id is the current one.

### Change states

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
judged changes did what was expected, by evidence level.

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
- `doctor` checks: the file parses and matches the schema; every mapped path exists; every adapter command resolves and, with `--probe`, returns a valid envelope; the run record's standard columns are present; the approvals file and the ledgers parse; the installed engine supports the contract's schema. It also reports the pause state, changes past their grading date without a verdict, and how many judged changes did what was expected.
- The weekly run starts with `doctor` and stops if it fails.
- The engine's tests run its scripts against fixture projects, one per site type, so a contract field cannot change meaning unnoticed.

| Level | The project provides | Unlocks |
|---|---|---|
| C0 Declared | A valid contract with site, repo and paths | `doctor`, `audit` |
| C1 Weekly-ready | Run record, plan, approvals, ledgers, facts, one search source (not needed in stage `prelaunch`), `live_check` | The weekly run |
| C2 Family-aware | Families, `family_counts`, `index_policy` | Index governance, staged rollouts |
| C3 Outcome-aware | Funnel, and outcomes from an adapter, a source or a statistics endpoint | Conversion reporting and prioritization |
| C4 Full | `crawler_summary` or `crawler_logs`, the prompt panel file, and `assistant_usage` where the module is on | The full GEO track |

## 11. What does not belong in the contract

- Rules that are true for any site. They belong to the engine.
- Secrets, tokens, key paths inside the repository.
- Personal data of any kind.
- Product history and reasoning. They belong in the plan, history and local rules files.
- Copies of engine recipes. If a recipe breaks, it is fixed in the engine.
