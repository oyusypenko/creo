---
id: PRV-02
title: Withdrawn or unavailable records answer with the wrong status
class: privacy
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [index_policy]
check_kind: port
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Removed records still answer 200 with their content or an empty shell, or a temporary outage
answers 404 so that good pages are dropped.

## Check

1. Get examples of withdrawn records from index_policy (intended gone) or from the project's
   fixtures.
2. Fetch them: expect 410 (or 404) and no record content.
3. Simulate an outage locally and fetch live records: expect 503 with Retry-After.
4. Check withdrawn URLs are absent from sitemaps and internal links.

## Causes

- The route shows a "not available" message with status 200.
- Lookup errors and missing records share one path.
- Cached copies of withdrawn records are still served.
- The framework sends 200 before the lookup finishes.

## Confirm

- Compare the status for a random id, a withdrawn id and a live id during an outage.
- Fetch with a cache bypass to see whether only the cached copy is wrong.
- Check response headers for streaming that starts early.

## Handling

1. Template: gone is 410, unknown is 404, outage is 503 with a retry hint.
2. Index policy: drop gone URLs from sitemaps and links.
3. Edge setting: purge cached copies of withdrawn records.
4. Owner action: for urgent removal of personal data, use the console removal tool.

## Do not

- Redirect every gone record to the home page: it reads as a soft 404 and hides the removal.
- Disallow the URL in robots.txt: the crawler then never sees the 410.

## Verdict

The number to move is sampled URLs with the correct status, to all (evidence level: check).
Index entries disappear after recrawl. Note records that are restored.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/http-network-errors
