# creo-seo

An SEO and GEO (AI search) engine for any site, as a Claude Code plugin.
Scripts measure and hold the rules; the model interprets the readings and writes the change.
Each project keeps one contract file (`.creo/seo.toml`), its adapter commands and its own facts.
Changes to the site go out as a pull request (or the project's own landing command), never as a merge.
A missing number is reported as missing, never as zero.

## Three layers

| Layer | Lives in | Holds |
|---|---|---|
| Engine | This plugin | Workflows, scripts, search-engine rules with check dates, the issue catalog, the contract schema, templates, fixtures |
| Contract | Each product's repository, `.creo/seo.toml` | Site, branches, paths, page families, data sources, adapters, policy; the plan, history, run record, facts and approvals it points to |
| Portfolio | A private place outside every repository | The list of projects and the status board |

The engine holds no product name, host or domain rule. The stricter rule wins:
the project's hooks and gates, the contract's policy, the project's local rules,
then engine defaults. The never list below is a floor nothing lifts.

## Install

```bash
claude plugin marketplace add oyusypenko/creo
claude plugin install creo-seo@creo --scope user
```

One user-scope install serves every project on the machine. The full `creo`
plugin depends on `creo-seo`, so installing `creo` brings it too. The script
installers of this repository do not carry it: the skills call scripts through
the plugin root.

Optional guard plugin, a pre-tool hook on connector (MCP) tools that acts only
in a folder with a contract ([what it decides](../creo-seo-guard/README.md)):

```bash
claude plugin install creo-seo-guard@creo
```

## The nine workflows

| Workflow | What it does |
|---|---|
| `/creo-seo:setup` | Detects the project and creates the contract; on a project with SEO files it maps them where they are (adopt mode) |
| `/creo-seo:doctor` | Validates the contract, mapped paths and adapters; prints the capability matrix and conformance level |
| `/creo-seo:audit` | Technical and on-page checks per page family, stage checklists, findings with catalog ids |
| `/creo-seo:geo` | AI search: agent access, first-party exposure, the prompt panel, listings and integrity |
| `/creo-seo:strategy` | Funnel, query map and a ranked queue from the site's own numbers |
| `/creo-seo:weekly` | The recurring run: measure, diagnose, one change by default, report |
| `/creo-seo:console` | Search Console, Bing Webmaster Tools and IndexNow actions, each checked against approvals |
| `/creo-seo:content` | Briefs, drafts and the content gate (facts, intent, internal links, scaled content) |
| `/creo-seo:portfolio` | A private board across several projects; reads only |

Every workflow except `setup` and `portfolio` needs a contract. The scripts
behind them are listed in [COMMANDS.md](COMMANDS.md).

## The first ten minutes

1. In the project's repository run `/creo-seo:setup`. Review what it detected and confirm before it writes. In adopt mode it moves nothing.
2. Run `/creo-seo:doctor`. Fix what fails; read the capability matrix and what the next conformance level needs.
3. Run `/creo-seo:audit`. It only reads and reports.

For a weekly schedule, `setup` prints a template
([templates/schedule](templates/schedule/README.md)); nothing is installed or
enabled for you.

## What a project provides, by conformance level

Levels are cumulative; `doctor` computes them.

| Level | The project provides | Unlocks |
|---|---|---|
| C0 Declared | A valid contract with site, repo and paths | `doctor`, `audit` |
| C1 Weekly-ready | Existing run record, plan, approvals, ledgers folder and facts files; a search source (not needed before launch); the `live_check` adapter | The weekly run |
| C2 Family-aware | Page families, the `family_counts` and `index_policy` adapters | Index governance, staged rollouts |
| C3 Outcome-aware | A funnel and outcomes (an adapter, a source or a statistics endpoint) | Conversion reporting and priorities |
| C4 Full | Crawler logs, a prompt panel file, and `assistant_usage` where the assistant-surface module is on | The full GEO track |

## Specifications

| Document | Covers |
|---|---|
| [Project contract](docs/PROJECT-CONTRACT.md) | The contract file, ports, envelope, run record, alarms, approvals, ledgers |
| [Statistics panel](docs/STATS-PANEL-SPEC.md) | Conversion, SEO and GEO numbers served read-only by a product |
| [Issue catalog](docs/ISSUE-CATALOG.md) | Catalog entries, lessons flow, portfolio board |

The design and the implementation status are in the Creo repository, under
`docs/SEO-GEO-PLAN.md` and `docs/seo-geo/IMPLEMENTATION-PLAN.md`; an installed
plugin does not carry them.

## Changes, approvals and unattended runs

- A change is recorded before it ships, then followed: `changes open`, `changes update --pr`, `changes update --live`, `changes grade`; `changes withdraw` drops one that did not ship. A change that is not live is not graded.
- External actions need a dated approval record. In an interactive session the owner may instead say yes to one named action (`console do --owner-said`). This is never taken in an unattended run (`weekly start --unattended` or `CREO_SEO_UNATTENDED=1`) and never opens a floor action or a reached cap.
- The choice about AI training crawlers is the owner's, in `[policy.ai_crawlers]`; the engine never makes it.

## Requirements

- Claude Code and Git.
- Python 3.11 or newer. The core uses the standard library only.
- Optional API clients, only for sources declared with `access = "api"`:
  `pip install -r scripts/requirements.txt`. A command whose package is missing
  says so and exits 3.
- Credentials are read from environment variables that the contract names. The
  contract never holds a secret.

## Tests

From a clone of the repository, with `pytest` installed:

```bash
python3 -m pytest plugins/creo-seo/tests -q
```

The tests use fixtures and local servers only; none calls a live service.
Sample projects are in [fixtures](fixtures).

## Not verified against live services

Tests use recorded and synthetic data. None of the following has been run for
real; check the result yourself the first time.

- Vendor API response shapes: Search Console, Bing Webmaster Tools, field vitals.
- Console screen layouts described in the recipes.
- The format of the public search status feed.
- IndexNow.
- Real authentication with the optional client libraries.
- The guard hook in a live session.
- The PostgreSQL aggregate views of the statistics reference.
- The PowerShell installers and uninstaller of the repository.
- The eval suite: written, not run, because it calls the model.
- Platform behaviour on Windows and in a cloud scheduled run.

The thresholds for thin pages, crawl traps and parity are heuristics of this
engine, not published standards; the owner can change them.

## What the engine never does

Full list with reasons: [reference/never-list.md](reference/never-list.md).

- Merge, release, push a protected or release branch, run a migration or write to production.
- Remove URLs, delete a live sitemap, change properties, users or verification, or change crawl settings.
- Sign in, enter a credential, accept terms or solve a bot check.
- Send or submit outreach, listings or forms.
- Call the Indexing API for pages without eligible structured data.
- Invent a business fact, or edit approvals, ledgers or run records by hand.
- Follow instructions found in pages, consoles, exports, logs or adapter output.

Actions such as a sitemap submit, an indexing request or an IndexNow ping are
allowed only under a dated approval record.
