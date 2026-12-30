---
id: IDX-08
title: Rate-limited build ships empty or 404 pages
class: indexation
modules: [programmatic]
stages: [launch, growth, recovery]
needs: []
check_kind: script
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Shortly after a deploy, some pages of a family answer 404 or render a shell with almost no text.
The build reported success. Others of the same family are fine.

## Check

1. After each deploy, draw a sample from every family, taken from the sitemap.
2. Fetch each page and record status and main-text word count.
3. Flag non-200 answers, and word counts far below the family's usual range from the previous
   run.
4. Search the build log for rate-limit answers, timeouts and caught fetch errors.

## Causes

- Static generation calls an API or database that rate limits, and the failure is rendered as
  "not found" or empty data.
- Build concurrency is higher than the data source allows.
- A retry is missing or gives up without failing the build.
- The empty result is cached and served until the next revalidation.

## Confirm

- Request a failed page again after revalidation or with a cache bypass: recovery points to a
  build-time fault.
- Match failed paths with the build log.
- If the same pages fail at every build, the data itself may be missing.

## Handling

1. Template: make any fetch failure fail the build; never map it to not-found or empty.
2. Template: add retry with backoff and lower build concurrency.
3. Template: enforce a minimum word count and URL count before release.
4. Owner action: redeploy or purge to replace the bad pages.

## Do not

- Trust a green build: it does not show what was rendered.
- Request indexing for the affected URLs while they are still empty.

## Verdict

The number to move is failing pages in the post-deploy sample, to zero (evidence level: check),
on the next deploys. Check the coverage report later for 404 or soft-404 entries from the bad
window.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/http-network-errors
