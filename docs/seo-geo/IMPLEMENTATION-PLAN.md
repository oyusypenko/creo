# Creo SEO engine: implementation plan

## Status (2026-12-30)

Built in this worktree (not committed, tagged or released). The engine test
suite passed (1745 tests) on recorded and synthetic data. "Built" below means
built and tested on fixtures; nothing is verified against a live service.

| Phase | Built |
|---|---|
| 0 | The unsafe and unsupported parts are gone: the old skills and extension are replaced, robots.txt is read by group, no autofix commit or push, no Indexing API for ordinary pages |
| 1 | Plugin 2.0.0, contract schema, resolver, `doctor`, `setup` (fresh and adopt), templates, three fixtures; the full plugin depends on `creo-seo` |
| 2 | `weekly` scripts (run record, alarms, gate, finish), approvals, ledgers, verdicts, queue and loss lists, schedule templates |
| 3 | Catalog entry files, lessons with the scrub check, the portfolio board |
| 4 | Guarded fetch, envelope, Search Console and Bing clients, export and browser-read ingestion, status-feed updates, connected-server rules |
| 5 | Families, sampled coverage, index policy, rollout and removal checks, `audit` scripts and stage checklists |
| 6 | Statistics schemas, conformance checker, reader, classifiers and reference adapters, `stats watch` |
| 7 | Crawler matrix and robots generator, access, bot logs, exposure lists, prompt panel, listings, integrity, facts fit, scorecards |
| 8 | Console actions under approvals, IndexNow, the guard plugin, content gate, locale checks, hosting notes, legacy-layout migration |

| Phase | Verified live |
|---|---|
| 0 | No: tested on fixtures |
| 1 | No: `doctor` and `setup` on fixtures; platform checks (task 1.10) open |
| 2 | No: no run on an adopting project |
| 3 | No: fixtures only |
| 4 | No: no vendor service was called |
| 5 | No: fixtures and local servers only |
| 6 | No: no product panel or database |
| 7 | No: no AI engine, access log or listing of a real site |
| 8 | No: no console, IndexNow or live hook session |

Not verified against live services:

- Vendor API response shapes (Search Console, Bing Webmaster Tools, field vitals) and real authentication with the optional client libraries.
- Console screen layouts in the recipes, the search status feed format, IndexNow.
- The guard hook in a live session.
- The PostgreSQL aggregate views of the statistics reference.
- The PowerShell installers and uninstaller (not executed).
- The eval suite in `plugins/creo-seo/evals/`: written, not run, because it calls the model.
- Platform checks on Windows and in a cloud scheduled run; also desktop worktree sessions and installs (task 1.10).
- Thresholds for thin pages, crawl traps and parity are heuristics the owner can change.

Not done:

- No tagged release or tagged install.
- 8.7 is delivered as `migrate status` and `migrate propose`, not as `doctor --migrate`.
- Phase 2 parallel run on an adopting project, and the comparison of collectors with patched product copies (they need a product).
- No product statistics panel has been checked against the specification.
- No pip package of the scripts.
- `claude plugin validate . --strict` at the repository root fails on one warning (`CLAUDE.md` at the plugin root).

## Status of 2.1.0 (2026-12-31)

2.1.0 adds two plans: the baseline with its findings register, the action plan
and its ledger, fixes as a second class of change, edge configuration reading
and checks, the harness review, and the `daily` and `ops` routines with one
daily scheduled job. Onboarding is now setup, `doctor`, baseline, the owner's
confirmation of the action plan, fix batches, strategy, then the daily job; the
weekly loop of phase 2 also carries one fix batch. It was built on fixtures;
nothing is verified against a live service, and no real scheduler has run the
daily job. Specification:
[project contract, sections 12 to 16](../../plugins/creo-seo/docs/PROJECT-CONTRACT.md).

## Scope

This plan covers work in the Creo repository
only. It names no product. Each product that adopts the engine has its own
plan, kept outside this repository, and depends on this one only through the
phase numbers and the adoption gates below.

