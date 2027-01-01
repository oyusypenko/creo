---
id: TRU-07
title: A page family has no presence in search, links or AI answers
class: trust
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [market_links]
check_kind: script
seen_on: 0
status: active
last_verified: 2027-01-01
---

## Symptom

The sitemaps list many pages of a family and the data service shows none of
them ranked, linked or cited.

## Check

`market families` prints per family: listed (sitemaps), indexed (console
sample), searches ranked, linking domains and AI-cited pages (service). The
finding needs 10 listed pages and all three service columns at zero.

## Causes

- Pages too thin or too alike to be chosen.
- No internal path from pages that have visibility.
- A young family, or a service that has not crawled it.

## Confirm

- `families coverage` for the indexed share; `site crawl` for the internal links.

## Handling

1. Read the indexed share first (IDX-01).
2. Content and internal links, from the plan's queue; one change per run.

## Do not

- Treat an estimate of zero as proof that nobody visits.
- Remove the family on this finding alone.

## Verdict

A later reading shows the family ranked, linked or cited.

## Evidence

- https://developers.google.com/search/docs/fundamentals/creating-helpful-content
