# Market data

Market data is what a third-party SEO data service says about the site and the
sites that compete with it: a link index, a keyword database, a rank tracker, an
index of AI answers, its own crawler. The engine never calls the service itself:
an agent reads it (or a project script does) and `data ingest` stores a reading.

## Standing

- A full source of the baseline and the audit, beside the search console. Its
  findings use the same levels and the same order as every other finding.
- Every figure of the service is an estimate and is labelled so. A finding that
  rests only on an estimate is at most `warn`.
- A finding whose evidence is the engine's own fetch is measured and may be
  `fail`.
- No market reading enters a verdict, a gate, a panel figure or an alarm, and it
  is never shown as the site's own traffic.

## Only the service can show

Who links to the site and to competitors; which searches competitors rank for;
which pages AI answers cite, across many questions; which sites compete for the
same searches; positions of sites the project does not own.

## The decision

Every contract says one of two things. Neither is `market.undecided`: a
`doctor` warning, part of stage 2 of `ops path`, and named by `baseline start`.

```toml
[sources.market_links]            # and the other capabilities the service gives
provider = "<service>"
access = "mcp"                    # mcp | export | browser | command | none
```

```toml
[market]
service = "none"                  # there is no such service
```

## Capabilities and checks

| Capability | Row kinds | Checks |
|---|---|---|
| `market_links` | competitor, linking_domain, linked_page, broken_inbound, link_gap | TRU-02 authority, TRU-03 spam domains, TRU-04 dead targets, TRU-05 link gap, TRU-06 link value lost |
| `market_keywords` | competitor, top_page, ranked, gap, competing_site | keyword gap list, IDX-11 unusable ranking pages, competitor suggestions |
| `market_ai` | assistant, competitor, cited_page | GEO-06 citations behind, IDX-11 unusable cited pages |
| `market_ranks` | tracked | MSR-08 target searches; the list of all tracked searches with and without a position |
| `market_crawl` | issue (with up to ten URLs) | CRW-09 crawler refused, the second opinion |
| `market_serp` | keyword, question, result, ai_source (one reading per target search; public result hosts only) | content research |
| `market_usage` | one row | the units left; `market_setup` when no project exists |

Checks that join the service with what the engine measures itself:

| Check | What the engine does | Finding |
|---|---|---|
| TRU-06 | fetches the most-linked pages (50 a run), reads robots.txt | more than one redirect hop (`warn`); 4xx, 5xx, noindex, canonical elsewhere, robots block (`fail`) |
| IDX-11 | fetches pages shown as ranking or cited (50 a run) | dead, gated, noindex, blocked or canonical elsewhere (`fail`) |
| TRU-07 | counts listed pages per family from the sitemaps | 10 or more listed and none ranked, linked or cited (`warn`, estimate) |
| IDX-12 | asks the `index_policy` adapter | pages with value that the policy excludes: a decision for the owner |
| second opinion | puts the service's crawl issues beside the audit's findings | none: confirm a sample with an engine command first |

A page the engine could not fetch is not judged. Without an `index_policy`
adapter IDX-12 is not read, and a page excluded on purpose may show in TRU-06 or
IDX-11. `market check` says for every check which readings it used and how old
each is. Lists are in the run folder under `lists/`: `page-problems.json`,
`family-presence.json`, `crawl-second-opinion.json`, `keyword-gap.json`,
`link-gap.json`, `broken-inbound.json`, `tracked-searches.json`, `new-links.json`,
`lost-links.json`.

The ranking of `analyze opportunity` and `analyze queue` takes two columns from
the readings, both estimates: the search volume of the family's keyword gap and
the linking domains of the page. They only break ties.

## The site's own figures in the service

A service project can hold a connected search console and tracked searches.
`market plan` asks for both in every baseline, audit and weekly run, before
anything is called missing.

- The console's figures are measured, not estimates: capability
  `search_performance`, variants `queries` (all searches) and `daily`. Asked for
  when the console is read by browser, connector or export; a script already
  reads everything. They feed `research query-map` and `analyze loss`.
- An undeclared `market_*` capability is named by `market plan`: what the service
  has and the contract leaves out is not read.
- Links flagged as spam fill a list fast: the own list is read without them, and
  their share is the total less `real_linking_domains`.

## Where market data is used

| Workflow or command | Capability | Basis |
|---|---|---|
| baseline, audit: `market check`, `market families` | links, keywords, ai, crawl | estimate, joined pages measured |
| `content brief`, `content gate --target`: research, no second page | serp, keywords | estimate |
| brief: pages to link from | links | estimate |
| `changes open`, `removal check`, `families policy`: link value | links, keywords, ai | estimate; a missing reading blocks nothing |
| `analyze opportunity`, `queue`: tie-break columns, near the first page | keywords, links | estimate |
| `research query-map`: topic, intent, AI answer, out_of_reach | serp, keywords, links | estimate |
| `changes grade`, `weekly start`: context beside the verdict | ranks, serp | estimate, never in the verdict |
| `market check`: lost links, pages new links point to | links | estimate; the fetch is measured |
| `panel suggest`, `geo listings`, `geo report` | ai, serp | estimate |
| `daily start`, `daily check` | usage, crawl; crawler_logs, analytics | feeds measured, score estimate |
| `doctor`, `ops path`, `next`, setup | usage, ranks, crawl | account state |
| `portfolio board` | links, ai | estimate |
| `market order` (console candidates) | links | estimate |

`out_of_reach`: the difficulty of a search is more than
`policy.market_difficulty_margin` (20) above the site's authority estimate; not
read when either is. A lost link is listed from
`policy.market_lost_link_authority` (30). A crawl with `cap_hit` is partial:
orphan, internal link and depth counts read "capped crawl: not reliable" and
make no finding.

## When it is read

| Stage | Command | What is read |
|---|---|---|
| baseline | `market plan --routine baseline` | everything declared, competitors in detail |
| audit | `market plan --routine audit` | stored readings up to 35 days old are used; only older or missing ones are read, within the cap |
| weekly | `market plan --routine weekly` | links, ranks, AI answers, crawl; at most every 7 days |
| daily | `market plan --routine daily` | only sources with `metered = false` |

After the reads: `market check`, then `market families`. When
`sources.crawler_logs.access = "mcp"` the plan also lists crawler visits: these
are first-party and measured, stored with `data ingest crawler_logs`. Free reads
(`metered = false`) are renewed after 7 days, also in an audit.

## Budget

- `[market] units_per_month` caps metered units; the account's own limit also
  applies. At zero left nothing metered is read.
- Read usage first and last in a run. Ask for few fields and no more rows than a
  list needs (`rows_per_list`, default 250). A cut list is marked partial.
- A metered read is a paid API call: `policy.paid_api` decides.

## Shared account

Open only the project's own host and the competitors in `[market].competitors`.
Never list, open or record other projects, members or billing. Record no e-mail
address and no account detail. A suggested competitor is a host name and its
overlap; it is written to the contract only on the owner's yes.

## Never

- Change anything in the service outside the console workflow and its approval.
- Delete anything in the service.
- Send outreach, change the edge, or disavow links.
- Treat an estimate as a measurement, or an unread value as zero or as a pass.

## Provider files

`console-recipes/<provider>.md` (what is recorded and how),
`console-recipes/<provider>-connector.md` (the connector's tools) and
`console-recipes/<provider>-setup.md` (set-up). For `provider = "ahrefs"`:
`ahrefs.md`, `ahrefs-connector.md`, `ahrefs-setup.md`.
