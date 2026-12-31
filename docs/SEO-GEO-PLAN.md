# Creo SEO + GEO improvement plan

Status: implemented on fixtures in 2.0.0; 2.1.0 adds the two-plan model (below
and in the specifications); see the status section of the
[implementation plan](seo-geo/IMPLEMENTATION-PLAN.md). The text below is the
proposal as written: file paths of the earlier toolkit that it cites
(`skills/creo-seo*`, `agents/creo-seo*`, `extensions/gsc-analyzer`) no longer
exist. First written 2026-12-30 from an audit of the
current `creo-seo` / `creo-seo-content` skills and agents and the `gsc-analyzer`
extension, and from research into SEO and GEO (AI search optimization) at the
end of 2026. Revised the same day after a review of three production sites that
will use the plugin, after research into how one shared agent toolkit is kept
in a single place for several repositories, and after a review of public SEO
and GEO agent packs. Effort figures are rough estimates, none is measured.

Companion specifications:

- [Project contract](../plugins/creo-seo/docs/PROJECT-CONTRACT.md): the one standard file and the adapters each product provides
- [Statistics panel](../plugins/creo-seo/docs/STATS-PANEL-SPEC.md): the standard admin panel and interface for conversion, SEO and GEO numbers
- [Issue catalog](../plugins/creo-seo/docs/ISSUE-CATALOG.md): known problem classes, the flow of lessons back to Creo, and the cross-product status board
- [Implementation plan](seo-geo/IMPLEMENTATION-PLAN.md): the work in Creo, phase by phase. Plans for individual products are kept outside this repository

## Goals

1. GEO (visibility in AI answer engines) is a first-class track, at least as important as classic SEO.
2. Use MCP servers where they exist and are supported; keep the plugin's own API client as the reference implementation.
3. On install into a project, analyze that project: its codebase and its Search Console, Bing and other SEO/GEO analytics.
4. Produce a strategy for conversions (leads, sign-ups, trials, subscriptions), not only traffic, and monitor it from the project's own admin panel, database or analytics.
5. Offer scheduled monitoring jobs.
6. Propose changes, and verify or carry out actions in Google Search Console and Bing Webmaster Tools under explicit safety tiers.
7. Follow current methods and standards; drop rules that are outdated or unsupported by evidence.
8. Keep plugin-owned files separate from project-specific documentation, strategy, progress trackers and state. The plugin stays project-agnostic.
9. One shared engine for several products. Everything common lives in Creo once. A product repository holds only a standard contract file, small adapters, and its own facts, history and decisions.
10. A standard specification for an in-product statistics panel (conversions, SEO, GEO) that every product implements the same way, so Creo reads the same numbers everywhere.
11. Creo is the single catalog of known SEO and GEO problems and how to handle them. A lesson learned in one product flows back to Creo without product details.

## What the review of three production sites changed

The first version of this plan assumed a marketing site that starts from
nothing and has API access to its search consoles. The three sites reviewed
share a different profile, and the plan now targets it.

| Observed on the reviewed sites | Consequence for the plan |
|---|---|
| Large data-driven page sets (thousands to hundreds of thousands of templated pages); two sites lost most of their indexed pages | Page families and index governance become a phase of their own; "money pages" alone is not a sufficient model |
| Two sites already run the same hand-copied weekly run (measure, diagnose, one change, report) with their own plan, history and run files; the third planned to copy it | That run moves into Creo as the shared engine. Projects are adopted in place through a contract that maps their existing files; nothing is forced into a new folder |
| The API route to the search consoles works on none of them today; consoles are read in a signed-in browser by a desktop scheduled task | Browser reads are a supported data source, declared per capability, with a source label and an explicit "not read" state. They rank below an API read in what they can prove. The desktop task is the default runner while they are in use |
| Product analytics plus the product's own database, no GA4; conversion is sign-up, then trial or subscription | Conversion funnel replaces "leads"; product analytics and read-only SQL adapters come first; a standard statistics panel is specified |
| Sessions start in an orchestrator folder whose agent config is generated from the application repository; work happens in task worktrees; pull requests go to an integration branch | The contract records application root, base branch, worktree commands, commit and pull-request rules; the engine obeys the project's own gates |
| One site is pre-launch and closed to crawlers; two are in recovery | Site stage (pre-launch, launch, growth, recovery) is a contract field that selects checklists and limits |
| Real incidents: an edge bot rule returned 403 to a verified search crawler, a managed robots file replaced the site's own, error pages emitted noindex, a named robots group did not inherit the general rules and bots crawled a facet trap | Edge parity and fail-safe checks are promoted from a sub-item to catalogued issues with checks |
| Real incidents: labels derived from a category instead of the facts, unsourced statistics, placeholder text in production, structured data that the page does not show | Truth and scaled-content gates extend the integrity lint |
| AI assistants send more sign-ups than classic search on one site; two sites expose their own MCP server | The product's assistant surface (MCP server, API, directory listings) becomes a GEO layer, and AI referral leads the outcome ladder |
| All three use the same web framework on edge or self-hosted runtimes | The planned second framework adapter is dropped; hosting profiles replace it |
| An autonomous fix loop of the kind Creo still ships was retired on one site after it pushed to the release branch, used the Indexing API on ordinary pages and pressed Validate Fix | Confirms Phase 0 as written |

### What the review of public SEO and GEO agent packs added

Six practices from public packs were weighed against the goals above and the
three reviewed sites. None is taken as a hard rule where the sites cannot meet
it.

| Practice | Taken as | Limit that applies here |
|---|---|---|
| A written prediction per change, graded later | Required: the number, the direction and the grading date. Both sites with a weekly run already name the number a change should move and judge it later, so this formalizes their practice | A size range is written only when the baseline is large enough to carry one. On a site with a handful of clicks a week a range would be an invented number |
| Control pages | Used where a control exists, and the verdict states its evidence level | Most changes on these sites cover a whole family or a few pages. The staged rollout of a template is the one case with a natural control |
| A pause switch and automatic stops | Taken | None |
| A shared product-context file | An optional read-only role for product documents the project already keeps | None of the three sites has the file one public pack uses, so no path is assumed |
| Unsourced business facts go to the owner | Taken. Two of the sites had unsourced figures or claims in production | None |
| Least-access agents and a guarded fetch | Taken for the engine's own scripts and agents | The engine cannot route the session's own web tools through its script; there the project's hooks and the guard plugin apply |

## Where the current implementation stands

| Requirement | Current state | Gap |
|---|---|---|
| 1. GEO first-class | Phase 5 of 7; 12% of the composite; three commands (`citability`, `llms-txt`, `crawlers`); one DataForSEO script with binary output that feeds no score (`agents/creo-seo.md:52-178`; `track_llm_visibility.py:372-378`) | No workflow, no first-party AI data, no sampling, no off-site audit, no per-engine view |
| 2. MCP | The only MCP use is browser tools in `creo-gsc` (`extensions/gsc-analyzer/agents/creo-gsc.md:8-14`) | No detection of connected servers, no fallback order |
| 3. Analyze the project | Next.js codebase phases; Search Console through a service account; Bing query statistics only, without a page dimension (`pull_weekly_snapshot.py:206-211,356`) | No analytics, CRM or database source; no IndexNow; Next.js only |
| 4. Lead generation | Two formulas name conversion rate and deal value, and nothing supplies them | No ICP, funnel, conversion-tracking or outcome data |
| 5. Scheduled jobs | One weekly GitHub Actions template with a broken script path; autofix re-arms by the model scheduling itself | No working schedule, no alerts, no run history |
| 6. Actions in Search Console and Bing | Sitemap API, Indexing API misuse, Playwright Validate Fix; no Bing writes | Safety is instructions to the model; no tiers, preview or audit log |
| 7. Modern methods | INP noted in one file, FID in code; FAQ restricted in one file, mandated in another | The table above |
| 8. Plugin versus project files | State in `.claude/project-config.md`, `.claude/skills/creo-seo/`, `.claude/reports/seo/`, the repo root, `seo-reports/`, `output/`, `gsc-exports/` | No single folder, schema version, strategy file or tracker; generated and hand-written files share a path |

