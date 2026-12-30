---
id: IDX-05
title: Sitemap files fail, are slow or swing in size
class: indexation
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: script
seen_on: 3
status: active
last_verified: 2026-12-30
---

## Symptom

Sitemap files answer 5xx or time out, the console reports fetch errors, or the number of listed
URLs jumps or collapses between runs. Discovery and recrawl of the affected family slow down.

## Check

1. Fetch the sitemap index and every child; record status, response time and size.
2. Count loc entries per file and per family; check the protocol limits (50,000 URLs or 50 MB
   uncompressed per file).
3. Compare with family_counts listed values and with the previous run; flag a move above the
   contract's sitemap_move alarm.
4. Flag an empty file, and a file in the console that is no longer in the index.
5. Read console status per sitemap (sitemaps_status).

## Causes

- The file is generated on request from a slow or heavy query and times out.
- A build or cache ran while the data source was down or rate limited, and stored an empty or
  short file.
- A pagination cap lower than the page size silently truncates the list.
- A legitimate listing window or seasonal cycle changed how many records qualify.
- A code change altered the listing rule.

## Confirm

- Fetch twice and time both: slow only on the first fetch points to on-demand generation.
- Compare the file count with a direct database count through family_counts: a mismatch means
  truncation.
- Before calling a swing a fault, read the listing window and the same period in the source
  data.
- Compare the date of the move with deploy dates.

## Handling

1. Template: generate sitemaps from a daily snapshot, not on each request.
2. Template: fail the build or keep the previous file when the count drops below a floor.
3. Edge setting: cache sitemap files for a short time and never cache an error.
4. Template: split large files into an index with children.
5. Owner action: resubmit a changed index in the consoles, if approved.

## Do not

- Treat a seasonal swing as a fault before checking the listing window: the source may really
  hold fewer records.
- Resubmit repeatedly while the file still fails: the next fetch fails the same way.

## Verdict

The number to move is the share of sitemap files answering 200 quickly with a count matching
family_counts (evidence level: check). Console discovered counts follow after the next read.
Note listing windows and data imports as confounders.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap
- https://developers.google.com/search/docs/crawling-indexing/sitemaps/large-sitemaps