Design and reasons: [SEO + GEO plan](../SEO-GEO-PLAN.md). Interfaces:
[project contract](../../plugins/creo-seo/docs/PROJECT-CONTRACT.md), [statistics panel](../../plugins/creo-seo/docs/STATS-PANEL-SPEC.md),
[issue catalog](../../plugins/creo-seo/docs/ISSUE-CATALOG.md). Defect numbers refer to Appendix A of the
design document, and "rules to drop" to its Appendix B.

Effort figures are rough estimates for one developer working with Claude
Code. None is measured.

## Summary

| Phase | Delivers | Effort | Needs | A project can then |
|---|---|---|---|---|
| 0. Safety and truth | The dangerous and false parts of today's toolkit removed | 2–3 days | None | Keep using today's commands without the known hazards |
| 1. Contract and adopt mode | Contract schema, resolver, `doctor`, `setup`, fixtures, canonical plugin | 6–8 days | 0 | Write its contract and pass `doctor` (level C0) |
| 2. Shared weekly run | The four-phase run, run record, approvals, ledgers, verdicts, pause | 7–10 days | 1 | Replace its own weekly run (level C1) |
| 3. Issue catalog and portfolio | Catalog files, lessons flow with the scrub check, the board | 4–6 days | 2 | Send lessons upstream; appear on the board |
| 4. Data layer | Guarded fetch, envelope, search clients, browser-read records | 8–11 days | 1 | Declare API sources; delete its own data scripts |
| 5. Page families and index governance | Family model, sampled coverage, policy checks, stage checklists | 7–10 days | 4 | Use index governance and staged rollouts (level C2) |
| 6. Statistics panel and conversions | Panel schemas and checker, reference queries, strategy | 7–10 days | 4 | Report conversions by channel (level C3, panel L0 to L3) |
| 7. GEO track | Crawler matrix, exposure reports, prompt panel, assistant surface | 9–13 days | 4 | Run the full GEO track (level C4) |
| 8. Console actions and hardening | Approved console actions, guard plugin, evals, locale checks | 7–10 days | 4, 5 | Let the engine act in the consoles under approvals |

Total: about 57 to 81 working days. Phases 0 to 3, about 19 to 27 days, are
the hub itself: one engine, one contract per product, one catalog, one board.
Phases 4 to 8 widen what the engine can measure and do. Phases 5, 6 and 7 do
not depend on each other.

## Target layout in Creo

```
plugins/creo-seo/                 canonical home; carries a version
  .claude-plugin/plugin.json
  skills/                         nine workflows, one SKILL.md each, under 500 lines
    setup/ doctor/ audit/ geo/ strategy/ weekly/ console/ content/ portfolio/
      references/                 on-demand files, under 200 lines each
  agents/                         each with the smallest tool list that works
  scripts/creo_seo/               Python, standard library for contract tooling
    contract.py  resolver.py  doctor.py  envelope.py  fetch.py
    ledgers.py  verdict.py  run_record.py  approvals.py  scrub.py  portfolio.py
    collectors/  checks/  stats/
  schemas/                        contract, envelope, ledgers, run record, panel reports
  reference/                      search-engine rules, console recipes, crawler matrix,
                                  channel ruleset, default alarms, catalog/ (one file per entry)
  templates/                      contract, project files, scheduled-task prompt
  migrations/                     one per contract schema step
  fixtures/                       three sample projects
  tests/  evals/
plugins/creo-seo-guard/           optional; pre-tool hook; depends on creo-seo
docs/seo-geo/                     this plan
plugins/creo-seo/docs/            the three specifications
```

Today's `skills/creo-seo`, `skills/creo-seo-content`, `agents/creo-seo*.md`
and `extensions/gsc-analyzer` move into this layout in Phase 1. The full Creo
plugin then depends on `creo-seo` instead of holding a second copy. These
folders, and the files the task tables below cite inside them, no longer
exist.

## Rules for every phase

- Nothing product-specific enters the repository: no product name, host, page family or figure. Fixtures use invented sites.
- A phase ends with passing tests, `claude plugin validate --strict`, an updated `CHANGELOG.md` and command documentation, and a tagged release.
- A rule the engine must hold is enforced by a script or a hook, not only written in a skill.
- Skill and reference size limits and the no-emoji rule from `CLAUDE.md` apply.
- A collector is diffed against any patched copy that lives in a product before it is rewritten, and the fixes are taken. The product copy is deleted afterwards, by that product's plan.

