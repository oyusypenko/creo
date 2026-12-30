---
id: IDX-04
title: Pages with demand are missing from sitemaps and hubs
class: indexation
modules: []
stages: [launch, growth, recovery]
needs: [search_performance]
check_kind: script
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Pages that get clicks or impressions are listed in no sitemap and are linked from no crawlable
page. They rank on old discovery and can fade or stay stale.

## Check

1. Read pages with clicks or impressions for a recent window (search_performance, by page;
   prefer a full export over a truncated console table).
2. Fetch the sitemap index and every child and collect all URLs.
3. Crawl the site's hubs and a sample of pages per family and collect internal link targets.
4. Report URLs with demand that are in neither set, with their status, robots state and
   canonical.

## Causes

- The sitemap query has a narrower filter than the page's own index rule (age, status, language,
  size floor).
- Hubs show only the first page of results, or load further items with a script and no link.
- A new route or locale was added without its sitemap entry.
- Old URLs still receive demand and now redirect; these are not missing pages.

## Confirm

- Fetch each reported URL: a redirect, 404 or noindex explains the absence and belongs to
  another check.
- For a 200 indexable self-canonical page, find which sitemap filter excludes it.
- If it is in no hub, follow the path from the home page and see where the chain ends.

## Handling

1. Index policy: let search demand keep a page listed even when a value floor or age window
   would drop it.
2. Template: add the missing family or locale to the sitemap.
3. Template: add plain anchor links from indexed hubs and related-item blocks, with pagination
   that has real URLs.

## Do not

- List every URL ever seen with demand: redirected and removed URLs must not be in a sitemap.
- Take the absence from a capped export as proof a page has no demand: exports can be truncated.

## Verdict

The number to move is the count of demand pages that are unlisted and unlinked, to zero
(evidence level: check), then their impressions. Hold the family's hold_weeks. Note seasonal
demand and update roll-outs.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/links-crawlable
- https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap
