---
id: TRU-06
title: Pages other sites link to lose the value of the link
class: trust
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [market_links]
check_kind: script
seen_on: 0
status: active
last_verified: 2027-01-01
---

## Symptom

A page that other sites link to redirects through several hops, fails, carries
noindex, names another canonical or is blocked by robots rules.

## Check

`market check` takes the most-linked pages of the reading, fetches each itself
(at most 50 a run) and reads robots.txt and the index policy. Rows are in
`lists/page-problems.json`. Dead targets the reading names as such are TRU-04.

## Causes

- Redirects added one on another.
- A template or robots rule that also covers pages with links.

## Confirm

- `site page <url>` and `site robots`; follow the redirects.

## Handling

1. Code: one permanent redirect to the live page, or remove the blocking rule,
   as a pull request.
2. A page excluded on purpose is IDX-12.

## Do not

- Open a page to the index only because it has links.
- Take the service's list as proof of a defect without the engine's fetch.

## Verdict

A second `market check` no longer reports the page.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/301-redirects
