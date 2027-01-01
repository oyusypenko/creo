# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [creo-seo 2.7.0] - 2027-01-01

### Added
- Baseline, audit and weekly read what the data service already holds of the site: every search query and daily clicks from a connected search console (free, measured), all tracked searches with and without a position, and linking domains gained and lost
- Lists `tracked-searches.json` and `new-links.json`; `market report` shows both
- `market plan` names a `market_*` capability the contract leaves out, and `market check` names a free console read that was not done
- `research query-map` works from a stored query list, so a console read in a browser no longer needs an export file
- `site.closed_hosts`: hosts the owner keeps closed to crawlers, such as an API

### Changed
- The site's linking domains are read without the ones flagged as spam, so spam no longer fills the list
- The report compares clicks and impressions without excluded days, and gives both figures

### Fixed
- An API or tool server that blocks crawlers in robots.txt was reported as a failure of the site; a host without pages is now a note, and messages name the host
- A blocked Googlebot or Bingbot was reported twice for one host
- The row limit could drop gained and lost links from a record
- A lost link still counted as an existing one in the link gap
- "No link was gained" or "lost" was reported as not read
- `analyze loss` read nothing when the console total was a day newer than the daily figures

## [creo-seo 2.6.1] - 2027-01-01

### Added
- `actionplan set ID --recommend do|later|drop --because TEXT`: advice on a proposed item, shown in its own sections of the action plan PDF; `accept --all` leaves out what is advised later or drop

### Changed
- The action plan is no longer inside the audit PDF; it is its own PDF, with counts by advice first, and the baseline makes both
- The plan PDF gives items that share a title a telling one, and counts duplicates instead of listing them

### Fixed
- The finding of a dropped item was proposed again as a new item
- `baseline status` and other steps failed on an audit started by an older engine with fewer steps
- The PDF cover showed the engine that started the audit instead of the one that made the PDF
- Long item titles were cut in the middle of a word

## [creo-seo 2.6.0] - 2027-01-01

Shipping the accepted fixes is a one-time run of its own, and the audit repeats
on a schedule. The root `creo` plugin stays at 2.0.0.

### Added
- `/creo-seo:baseline-ship-fixes` and command group `fixes`: resumable, interactive run that fixes every accepted batch, checks it locally, merges only on the owner's approval of that commit, checks the live site, does approved console work, audits again and fixes again
- `/creo-seo:baseline-recheck`: every audit step again, read-only, compared with the last register; regressed items reopen
- `repo.commands.merge` and `release`, `schedule.audit_cron`, `cadence.audit_days`, `policy.fix_rounds`; `setup schedule-template --kind recheck`; report kinds `ship-fixes` and `recheck`

### Changed
- The weekly run ships no fixes; `weekly gate --class fix` refuses and names the fix run
- Floor: the engine never merges or releases without the owner's approval of that exact commit in an interactive session, and only through `fixes merge` and `fixes release`
- The baseline is done once; `baseline_days` is kept as the re-audit cadence when `audit_days` is not set
- A pause no longer blocks path stage 5

## [creo-seo 2.5.0] - 2027-01-01

Readable PDF copies of the reports. The root `creo` plugin stays at 2.0.0.

### Added
- `report pdf --kind baseline|action-plan|weekly|daily|audit|geo` and `report pdf --file PATH`, with `--run-date`, `--out` and `--html`; the markdown stays the source
- The baseline PDF: counts at a glance, what was checked, the action plan with what waits for the owner, the report and the findings; marked as a draft while the baseline is open
- Printing with an installed Chromium-family browser, offline and sandboxed (`CREO_SEO_BROWSER`); an HTML copy when none can print
- `doctor` line `reports.pdf`

### Changed
- The baseline and weekly workflows make the PDF; audit and geo save `audit-report.md` and `geo-report.md` in the run folder and make it (they may now write that one file)

## [creo-seo 2.4.0] - 2027-01-01

Market data is a full source of the baseline and the audit, beside the search
consoles. The root `creo` plugin stays at 2.0.0.

### Added
- `[market] service = "none"`: a contract with neither this nor a `market_*` source is undecided (`doctor` `market.undecided`, path stage 2, `baseline start`)
- Checks that join market readings with the engine's own fetch: linked pages that lose their value (TRU-06), ranking or cited pages that cannot be used (IDX-11), page families with no presence (TRU-07), pages with value that the index policy excludes (IDX-12); a second opinion list from the service's crawl
- `market families`, `market plan --routine audit`, row kinds `linked_page` and `competing_site`, sample URLs on crawl issues, competitor suggestions
- Keyword gap volume and linking domains as extra columns and tie-breakers of `analyze opportunity` and the queue, labelled estimates
- References `market-data.md` and `console-recipes/ahrefs-connector.md`

