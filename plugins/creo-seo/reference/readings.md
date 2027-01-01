# Readings: row shapes and summary columns

A reading is an envelope (PROJECT-CONTRACT.md section 5) whose `port` is the
capability name. It is stored as
`<runs_dir>/<run date>/readings/<capability>[.<variant>].json`. `rows` follow
`schemas/readings/<capability>.schema.json`. `summary` maps run-record columns
to value records; the run record is built from `summary` only.

A number that was not read is `null` with state `not_read`, never 0. A 7-day
column needs seven dates ending at the data date. Excluded days
(`<runs_dir>/excluded-days.json`, `data exclude-days`) are left out of the sum
and the value is then `estimated`.

## Rows and columns

| Capability | Row fields | Summary columns |
|---|---|---|
| `search_performance` | `breakdown` (date, page, query, branded, non_branded, hour), `date`, `hour`, `page`, `query`, `clicks`, `impressions`, `ctr`, `position` | `google_clicks_7d`, `google_impressions_7d`, `google_data_date` |
| `search_ai_performance` | `breakdown` (date, page), `date`, `page`, `clicks`, `impressions`, `ctr`; no other field is allowed | `google_ai_clicks_7d`, `google_ai_impressions_7d` |
| `index_totals` | `breakdown` (date, reason, sitemap, issue, crawl, url), `url`, `last_crawl`, `date`, `indexed`, `not_indexed`, `impressions`, `reason`, `pages`, `sitemap`, `name` | `google_indexed`, `google_manual_actions`, `google_security_issues` |
| `url_inspection` | `url`, `family`, `indexed`, `verdict`, `coverage_state`, `last_crawl`, `robots_txt_state`, `indexing_state`, `page_fetch_state`, `google_canonical`, `user_canonical`, `rich_results_verdict`, `rich_result_types`, `error` | `indexed_sample.<family>`: indexed share of the sample, 0 to 1, with `n` |
| `sitemaps_status` | `sitemap`, `last_submitted`, `last_downloaded`, `pending`, `errors`, `warnings`, `submitted`, `status` | none |
| `bing_performance` | `breakdown` (date, query, page), `date`, `query`, `page`, `clicks`, `impressions`, `ctr`, `position` | `bing_clicks_7d`, `bing_impressions_7d`, `bing_indexed`, `bing_data_date` |
| `bing_ai_performance` | `breakdown` (date, query, page), `date`, `query`, `page`, `citations`, `cited_pages`, `share` | `bing_ai_citations_7d` |
| `links` | `domain`, `links`, `linking_pages`, `target_pages` | `linking_domains` |
| `crawler_logs` | as the `crawler_summary` port: `bot`, `purpose`, `verification`, `status_class`, `hits` | none |
| `analytics` | `period`, `channel`, `sessions` (as the `outcomes` port) | `sessions_ai_7d`, `sessions_organic_7d` |
| `outcomes` | as the `outcomes` port: `period`, `channel`, `family`, `sessions`, one count per funnel step | `sessions_ai_7d`, `sessions_organic_7d`, `conversions_7d`, `conversions_ai_7d`, `conversions_organic_7d` |
| `assistant_usage` | as the `assistant_usage` port: `day`, `calls`, `errors`, `accounts`, `signups_after_connect` | `assistant_calls_7d`, `assistant_error_share` |
| `ai_panel` | owned by the prompt panel | owned by the prompt panel |
| `algorithm_updates` | `name`, `start`, `end` (null while open), `kind` (ranking, incident) | none |
| `edge_config` | one row: the edge record itself (`schemas/readings/edge_config.schema.json`) | none |
| `market_links` | `kind`: competitor, linking_domain, linked_page, broken_inbound, link_gap | none |
| `market_keywords` | `kind`: competitor, top_page, gap, ranked, competing_site | none |
| `market_ranks` | `kind`: tracked | none |
| `market_ai` | `kind`: assistant, competitor, cited_page (with `retrieved`), cited_domain, answer | none |
| `market_crawl` | `kind`: issue (up to ten `urls` of the site) | none |
| `market_serp` | `kind`: keyword, question, result, ai_source; the record names `target`, stored as `market_serp.<target>` | none |
| `market_usage` | one row: limits and use of the account | none |

