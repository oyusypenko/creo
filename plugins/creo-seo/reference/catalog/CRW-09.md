---
id: CRW-09
title: The data service's crawler cannot reach the site
class: crawl
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [market_crawl]
check_kind: script
seen_on: 0
status: active
last_verified: 2026-12-31
---

## Symptom

The service's site crawl reports that it could not reach the site, for example
an HTTP 403 on the home page.

## Check

`market check` reads `reached` and `http_status` of `market_crawl`.

## Causes

- A bot rule or challenge at the edge refuses the crawler.
- The server blocks its address range.
- The site was down during the crawl.

## Confirm

- Read the edge configuration record and the server logs for the crawler.

## Handling

1. Decision for the owner: let the crawler through at the edge, or do without
   the service's crawl. The engine describes the setting and changes nothing.
   Links, tracked searches and a connected search console work without it.

## Do not

- Change the edge, the user agent or the crawl speed to get around the refusal.

## Verdict

The next crawl reaches the site, or the owner records that it stays refused.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/verifying-googlebot