- Market data in the other workflows: capability `market_serp`; `content brief` research and `--new-page-anyway`, `content gate --target`; `changes open --url --affects --redirect-plan` and link value in `removal check` and `families policy`; "near the first page"; query-map columns and `out_of_reach`; context beside a verdict; lost and gained links; `panel suggest`, listing and rewrite candidates; daily read order; capped-crawl rule; doctor warnings; board columns; `market order`

### Changed
- A count that includes retrieved pages reads "cited or retrieved"
- A market finding that the engine's own fetch measured may be `fail` (dead inbound targets now are); one resting on an estimate stays at most `warn`
- The audit has a "Market data" step and per-family market lines

### Fixed
- `daily record` failed on a project with market data: the due ledger did not accept routine `market`

## [creo-seo 2.3.0] - 2026-12-31

The path from install to a running routine is computed and shown, in three
plans, and a project can start read-only. The root `creo` plugin stays at 2.0.0.

### Added
- `ops path`: seven stages under three plans (adoption, action, operating) with the one next step; `ops status`, `doctor`, `baseline start`, `weekly start` and the portfolio board show the stage
- `/creo-seo:next`, the twelfth workflow; every workflow report ends with the next step
- `ops mark-strategy`: marks the strategy the owner confirmed
- Market data from a third-party SEO data service: capabilities `market_links`, `market_keywords`, `market_ranks`, `market_ai`, `market_crawl`, the `[market]` block, `data ingest` with a record that accepts only own hosts and named competitors, `market plan|check|report`, baseline step `market`, `/creo-seo:market` (the thirteenth workflow), one provider recipe, and catalog entries TRU-02 to TRU-05, GEO-06, CRW-09, MSR-08. Every figure is an estimate and takes part in no verdict, gate, panel figure or alarm
- Market data used from the audit onward: `market plan --routine baseline|weekly|daily`, `metered` sources, `market_usage` readings, link and keyword gaps computed by the engine, access `command` through a project adapter, a set-up procedure, market lines in the audit and geo reports, routine `market` in `ops due`, a portfolio board column, SEO tool crawlers as class `seo_tool` in the crawler matrix
- Actions `market.ai_report.create` and `market.ai_prompts.set`; floor entry: nothing is deleted in a market data service
- Actions `market.project.create`, `market.keywords.track`, `market.competitors.set`, `market.crawl.schedule` (ask by default, capped, refused under the read-only start); the guard plugin asks about such writes
- Read-only start, policy key `policy.read_only_until_plan`: until the action plan is confirmed the engine refuses changes, console and IndexNow actions and their approvals; `actionplan accept` needs a finished baseline; `doctor` check `start.read_only`

### Changed
- `setup write` and `setup adopt` write `read_only_until_plan = true`; a contract without the key behaves as before

## [creo-seo 2.2.0] - 2026-12-31

A project can now have the engine hold a stricter repeat window for indexing
requests. The root `creo` plugin stays at 2.0.0.

### Added
- Policy key `policy.request_indexing_repeat_days` (default 30, may only be raised; a lower value is a contract error): the days before `console.request_indexing` is allowed again for the same URL
- `ledger check-import --file FILE`: read-only check of converted ledger lines before they are appended
- `approvals check` and `console preview` show that window and the last request of the target; their JSON carries `last_done` and `allowed_again`
- `doctor` says which role files are still the empty template (`roles` in its JSON) and which ports have no adapter, with what stays unknown without each; catalog entries PRC-07 and PRC-08
- `baseline` records both as findings of step `contract`; `weekly start` and `daily start` say what they cannot read (`unread_ports`); `migrate harness` lists the missing ports with candidate files
- `setup write` and `setup adopt --create-missing` say which new files are empty
- `doctor` reports setup states that look fine and are not: a cron that misses days (`schedule.*`), a module without its source (`modules.*`), the steps a baseline will not read (`baseline.steps`), browser sources under a schedule (`schedule.unattended`, also under the routine table of `ops render`), history the engine's files do not hold (`run.history`, `changes.history`, both baseline findings) and an unmapped prompt list

