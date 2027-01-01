# The Ahrefs connector

How an agent reads this provider through its connector (MCP). What to record and
the rules: `ahrefs.md`. Names and costs are from the connector's own tool
documentation (December 2026).

## Before a call

- Call the connector's `doc` tool for any tool not used before in the session,
  and with `{"tool": "filter-syntax"}` for filters. Open points: check with it.
- `select` names the fields and decides the cost. Always set `limit` (default
  1000). `target` is the host, `mode = "subdomains"`, `protocol = "both"`.
- `history` defaults to `all_time`, which counts lost links: set `live`.
- `where` is a JSON string in site, keyword and rank tools, an object in AI
  (Brand Radar) tools. Example: `{"field": "http_code_target", "is": ["eq", 404]}`.
- `date` is required by metrics, keywords, top pages and competing sites.

## Reads

Units are for 100 rows, counted as the larger of 50 and rows x field costs.

| Read | Tool | Parameters and fields | Record | Units |
|---|---|---|---|---|
| usage | `subscription-info-limits-and-usage` | none | usage record | 0 |
| totals, all sites in one call | `batch-analysis` | `targets` (`url`, `mode`, `protocol`); `url,domain_rating,refdomains,refdomains_dofollow,backlinks,org_traffic,org_keywords` | `competitor` rows and totals of links and keywords | 144 for 6 sites |
| the site's project | `site-audit-projects` | `project_url` = the host; use that row only | `project_exists`; its `project_id` for the reads below | 0 |
| linking domains | `site-explorer-referring-domains` | `history=live`, where `is_spam` eq false for the own site; `domain,domain_rating,is_spam,links_to_target` | `linking_domain`; their number in `real_linking_domains` when the list was not cut | 400 |
| dead inbound | `site-explorer-broken-backlinks` | `aggregation=1_per_domain`, where `http_code_target` eq 404; `url_from,url_to,http_code_target,domain_rating_source,is_dofollow,is_spam` | `broken_inbound` | 600 |
| most-linked pages | `site-explorer-pages-by-backlinks` | `history=live`, `order_by refdomains_target:desc`; `url_to,http_code_target,refdomains_target` | `linked_page` | 700 |
| ranked searches | `site-explorer-organic-keywords` | `keyword,best_position,volume,keyword_difficulty,best_position_url` | `ranked` | 2300 |
| top pages | `site-explorer-top-pages` | `url,sum_traffic,top_keyword,top_keyword_best_position` | `top_page` | 1300 |
| competing sites | `site-explorer-organic-competitors` | `country` required; `competitor_domain,keywords_common,share,domain_rating` | `competing_site` (`host`, `shared_keywords`) | 400 |
| cited pages | `brand-radar-cited-pages-entities` | one `data_source` a call; `url,cited_responses,responses` | `cited_page` (`citations` = `cited_responses`, only above 0) | 300 per assistant, 0 with `prompts=custom` |
| citation totals | `brand-radar-citations-overview-entities` | one `data_source` a call; `url_groups` on each entity; `brand,total` | `assistant`, `competitor` | 0 with `prompts=custom`, else at least 50 |
| tracked searches | `rank-tracker-overview` | `project_id`, `device`, `date`, `date_compared`; `keyword,position,position_prev,url,volume,country,serp_features,best_position_kind`; a search not found has `position` null, never 0 | `tracked` | 0 |
| AI answer of one search | `rank-tracker-serp-overview` | one call per keyword; own URL where `type` has `ai_overview` | `cited` of the `tracked` row | 0 |
| crawl health | `site-audit-projects` | `project_id` | `pages_crawled` from `total` | 0 |
| crawl issues | `site-audit-issues` | `project_id`; `name` to `type`, `crawled` to `count`, `importance` to `severity` | `issue` | 50 a call |
| sample URLs of an issue | `site-audit-page-explorer` | `issue_id`, `limit=10`; verified projects only; `url,http_code,title` | `urls` of the `issue` row | 50 a call |
| crawler visits | `bot-analytics-crawlers`, `bot-analytics-status-codes` | `project_id`, `from`, `to`, where `bot_http_status_code_bucket` | `crawler_logs` record | 0 |
| visits by channel | `web-analytics-source-channels` | `project_id`, `from`, `to` | `analytics` record; channel `llm` is AI assistants | 0 |

