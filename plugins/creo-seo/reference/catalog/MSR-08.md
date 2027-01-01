---
id: MSR-08
title: Target searches of the plan are not tracked
class: measurement
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [market_ranks]
check_kind: script
seen_on: 0
status: active
last_verified: 2026-12-31
---

## Symptom

A target search of the operating plan has no tracked position: it is not tracked,
or tracked with none.

## Check

`market check` compares the list under "Target searches" of the plan file with
the `market_ranks` rows.

## Causes

- The plan changed and the service was not updated.
- The site does not rank for the search within the depth the service reads.

## Confirm

- Look the search up in the console's query report.

## Handling

1. Add the missing searches in the service (`market.keywords.track`, under
   approval).
2. A search with no position is a gap to plan content for, not a fault. All
   tracked searches are in `lists/tracked-searches.json`, also when the plan
   names no target searches yet.

## Do not

- Treat a tracked position as the average position the console measures.

## Verdict

Every target search has a tracked row.

## Evidence

- https://support.google.com/webmasters/answer/7576553
