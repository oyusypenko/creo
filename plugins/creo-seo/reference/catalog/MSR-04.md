---
id: MSR-04
title: An update, seasonal window or deploy coincides with a change
class: measurement
modules: []
stages: [launch, growth, recovery]
needs: [search_performance, algorithm_updates]
check_kind: script
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

A number moves around the date of a change, and the same date also has a core or spam
update, a seasonal rise or fall in listed items or demand, or a release of the site.

## Check

1. Read `algorithm_updates` and keep start and end dates of each update.
2. Collect deploy dates and the changes ledger entries for the same period.
3. Record known seasonal windows of the site's listings or demand in the local rules file.
4. Annotate every series with these events.
5. Mark a verdict "confounded" when an event overlaps either comparison window.
6. Judge a change no earlier than one week after an update has ended.

## Causes

1. Ranking system updates rolling out over days or weeks.
2. Seasonal supply or demand, including expiring items that leave sitemaps.
3. A deploy that changed templates, robots rules or performance.
4. The change under test itself.

## Confirm

- Update: families you did not change moved in the same direction on the same days.
- Season: the same window one year earlier, or the source listing counts, shows the same shape.
- Deploy: the move starts on the release date and the served pages differ before and after.
- The change: only the changed pages moved, and untouched pages of the family held.

## Handling

1. Annotate updates, deploys and changes in the run record. (tracking change)
2. Keep control pages of the same family where a change is rolled out in stages. (template)
3. Start no new change on a family while an update is rolling out. (owner action)
4. If a deploy caused the loss, name the rollback for the owner. (owner action)

## Do not

The seed list records none. In line with the engine's rules:
- Do not call a change worked or worse from a window that an update overlaps without saying so.
- Do not react to a partial update with a fix: the positions are still moving.

## Verdict

The number the change named, compared over equal windows outside update dates.
Control: untouched pages of the same family. Hold: at least the family's hold period,
and one week after an update ends.
Confounders: updates, season, deploys, excluded scraper days.

## Evidence

- Seen on 2 of the reviewed sites.
- Google Search Status Dashboard: https://status.search.google.com/
- Google core updates guidance: https://developers.google.com/search/docs/appearance/core-updates