## Research of one search (`market_serp`)

One record per target search, with `target` set. Hosts of results and AI sources
are public search results; record nothing else about them.

| Read | Tool | Parameters and fields | Row | Units |
|---|---|---|---|---|
| the search | `keywords-explorer-overview` | `country`, `keywords`; `keyword,volume,difficulty,parent_topic,intents,traffic_potential` | `keyword` | 4200 |
| its history | `keywords-explorer-overview` | `volume_monthly_history`, `volume_monthly_date_from`, `volume_monthly_date_to` | `monthly` of the `keyword` row | 2 a month, at least 50 |
| questions | `keywords-explorer-matching-terms` | `terms=questions`; `keyword,volume` | `question` | 1100 |
| results | `serp-overview` | `keyword`, `country`, `top_positions=10`; `position,url,type,page_type` | `result` (`result_type` = `page_type`; `in_ai_answer` when `type` has `ai_overview`) | 400 |
| AI answers | `brand-radar-ai-responses-entities` | `data_source`, `where` on the topic; `question,links,data_source` | `market_ai` `answer` rows: cited named competitors, `site_cited` | 1200 |
| cited domains | `brand-radar-cited-domains-entities` | one `data_source` a call; `domain,cited_responses` | `ai_source`, or `market_ai` `cited_domain` | 200 |

## Movement, links and account

- `rank-tracker-competitors-overview` (free of units): `competitors_list` to
  `rivals` of the `tracked` row (named competitors only, `position`, previous);
  `keyword_is_frozen` of `rank-tracker-overview` to `frozen`.
- Gained and lost linking domains since the date the plan prints:
  `site-explorer-referring-domains`, `history=since:<date>`, where `is_spam` eq
  false; `domain,domain_rating,is_spam,first_seen,last_seen` (500).
  `first_seen` on or after the date: `change` new. `last_seen` filled: `change`
  lost. Write no second row for a domain of the live list: give that row the
  `change`. For the page a new one links to: `site-explorer-all-backlinks`,
  `aggregation=1_per_domain`, where `first_seen_link` gte the date and `is_spam`
  eq false; `url_from,url_to`; `url` = `url_to`. Write the counts in
  `new_linking_domains` and `lost_linking_domains`; 0 when none was found.
- Crawl totals: `health_score` of `site-audit-projects`. The tool documentation
  names no page-cap field: set `page_cap` and `cap_hit` only when the project's
  crawl settings or status show them.
- Usage: `api_key_expiration_date` to `key_expiry_date`.
- Portfolio: one `batch-analysis` call with every listed site as a target
  (`url,domain_rating,refdomains`: 7 units a site, at least 50); AI counts are one
  `site-explorer-ai-responses-count` call per site (cited or retrieved).

## The search console through the connector

When the owner connected the search console to the project, these two reads give
Google's own figures, measured and free of units. They fill what a browser table
cuts off. Store each as a browser-read record
(`console-recipes/browser-read-record.md`): capability `search_performance`,
`console = "google-search-console"`, `method = "connector"`, `totals = {}`,
`data_through` = the last day with data (often a day behind the console).

| Read | Tool | Parameters | Rows, then `data ingest search_performance --variant` |
|---|---|---|---|
| all searches | `gsc-keywords` | `project_id`, `date_from`, `date_to` (90 days), `limit=5000` | `breakdown: query`, `query` (= `keyword`), `clicks`, `impressions`, `position`: `queries` |
| by day | `gsc-performance-history` | `project_id`, `date_from`, `date_to` (112 days), `history_grouping=daily` | `breakdown: date`, `date` (first ten characters), `clicks`, `impressions`: `daily` |

- An error or no row: write `console_connected: false` in the usage record. An
  answer: `true`. Never connect it: that is the owner's act.
- Totals of 7 days, pages and index counts still come from the console itself.
  `gsc-pages` may return far fewer pages than the console: never use its count.

## Three traps

- **`site-explorer-ai-responses-count` is not a count of citations.** Its
  `citations` counts answers with a matching URL **whether or not it was cited**,
  pages only retrieved included. The same holds for the `ai_responses_*` fields
  of `site-explorer-top-pages` and for `responses` in the AI tools. For cited
  pages read `cited_responses` of `brand-radar-cited-pages-entities`. If only the
  wider count can be read (15 units per platform), record it and set
  `includes_retrieved: true` in the `market_ai` totals; write no `cited_page` row
  from it.
