---
id: MSR-01
title: Scraper queries inflate impressions
class: measurement
modules: []
stages: [growth, recovery]
needs: [search_performance]
check_kind: script
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

Impressions jump on one or a few days while clicks stay flat or near zero.
Click-through rate falls and average position may move at the same time.
The queries look mechanical: search operators, exact URL or site restrictions,
long strings of one shape, or many variants that differ by one token.

## Check

1. Read `search_performance` by date for at least 28 days, totals without the query dimension.
2. Flag a day whose impressions are far above the trailing median while clicks are not.
3. For each flagged day, read the query rows and count operator-style queries and
   zero-click queries with one shared shape.
4. Check `algorithm_updates`, deploys and new indexed pages for the same dates.
5. A flagged day with near-zero clicks and operator-style queries goes on the excluded-days list.

## Causes

1. Automated tools or scrapers running searches against the site.
2. Rank checkers, including ones the team or a vendor runs.
3. A real new exposure with a weak snippet (not this entry; see Confirm).

## Confirm

- Scraper traffic: queries share a mechanical shape, clicks stay at zero, and the rise
  is not matched by indexed count, analytics sessions or crawler hits.
- Real new exposure: queries read like people, many different pages gain, and some clicks follow.
- Own tooling: the dates match a scheduled job or a vendor run.

## Handling

1. Keep an excluded-days list with the date and the reason, in the project files. (tracking change)
2. Compute baselines, trends and verdicts with those days left out, and say so in the report. (tracking change)
3. Name the machine traffic in the report instead of counting it. (tracking change)
4. If the team's own tool is the source, stop or reschedule it. (owner action)

## Do not

- Do not report the spike as growth: the impressions were not seen by people who might click.
- Do not use the spike as a baseline: every later week would read as a loss.
- Do not rewrite titles or snippets to raise the click-through rate on these queries: no searcher reads them.

## Verdict

Not a change to judge. The number that should become stable is the weekly impression total
with excluded days removed. No control pages. No hold period.
Confounders: core updates, seasonal demand, newly indexed pages.

## Evidence

- Seen on 2 of the reviewed sites.
- Search Console performance report help: https://support.google.com/webmasters/answer/7576553?hl=en