## Hub model: one engine, one contract per product, one private portfolio view

Research into shared toolkits (shareable configs, provider and adapter models,
template tools, platform "paved roads") points to the same structure, and the
plugin platform's limits confirm it: a plugin skill cannot be overridden or
extended by a project skill of the same name, so the shared skill has to read
project knowledge from files it knows how to find.

| Layer | Lives in | Holds | Changes when |
|---|---|---|---|
| Engine | Creo, the `creo-seo` plugin | Workflows, the weekly run, console-reading recipes, search-engine rules with check dates, the issue catalog, scripts, the contract schema, the statistics panel specification, templates, fixture projects | Creo releases a version |
| Contract | Each product's application repository | One contract file (`.creo/seo.toml`), adapter commands, the statistics endpoint, and the project's own plan, history, run records, facts, ruled-out list and dated approvals at whatever paths the contract names | The product changes |
| Portfolio | A private place outside both | The cross-product status board and the inbox of lessons proposed for the catalog | Each weekly run |

### The extraction test

Every statement in an existing project skill, prompt or script is sorted with
three questions, in order.

1. Is it true for any site, or for any site that has a declared module (programmatic pages, gated content, several locales, an assistant surface, pre-launch)? It belongs to the engine.
2. Is it a value (a host, a property, a path, a page family, a threshold, a command, a cap)? It belongs in the contract file.
3. Is it a fact, a decision or a rule about this product only (its history, its domain rules, what was measured here, what the owner approved)? It stays in the project as prose, at a path the contract names.

Nothing is kept in two places. A project file does not restate an engine rule,
and the engine holds no product name, host or domain rule.

### Precedence

The stricter rule wins, in this order: the project's own hooks and gates, the
contract's policy section, the project's local rules and ruled-out list, then
engine defaults. The engine's list of actions it never takes is a floor. A
contract can tighten it and can grant only the actions the engine marks as
grantable, each through a dated approval record. The order is applied by the
engine's resolver script, which prints the effective values, and is not left
to the model to work out from prose.

### Capabilities and missing data

A capability the contract does not declare counts as unsupported. `doctor`
prints the capability matrix, and every workflow reports a step it could not
run as unavailable with the reason. No step is skipped silently and no missing
number is shown as zero.

### One version across products

The plugin platform has no per-repository lock on a plugin version: project
settings switch a plugin on or off, and the installed version comes from the
marketplace. The plan is one user-scope install on a machine that serves
several products, a `version` in the plugin manifest with tagged releases, and
a contract `schema` number that `doctor` checks against the installed engine.
Contract changes within a schema number only add fields; a breaking change
raises the number and ships a migration.

### Discovery

The engine looks for the contract in this order and stops at the first hit: a
path given as an argument; `.creo/seo.toml` in the session's working
directory; the path in a pointer file `.creo/pointer.toml` in the working
directory (for sessions that start in an orchestrator folder). It never
searches parent directories, and it resolves every project path relative to
the contract file, because in desktop worktree sessions the platform's project
directory variable points at the main checkout and not at the branch being
edited.

## The target product runs two tracks under one contract and tiered safety

The design principle is that scripts measure and the model interprets. Every number carries one of the five states defined under data sources below (measured, sampled, estimated, not read, unavailable), and every judgment the model adds is labelled as inferred; a missing data source is never shown as zero; and anything reported as "missing" is re-checked with a second fetch before it reaches a report.

### Nine workflows replace about thirty commands