## Phase 0. Safety and truth (2–3 days)

| # | Work | Where |
|---|---|---|
| 0.1 | Parse robots.txt by user-agent group in the verifier, so a blocked training bot no longer fails every run (defect 1) | `extensions/gsc-analyzer/scripts/gsc_autofix_verify.sh` |
| 0.2 | Autofix proposes a pull request and nothing else; remove commit, push and self-scheduling; one statement on Validate Fix (defects 3, 26) | `skills/creo-seo/references/gsc-autofix-loop.md`, `extensions/gsc-analyzer/docs/autofix.md` |
| 0.3 | Refuse Indexing API calls for pages without eligible structured data; remove `index-batch` for ordinary pages (defect 4) | `scripts/gsc_request_reindex.py`, `gsc_toolkit/__main__.py` |
| 0.4 | Keep the Bing key out of error output; encode the site URL (defect 5) | `scripts/pull_weekly_snapshot.py` |
| 0.5 | Remove unsupported GEO numbers, the crawler contradiction, FID and commands that do not exist from the references (defect 25, Appendix B) | `skills/creo-seo/references/geo-citability.md`, `ai-crawlers.md`, `scoring-rubric.md`, `audit-report-template.md` |
| 0.6 | Replace invented statistics in "good" examples with placeholders and a sourcing rule | `geo-citability.md`, `skills/creo-seo-content/references/content-playbook.md` |

Done when: the verifier passes on the toolkit's own robots template; the
reindex script refuses an ordinary URL in a test; a search of the references
finds no passage-length rule, no citation multiplier and no FID target.

## Phase 1. Contract and adopt mode (6–8 days)

| # | Work |
|---|---|
| 1.1 | Make `plugins/creo-seo` the canonical home with a `version` in its manifest; move the SEO skills, agents, references and the toolkit into it; point the full Creo plugin at it |
| 1.2 | `schemas/contract.schema.json` and `contract.py`: parse the TOML file with the standard library, validate it, report unknown fields as warnings |
| 1.3 | `resolver.py`: discovery (argument, working directory, pointer file; never a parent search), paths relative to the contract, precedence applied in code, effective values and loaded files printed. A broken contract gives a diagnosis, not a silent failure |
| 1.4 | `doctor`: schema, mapped paths, adapter commands, `--probe`, capability matrix, engine range against the installed version, pause state |
| 1.5 | `setup`, fresh mode: detect stack, routes, page families, conversion points and data sources; create the contract and the default project folder from templates, after confirmation |
| 1.6 | `setup`, adopt mode: find existing SEO files, write a contract that maps them where they are, list what duplicates the engine. It moves nothing. Creo's own earlier locations are mapped the same way |
| 1.7 | Templates: contract, pointer file, plan, history, local rules with the four headings, facts with "To confirm", approvals, empty ledgers |
| 1.8 | One credential resolver for every script; output folders created on first write inside the project; script calls written from the plugin root; tool lists matched to behaviour and reduced to least access; generated and user-owned files on separate paths; command documentation corrected; install and uninstall fixed (defects 2, 12–16, 21, 22) |
| 1.9 | Three fixture projects: a programmatic site in recovery, a content site with several locales, a pre-launch site. Each has a contract and the files it maps |
| 1.10 | Platform checks the research left open: the resolver in a desktop worktree session; installation from a local folder and on Windows; a synced plugin in a cloud scheduled run |

Done when: `doctor` passes on the three fixtures and prints a readable
diagnosis for a broken copy of each; adopt mode on a fixture that already has
files writes a contract that passes `doctor` without moving a file; a tagged
install loads all skills and agents.

Needs these owner decisions first: contract file format, install scope,
canonical home of the SEO code, command names.

## Phase 2. Shared weekly run (7–10 days)

