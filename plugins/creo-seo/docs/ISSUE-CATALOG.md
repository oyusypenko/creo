# Creo SEO issue catalog, lessons flow and portfolio board

Status: implemented in `plugins/creo-seo` (entries in `reference/catalog/`,
lessons and board commands in the engine). Part of the
SEO + GEO plan (`docs/SEO-GEO-PLAN.md` in the Creo repository).

Creo is the one place that knows every SEO and GEO problem class its products
have met and how each is handled. This document defines three things:

1. the **catalog**: generic problem classes, each with its symptom, check, handling and the actions that do not help;
2. the **lessons flow**: how something learned in one product reaches the catalog without product details;
3. the **portfolio board**: a private view of which product has which issue now.

The catalog holds no product name, host, domain rule or figure that identifies
a product. "Seen on" counts how many of the three reviewed sites showed the
problem; it is evidence of relevance, not of frequency in general.

## 1. Catalog entry format

Each entry is one file, `reference/catalog/<id>.md`, under 200 lines: front
matter checked against `schemas/catalog-entry.schema.json` (`id`, `title`,
`class`, `modules`, `stages`, `needs`, `check_kind` as script, port or manual,
`seen_on`, `status`, `last_verified`, optionally `checked_on`) and the body
sections Symptom, Check, Causes, Confirm, Handling, Do not, Verdict and
Evidence. `catalog validate` checks them, `catalog index` keeps
`INDEX.md` and `index.json`.

| Field | Content |
|---|---|
| `id`, `title` | Stable id with a class prefix |
| `modules` | Contract modules the entry applies to; empty means every site |
| `stages` | Site stages in which the check runs |
| `symptom` | What the numbers or pages show |
| `check` | The deterministic check, and the capability or port it needs |
| `causes` | Known causes, most likely first |
| `confirm` | How to tell the causes apart |
| `handling` | The steps, with the kind of change each is (index policy, template, content, edge setting, owner action) |
| `do_not` | Actions measured or documented not to help |
| `verdict` | The number that should move, the usual control pages, the hold period, and the confounders to note |
| `evidence` | Engine documentation links, and "seen on n sites" |
| `last_verified`, `status` | Date a person or run last confirmed the entry; `active` or `retired` |

A project switches entries on through its contract modules. Its local rules
file can mark an entry as ruled out for that site, with a date and evidence.

## 2. Seed entries

The entry files are the source of truth; `catalog list` and
`reference/catalog/INDEX.md` show the current set (67 entries), and
`catalog applicable` the ones that run on one site. Candidates that are not yet
entries are kept in `reference/catalog/CANDIDATES.md`. The tables below are
the summary the entries started from.

Checks marked (port) need a project adapter; the others run from the engine.

### Indexation

| ID | Problem | Check | Do not | Seen on |
|---|---|---|---|---|
| IDX-01 | A templated family is crawled and then dropped ("crawled, currently not indexed"); indexed count collapses | Sampled inspection per family, week over week; date the drop against updates and deploys | More sitemap resubmissions, bulk indexing requests, extra structured data, title rewording, new templated families | 2 |
| IDX-02 | The robots tag, canonical, sitemap, internal links and change pings disagree about one URL | `index_policy` (port) against the served page and the sitemap, on a sample | Fix one surface only | 2 |
| IDX-03 | A backend error makes pages answer with noindex or an error status that removes them | Fetch sampled pages with the backend degraded in a local run; error templates must not carry noindex | | 1 |
| IDX-04 | Pages with real search demand are missing from sitemaps and hubs | Pages with clicks or impressions that no sitemap or internal link reaches | | 1 |
| IDX-05 | Sitemap shards answer 5xx, are slow, or their URL count swings | Fetch the index and every child; count `<loc>` per family; compare with `family_counts` (port) | Treat a seasonal swing as a fault before checking the listing window | 3 |
| IDX-06 | Canonical or grouping logic fails silently on an edge runtime | Compare canonical output between the local build and production for a sample | | 1 |
| IDX-07 | Facet or parameter URLs form a crawl trap | Crawler log (port) grouped by path pattern; robots rules per named bot group | | 1 |
| IDX-08 | A build that hit a rate limit ships pages as 404 or empty | Post-deploy sample of each family for status and word count | | 1 |
| IDX-09 | A new or enlarged template family goes out in full at once | Batch size against the contract's first-batch and stop rule | Continue a family that is under half indexed after the hold period | 3 |
| IDX-10 | `lastmod` is identical everywhere or moves without a content change | Sitemap `lastmod` distribution; compare with content hashes or version control dates | Bump dates to look fresh | 2 |