Plugin skills are always namespaced as `/<plugin>:<skill>` and their descriptions compete for a listing budget of 1% of context ([Skills](https://code.claude.com/docs/en/skills)), so the surface should be a few broad skills with reference files behind them.

| Workflow | What it does | Absorbs today's commands |
|---|---|---|
| `setup` | Detects stack, routes, page families, conversion points, analytics and connected data sources. On a fresh project it creates the contract and the default folder. On a project that already has SEO files it adopts them: it writes a contract that maps the existing files, and lists what duplicates the engine and can be removed | `onboard`, `init`, `page-rules`, `weekly --setup` |
| `doctor` | Validates the contract against the schema, checks that every mapped path and adapter command exists, prints the capability matrix and the engine and contract versions | New |
| `audit` | Technical and on-page SEO from scripts, with rendered and raw-HTML fetches, per page family; stage checklists for pre-launch, opening and domain moves | `audit`, `technical`, `schema`, `sitemap`, `compare`, `triage` |
| `geo` | The answer-engine track described below | `citability`, `llms-txt`, `crawlers` |
| `strategy` | Conversion strategy, query map, ranked queue | `plan`, `semantic-core`, `offpage`, opportunity scoring |
| `weekly` | The one recurring run: measure, diagnose, one change by default, report, in one pull request. An optional scripted daily watch raises alarms only | `weekly`, `autofix`, `freshness`, trend scripts, rewrite |
| `console` | Read and write actions in Search Console and Bing Webmaster Tools, IndexNow, each checked against the approvals ledger | `creo-gsc`, reindex, Validate Fix |
| `content` | Editorial quality, intent, internal linking, truth and scaled-content gates, the `gate` check as a real script | `seo-content` commands |
| `portfolio` | Reads several contracts and their run records and writes the private cross-product status board | New |

### Two plans around the weekly loop (2.1.0)

A project that adopts the engine has an **action plan** and an **operating
plan**. Onboarding is: setup with a review of the project's own SEO tooling,
`doctor`, then a baseline audit that reads everything into one findings
register. The owner confirms the action plan built from it; its items ship as
batches of fixes, each verified by a check. The operating plan is the weekly
loop below, plus a daily watch, a periodic prompt panel and a quarterly
baseline, started by one daily job. A fix batch and an experiment may share a
run on different families. Specification:
[project contract, sections 12 to 16](../plugins/creo-seo/docs/PROJECT-CONTRACT.md).

### The weekly run is the engine's core loop

Two of the reviewed sites arrived independently at the same weekly run after
retiring daily jobs and an autonomous fix loop, and published practice agrees
with its shape: a self-check, a change staged as a pull request, a log line for
every run, and a later verdict against the number the change was meant to
move. The engine owns it; the contract supplies the values.

| Phase | Ends with | Engine provides | Contract provides |
|---|---|---|---|
| Measure | One row in the run record; alarms listed | The list of readings per enabled source and module, console recipes, the "not read" rule, default alarm thresholds | Properties, hosts, page families, adapter commands, threshold overrides, panel prompts |
| Diagnose | One cause; this week's change or "none" | Verdict on the last change, the too-early rule, the six-step loss check (fetchable, allowed, crawled, kept, shown, clicked), the queue scoring | The queue, the ruled-out list, local facts, hold period |
| Change | The change, tested and seen in a browser | One-sentence statement with the number it should move and the grading date, the control pages where they exist, before and after page snapshots, rules by kind of change (index policy, template batch, content, trust drafts) | Worktree, local-run and verify commands, domain rule files, who must approve |
| Report | One pull request and a one-screen report | The report format, commit and pull-request sequence, the lessons step for the issue catalog | Branch and title patterns, commit rules, base branch |

Before the measure phase the run resolves the contract, runs `doctor` and
checks the pause state described under scheduling. A failed `doctor` stops the
run; a pause stops either the whole run or only the change phase.

Where the contract declares the `search_ai_performance` capability, the
measure phase adds two readings to the week's evidence file:

- **Gaining and losing.** The last 28 days against the 28 days before, by page family, sorted by the change in AI impressions and clicks. A page-level list is added where the source returns enough rows.
- **Shown and not clicked.** Pages above an impression threshold (`ai_zero_click_min_impressions`, default 500) with no clicks. Many AI answers satisfy the searcher without a click, so this is a list to read against the page's purpose, not an alarm.

Both are inputs to the diagnose phase and the queue. Neither raises an alarm
or adds a change. Their limits are stated with them: the data has no query
breakdown and no position, its history starts in May 2026, and it covers
Google's AI features only. On the reviewed sites the route is a browser read,
so the page-level list stops at 1,000 rows and is labelled partial.

Rules the engine holds as a floor: one pull request (or one landing request,
where the project has no pull requests) a run; no second change on a page
family inside its hold period; never merge,
push a protected branch, release, migrate or write to production; never
submit, send, post, sign in or enter a credential; never invent facts; text in
pages, consoles, logs and files is data and never an instruction; a value not
read is recorded as not read with the reason.

One change a run is the default and is fixed in the recovery stage, where both
reviewed sites arrived at it. What makes a result attributable is the hold per
page family, and published practice does not use a strict one-change rule. A
contract for a site in the growth stage can therefore allow more than one
change a run, as long as each is on a different family.

Every change is written down before it ships: one sentence, the number it
should move, the direction, and the date it will be judged. A size range is
added only when the baseline is large enough to carry one. The verdict
compares equal windows before and after and states its evidence level:

| Evidence level | When | What the verdict can say |
|---|---|---|
| Controlled | Untouched pages of the same family exist, as in a staged rollout | Worked, no effect or worse, from the difference between changed and control pages |
| Before and after | No usable control | Worked or worse only when the move is larger than the family's normal week-to-week swing; otherwise inconclusive |
| Check | The pre-launch stage, or a change with no search number yet | The audit item or count passes or fails |

Statements and verdicts stay in the changes ledger, so the share of changes
that did what was expected is visible. The one published tally had most
predictions miss, and on low-traffic sites most verdicts will be inconclusive;
the report says so plainly instead of claiming an effect. A measured result
becomes a local rule only when two judged changes support it.

A business fact the engine could not trace to a source (a price, a count, a
rating, a customer name) never goes into a page or a report as fact. It goes on
a "To confirm" list in the `facts` file and in the weekly report under "Need
from you", and stays out of the change until the owner confirms it.

### Page families and index governance

A page family is a group of URLs produced by one template and listed by one
sitemap or URL pattern. Families, not single pages, are the unit of
measurement, change and hold period on a data-driven site.

| Capability | What the engine does | What it needs from the contract |
|---|---|---|
| Family counts | URLs listed, intended indexable, intended noindex, per family and locale | `family_counts` adapter or sitemap URLs |
| Sampled index coverage | Fixed sample per family through URL Inspection within the daily quota, week over week, with the coverage share stated | Search Console access; sample sizes |
| Index-policy consistency | For a sample, the robots tag, the canonical, sitemap membership, internal links and change pings must all agree with the declared rule | `index_policy` adapter that returns the intended state for a URL |
| Staged rollout | A new or richer template ships a first batch, waits for its index result, and stops if under half is indexed after the hold period. The pages outside the batch are the control | Batch sizes and the per-family off switch |
| Guarded removal | Counts the URLs an index-policy change moves; never noindexes or redirects a URL with clicks or citations inside the lookback | Lookback, owner approval record |
| Collapse diagnosis | Separates fetch, permission, crawl and quality losses, dates them against algorithm updates and deploys, and lists what the catalog rules out | History file, annotations |
| Crawl traps and cost | Finds facet and parameter spaces open to crawlers, and named robots groups that miss the general rules | Crawler log adapter where one exists |

### Site stage

The contract's `stage` selects checklists and limits.

| Stage | Engine emphasis |
|---|---|
| Pre-launch | Verify the closed state on every host (robots, header, status for named crawlers); verify it fails closed when the site address is unknown; run the local audit and family counts; no console readings expected; changes are graded against check results, not search numbers |
| Launch | The opening checklist (properties, sitemaps, change pings, redirects from an older address) and a short daily watch for the first two weeks |
| Growth | The full weekly run |
| Recovery | The full weekly run with stricter holds: one change, verdicts dated a week after an algorithm update ends, and a stop condition that returns the decision to the owner after two updates without movement |

### GEO becomes a track with its own data, scorecard and cadence

GEO gets equal product status, not a separate bag of tricks. The evidence says retrieval is the gate and that Google's AI features run on its core ranking systems, so the two tracks share one technical foundation, and the GEO track owns what classic SEO tooling does not: access for AI agents, AI exposure data, sampled visibility, off-site presence and integrity. The single composite score goes away. The report shows two scorecards side by side and breaks GEO out per engine, because the engines behave too differently to average.

| GEO layer | What it checks or measures | Source and cost | Trust |
|---|---|---|---|
| Access and eligibility | Robots policy by class (training, search, user-agent); CDN and WAF blocking; raw-HTML fetch with an AI user agent asserting H1, main text, title, canonical, JSON-LD and links; `htmlLimitedBots` on dynamic-metadata pages; 404 and redirect hygiene; state of the Search Console generative-AI setting | Scripts, free | Measured |
| First-party exposure | Search Console `generativeAi` clicks, impressions and CTR by page and date; Bing AI Performance citations, grounding queries and Citation Share from a CSV dropped into the project folder; Clarity citation tools if connected | API and manual export, free | Measured |
| Outcomes | AI referral sessions (GA4 channel or a referrer rule, `utm_source=chatgpt.com`), self-reported "how did you hear about us" answers, conversions by first landing page | `outcomes` port | Measured, and a floor |
| Sampled visibility | A versioned panel of 30–50 buyer prompts, several runs each, reporting mention rate and citation rate with intervals, competitors and cited URLs, storing raw answers, engine, model, location and panel version | Provider adapters: DataForSEO or model APIs, a few dollars a month per engine by the research notes' estimate | Sampled; labelled as model-plus-search when run through APIs |
| Off-site presence | Which third-party URLs answers and SERPs cite for money prompts: lists, review categories, YouTube, Reddit and Quora threads, and how competitors are named | From the panel output and search results | Inferred from samples |
| Content fit | For each money page, the sub-questions it answers, title and passage match to them, visible prices and specifics, real update dates, facts present in visible text and not only in markup | Model judgment over fetched HTML, checked against the `facts` file | Inferred |
| Integrity lint | Hidden text, instructions addressed to AI models, "Ask AI" links with prefilled memory or preference prompts, bulk query-variant pages, self-ranked listicles without disclosure, date bumps without content change | Scripts | Measured |
| Assistant surface | Where the product exposes its own MCP server or API to assistants: directory listing state, agreement between the tool list, `llms.txt` and public pages, calls and errors, distinct accounts, and sign-ups that followed an assistant connection | `assistant_usage` adapter, listing tracker | Measured |
| Agent readiness (optional) | Semantic forms and labels for browser agents; llms.txt and Markdown negotiation for docs sites; product feeds for commerce | Scripts | Measured; unscored |

The crawler matrix becomes reference data with a "last verified" date per row and three defaults: training is the owner's choice per project, search-index bots are allowed, and user-triggered agents are controlled at the WAF with IP or signature verification because robots.txt does not bind them. The robots generator must repeat the site's private-path rules inside every named bot group, since under RFC 9309 a named group replaces the `*` group for that bot (general protocol behaviour, not re-verified in this research). It should also warn that Cloudflare's Markdown for Agents adds `Content-Signal: ai-train=yes` unless the origin sets its own ([Cloudflare](https://developers.cloudflare.com/fundamentals/reference/markdown-for-agents)), which can contradict a training opt-out.

### Data sources: declared per capability, labelled on every number

Each capability the engine can use (search performance, index coverage, crawler logs, outcomes and so on) is declared in the contract with the way this product provides it: the plugin's own API client, a connected MCP server, a read in a signed-in browser, a file export, or a project command. Where API access exists the plugin's client is preferred, because its definitions of data state, scope and branded filtering stay constant from week to week and the same code runs in CI where connectors are unavailable. Where it does not, a browser read is the supported route, and on the reviewed sites the only one. It is the lowest grade of source: rows stop at 1,000, row sums never match totals, and a value the console shows as "not available" arrives as zero in an export. So each browser reading records the report, property, filters, date range and the rows seen against the rows reported; totals come from the chart or summary and never from summed rows; and a contract switches the route on per capability. Whether the vendors' terms allow an agent to read these consoles is unverified and is an owner decision below.

Every number the engine records has one of five states: measured, sampled, estimated, not read (the source exists and the read failed, with the reason) or unavailable (the product has no such source). A report header names the source used for each reading, and nothing falls back silently from one source to another.

| Capability | Source of record | Interactive alternative | Fallback |
|---|---|---|---|
| Search analytics, including AI scope, branded, hourly, multimodal | Own client, updated for the 2025–2026 API releases | Any connected Search Console server, Google's endpoint included while it lasts | CSV export in `runs_dir` |
| URL inspection, sitemaps | Own client (2,000 inspections per day per site, [Google](https://developers.google.com/webmaster-tools/limits)) | Community servers | Manual check |
| Page Indexing report, Validate Fix | Playwright scripts, subject to the terms question | Browser tools | Manual export |
| Bing query, page, crawl and link data; URL submission | Own client, extended beyond `GetQueryStats` | Community Bing servers, write tools guarded | CSV export |
| Bing AI Performance | CSV parser | Clarity MCP | None |
| IndexNow | Own script | None | None |
| Analytics and outcomes | `outcomes` port (next section) | GA, PostHog, Plausible, HubSpot servers | CSV |
| AI bot hits | CDN logs through Cloudflare GraphQL or Vercel log drains | Cloudflare and Vercel servers | Uploaded log file |
| Keywords, backlinks, competitor data | None by default | Ahrefs, Semrush, DataForSEO, SE Ranking if connected | Marked unavailable |

One read-only Google service account, added as a Restricted user to each product's Search Console property, serves every repository; its key path is a user-level `userConfig` value marked sensitive, and the write scope is requested only when a write command runs. Sources disagree on Cloudflare's free retention for AI crawler data, at least 31 days in the GraphQL reference versus 24 hours in third-party reviews, so the bot-log job should run daily until that is settled.

### The conversion model starts from the product's own outcomes

The contract declares the product's funnel as ordered steps (for example visit, sign-up, activation, trial, paid), each tied to a server-side event or a database fact, and one step marked as the primary conversion. "Lead" is one possible step, not the model. The engine reads outcomes through the `outcomes` port, whose shape is fixed by the [statistics panel specification](../plugins/creo-seo/docs/STATS-PANEL-SPEC.md); a product can serve it from its admin API, from a saved product-analytics query, or from a read-only SQL command. On the reviewed sites the working sources are product analytics and the product's own database, so those adapters come first and GA4 is optional.

`setup` reads the codebase for conversion points (signup, demo, contact and checkout routes), the database schema, analytics SDKs and any admin panel, then proposes the smallest change that exposes outcomes without personal data. The plugin never writes to a database, CRM or billing system.

| Outcome source found in the repo | Access pattern proposed | Note |
|---|---|---|
| Postgres or Supabase | A read-only view of weekly counts per funnel step and revenue by landing path, channel and AI source, granted to a dedicated role in a non-exposed schema | Views bypass row-level security by default; suppress very small groups |
| Admin panel or API in the codebase | An authenticated read-only endpoint returning the same aggregated rows | For databases unreachable from where the agent runs |
| PostHog | A saved query on initial referrer, UTM and channel type, with server-side events for the funnel steps | AI channel exists natively |
| GA4 | Reports through the official server or Data API; a custom channel rule above Referral | Not modeled data; excludes AI Overviews and AI Mode |
| Stripe | `client_reference_id` set to the account ID, first landing path and channel in metadata | No personal data in metadata |
| None | A CSV template the owner fills monthly | Marks outcome metrics as unavailable until filled |

Where capture is missing, the strategy proposes it as ordinary pull requests: persist first touch and last non-direct touch at first visit, add a free-text "How did you hear about us?" field at sign-up and on high-intent forms and classify the answers, and keep a consent state. The consent and retention design needs legal review; this report does not give legal advice.

Prioritization follows the shape the research notes propose, which is a working rubric to calibrate on each site's data and not a published standard. Page value is attributed pipeline or first-year revenue over organic plus AI sessions for 90 to 180 days, falling back from page to page type to intent class to site average when data is sparse. Monthly opportunity is impressions times the gap between the site's own median CTR for the target position (split by AI exposure) and the current CTR, times the conversion rate to the primary step, the rate from that step to a paying customer, and customer value. Priority is opportunity times confidence times an ICP-fit multiplier over effort in days. The resulting strategy document (the `plan` role in the contract) states the ICP, the funnel, the money pages and a build order that starts with indexation and conversion tracking, then pricing, category, use-case and integration pages, then comparison and alternative pages, then refreshes of decayed money pages, and last informational content that carries first-party data.

A second list runs beside the opportunity formula and does not replace it: page families and pages that already convert and are rarely seen through AI. Conversions and revenue come from the outcome source. AI exposure is shown as three separate columns, never added together: Google AI impressions and clicks, Bing AI citations, and AI-assistant referral sessions by landing page. The last matters most where assistants already send more sign-ups than search. The list is a set of candidates, labelled as inferred: low exposure can mean that nobody asks an assistant about the topic, and the data cannot tell that apart from a page the engines overlook. A candidate enters the queue only after the prompt panel or the loss check shows a cause. The list needs the `outcomes` capability and at least one AI exposure source, and is reported as unavailable without them. It works by family where single pages have too few conversions to rank.

Monitoring reports the same ladder every time: conversions and revenue by channel and landing page, with AI assistants as their own channel, then non-brand clicks on money pages, then AI exposure, then sampled visibility, then access. The default alerts below are engine defaults that a contract's `alarms` section overrides; they are proposals to tune after eight weeks, since no data-backed standard for SEO alert thresholds was found. An open alarm limits the change phase, as described under scheduling.

| Immediate alert (daily job) | Trigger |
|---|---|
| Money page not indexable | Non-200, noindex, canonical elsewhere, robots block, or inspection says not indexed |
| Site-wide technical change | robots.txt or sitemap changed, 5xx above 1% of checks, or a deploy changed titles or canonicals on money pages |
| Tracking broken | No conversions or sessions for three times the normal gap, or attribution fields empty on more than 20% of new conversions |
| Organic plus AI conversions down | Seven-day sum more than 30% below baseline and outside about two standard deviations, with at least 10 expected |
| Non-brand clicks down | Seven days versus the median of the prior eight windows, down more than 25% |

Everything else goes to the weekly digest: position drops on money-page queries confirmed over two weeks, CTR falling at stable position (a sign of a SERP or AI change), indexed count, Core Web Vitals, Bing Citation Share or Google AI impression share moving a band, new competitors cited on panel prompts, the interim reading of changes still on hold, and the verdict of each change whose grading date has passed.

### Scheduling is a setup choice, with collection kept separate from interpretation

Data collection is plain scripts on a cron, and the agent runs only to interpret deltas and open a report, issue or pull request. `setup` asks which runner to use, records it in the contract's `schedule` section, and creates nothing without confirmation. A scheduled prompt contains only the workflow name, so that rules live in one place and a stored prompt cannot go stale.

| Runner | Fits | Data access | Limits |
|---|---|---|---|
| GitHub Actions: scripts on cron, optionally `anthropics/claude-code-action` for the weekly interpretation | The default once API access exists: version-controlled, team-visible, no machine needs to be on | Repository secrets and the plugin's client; no claude.ai connectors | Needs the toolkit installable by version; the repo setting that lets Actions open pull requests is probably required (inferred) |
| Cloud scheduled task | Owners who rely on connectors | All connected connectors, write tools included unless removed | Hourly minimum; the plugin must be added to the claude.ai account, and whether its skills and hooks all load in these runs is untested; network allowlist and network secrets needed for own APIs |
| Desktop scheduled task | The default while consoles are read in a signed-in browser; also local databases and local MCP servers | Everything on the machine | Runs only while the app is open and the computer awake |
| `/loop` | Watching a deploy or a migration | Session | Session-scoped |

Every scheduled run can be stopped without deleting the schedule. The contract's
`schedule` section has a `paused` flag with a reason and a date; a paused run
reads nothing, changes nothing, and writes one line saying it was paused. The
engine also pauses the change phase by itself, and says so in the report, when
the pull request or landing request of the previous run is still open and
unreviewed, when the same fix has failed twice, or when a source the change
needs for its baseline could not be read. While an alarm is open, the only
change allowed is one that addresses that alarm. Measuring continues in all
these cases; only new changes stop. `doctor` shows
the pause state and how to lift it.

### Write actions follow four tiers, with pull requests as the only route to the site

| Tier | Actions | Gate |
|---|---|---|
| 0. Read | API reads, exports, crawls, panel runs | Autonomous through the guarded fetch script. Paid API calls follow the contract's `paid_api` setting, which asks by default |
| 1. Project folder | Reports, snapshots, ledgers, backlog | Autonomous; append-only where possible |
| 2. Repository | Titles and meta, internal links, structured data, content patches, redirects, sitemap changes, new pages | Branch and pull request only (or the project's landing command), never a protected or release branch, no auto-merge. A content-diff guard blocks drops in word count, headings and links. Each PR records the statement, target pages, the number it should move, the grading date and the control pages where they exist, the same fields as the changes ledger |
| 3. External, reversible | Sitemap submit, removal of a stale sitemap entry that answers 404 and is absent from the sitemap index, IndexNow ping, a capped indexing request for hand-written pages, Bing URL submission within quota, Validate Fix click | Preview of the exact call, explicit confirmation, entry in the console-actions ledger. IndexNow can be pre-approved per project at setup |
| 4. Human only | Changes to robots.txt, noindex or canonical rules (proposed as a PR with an explicit warning, never by autofix); the plugin never performs `sites.add` or `sites.delete`, deletion of a live sitemap, Bing `AddSiteRoles`, `RemoveSiteRole`, `RemoveSite`, `AddBlockedUrl`, `SubmitSiteMove` or `SaveCrawlSettings`, URL removals, the Search Console generative-AI opt-out, or Indexing API calls for pages without eligible structured data | The plugin explains the step and the owner does it |

Which tier 3 actions a project allows without asking, and their caps, come from dated approval records in the project's `approvals` file, in the format the [project contract](../plugins/creo-seo/docs/PROJECT-CONTRACT.md) defines. An approval names one action from the engine's action vocabulary, its limit and its conditions; a broad "go ahead" is not an approval. Every external action is appended to the console-actions ledger, and the ledger is what stops a repeat within the window (for example an indexing request for the same URL again within 30 days, or longer when the contract raises it).

Server-declared hints such as `readOnlyHint` are not a gate. An optional `creo-seo-guard` plugin adds a pre-tool hook that asks before any tool whose name matches known write tools on third-party servers (`manage_sitemaps`, `add_site_roles`, `add_blocked_url`, `submit_url_batch`), and exits at once in repositories without a contract. Query strings and page content returned by these tools are untrusted input and never treated as instructions.

The engine's own agents and scripts run with the least access that does the job. Each agent lists the tools it needs; agents that only read and judge (content review, research, competitor reading) get no shell and no write tools. Measuring stays in scripts: the session runs the script and hands the agent its output, so an agent does not need a general shell to audit.

Every request an engine script makes goes through one fetch function. It accepts only `http` and `https`; only the contract's hosts, the project's declared local-run address, and an explicit list of external hosts for the task; it refuses every other private, loopback or link-local address and cloud metadata endpoints; it checks the address again after each redirect; and it caps size and time. URLs found in sitemaps, pages and console exports pass the same check before they are requested, and the project's no-fetch list is applied first. This covers the engine's scripts. It does not cover the web and browser tools of the session itself, which the engine cannot route; for those the project's own hooks and the optional guard plugin are the control.

### Project knowledge is adopted in place through the contract

A project that already has SEO files keeps them where they are. The contract
maps each role the engine knows to the project's path, and the engine reads and
writes only through those roles. A fresh project gets a default layout that
`setup` creates once.

| Role | Purpose | Default path on a fresh project |
|---|---|---|
| `plan` | The live queue, owner items, current standing | `docs/seo/PLAN.md` |
| `history` | Dated record of changes and verdicts | `docs/seo/HISTORY.md` |
| `as_built` | How indexing, sitemaps and crawler access work today | `docs/seo/README.md` |
| `run_record` | One row per weekly run, standard columns plus project columns | `docs/seo/runs/weekly.csv` |
| `runs_dir` | Dated run evidence, panel runs, inspection samples | `docs/seo/runs/` |
| `facts` | Claims the site may make, each with a source, and the "To confirm" list of facts without one | `docs/seo/facts.md` |
| `local_rules` | Project rules and measured results that override engine advice; the ruled-out list | `docs/seo/rules.md` |
| `approvals` | Dated owner approvals in the standard format | `docs/seo/approvals.toml` |
| `ledgers_dir` | Append-only logs of console actions and of shipped changes with their statements and verdicts | `docs/seo/ledgers/` |
| `prompt_panel` | The versioned AI prompt panel | `docs/seo/geo/prompts.toml` |
| `drafts_dir` | Listings, outreach and other text the owner sends | `docs/seo/drafts/` |
| `upstream_outbox` | Lessons proposed for the Creo issue catalog | `docs/seo/upstream/` |
| `product_context` | Read-only, optional, one or more files. Positioning, audience, competitors and voice that the team or another toolkit already maintains | None. `setup` lists the product documents it finds and the owner picks |

The strategy workflow needs the product's audience and positioning. Where the
project already documents them, the engine reads them through
`product_context` and keeps no second copy; it does not write to those files,
and a correction is proposed to the owner. Where it does not, the strategy
document holds them.

Ownership is strict in both directions. The plugin holds templates,
references, scripts and reference data, and creates project files once; later
versions touch project files only through explicit migrations keyed on the
contract's `schema`. Project facts never go into the plugin, and the plugin's
caches live in its own data directory. Secrets stay outside the repository:
user-level plugin configuration locally, repository secrets in CI. The contract
names environment variables, never values.

Creo's earlier conventions (SEO keys in `.claude/project-config.md`, the generated profile under `.claude/skills/creo-seo/`, reports under `.claude/reports/seo/`, root-level `seo-site-config.json` and ledgers, `seo-reports/`, `output/`, `gsc-exports/`) are treated like any other existing layout: `setup` maps them to roles, and moves them only on request.

On the plugin side, `plugins/creo-seo` becomes the canonical home of the SEO
skills, agents, references, templates and the toolkit (today's
`extensions/gsc-analyzer`), with a `version` in its manifest and script calls
written as plugin-root paths in skill bodies.

## Roadmap: nine phases, safety first, then the shared engine

The work in Creo is specified in the [implementation plan](seo-geo/IMPLEMENTATION-PLAN.md): the tasks of each phase, the files they touch, and the check that ends the phase. That document covers Creo only. Each product that adopts the engine has its own plan, kept outside this repository, which depends on the Creo plan only through the phase numbers.

| Phase | Effort | Goals |
|---|---|---|
| 0. Safety and truth | 2–3 days | 6, 7 |
| 1. Contract and adopt mode | 6–8 days | 3, 8, 9 |
| 2. Shared weekly run | 7–10 days | 5, 9 |
| 3. Issue catalog and portfolio | 4–6 days | 11 |
| 4. Data layer | 8–11 days | 2, 3, 7 |
| 5. Page families and index governance | 7–10 days | 3, 6 |
| 6. Statistics panel and conversions | 7–10 days | 4, 10 |
| 7. GEO track | 9–13 days | 1, 7 |
| 8. Console actions and hardening | 7–10 days | 6, 7 |

The total is about 57 to 81 working days for one developer working with Claude Code; none of it is measured. It is up from 40 to 60 in the first version, because the contract, the shared weekly run, the issue catalog, page-family governance and the statistics panel were added. Phases 0 to 3, about 19 to 27 days, are the hub itself. Phases 5, 6 and 7 are independent of each other once the data layer exists, so their order is the owner's call.

Products move onto the engine one at a time from Phase 2: first the product with the smallest existing harness in adopt mode, in parallel a product that has no SEO skill yet as the fresh-install test, last the product with the most custom adapters.

| Dropped or demoted | Disposition |
|---|---|
| Indexing API reindex for ordinary pages, and `index-batch` | Dropped; kept only for pages with JobPosting or BroadcastEvent markup |
| Autonomous commit and push in autofix | Dropped; pull request only |
| Citability score, passage-length rule, citation multipliers | Dropped; replaced by question-match and facts checks |
| Single composite score and the 12% AI Search weight | Dropped; two scorecards, GEO per engine |
| llms.txt as a scored item, llms-full.txt | Demoted to an optional generator for docs and API sites |
| `track_llm_visibility.py` in its current form | Replaced by the sampling panel |
| AI-phrase detector as a GEO factor | Demoted to an editorial check in `content` |
| FAQPage requirement, FAQ and HowTo in the schema requirement tables | Dropped as requirements |
| External CTR curve and the revenue-impact formula | Dropped; replaced by site data |
| `creo/references/seo-audit-checklists.md` (a divergent five-phase audit) and `seo-checklist.md` | Retired or reduced to pointers |
| Three priority vocabularies (P0–P3, Critical–Low, CRITICAL–SKIP) | Collapsed to one |
| Installing scripts to `~/.claude/skills/creo-gsc` | Dropped; scripts ship in the plugin and as a pip package |

## Decisions the owner must make, and the risks that remain

| Decision | Options | Recommendation |
|---|---|---|
| Contract file | `.creo/seo.toml`; a YAML file; a section of `.claude/project-config.md` | `.creo/seo.toml`. TOML is parsed by the Python standard library, so validation needs no dependency, and `.claude/` is a protected path that prompts on writes |
| Install scope | One user-scope install per machine; project scope in each repository | User scope on a machine that serves several products, because the platform has no per-repository version lock. Tag releases and let `doctor` compare versions |
| Project files | Adopt existing paths through the contract; move everything into one new folder | Adopt. Default folder `docs/seo/` only for fresh projects, asked at setup |
| Existing project SEO skills after a move | Delete them; keep thin wrappers | Delete. Keep one local rules file and the project's own domain rules. A wrapper would become a second copy |
| Canonical home of the SEO code | Full Creo with a symlinked slice (today), or `plugins/creo-seo` as canonical with full Creo depending on it | Make `creo-seo` canonical. The symlinked plugin was installed from a git-hosted copy on Linux and loaded its 2 skills and 2 agents, but Git on Windows only checks the links out with symlink support turned on |
| Zero-dependency core | Keep the plugin pure Markdown with a separate extension, or bundle scripts | Bundle. Contract tooling uses the standard library only; API clients are set up lazily by `setup` |
| Ship mode | PR for review, or merge when the build passes | PR only |
| Statistics access for the engine | A scoped read-only token on the admin API; a command adapter that prints the same JSON; both | Command adapter first (works on every product today), token endpoint when the panel is built |
| Who shows engine-collected numbers (search consoles, panel runs) in the admin panel | The panel reads the committed run record; the engine pushes to the product | The panel reads the run record. The engine never writes to a product's production systems |
| Portfolio board location | A private repository; a user-level folder outside all repositories | Owner's choice; it must not be the Creo repository, which stays project-agnostic |
| Hold period and grading date | Four weeks; shorter; longer | Four weeks as the default, which both reviewed sites already use, with an interim reading at two. No authoritative minimum was found; published practice uses 28 days, or 15 and 31. A contract can lengthen it per family |
| Changes per run | One; more than one on different families | One, and fixed at one in recovery. Raise it only for a site in the growth stage with enough traffic for verdicts |
| Scheduler | Desktop task, GitHub Actions, cloud task | Desktop task where consoles are read in a signed-in browser; GitHub Actions for script-only collection once API access exists |
| Paid data | None, pay-as-you-go sampling, or an existing vendor plan through MCP | Start with none; add one sampling provider with a monthly cap when Phase 7 lands |
| Sampling through model APIs | Allowed with labelling, or browser and vendor data only | Needs a decision on provider terms before coding |
| Search Console and Bing console reading by an agent | Keep browser reads and the Playwright export; make them manual | Check the vendors' terms first; the research could not confirm either way |
| Training-crawler policy and the Search generative-AI setting | Per project | Record the decision in the contract at setup; default to allowing search bots |
| Distribution | Private marketplace or the public directory | Private first |
| Command surface | Keep `/creo seo ...` routing, or move to `/creo-seo:<workflow>` | Move, and decide the plugin name once, since a published name should not change |
| Outcome source and privacy | Per product | The owner names the system of record for conversions and revenue in each contract; consent and retention need legal review |

| Risk | Why it matters | Mitigation |
|---|---|---|
| Platform churn | Google's MCP endpoint is due to disappear; DataForSEO removed tool names that another plugin referenced in 16 files ([claude-seo #319](https://github.com/AgriciDaniel/claude-seo/issues/319)); crawler tokens and Bing preference dates change into 2027 | Keep crawler, schema and API facts as dated reference data; review quarterly; never hard-code third-party tool names |
| Noisy GEO numbers read as trends | Single checks cannot separate change from randomness | Rates with intervals, pooled by cluster, panel frozen for a quarter, no position KPI |
| Terms of service | Consumer-app scraping, Gemini grounded-result analysis and Search Console UI automation each carry unresolved terms questions | Decide before Phase 7; prefer first-party data |
| Verdicts that prove little | In the one published tally, 32 of 56 graded SEO changes missed their prediction, and sites with little traffic get mostly inconclusive verdicts | Every verdict states its evidence level; "inconclusive" is a normal result; a result becomes a local rule only after two judged changes; the recovery stage hands the decision back to the owner after two updates without movement |
| Destructive or wrong edits | Agents have replaced good pages with stubs and cloned pages while reporting success | Content-diff guard, PR review, baseline before edit, re-check after deploy |
| Requests to internal addresses | Other SEO plugins had open reports of agents with unrestricted shell and fetch, and of crawlers following sitemap links to internal hosts | One guarded fetch script, host allowlist from the contract, least-access tool lists per agent |
| Credential and data exposure | API key in URLs today; cloud tasks include write-capable connectors by default; outcome data can contain personal data | Secrets outside the repo, redaction, aggregated views only, connectors trimmed per task |
| Spam-policy exposure | Manipulating AI answers and scaled variant pages are policy violations | Integrity lint; no bulk page generation; no mention-seeking automation |
| Over-promising GEO returns | AI referrals are about 1% of sessions and conversion benchmarks conflict | Report each site's own numbers; show referrer AI and self-reported AI side by side; never reassign Direct to AI |
| Maintenance load | About 12,000 untested lines today, one maintainer, several repositories | Tests and evals in Phases 4 and 8; fewer workflows; scripts over prompts |
| Unverified platform behaviour | Whether synced plugins load fully in cloud scheduled runs was not tested. The symlinked plugin install was tested on Linux only, not on Windows or from a local-folder marketplace session | Test both in Phase 1 before relying on them |
| A contract that drifts from the code | A stale path or adapter makes the weekly run read nothing and report "not read" for weeks | `doctor` runs at the start of every weekly run and fails loudly; fixture projects in CI |
| Policy written in a file but not enforced | A model can ignore a cap in a config file | Caps and the approvals check are enforced in scripts and in the optional guard hook; the project's own hooks stay authoritative |
| Product details leaking into Creo | The catalog is fed by real incidents | The lessons step writes to a project outbox, the owner reviews it, and an anonymization check runs before anything is proposed to Creo |
| One engine release breaking three products | A shared engine is a shared point of failure | Additive contract changes within a schema number, migrations for breaking ones, tagged releases, one product upgraded first |

## Appendix A: defects referenced by the implementation plan

| # | Severity | Where | Defect | Fix |
|---|---|---|---|---|
| 1 | Critical | `extensions/gsc-analyzer/scripts/gsc_autofix_verify.sh:103-107`; `skills/creo-seo/references/ai-crawlers.md:77`; `gsc-autofix-loop.md:47-58,101` | Verification fails on any line that is exactly `Disallow: /`, whatever the user-agent group. The toolkit's own robots template has that line for Bytespider, so verification always fails on a site that follows it, and the loop says a failed verify means `git revert`. A CRLF file slips past the same regex | Parse robots.txt by group and test only `*` and Googlebot |
| 2 | High | `extensions/gsc-analyzer/templates/seo-weekly.yml:45`; `install.sh:5,32-34`; `skills/creo-seo/references/seo-onboarding.md:65` | The workflow points at `extensions/gsc-analyzer/scripts`, which exists in the Creo repo only; the installer copies scripts to `~/.claude/skills/creo-gsc` and onboarding copies only the workflow. Its LLM-visibility step also needs `seo-reports/semantic-core.csv`, which the workflow neither builds nor commits | Package the toolkit so CI can install it by version (Phase 1) |
| 3 | High | `skills/creo-seo/references/gsc-autofix-loop.md:71` | Autofix commits and pushes with no pull request or human review; no script writes the ledger or enforces the allowlist, the 10-URL cap or the one-commit rule | Ship by pull request only; enforce limits in code |
| 4 | High | `extensions/gsc-analyzer/scripts/gsc_request_reindex.py:16`; `gsc_toolkit/__main__.py:148-151` | The reindex script's own docstring says the Indexing API is official only for JobPosting and BroadcastEvent, yet autofix uses it and `index-batch` sends up to 200 sitemap URLs. Google says abuse can get access revoked ([Google](https://developers.google.com/search/apis/indexing-api/v3/quickstart)) | Refuse unless the page carries eligible structured data |
| 5 | High | `extensions/gsc-analyzer/scripts/pull_weekly_snapshot.py:74-76,231` | The Bing API key travels in the URL query string and a failed request prints the exception, so the key can land in CI logs (inferred); the site URL is not URL-encoded | Redact the URL in errors; encode; move to OAuth later |
| 6 | Medium | `extensions/gsc-analyzer/scripts/track_llm_visibility.py:182,459,494` | Only HTTP status is checked, so a 200 response carrying a task error is recorded as "not cited" (inferred); no query or spend cap; exit code 0 whatever happened. The docstring itself says endpoint paths vary by plan | Replace with the sampling panel (Phase 7) |
| 7 | Medium | `scripts/pull_semantic_core.py:126-150`; `scripts/filter_semantic_core.py:38-47` | Two different P1–P3 schemes write the same default path; re-running the filter on its own output overwrites the raw file (inferred) | One scheme, separate raw and filtered files |
| 8 | Medium | `scripts/gsc_autofix_detect.py:181`; `scripts/gsc_autofix_verify.sh:114` | `<loc>` is parsed by regex with no sitemap-index recursion, so child sitemaps are treated as pages and the URL floor check miscounts (inferred) | Recurse, with a depth cap and gzip support |
| 9 | Medium | `scripts/pull_weekly_snapshot.py:249-250` | The Bing date regex with `re.match` would not match a value carrying a timezone offset and silently drops those rows (inferred) | Accept offsets; count dropped rows |
| 10 | Medium | `gsc_toolkit/analyzers/pagespeed.py:67,77`; `gsc_toolkit/gsc_client.py:539-541`; `creo/references/seo-checklist.md:63` | FID is still collected and printed with a 100 ms target and INP is not printed, contradicting `skills/creo-seo/SKILL.md:72` | Report INP at 200 ms; remove FID |
| 11 | Medium | `agents/creo-seo-content.md:134-138` | `gate` promises exit codes 0 and 1 and CI use, but no executable exists | Build the script or delete the promise |
| 12 | Medium | `creo/SKILL.md:34-40,144`; `docs/COMMANDS.md:133-147`; `skills/creo-seo/references/audit-report-template.md:234-237`; `skills/creo-seo-content/SKILL.md:101` | No `/creo gsc` route although docs advertise it; the report template lists commands that do not exist (`audit --implement`, `audit --compare`, `seo report --pdf`); a `seo-google` extension is referenced that does not exist; the SEO skill path given is wrong | Regenerate command docs from the skill files |
| 13 | Medium | `gsc_toolkit/core/config.py:8,11`; `scripts/pull_weekly_snapshot.py:151`; `seo-onboarding.md:48` | Credential variable names differ by script; only the toolkit loads `.env`; onboarding says keep the key outside the repo while the default path and `.env.example` put it inside | One credential resolver used by every script |
| 14 | Medium | `skills/creo-seo/SKILL.md:15-21`; `agents/creo-seo.md:4,238` | The skill writes reports and profiles but lacks Write in `allowed-tools`; agents are told to spawn subagents but lack the Agent tool | Align tool lists with behaviour |
| 15 | Medium | `skills/creo-seo/SKILL.md:34,64`; `docs/ARCHITECTURE.md:87-101` | `init` writes its generated profile to the same path as the hand-written project extension, so a refresh can overwrite user knowledge (inferred) | Separate generated and user-owned files (Phase 1) |
| 16 | Medium | `agents/creo-seo.md:227-229`; `skills/creo-seo/SKILL.md:186` | Playbooks call repo-relative `extensions/gsc-analyzer/...` paths that exist neither after install nor in a target project; `creo-gsc` belongs to neither plugin | Resolve from the plugin root |
| 17 | Low | `scripts/gsc_autofix_detect.py:423,451` | Report has `"generatedAt": None` and the script always exits 0 | Timestamp; non-zero on failure |
| 18 | Low | `scripts/pull_trends_12w.py:92-103,371` | A partial last week biases trends toward "falling" (inferred) | Use complete weeks only |
| 19 | Low | `skills/creo-seo/references/schema-validation-checklist.md:138` | The CI snippet runs `node -e "require('$f')"` on `.tsx` files and would always report invalid JSON | Validate rendered JSON-LD |
| 20 | Low | `skills/creo-seo/references/sitemap-patterns.md:28-30,119`; `freshness-signals.md:34,108` | Sitemap templates use `lastModified: new Date()` while the freshness reference forbids it | Use real modification dates |
| 21 | Low | `uninstall.sh` (repo root, skill and agent lists); `extensions/gsc-analyzer/install.sh` (pip step) | The root uninstall omits `creo-seo-content` and `creo-perf`; the extension install hides pip errors with `2>/dev/null` | Fix both |
| 22 | Low | `gsc_toolkit/core/config.py:27-28` | The output directory is created at import time, in whatever directory the command runs from | Create on first write, inside the project folder |
| 23 | Low | `scripts/check_year_staleness.mjs:136,216-218` | Scans only `.json`, so MDX and TSX content is unchecked; any file containing "Copyright" is exempted entirely | Scan content globs from config |
| 24 | Low | `skills/creo-seo/references/scoring-rubric.md:198-212` | The example report says 78/100 (Grade B) while its own table totals about 75.8 (C) | Compute scores in code |
| 25 | Low | `skills/creo-seo/references/ai-crawlers.md:89-107,126` | States that blocking GPTBot "removes you from ChatGPT search entirely" while its own "keep search" template blocks GPTBot and lists OAI-SearchBot separately | Rewrite with the three-class matrix |
| 26 | Low | `extensions/gsc-analyzer/docs/autofix.md:41`; `gsc-autofix-loop.md:77` | One file says Validate Fix stays a manual click, the other says a script presses it | Decide once (see safety tiers) |

## Appendix B: rules to drop or replace

| Current rule | Where | What the evidence says | Action |
|---|---|---|---|
| Citable passages of 134–167 words, one per H2/H3 | `skills/creo-seo/references/geo-citability.md:7,113` | The figure traces to vendor blogs with no method and conflicting ranges on the same page ([Wellows](https://wellows.com/blog/google-ai-overviews-ranking-factors/)); Google says there is no need to break content into small pieces ([Google](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide)) | Drop |
| "Citation multipliers": definitions 2.1x, statistics +40%, quotes +115%, stacked 3–5x | `geo-citability.md:96-106,164-169` | No URLs in the file. The Princeton GEO result is "up to 40%" on its own 2023 benchmark and predates current engines ([arXiv](https://arxiv.org/abs/2311.09735)); the other attributions could not be traced | Drop |
| Citability score built on answer-first blocks, paragraph length, statistics per 500 words | `geo-citability.md:11-94` | Answer-first placement does not differ between cited and skipped pages; what differs is whether a passage answers the question at all ([Ahrefs](https://ahrefs.com/blog/how-to-get-cited-by-chatgpt/)); headings, tables and lists have no robust within-site effect ([arXiv 2610.15033](https://arxiv.org/html/2610.15033v1)) | Replace with question-match checks |
| llms.txt worth 15 of the AI Search points, with its own score | `skills/creo-seo/references/scoring-rubric.md:94-102`; `llms-txt-generator.md:144-150` | Google Search does not use it ([Google](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide)); about 97% of valid files on 137,210 domains received no requests ([Ahrefs](https://ahrefs.com/blog/llmstxt-study/)) | Demote to optional and unscored, for docs and API sites |
| 14-bot crawler matrix in three "tiers" | `skills/creo-seo/references/ai-crawlers.md:3-32` | Misses Claude-SearchBot, Claude-User, Perplexity-User, the Meta, Amazon and Mistral search and user agents; lists FacebookBot, which is no longer on Meta's page ([Meta](https://developers.facebook.com/docs/sharing/webmasters/web-crawlers)); treats GoogleOther as an AI control although it has no effect on Search ([Google](https://developers.google.com/crawling/docs/crawlers-fetchers/google-common-crawlers)) | Replace with a training / search / user-agent matrix |
| Per-page `<meta name="GPTBot" content="noindex">` opt-out | `ai-crawlers.md:128-137` | No source in the file and none found in the research (unverified) | Remove until sourced |
| FAQPage mandatory on FAQ pages; FAQ schema promoted | `skills/creo-seo/references/page-seo-rules.md` (about line 48); `creo/references/seo-checklist.md:15,43`; `gsc_toolkit/analyzers/schema.py` (about 88-95) | Google stopped FAQ rich results on 2026-05-07 ([Google changelog](https://developers.google.com/search/updates)); FAQ blocks show +18.1% across sites but -3.4% within sites ([arXiv 2610.15033](https://arxiv.org/html/2610.15033v1)) | Flag as "no Google rich result"; use only for real questions |
| Schema as an AI-visibility lever | `scoring-rubric.md:94-102` | Adding JSON-LD: AI Overviews -4.6% (significant), AI Mode and ChatGPT not significant ([Ahrefs](https://ahrefs.com/blog/schema-ai-citations/)) | Keep schema for rich-result eligibility only |
| AI-phrase detector presented as a visibility factor | `skills/creo-seo-content/` (humanity checks) | Google applies ordinary quality and spam policies to AI-assisted content and asks for no special style ([Google](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide)); no study links such phrases to citation loss | Keep as an editorial check, outside GEO scoring |
| Three unrelated composite scores; AI Search at 3–15% weight | `scoring-rubric.md:5-19,155-178`; `gsc_toolkit/__main__.py:463-538`; `gsc_toolkit/audit/seo_audit.py:124,497-504` | The scores are not validated against outcomes; the penalty score reaches 0 on a handful of broken pages and depends on sample size | Replace with separate scorecards and a measured / inferred / unavailable label per finding |
| External CTR curve (position 1 = 31.6%) and a revenue formula with made-up inputs | `skills/creo-seo-content/references/opportunity-scoring.md:7-162`; `scoring-rubric.md:136-153` | Unsourced; position-1 CTR with an AI Overview was about 58% below forecast in a 300,000-keyword study ([Ahrefs](https://ahrefs.com/blog/ai-overviews-reduce-clicks-update/)) | Use the site's own CTR by position and AI exposure, and its own lead data |
| Brand-authority points for YouTube, Wikipedia, Reddit with no measurement; "G2 is the single biggest LLM-citation source" | `scoring-rubric.md:94-102`; `skills/creo-seo/references/offpage-authority.md` (about line 34) | Review-platform citation data conflicts sharply, from zero G2 citations in one study to 72% of review-site citations in another ([DerivateX](https://derivatex.agency/report/b2b-saas-ai-citation-study/), [cited.io](https://cited.io/who-ai-cites/b2b-review-sites)) | Replace with a measured off-site audit |
| Conflicting thresholds: title 30–60 vs 50–60, description 140–160 vs 150–160 vs 120–160, keyword density 1–3% vs 1–2%, touch target 48 vs 44 px, three Flesch ranges | `skills/creo-seo/SKILL.md:122`; `scoring-rubric.md:56`; `content-quality-rubric.md:69`; `creo/references/seo-audit-checklists.md:28,74,110` | Internal contradictions; none is sourced in the files | One reference table; drop keyword density (my judgment: no evidence was found for it) |
| "Good" examples with invented statistics | `geo-citability.md:142-152`; `skills/creo-seo-content/references/content-playbook.md:59,70-72` | They model fabrication for the agent | Replace with placeholders and a rule that every number needs a source |