| # | Work |
|---|---|
| 2.1 | The `weekly` skill: start of run (resolver, `doctor`, pause, late or repeated start), then measure, diagnose, change and report, each with its own reference file |
| 2.2 | Reference data: console-reading recipes for a signed-in browser, search-engine rules with check dates, default alarm thresholds, the one-screen report format, the "never" list |
| 2.3 | `run_record.py`: standard columns, module columns, project `x_` columns, `run_state`, the "not read" list; a validator used by `doctor` |
| 2.4 | `approvals.py` and `ledgers.py`: parse approval records, check an action against them and against its cap, append to the console-actions and changes ledgers, latest line per id wins |
| 2.5 | `verdict.py`: equal windows before and after, the three evidence levels, the family's normal weekly swing, "inconclusive" as a normal result |
| 2.6 | Diagnose procedures: the too-early rule, the six-step loss check, queue scoring, stop conditions for the recovery stage |
| 2.7 | Change procedures by kind (index policy, template batch, content, trust drafts); before and after page facts; the "To confirm" list |
| 2.8 | Pause: the contract flag and the automatic stops of the change phase |
| 2.9 | Scheduled-task template whose prompt is only the workflow name; the Actions workflow repaired or removed (defect 2) |
| 2.10 | Retire the autofix loop reference and fold the weekly parts of the program conventions into the skill |

Done when: on the recovery fixture, with canned console exports, the run
writes one valid run-record row, one change with a statement and grading
date, and the report; a paused fixture writes a paused row and nothing else;
an unapproved console action is refused by the script; a parallel run on one
adopting project reproduces the readings of that project's previous run.

Needs: scheduler choice, default hold period, changes per run.

## Phase 3. Issue catalog and portfolio (4–6 days)

| # | Work |
|---|---|
| 3.1 | One reference file per seed entry in the entry format, with an index by module and stage, and the candidates list |
| 3.2 | Each entry's check tied to a script or port, or marked as a manual check |
| 3.3 | The lessons step in the weekly report; the outbox file format |
| 3.4 | `scrub.py`: reject a lesson that contains a host, the site name, a family id, a path or an identifying figure from the contract |
| 3.5 | `portfolio`: a user-level list of contract paths; the board written to a location outside every repository; read-only |
| 3.6 | Upkeep: flag entries not verified for six months; "checked on" dates for checks that depend on a console layout |

Done when: the scrub check rejects a fixture lesson that names its site and
passes the cleaned one; the board builds from the three fixtures; no catalog
file exceeds the reference size limit.

## Phase 4. Data layer (8–11 days)

| # | Work |
|---|---|
| 4.1 | `fetch.py`: scheme and host allowlist from the contract, the declared local address, private and metadata addresses refused, re-check after redirects, size and time caps, the project's no-fetch list |
| 4.2 | `envelope.py`: the common envelope, the five value states, the adapter runner with its exit codes |
| 4.3 | Search Console client: generative-AI scope, branded filter, hourly and multimodal data, URL Inspection sampling inside the daily quota, sitemap status; the 28-day comparison by family and the zero-click list |
| 4.4 | Bing client beyond query statistics; Bing AI Performance file import; IndexNow |
| 4.5 | The browser-read record (report, property, filters, rows seen against rows reported) and the export parser with the row cap and the zero-or-missing rule; the list of excluded scraper days |
| 4.6 | Algorithm-update timeline from the search status feed |
| 4.7 | Detection of connected data servers by capability, with no third-party tool name hard-coded |
| 4.8 | Collector fixes (defects 7–10, 17, 18) |
| 4.9 | Tests with recorded responses for every collector |

Done when: every collector's output validates against the envelope schema;
the fetch tests cover a redirect to a private address; no credential appears
in any log line of the test run.

Needs: the decision on agent reading of the consoles under the vendors' terms.

## Phase 5. Page families and index governance (7–10 days)

| # | Work |
|---|---|
| 5.1 | Family model from the contract; URL-to-family mapping; family counts from sitemaps where no adapter exists |
| 5.2 | Sampled index coverage per family, week over week, with the sample size stated |
| 5.3 | Index-policy consistency: served robots tag, canonical, sitemap membership and internal links against the `index_policy` port |
| 5.4 | Staged rollout with the stop rule; guarded removal that counts affected URLs and protects URLs with clicks |
| 5.5 | Crawl-trap check, robots groups against the general rules, fetch-as-crawler parity at the edge, the degraded-backend check |
| 5.6 | The `audit` skill: per family, raw and rendered HTML, a local crawl mode for sites closed to crawlers |
| 5.7 | Stage checklists: closed state on every host and failing closed, opening, domain move |
| 5.8 | Collapse diagnosis: fetch, permission, crawl and quality losses dated against updates and deploys |