## Notes per source

- Search Console API: `page` rows are top rows only and never add up to the
  totals. The branded and non-branded rows use the contract's
  `sources.search_performance.brand_terms`; filtered totals leave out
  anonymized queries, so the two parts add up to less than the whole.
- The generative-AI scope has no query and no position and returns no row for a
  day without impressions; the data date comes from the overall report.
- `conversions_*` counts the funnel's primary step. A suppressed or missing
  cell, or a channel without a row, gives `not_read`.
- Export files: exactly 1,000 rows means truncated; totals come from the daily
  series; a zero total is `not_read`.
- URL Inspection rich results: the verdict and detected types are null when
  the answer carries none. `families coverage` counts, per family, verdicts of
  `FAIL` among URLs with a verdict (sampled, with n).
- Links: rows are the top linking sites table (a browser record may name the
  column `site`). The table is capped, so `linking_domains` comes only from
  the console's total; an export without one leaves it `not_read`.
- Page indexing drill-down exports: each listed URL is a `breakdown: url` row.
  The reason comes from a header line or metadata table, else the sheet name,
  else the file name (`index_totals*<reason>*`); otherwise it is null with a
  caveat.
- Columns of a reading left out of `summary` are reported by the run record as
  not read.

## Edge configuration

`data ingest edge_config --file record.json` takes the record of
`console-recipes/edge-config.md`, not a browser-read record, for access `mcp`,
`browser` or `export`. The single row is the record; `source` and `access` are
the envelope's. A section left out of the record was not read and makes the
status `partial`; a record with no section is `unavailable`. Unknown fields are
kept, named in the caveats and not judged. `audit run` checks the reading of the
same run date and writes `checks/edge.json`; without a reading its result is
`not_read`.

## Market data

`data ingest market_<x> --file record.json` takes the market record
(`schemas/market-record.schema.json`, rows and totals in
`schemas/readings/market_<x>.schema.json`; the provider's recipe explains it),
for access `mcp`, `export` or `browser`. The reading is stamped
`basis: "estimate"` and has no summary column, so it never reaches the run
record, a verdict, a gate, a panel figure or an alarm. Refused with exit 1, and
nothing stored: a scope or own URL outside the site hosts, a competitor not in
`[market].competitors`, an unknown field, an e-mail address. A total left out
was not read. Lists longer than `market.rows_per_list` are cut and marked
partial. A `competing_site` row (a host and the searches shared) is the one row
about a site not named yet: a suggestion for the owner. Totals `linked_pages`
and `cited_pages` of 0 say the list was read and is empty; `includes_retrieved`
says the AI counts also hold answers that only retrieved a page. Crawler visits
from a connector are `crawler_logs`, a browser-read record: measured, not an
estimate. `market_usage` has its own record
(`schemas/market-usage-record.schema.json`, with `key_expiry_date`) and replaces the day's earlier one.
Optional: `frozen` and `rivals` on tracked rows, `url` (the page a link points to) on linking domain
rows, `health_score`, `page_cap` and `cap_hit` in the crawl totals. Hosts of `result`, `ai_source`,
`cited_domain` and `competing_site` rows are public search results and need not be named competitors.

## Full lists from a connected service (variants `queries` and `daily`)

`search_performance.queries` holds `breakdown: query` rows of 90 days and
`search_performance.daily` holds `breakdown: date` rows of 112 days, from a search
console connected to a data service or read by hand. `research query-map` uses the
stored reading with the most queries when there is no export file. `analyze loss`
sums the daily rows, so it can leave excluded days out.

## Page tables for a 28-day comparison (variants `last28` and `prev28`)

A console or export reading has no daily rows per page. For a comparison, save
two page tables of one capability: `data ingest <capability> --variant last28`
(the last 28 days ending at the data date) and `--variant prev28` (the 28 days
before). Each record states its `date_range` and has `breakdown: page` rows
without dates. `analyze ai-reads` and `analyze exposure` compare them only when
both ranges are 28 whole days, adjacent and free of excluded days; otherwise,
or with one of the two, the comparison is `not_read` with the reason.