### Crawler access

| ID | Problem | Check | Do not | Seen on |
|---|---|---|---|---|
| CRW-01 | An edge bot rule (for example a training-bot block) refuses a verified search crawler | Edge analytics for verified crawlers that were blocked or challenged; fetch as each crawler from outside | Judge from robots.txt alone | 1 |
| CRW-02 | A CDN-managed robots.txt replaces the site's own | Compare served robots.txt with the one in the repository | | 1 |
| CRW-03 | A bot with its own robots group ignores the general group, so private or facet rules do not apply to it | Parse by group; every named group must repeat the general disallows | | 1 |
| CRW-04 | Gated or paywalled pages serve crawlers the locked view, or serve them more than the documented allowance | Compare what a verified crawler, a signed-out person and a signed-in person receive | Open content on a user-agent string alone | 1 |
| CRW-05 | A host that crawlers reach (an API, an asset host) answers 401 or 5xx at volume | Crawl stats by host and response | | 1 |
| CRW-06 | Main content or metadata is streamed where a non-rendering fetcher does not read it | Raw-HTML fetch: title, canonical, H1, main text and JSON-LD present, and in the expected place | | 1 |
| CRW-07 | Conditional requests do not work because the edge strips validators | 304 share in crawl stats; headers on a repeat fetch | Use a live-test tool that fetches as a different agent as evidence | 1 |
| CRW-08 | Crawler traffic costs real money or triggers load shedding | Hits and render cost by bot and family (port) | Block a search crawler to save cost before checking its value | 2 |

### Content and trust

| ID | Problem | Check | Do not | Seen on |
|---|---|---|---|---|
| CNT-01 | Pages of one family share most of their text | Text overlap and boilerplate share on a sample per family | Add filler text to differ | 2 |
| CNT-02 | A label or claim on a page is derived from a category and not from the facts of that page | Rule-level review of every derived label; sample pages against source data | | 1 |
| CNT-03 | Unsourced statistics, invented reviewers or ratings, or placeholder markers reach production | Lint for numbers without a source, placeholder tokens, reviewer names without a profile | | 1 |
| CNT-04 | Structured data describes something the page does not show, or ratings without real ratings | Compare JSON-LD fields with visible text | Add markup as a ranking or citation lever | 2 |
| CNT-05 | Pages claim features, prices or policies that are planned, or that differ between pages | Claims checked against the `facts` file; a fact with no source goes on its "To confirm" list | Write an untraced figure as fact | 2 |
| CNT-06 | Year-stamped titles and dates decay | Year tokens and visible dates against real modification dates | | 1 |
| CNT-07 | Translation leftovers: model messages, translated product names, broken links | Per-locale lint on built pages | | 1 |
| TRU-01 | Very few linking domains; listing and outreach drafts exist and were never sent | Linking domains over time; the drafts tracker | Submit or send on the owner's behalf | 3 |

### Measurement

| ID | Problem | Check | Do not | Seen on |
|---|---|---|---|---|
| MSR-01 | Scraper or machine queries inflate impressions | Impression spikes with near-zero clicks and operator-style queries; keep a list of excluded days | Report the spike as growth, or use it as a baseline | 2 |
| MSR-02 | Console exports stop at 1,000 rows, a preset range drops a day, or "not available" is exported as zero | Prefer totals without the query dimension; cross-check a preset against the daily series | Sum query rows into a total | 2 |
| MSR-03 | Console data lags by days | Record the data date, not the run date | | 2 |
| MSR-04 | A core or spam update, a seasonal listing window or a deploy coincides with a change | Annotate every series; judge a change a week after an update ends | | 2 |
| MSR-05 | A console, analytics tool or CLI is signed out or points at another account | The reading is `not_read` with the reason; the owner item is "sign in to X" | Reuse last week's number | 2 |
| MSR-06 | A stored scheduled prompt carries old rules | Scheduled prompts hold only the workflow name | | 1 |
| MSR-07 | The team's own scripted runs skew the product's usage numbers | Tag automated traffic as `test` at the source | | 1 |

### GEO

| ID | Problem | Check | Do not | Seen on |
|---|---|---|---|---|
| GEO-01 | AI referral visits fall with no known cause | AI sessions by source against crawler access, engine-reported exposure and deploys | | 1 |
| GEO-02 | The brand is rarely or never named for the prompt panel | Mention rate over repeated runs with its sample size, per engine | Read a single answer as a result | 2 |
| GEO-03 | The product's assistant listing is pending or blocked, or its usage is not linked to sign-ups | Listing tracker; `assistant_usage` (port) | Submit a listing on the owner's behalf | 2 |
| GEO-04 | Extra structured data or `llms.txt` is treated as a lever for AI visibility | Engine documentation and the site's own measurements | Count either as an improvement | 2 |
| GEO-05 | Search-index bots of AI engines have no explicit decision; training and search bots are treated as one | Crawler matrix against robots groups and edge rules | | 2 |

### Locales

| ID | Problem | Check | Do not | Seen on |
|---|---|---|---|---|
| LOC-01 | hreflang lists locales that do not have the page, or disagrees with the canonical | Reciprocity and canonical agreement on a sample per family | | 2 |
| LOC-02 | Translated page chrome wraps data that exists in one language only | Share of main text in the declared language | Index every locale copy of single-language data | 2 |

### Launch and privacy

| ID | Problem | Check | Do not | Seen on |
|---|---|---|---|---|
| LCH-01 | A site meant to be closed is open, or opens when its address setting is missing | Closed-state check on every host: robots.txt, header, status for named crawlers; repeat with the setting unset | | 1 |
| LCH-02 | A domain or URL move is documented in two ways | Redirect check from the old addresses, single hop, and the old host's robots rules | | 1 |
| LCH-03 | A new site has no search history | Stage `prelaunch`: local audit and family counts stand in for console readings | Report empty console data as a fault | 1 |
| PRV-01 | Names of private persons appear in indexable pages or URL slugs | Family rule for person-type records; slug review | | 2 |
| PRV-02 | Withdrawn or unavailable records answer with the wrong status | Status contract: gone is 410, outage is 503 with a retry hint | | 1 |

### Attribution

| ID | Problem | Check | Do not | Seen on |
|---|---|---|---|---|
| ATR-01 | Sign-ups are not linked to a first touch in the product's own data | `health.coverage` in the statistics panel | Rely on a client-side tool alone | 2 |
| ATR-02 | Identity does not carry from the public site to the application subdomain | Share of sign-ups matched to a prior session | Trust the hand-off code without checking the data | 1 |
| ATR-03 | Social sign-in creates accounts without a sign-up event | Sign-ups by method, database against events | | 2 |
| ATR-04 | Revenue cannot be split by channel | Paid accounts linked to a sign-up with a first touch | | 3 |

### Process

| ID | Problem | Check | Do not | Seen on |
|---|---|---|---|---|
| PRC-01 | An autonomous loop pushes to a release branch, calls the Indexing API for ordinary pages or presses console buttons | The engine floor | | 1 |
| PRC-02 | Several daily jobs make overlapping small changes | One weekly run, one change, a hold period per family | | 1 |
| PRC-03 | The scheduled run cannot start (no free worktree slot, application closed, machine asleep) | The run reports its numbers in the answer and names the blocker | Free resources by deleting data | 1 |
| PRC-04 | Documents disagree with the code or with each other | `doctor` path checks; the as-built file is updated in the commit that changes the system | | 3 |
| PRC-05 | SEO checks exist and no pipeline runs them | `live_check` and the project's verify command in the contract; the weekly run calls both | | 3 |
| PRC-06 | Recipes or scripts are copied between products and drift apart | The extraction test in the plan; one copy in the engine | | 2 |
| PRC-07 | A role file holds only the empty template | `doctor` role states | Counting a role as written because the file exists | 1 |
| PRC-08 | A port the engine needs has no adapter | `doctor` port lines | Reporting an alarm clear while its port is missing | 1 |

### Edge configuration

Added in 2.1.0 with the capability `edge_config` ([contract](PROJECT-CONTRACT.md),
section 4). The check reads the edge record of the run; with no record, or a part
missing from it, the result is `not_read`. These entries were not seen on a
reviewed site.

| ID | Problem | Finding | Do not |
|---|---|---|---|
| EDG-01 | An edge bot rule or the AI crawler setting blocks or challenges an AI crawler the owner allows (a blocked search crawler is reported under CRW-01) | fail | Change the edge from the engine |
| EDG-02 | A challenge covers pages of a public family | fail; info before launch | |
| EDG-03 | The edge redirects the canonical host or a family URL to somewhere the contract does not expect | warn | |

The same check reports a managed robots.txt that differs from the repository's
under CRW-02 (warn). Long HTML caching and edge rewriting of HTML are info
findings without an entry. Every fix of an edge finding is the owner's: the
engine never changes CDN, DNS or firewall configuration.

### Kinds of work

