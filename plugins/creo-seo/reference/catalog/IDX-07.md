---
id: IDX-07
title: Facet or parameter URLs form a crawl trap
class: indexation
modules: []
stages: [launch, growth, recovery]
needs: [crawler_summary]
check_kind: port
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

A large share of crawler hits goes to filter, sort, search or parameter URLs, while content
pages are crawled rarely. Coverage reports show many parameter URLs as duplicate, noindex or
discovered and not indexed.

## Check

1. Read crawler hits by path pattern and bot (crawler_logs or crawler_summary).
2. Group URLs by path with parameter names, ignoring values; compute each group's share of hits.
3. Flag groups with many distinct URLs that are not in the sitemap or intended for the index.
4. Parse robots.txt per named group and test sample URLs of each flagged group for every
   crawler.

## Causes

- Filter and sort controls are plain links, so every combination is discoverable.
- Parameters add up without limit, including calendars and paging past the end.
- A disallow exists only in the general group and named groups ignore it (see CRW-03).
- External links or old sitemaps still point at parameter URLs.

## Confirm

- Follow the links on a listing page and count how many new parameter URLs one step creates.
- Test the flagged URL against the group each bot actually obeys.
- Check whether empty result sets answer 200 instead of 404.

## Handling

1. Template: stop linking crawlable URLs for combinations that should not be crawled.
2. Index policy: disallow the parameter patterns in robots.txt, repeated in every named group,
   after any pages that must be dropped have been recrawled with noindex.
3. Template: answer 404 for impossible or empty combinations.
4. Template: keep a canonical to the unfiltered page where the filtered one stays crawlable.

## Do not

- Add noindex to save crawl: the page must still be fetched to read it.
- Disallow and noindex at once: the noindex is never seen.
- Block the parameters that paginate to real content: pages behind them stop being discovered.

## Verdict

The number to move is the share of crawler hits on flagged patterns, down, and hits on content
families, up. Hold several weeks. Note bot spikes unrelated to the change and log sampling.

## Evidence

-
  https://developers.google.com/search/docs/crawling-indexing/crawling-managing-faceted-navigation
- https://developers.google.com/search/docs/crawling-indexing/robots/robots_txt
- https://www.rfc-editor.org/rfc/rfc9309