- **`site-explorer-pages-by-traffic` returns a histogram, not pages** (page
  counts per traffic range). For a list of pages read `site-explorer-top-pages`.
- **Estimates that can be far off.** The visit estimate of a site with many rare
  searches can be near zero while the console counts thousands of clicks.
  Difficulty can differ between two tools for one search: compare searches only
  within one list. Volume of names and rare searches is often 0: that is unknown.

## Crawler visits

The bot analytics tools report which crawlers asked for which pages and with
which status codes, when the project holds bot log data. This is the site's own
first-party data, not an estimate: declare `sources.crawler_logs` with
`access = "mcp"` and store a browser-read record (`console-recipes/browser-read-record.md`),
capability `crawler_logs`, `state = "measured"`, one row per crawler and status
class: `bot` (`bot_name`), `status_class` (`2xx` to `5xx`), `hits` (`count`).
Call `bot-analytics-crawlers` once per status bucket. A name shown as spoofed gets
`verification = "failed"`. `bot-analytics-crawled-pages-by-crawler` does not mark
spoofed requests: do not use it for counts.

## Keeping cost low

- Few fields; no `traffic`, `volume`, `response` or `links` unless needed (10
  units each). Fields used only to filter or sort may be billed too.
- One row per linking domain (`1_per_domain`, referring domains), not per link.
- A cached answer costs nothing. Free of units: usage, rank tracker, crawl
  health, bot and web analytics, project management, AI reads with custom
  prompts. Free of units is still not free of a plan.

## Plan and add-ons

- The connector needs the Lite plan or higher. Brand Radar reads need
  `brand-radar-custom-prompts` or one `brand-radar-index-*` add-on per assistant.
- `country=all` in keyword tools, `comparison_countries` in `serp-overview`:
  Enterprise. `terms=global` in `keywords-explorer-matching-terms`: Advanced.
- A tool refused for the plan: record nothing for that read, leave its total out,
  and say `not read: the plan does not include <tool>`. Never store zero.

## Tools that change things

`management-projects-create`, `management-project-keywords-add`,
`management-project-competitors-create`,
`management-brand-radar-reports-create`,
`management-brand-radar-prompts-create`: none costs units and the documentation
marks none as destructive, so treat every one as a change: only through the
console workflow with its approval. Every update tool likewise.
`management-projects-delete` and every tool whose name ends in delete: **never**,
with or without approval. `management-projects` reads: pass the project's own
`project_id`; record no other project.

## Units of the values

- Money (`value`, `cpc`, `org_cost`, `paid_cost`, `traffic_value`) is in US
  cents: divide by 100.
- `traffic` and `visits` figures are estimates; `domain_rating` is the provider's
  own scale. `is_spam` is yes or no, not a score.

## Showing results

When a response's metadata names `render_with`, the connector's instructions ask
to call that render tool before showing the data to a person. That is about the
display only: recording a reading never depends on it.

## Dry run

The provider allows free demo queries for the targets `ahrefs.com`,
`wordcount.com`, `yep.com` and `firehose.com` (keywords: the same words without
the ending), at most 100 results. Use them to try a call; never store their data
in a project's run.

## Unattended scripts

A script uses the REST interface (`https://api.ahrefs.com/v3/<path>`, bearer key
from an environment variable), never the connector's endpoint.

| Tool | REST path |
|---|---|
| `subscription-info-limits-and-usage` | `subscription-info/limits-and-usage` |
| `batch-analysis` (POST) | `batch-analysis` |
| `site-explorer-referring-domains` | `site-explorer/refdomains` |
| other `site-explorer-<name>` | `site-explorer/<name>` |
| `keywords-explorer-<name>` | `keywords-explorer/<name>` |
| `serp-overview` | `serp-overview` |
| `site-audit-projects`, `site-audit-issues` | `site-audit/projects`, `site-audit/issues` |
| `brand-radar-*` (POST) | `brand-radar/<report>`, for example `cited-pages` |
| `management-projects-create` (POST) | `management/projects` |

Rank tracker, web analytics and bot analytics are REST groups of the same names;
take exact paths and parameters from the provider's API reference.