Each finding of a baseline is given one kind of work, which decides who can do
the item and how the action plan groups it: `code`, `edge`, `console`,
`schedule`, `content`, `offsite`, `tracking`, `harness` or `decision`. The table
is data, `reference/fix-kinds.toml`, read in this order: catalog id, catalog
family prefix (for example `EDG` to `edge`), check name, baseline step. The kind
of a finding added by reading is the one given with it. `edge` and `decision`
items are always the owner's, and so is console work on the never list.

### Candidates, not yet entries

These come from public reports about other toolkits, not from a reviewed
site. Under the promotion rule below they enter the catalog on a first
sighting or by the owner's decision.

| Candidate | Check the engine already has |
|---|---|
| Changes ship without a stated number to move, or are never judged | Changes ledger rows without `metric` or past `grade_on` without a verdict |
| A scheduled run keeps shipping changes nobody reviews, or repeats a fix that failed | The automatic pause rules |
| A script requests an internal address reached through a sitemap or page link | The guarded fetch function |

## 3. Lessons flow: from a product back to the catalog

Published practice for shared agent toolkits promotes a lesson only after it
has occurred more than once or a person approves it, and no toolkit reviewed
documents how it removes product details first. This flow does both.

The commands are `lessons new` (writes a draft into the outbox), `lessons
check` (format and scrub; exit 1 on a finding) and `lessons list`.

1. **Capture.** The report phase of the weekly run ends with a lessons step. If the run met a failure class that is not in the catalog, a recipe that no longer works, or a result that confirms or contradicts an entry, it writes one file to the project's `upstream_outbox`.
2. **Shape.** The front matter has the fields of `plugins/creo-seo/schemas/lesson.schema.json`: `kind` (`new_entry`, `entry_change`, `recipe_fix`, `rule_check_date`), `catalog_id` (an entry id or `new`), `class`, `modules`, `stage`, `evidence_level`, `change_ids`, `date`, and `promoted_as` once accepted. The body has four sections in generic words: Symptom, What was tried, Result, Proposed catalog text; figures are relative.
3. **Scrub.** A script checks the file against the contract: no host, product name, family id, person name, path or absolute figure that identifies the product. The file stays in the project either way; only a scrubbed file may leave it.
4. **Review.** The owner reads the outbox. Nothing is sent, committed or opened anywhere by the run.
5. **Promote.** An accepted lesson becomes a change to the Creo repository. A new entry needs either a second site showing it or the owner's decision. An existing entry gains a "seen on" count and a new `last_verified` date.
6. **Return.** The next engine release carries the entry to every product. The project marks the outbox file as promoted with the entry id.

A judged change is evidence for the entry it came from: a verdict that
confirms or contradicts an entry's handling is a lesson of kind "change to an
entry". The entry's `do_not` list grows only from judged results or engine
documentation, and an inconclusive verdict changes nothing.

Catalog upkeep: `catalog stale` lists the active entries not verified for six
months; a check that depends on a third-party page or console layout
carries its own "checked on" date; a retired entry stays in the catalog with
the reason.

## 4. Portfolio board

A private file, kept outside the Creo repository and outside the product
repositories, that shows every product on one screen. The `portfolio`
workflow writes it from the products' contracts, run records, plans and
ledgers. It reads only; it changes nothing in a product.

Input: a user-level list of projects, `portfolio.toml` in the engine home,
edited with `portfolio add`, `remove` and `list`. `portfolio board` writes
`board.md` there, or the file given with `--out`; it refuses a destination
inside a listed project or any git work tree. A project that cannot be read is
listed with its diagnosis and does not stop the board.

| Section | Per product |
|---|---|
| Standing | Stage, engine version, contract schema, conformance level, phase of the action plan with its verified and accepted item counts, whether a statistics panel is configured, date and state of the last run (full, measure only, paused), days since, approval records, catalog entries applicable and disabled |
| Alarms | Open alarms from the last run |
| Numbers | The standard run-record columns for the last run and the change against four weeks earlier; "not read" kept as such |
| Issues | Catalog entries open on this product, each with its state: `open`, `in hold` (until date), `fixed`, `ruled out here`, `waiting on owner` |
| Last change | What it was, live since, the grading date, the verdict and its evidence level; the changes awaiting a verdict; judged changes by evidence level |
| Owner items | At most three, from the last report |
| Outbox | Lessons waiting for review |

A second table turns the view around: one row per catalog entry, with the
products it is open on. An entry open on two or more products is the engine's
next priority.

Because the board names products, it is never committed to the Creo
repository.
