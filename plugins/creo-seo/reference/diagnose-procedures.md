# Diagnose procedures

Each procedure names the command that computes it. Commands run as
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" analyze <list>` and write
`<run folder>/lists/<list>.json`. A value shown as not_read stays not read in
the report; it is never treated as zero or as "fine".

## 1. The two AI reads (`analyze ai-reads`)

1. Needs `search_ai_performance`, with 56 days stored for the comparison.
2. Gaining and losing: last 28 days against the 28 before, by page family, then
   the pages that moved most. Family figures are sums of page rows (estimated).
3. Shown and not clicked: pages at or above `ai_zero_click_min_impressions`
   with no click.
4. Both are lists to read against each page's purpose. Neither is an alarm.
5. The source has no query and no position. Do not infer either.

## 2. The too-early rule (`analyze loss`, field `too_early`; `changes grade`)

1. A change is not judged before its `grade_on` date.
2. A family with an open change is held until `hold_until`; do not read its
   movement as the result yet, and open no second change on it.
3. A verdict waits at least 7 days after a ranking update has ended.
4. A window ends at the source's data date, never at today.
5. Grade with `changes grade`; it refuses an early verdict.

## 3. The six-step loss check (`analyze loss [--since YYYY-MM-DD]`)

Before the steps:

1. Pull `algorithm_updates` (`data pull algorithm_updates`). Store annotations
   as `panel/annotations.json` where the statistics endpoint serves them.
2. Is the drop real: check each source's `lag_days`, the excluded days, the
   `too_early` list, and whether the move exceeds the weekly swing.
3. Which lost: read `sources` and `families`.

The steps, in order:

1. Fetchable (fetch loss): inspection fetch state, live checks, 5xx in crawler
   logs, site check findings.
2. Allowed (permission loss): robots and noindex state, site check findings.
3. Crawled (crawl loss): discovered-not-crawled, sitemap errors.
4. Kept (quality loss): sampled index share and index totals over the run
   record, crawled-not-indexed, content findings.
5. Shown: impressions by source and family.
6. Clicked: clicks by source and family.

Reading the result:

1. `needs a console read` means no script had data for the step. Read it with
   the console recipe before ruling the step out.
2. `no_loss_seen` covers only the evidence listed, which for steps 1 to 3 may
   be a sample.
3. Index reasons appear under `observations`; a standing count is not a loss,
   compare it with the earlier reading.
4. Place the drop on the `timeline` (updates, changes, deploys, excluded days).
   A shared date is not yet a cause.
5. Check the catalog entry named by a step before proposing a handling.

## 4. Converting pages with little AI exposure (`analyze converting-pages`)

1. Needs `outcomes` and at least one AI exposure source.
2. Exposure is three separate columns (`analyze exposure`); never add them.
3. The list is inferred. A candidate enters the queue only after the prompt
   panel or the loss check shows a cause.

## 5. Opportunity (`analyze opportunity --inputs FILE`)

1. Supply `target_position` and `customer_value`; optionally `paying_step`,
   `confidence`, `icp_fit`, `effort_days`, per item set, family or page.
2. An item with a missing number reads `cannot rank: <number>`.
3. Every figure is estimated. State its inputs with it.
4. Run `research query-map` first, in the same run. When `lists/query-map.json`
   exists, the ranking takes from its query and page rows the position of a page
   the readings give none for, and the median CTR at a target position when
   fewer than three pages rank there; each item lists its top queries. Query
   rows leave out anonymized queries. A stored `search_performance` reading is
   still needed. Without the map only page readings are used.

## 6. Queue scoring (`analyze queue --file FILE`)

1. Each candidate: `family`, `kind`, `evidence`, `direction`, `effort_days`;
   optionally `catalog_id`, `needs`, `opportunity`, `confidence`, `icp_fit`,
   `addresses`, `statement`, `page`.
2. Not eligible: held family; catalog id ruled out in the local rules or
   disabled; undeclared capability; open alarm not addressed; stop condition.
3. Order: opportunity x confidence x ICP fit / effort days. Items without the
   numbers follow, in the order given.
4. Then `weekly gate` decides whether a change may be opened at all.

## 7. Stop condition in stage recovery (`analyze queue`, `stop_condition`)

1. Take the last two ranking updates that ended at least 7 days ago.
2. For each, compare the last weekly row before it started with the first row
   whose data date is 7 days or more after it ended.
3. Movement is a rise in Google clicks or impressions above the weekly swing
   (else `verdict_min_effect`).
4. Both without movement: `met`. Propose no change and return the decision to
   the owner.
5. A missing week gives `unknown`; say so and ask for the reading.
