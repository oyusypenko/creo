---
id: CRW-05
title: A secondary crawled host answers 401 or 5xx at volume
class: crawl
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [crawler_logs]
check_kind: port
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Crawl statistics show many 401, 403 or 5xx responses on a host other than the main site, such as
an API or asset host. Crawl of pages that depend on it may render incompletely.

## Check

1. Read crawl statistics by host and response code (console crawl stats, or crawler_logs).
2. Compute the share of error responses per host and compare with the contract's
   crawler_5xx_share alarm.
3. Fetch sample failing URLs without credentials.
4. See whether public pages load those URLs to render content.

## Causes

- Client code calls an authenticated API during rendering, so a crawler gets 401.
- A JSON or internal endpoint is discoverable from page markup and is crawled.
- The host is overloaded or rate limits crawlers.
- An asset host fails after a release removes old files.

## Confirm

- Find which page triggers the request and whether main content depends on it.
- Separate URLs needed for rendering from URLs that should never be fetched.
- Match 5xx times with deploys and load.

## Handling

1. Template: render public content on the server so crawlers need no authenticated calls.
2. Template: stop exposing internal URLs as links or in markup.
3. Edge setting: disallow non-content API paths in that host's own robots.txt, keeping what
   rendering needs. Blocking the whole host is right when public pages carry their main content
   and links in the served HTML: check raw HTML of one page per family first (CRW-06).
4. Edge setting: keep previous asset versions available after a release.

## Do not

- Change only the main host's robots.txt: each host has its own.
- Disallow endpoints that rendering depends on: the page renders without its content.

## Verdict

The number to move is the error share on that host, below the alarm threshold. Crawl stats lag;
hold before judging. Note outages and scanners that hit protected endpoints by design.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/http-network-errors
- https://developers.google.com/search/docs/crawling-indexing/robots/robots_txt
