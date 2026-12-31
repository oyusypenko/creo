---
id: MSR-02
title: Console exports truncate, drop a day or export missing as zero
class: measurement
modules: []
stages: [launch, growth, recovery]
needs: [search_performance]
check_kind: script
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

Totals from exported rows are lower than the console totals. A list of rows stops at
exactly 1,000. A preset date range shows one day fewer than expected. A metric reads
as zero where the console says it is not available.

## Check

1. Count the rows of every export or browser read. Exactly 1,000 rows means truncated:
   label the reading partial.
2. Take site totals from a read without the query dimension and compare them with the sum
   of query rows.
3. For a preset range, compare the days in the daily series with the days the range claims.
4. Trace every zero to its source: a real zero, or a "not available", empty cell or dash.
5. Every reading carries a value state (see the contract's port envelope); missing is not zero.

## Causes

1. Interface and export row limits.
2. Rare queries withheld from query-level data for privacy, so rows do not add up to the total.
3. Preset ranges that leave out the oldest day or an incomplete latest day.
4. Parsing code that turns text or blank cells into 0.

## Confirm

- Truncation: the row count is a round limit, and narrower filters return more distinct rows.
- Withheld queries: totals without the query dimension are higher than the query sum.
- Preset fault: an explicit date range gives a different day count than the preset.
- Parser fault: the raw export holds text where the stored value is 0.

## Handling

1. Read totals without the query dimension; use query rows only for lists and examples. (tracking change)
2. Use an API with paging, or narrower filters, when a full row set is needed. (tracking change)
3. Set explicit start and end dates, or add up the daily series yourself. (tracking change)
4. Store "not read" or "not available" as such, never as 0. (tracking change)
5. Label a partial list as partial wherever it is used, and do not build an exclusion or
   noindex list from it. (index policy)

## Do not

- Do not sum query rows into a total: withheld and truncated rows make the sum too low.

## Verdict

The check passes when exported totals match console totals for the same explicit range
and no stored zero came from a missing value. No control pages, no hold period.
Confounders: data still being processed for the latest days (see MSR-03).

## Evidence

- Seen on 2 of the reviewed sites.
- Search Analytics API reference (row limit and paging): https://developers.google.com/webmaster-tools/v1/searchanalytics/query
- Google on performance data filtering and limits: https://developers.google.com/search/blog/2022/10/performance-data-deep-dive
