---
id: TRU-04
title: Inbound links point to pages that do not answer
class: trust
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [market_links]
check_kind: script
seen_on: 0
status: active
last_verified: 2026-12-31
---

## Symptom

Other sites link to addresses of the site that answer 404 or 410.

## Check

`market check` fetches every target of the reading itself (at most 50 a run) and
keeps only those that answer 404 or 410. The list is `lists/broken-inbound.json`.

## Causes

- A page moved or was renamed without a redirect.
- A mistyped link on the other site.

## Confirm

- Fetch the target again and look for the page under its new address.

## Handling

1. Code: a permanent redirect to the closest live page, as a pull request.
2. Where no page is close, leave it: the status is correct.

## Do not

- Redirect every missing address to the home page.
- Trust the service's status without the engine's own fetch.

## Verdict

The target answers 301 to a live page on a second fetch.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/301-redirects