### Changed
- A repeat-window refusal says on which date the action is allowed again
- An answer that needs the owner's approval shows the repeat window and the last request too
- The pause warning says how many days the project has been paused; a step is `not_read` at baseline start with the key that would make it readable
- `migrate harness` never says `replace` for site source; its text output counts kept site source per folder

## [creo-seo 2.1.0] - 2026-12-31

A project now has two plans: a one-time action plan from a full first audit, and
the recurring operating plan. The root `creo` plugin stays at 2.0.0.

### Added
- `/creo-seo:baseline` and the `baseline` command group: a full first audit read into one findings register, stable finding ids, new, persisting and resolved between baselines
- Action plan: the role `action_plan`, the ledger `action-items.jsonl`, the `actionplan` command group; items are accepted only with the owner's words
- Fixes as a second class of change (`changes open --class fix`): no prediction and no hold, verified or failed by a check, one batch a run, with their own gate; a live fix keeps experiments off its family for `policy.fix_settle_days`
- Edge configuration: capability `edge_config`, a record written from a connected server, dashboard or export, seven checks, catalog entries EDG-01 to EDG-03; a floor line forbids changing edge, DNS or firewall configuration
- Harness review: `migrate harness` says which of the project's own SEO skills, scripts and jobs to replace, adapt, keep or review
- `/creo-seo:daily`, the `daily` and `ops` command groups and the ledger `daily.jsonl`; one daily scheduled job runs whatever routine is due
- Policy keys `fixes_per_batch`, `fix_scope`, `fix_settle_days`; `[cadence]`
- `setup schedule-template --kind daily|weekly`; `site robots`, `site sitemaps` and `site verify` can save their results to the run

### Changed
- The role `plan` is the operating plan; its template has a routine block the engine renders
- Schedule templates are daily by default; the weekly-only variants are kept
- `doctor` checks the action plan and reports the phase; the portfolio board shows it
- `analyze queue` holds candidates on families with open fixes or inside the settle window

### Compatibility
A 2.0 contract stays valid and nothing has to be migrated. Without
`paths.action_plan`, the commands that need it exit 3.

### Never run against live services
Tests use recorded and synthetic data only. Besides what 2.0.0 lists: edge
configuration read through a connected server or a dashboard, chat assistants
asked by hand, the daily job on a real scheduler, and a baseline, action plan or
fix batch on a real project. The eval suite is written, not run.

## [creo-seo 2.0.0] - 2026-12-30

The SEO part becomes its own engine in `plugins/creo-seo/`: project-agnostic,
one contract per product, scripts that hold the rules. See
[plugins/creo-seo/README.md](plugins/creo-seo/README.md).

### Added
- `/creo-seo:setup`: detects a project and creates `.creo/seo.toml`; adopt mode maps existing SEO files where they are
- `/creo-seo:doctor`: contract validation, mapped paths, adapter probes, capability matrix, conformance levels C0 to C4
- `/creo-seo:audit`: script checks per page family, stage checklists, domain moves, findings with catalog ids
- `/creo-seo:geo`: AI crawler access, robots generator, bot logs, first-party AI exposure, prompt panel with intervals, listings, integrity and facts checks
- `/creo-seo:strategy`: funnel and query map, opportunity ranking from the site's own numbers, loss check, queue
- `/creo-seo:weekly`: measure, diagnose, one change by default, report; run record, changes ledger with verdicts, pause and stop rules
- `/creo-seo:console`: Search Console, Bing Webmaster Tools and IndexNow actions checked against dated approvals and caps
- `/creo-seo:content`: confirmed-facts file, briefs and a content gate script
- `/creo-seo:portfolio`: a private board across several projects
- Project contract schema, statistics panel checker and reference classifiers, issue catalog with a lessons flow and scrub check, migration of the older layout, fixtures and tests
- One command line (`creo_seo.py`) behind the workflows, including a `research` group (query map, weekly trends, field vitals); see [COMMANDS.md](plugins/creo-seo/COMMANDS.md)
- Change life cycle: `changes update`, `withdraw` and `decide`; a change that is not live is not graded and the hold counts from the live date
- Alarms from the weekly run, including `conversions_drop`
- A one-time session permission for a single action (`--owner-said`), never in unattended runs (`weekly start --unattended` or `CREO_SEO_UNATTENDED=1`)
- External actions are sent or recorded only under the real date (today or the day before, UTC)
- Specifications shipped inside the plugin (`plugins/creo-seo/docs/`)
- Optional `creo-seo-guard` plugin: a pre-tool hook for connector write calls

