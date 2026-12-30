---
id: CNT-04
title: Structured data does not match the visible page
class: content
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: script
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

JSON-LD states values, ratings, offers, authors or questions that a visitor cannot see. Rich
results are lost or a manual action for structured data may follow.

## Check

1. Parse all JSON-LD on a sample per family.
2. Compare names, prices, ratings, counts, dates, authors and question text with the visible
   text.
3. Flag aggregateRating or review without real ratings behind them.
4. Flag parse errors and placeholder values.

## Causes

- Markup is built from a different data source than the page body.
- A section was removed from the page and its markup stayed.
- Ratings or reviews were added to earn a rich result.
- Cached markup and cached content differ.

## Confirm

- Check which data source feeds each value.
- For ratings, find the stored reviews that support the number.
- Read the console's manual actions and rich result reports.

## Handling

1. Template: build markup from the same object that renders the visible content.
2. Template: remove ratings and reviews that have no real source.
3. Content: show on the page whatever the markup legitimately describes.
4. Owner action: request a review only if a manual action exists and the cause is fixed.

## Do not

- Add markup as a ranking or citation lever: it describes content and does not replace it.
- Mark up content hidden from visitors: it breaks the guidelines.

## Verdict

The number to move is mismatches in the sample, to zero (evidence level: check). Rich result
appearance is at the engine's discretion.

## Evidence

- https://developers.google.com/search/docs/appearance/structured-data/sd-policies
