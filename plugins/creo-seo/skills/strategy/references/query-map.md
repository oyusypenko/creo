# Query map and opportunity

`engine` = `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py"`. How the map is
built and read: `${CLAUDE_PLUGIN_ROOT}/reference/research/query-map.md`.

## Query map

1. `engine research query-map` (API access pulls 90 days; otherwise it reads an
   export in the run folder, else the fullest stored query list, and its exit 3 message says what to export and
   where). Use `--exclude` only for noise the local rules name.
2. Read `lists/query-map.json`: priorities, queries by landing page,
   `competing` (a candidate to look at, not a proven problem), `no_click_pages`.
3. No brand terms in the contract: "brand split not available". Do not guess.
4. Intent labels and clusters you add are labelled inferred.

## Market data estimates

When a run holds `lists/keyword-gap.json` (from `engine market check`), the
query map carries it under `market_gap` and marks matching queries with
`volume_estimate` and `difficulty_estimate`. They rank nothing: priority and
opportunity come from the site's own numbers. `lists/tracked-searches.json` shows
the tracked searches without a position: candidates for target searches.

## Opportunity

Run `research query-map` first: when this run holds `lists/query-map.json`,
`analyze opportunity` takes from it a page's missing position and, where too few
pages rank at the target, the median click-through rate. Impressions and clicks
still come from stored `search_performance` readings. Store one first: `engine data pull search_performance`, or in
a browser a record with page rows (position, clicks, impressions) and
`engine data ingest search_performance --file <record.json> --variant last28`.
Without it the list reads `not_read`.

Write the inputs file outside the repository:

```json
{"target_position": <position to reach>, "customer_value": <number from source>,
 "paying_step": "<funnel step id>", "effort_days": <days>,
 "families": {"<family id>": {"effort_days": <days>}},
 "pages": {"<page URL>": {"confidence": 0.5, "icp_fit": 1}}}
```

- `customer_value` is a business fact: facts file, product context or the
  person's answer. Otherwise leave it out; the items then read "cannot rank:
  customer value", which is the honest result.
- `target_position`, `effort_days`, `confidence`, `icp_fit` are planning
  assumptions. State each and who chose it.
- `paying_step` defaults to a step named `paid`, when the funnel has one.

Report the ranked items with their inputs, the "cannot rank" items with the
missing numbers, and the caveats the command prints. The result is monthly and
estimated; it uses the site's own click-through rates and no external curve.