### Removed or replaced
- Skills `creo-seo` and `creo-seo-content` with their agents, and every `/creo seo ...` and `/creo seo-content ...` command: replaced by `/creo-seo:<workflow>`
- The `gsc-analyzer` extension and `/creo gsc ...`: replaced by the engine's collectors and the console workflow
- The autofix loop that committed and pushed: changes now go out as a pull request only
- Composite scores, the citability score and passage-length rules, FID targets
- `creo/references/seo-audit-checklists.md`; `/creo-seo:audit` has its own stage checklists
- Indexing API calls for ordinary pages

### Upgrading a project from the old layout
1. Remove an old script install with `uninstall.sh` or `uninstall.ps1`, which also removes the old SEO skills, agents and `gsc-analyzer` folders. Then install the plugin.
2. In the project run `/creo-seo:setup` (adopt mode). It maps existing SEO files where they are and moves and deletes nothing; `setup adopt --write --create-missing` also creates the role files it did not find.
3. `creo_seo.py migrate status` shows which migrations apply; `migrate propose` previews one and writes only with `--apply`.
4. Run `/creo-seo:doctor`.

### Never run against live services
Tests use recorded and synthetic data only.
- Search Console, Bing Webmaster Tools and field-vitals APIs: response shapes and real authentication
- Console screen layouts in the recipes, the search status feed format, IndexNow
- The guard hook in a live session and the PostgreSQL aggregate views
- The PowerShell installers and uninstaller
- The eval suite (written, not run: it calls the model)
- Windows installs, desktop worktree sessions and cloud scheduled runs

## [2.0.0] - 2026-12-30

### Changed
- **Breaking:** the `creo` plugin no longer holds SEO skills. It depends on the `creo-seo` plugin, so installing `creo` brings it
- `/creo` routes SEO, GEO and Search Console requests to the `creo-seo` workflows
- Script installers no longer install anything for SEO; uninstallers still remove the old SEO skills, agents and `gsc-analyzer` folders

### Added
- `creo-perf` sub-skill (`/creo perf`): full-stack performance optimization with measured proof — six-layer audit, immutable labeled baselines, deterministic before/after captures, one-concern-per-commit fix loop, SOLUTION-style reporting, and `/creo perf init` which scaffolds and fills a project's `.claude/skills/creo-perf/` (targets, scenarios, SQL sources, FE probes, dashboard config, extension doc)
- `creo-perf-audit` subagent: measure-only six-layer auditor (baseline / after / discover modes)
- `perf-harness` extension: project-agnostic benchmark scripts (scenario captures with EXPLAIN medians, p50/p95 loops, wire bytes, ETag replay, Playwright interaction probe; Lighthouse initial-load audit; platform and schema audits with hypopg; pg_stat_statements workload discovery; auto-built dashboard with deltas) plus the templates `init-project.sh` copies into a project
- Plugin marketplace file (`.claude-plugin/marketplace.json`) so the repository is installable via `/plugin marketplace add oyusypenko/creo` in Claude Code and `codex plugin marketplace add oyusypenko/creo` in Codex
- Marketplace and Codex install instructions in README and INSTALLATION docs

### Fixed
- `plugin.json` now matches the Claude Code plugin manifest schema (`author` as object, directory-based `skills` paths, removed unrecognized `entry_point` field)

## [1.0.0] - 2026-03-21

### Added
- Initial release of Creo as a Claude Code skill
- Main orchestrator skill with `/creo` command routing
- 12 sub-skills: design-review, design-implement, ux-internal, ux-competitor, content, image-prompt, seo, devops, pipeline, test, marketing-site, ai-generation
- 12 parallel subagents for concurrent execution
- 12 on-demand reference files (design principles, UX methodologies, pain points framework, SEO checklists, etc.)
- 3 optional extensions: image-generation (Node.js), i18n-translator (Python), gsc-analyzer (Python)
- One-liner install/uninstall scripts for Unix and Windows
- Plugin manifest for Claude Code discovery
- Comprehensive documentation (CLAUDE.md, README, CONTRIBUTING, SECURITY)

### Changed
- Restructured from git submodule (design-ux-toolkit) to Claude Code skill format
- Tools (image-generation, i18n-translator, gsc-analyzer) moved to self-contained extensions
- Agents refactored from `dut_` prefix to `creo-` prefix
- Project-specific extension pattern replaced with `.claude/project-config.md` runtime check
