---
id: IDX-03
title: Backend errors turn pages into noindex or errors
class: indexation
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: manual
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Indexed pages disappear without any policy change. Inspection shows noindex or an error status
on pages that are normally fine, with crawl dates that fall in an outage or a slow period of the
data backend.

## Check

1. Start the site locally with the project's local_up command.
2. Make the data backend fail or time out (stop it, or point the site at a closed port).
3. Fetch a sample of pages per family with the backend degraded.
4. Each must answer 503 (or serve a good cached copy). It must not answer 200 with noindex, 200
   with an empty body, or 404 or 410.
5. Read the error and not-found templates for robots directives.

## Causes

- A missing record and a failed lookup take the same code path, so an outage looks like "not
  found".
- The error boundary or fallback template sets noindex.
- The metadata function returns noindex when data is absent.
- A cache stores the degraded response and keeps serving it.

## Confirm

- Search the code for the not-found path and see what a thrown lookup error does.
- Compare the response headers and body under failure with a genuine missing record.
- Match crawl dates of affected URLs with server error logs.

## Handling

1. Template: separate "does not exist" (404 or 410) from "could not be read" (503 with
   Retry-After).
2. Template: remove noindex from every error and fallback template.
3. Edge setting: do not cache error responses; serve a stale good copy if the platform allows.
4. Template: add a test that renders each family with the backend failing.

## Do not

- Answer 200 with an error message: it can be indexed as an empty or soft-404 page.
- Request indexing for the lost pages before the error path is fixed: the next outage removes
  them again.

## Verdict

The number to move is the count of sampled pages that answer correctly under failure (evidence
level: check). Indexed totals recover only as pages are recrawled; hold before judging. Note
real deletions of records as a confounder.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/http-network-errors
- https://developers.google.com/search/docs/crawling-indexing/block-indexing