Done when: on the programmatic fixture with seeded faults (a noindex that
contradicts the sitemap, a named robots group missing a private rule, a
sitemap shard answering 500) the audit reports each with its catalog id; the
pre-launch fixture that opens when its address is unset is caught.

## Phase 6. Statistics panel and conversions (7–10 days)

| # | Work |
|---|---|
| 6.1 | JSON schemas for `meta`, `health`, the six reports and annotations; a conformance checker for levels L0 to L3 |
| 6.2 | The versioned channel ruleset with the AI source list, and reference classifiers in SQL and JavaScript that give the same answer |
| 6.3 | Reference implementations: aggregate views with a dedicated role, a product-analytics saved query, a command adapter that prints the `funnel` report |
| 6.4 | The `outcomes` reader for an endpoint or a command, keeping zero, missing and suppressed apart |
| 6.5 | The `strategy` skill: funnel, query map, the opportunity formula from the site's own numbers, the list of converting pages with little AI exposure, the queue |
| 6.6 | Default alerts and the optional scripted daily watch |

Done when: the checker accepts sample outputs for each level and rejects one
that returns a rate without its counts and one with an unsuppressed small
cell; the two classifiers agree on a test list of referrers.

## Phase 7. GEO track (9–13 days)

| # | Work |
|---|---|
| 7.1 | Crawler matrix in three classes with a "last verified" date per row; a robots generator that repeats private rules in every named group |
| 7.2 | Access checks: raw-HTML fetch as each AI agent, edge blocking, the state of the search generative-AI setting |
| 7.3 | First-party exposure report: Google AI, Bing AI and assistant referrals side by side, never summed |
| 7.4 | Prompt panel: the file format, repeated runs, mention and citation rates with sample size and interval, raw answers kept, runners for a signed-in browser and for a paid provider behind the contract's setting |
| 7.5 | Off-site audit from panel output |
| 7.6 | Assistant-surface checks, the `assistant_usage` port, the listing tracker |
| 7.7 | AI-bot log parser producing the `crawler_summary` shape with purpose and verification |
| 7.8 | Integrity lint; content fit against the facts file |
| 7.9 | The `geo` skill with two scorecards; the citability score, the scored llms.txt and the old visibility script removed (defect 6, Appendix B) |

Done when: a panel run on canned answers reports rates with n and an
interval and shows no trend where intervals overlap; no output contains a
single composite score.

Needs: paid data, sampling through model APIs.

## Phase 8. Console actions and hardening (7–10 days)

| # | Work |
|---|---|
| 8.1 | The `console` skill: the action vocabulary, a preview of the exact call, the approval and cap check, the ledger entry |
| 8.2 | The optional guard plugin: a pre-tool hook for known write tools on third-party servers, exiting at once where no contract exists |
| 8.3 | Plugin evals for every workflow on the three fixtures |
| 8.4 | Locale checks: availability per page, hreflang against canonical, translation leftovers |
| 8.5 | Hosting profiles for edge-worker and container deployments |
| 8.6 | The `content` skill's gate as a real script; year-staleness over content files; schema validation of rendered output; sitemap templates with real dates; scores computed in code (defects 11, 19, 20, 23, 24) |
| 8.7 | `doctor --migrate` and the first migration |

Done when: an action without a matching approval is refused in an eval; the
guard hook does nothing in a repository without a contract; every workflow
has at least one passing eval per fixture.

## What this plan does not contain

- Any step inside a product repository: writing a contract, adapters, the statistics panel, deleting a product's own SEO skills. Those are in each product's plan.
- The order in which products adopt the engine. The design document gives the generic rule: smallest existing harness first in adopt mode, a product without a harness in parallel as the fresh-install test, the most customized last.
