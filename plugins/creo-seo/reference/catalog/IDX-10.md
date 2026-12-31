---
id: IDX-10
title: Sitemap lastmod is uniform or moves without a change
class: indexation
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: script
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

Every URL has the same lastmod, or lastmod advances at every build although page content is the
same. Real changes are no longer picked up faster than anything else.

## Check

1. Read lastmod values from all sitemap files and look at their distribution per file.
2. Flag one value on most URLs, values equal to the generation time, and dates in the future.
3. Compare two runs: for a sample, hash the main text and see whether lastmod moved without a
   change or the reverse.
4. Where content lives in files, compare with version control dates; otherwise use changed_urls.

## Causes

- lastmod is set to the current time or the build date.
- A hard-coded constant is used.
- It follows a database row timestamp that bulk jobs touch without visible change.
- A shallow checkout makes every file date the same.

## Confirm

- Read the sitemap code for the source of the value.
- Check whether a nightly job updates the timestamp column.
- Check the history depth of the build checkout.

## Handling

1. Template: derive lastmod from the last change of visible content, one source for sitemap,
   structured data and the visible date.
2. Template: omit lastmod where no true value exists.
3. Template: in builds, fetch full history if dates come from version control.

## Do not

- Bump dates to look fresh: engines stop trusting lastmod that is not accurate, and readers are
  misinformed.
- Ping unchanged URLs: pings are for changes.

## Verdict

The number to move is the share of sampled URLs whose lastmod matches a real content change
(evidence level: check). Crawl effects are slow and hard to attribute; do not claim ranking
gains.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap
- https://developers.google.com/search/docs/appearance/publication-dates
