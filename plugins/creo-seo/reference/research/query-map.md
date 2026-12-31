# Query map: how it is built and read

Command: `research query-map [--from D --to D] [--min-impressions N]
[--exclude REGEX] [--file F]`. It reads only. It writes two files in the run
folder:

- `lists/query-map.raw.json`: the rows as they arrived.
- `lists/query-map.json`: the filtered map (an envelope, port `query_map`).

## Where the rows come from

| `sources.search_performance.access` | Input |
|---|---|
| `api` | Query by page, and page totals, for 90 days ending 3 days ago |
| `csv` | `search_performance*.csv` or `.zip` in the run folder or its `exports/` |
| `browser`, `mcp` | The same files; without one the command exits 3 and says what to export |

The console's own export has a Queries table and a Pages table and no table
that joins them. With it the map has no landing pages and no competing pages,
and says so. A csv with query, page, clicks, impressions and position columns
gives the full map. A table of exactly 1,000 rows is flagged as truncated: an
absent query or page may still have data.

## Filtering

- A `#fragment` is the same page. Rows are summed; position is weighted by
  impressions.
- `--min-impressions` (default 10) applies to each query and page pair, and to
  the page list.
- `--exclude` drops queries that match a regular expression. Site-specific
  noise patterns belong to the project's own rules, not to the engine.

## Priority

First match wins.

| Priority | Rule |
|---|---|
| P0 | Family with `conversion_page = true`, and 50 or more impressions or position 20 or better |
| P1 | 100 or more impressions at position 4 to 30 |
| P2 | Any other declared family with 30 or more impressions |
| P3 | Everything else |

Inside one priority the order is impressions divided by position. These are
working thresholds chosen for a 90-day window, not a published standard. A
shorter export gives lower priorities.

## Reading it

- `rows`: query, page, family, branded, impressions, clicks, position, priority.
- `groups`: queries per landing page, by family. `family: null` matched none.
- `brand_split`: a query is branded when it contains one of
  `sources.search_performance.brand_terms`. Without terms it reads "brand split
  not available"; do not guess the brand.
- `competing`: one query with two or more landing pages. This is a candidate to
  check, not proof of a problem: look at the pages before changing anything.
- `no_click_pages`: pages with impressions and no clicks. Check position first;
  no click on a far position is expected.
- `null` instead of a list means it could not be worked out. It is not zero.

The map holds no intent labels and no topic clusters. If the strategy needs
them, the agent adds them and labels them as inferred.

## Used by the opportunity ranking

`analyze opportunity` reads `lists/query-map.json` of its run folder for page
positions and CTR by query and page where the page readings cannot give them
(`../diagnose-procedures.md`, section 5). Build the map first, in the same run.

## Companions

- `research trends [--weeks 12]`: complete Monday to Sunday weeks from stored
  readings and the run record, with each family's normal weekly swing. Family
  figures are sums of reported page rows, so they are estimates.
- `research vitals URL... [--strategy mobile|desktop]`: field data for LCP, INP
  and CLS. Needs `sources.web_vitals.key_env`, the name of the variable that
  holds a Chrome UX Report API key.
