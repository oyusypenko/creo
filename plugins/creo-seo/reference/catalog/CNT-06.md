---
id: CNT-06
title: Year-stamped titles and dates decay
class: content
modules: []
stages: [launch, growth, recovery]
needs: []
check_kind: script
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Titles or headings name a past year, or a current year on a page not revised for a long time.
Visible dates, structured data dates and sitemap dates disagree. Impressions on year queries
fall.

## Check

1. Find year tokens in titles, headings and descriptions of sampled pages, ignoring copyright
   lines and date fields.
2. Read each page's real last modification from content history or changed_urls.
3. Flag a past year, or the current year on a page with an old modification date.
4. Compare the visible date, dateModified and sitemap lastmod.

## Causes

- Years are typed into copy with no update routine.
- A template inserts the current year automatically without a review.
- Dates come from different sources per surface.
- The page was never meant to be yearly.

## Confirm

- Check whether the queries the page serves carry a year.
- Check history for real content changes since the year was added.
- Read where each date value comes from.

## Handling

1. Content: keep a year only where searchers include it; otherwise remove it from title and
   heading.
2. Content: where kept, re-verify the facts, then update the year.
3. Template: feed visible date, structured data and lastmod from one value.
4. Content: schedule the yearly review.

## Do not

- Change the year without reviewing the content: the title then makes a false promise.
- Insert the current year by template on every page for the same reason.

## Verdict

The number to move is flagged pages, to zero (check), then clicks on the affected pages over the
hold period. Note year-turn seasonality, which shifts demand on its own.

## Evidence

- https://developers.google.com/search/docs/appearance/publication-dates
- https://developers.google.com/search/docs/appearance/title-link
