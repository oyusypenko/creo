---
id: MSR-03
title: Console data lags by several days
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

The latest days look like a sharp fall. Two runs report different numbers for the same
dates. A change is credited with an effect before its days are complete.

## Check

1. For every reading, store the data-through date next to the run date.
2. Find the last complete day in the daily series of each source.
3. End every comparison window on that day, and give both windows the same length.
4. Fail the reading if a window includes a day after the data-through date.
5. Record the lag per source; each console and report has its own.

## Causes

1. Search consoles process data some days behind real time.
2. Different reports of one console have different lags.
3. Fresh or preliminary data that is revised later.
4. The run records today's date in place of the date the data covers.

## Confirm

- Lag: the low days are the newest ones, and they rise on a later read.
- Real fall: the drop is inside complete days, and analytics or crawler logs show it too.

## Handling

1. Write the data date in the run record and in the report. (tracking change)
2. Compare only complete days, in windows of equal length. (tracking change)
3. Date a change from the day it went live, and judge it only when the data-through date
   has passed the grading date. (tracking change)
4. Recheck the most recent week on the next run and correct the record if the source revised it. (tracking change)

## Do not

The seed list records none. In line with the engine's rules:
- Do not raise an alarm from incomplete days: they are not yet measured.
- Do not fill a missing day with zero or with an estimate.

## Verdict

The check passes when every stored reading has a data-through date and no window crosses it.
No control pages, no hold period.
Confounders: weekday patterns; use whole weeks where possible.

## Evidence

- Seen on 2 of the reviewed sites.
- Search Analytics API reference (date range and data state): https://developers.google.com/webmaster-tools/v1/searchanalytics/query
- Google on performance data: https://developers.google.com/search/blog/2022/10/performance-data-deep-dive
