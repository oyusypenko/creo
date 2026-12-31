---
id: CRW-02
title: CDN-managed robots.txt replaces the site file
class: crawl
modules: [edge]
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: script
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

The robots.txt served on the live host differs from the file in the repository: extra groups,
added disallows, or the site's rules and sitemap line are gone.

## Check

1. Get the repository's robots.txt, or render it from the local build.
2. Fetch robots.txt from every host listed in the contract.
3. Compare group by group, ignoring comments and whitespace.
4. Report added, removed and changed rules and missing sitemap lines.

## Causes

- A CDN feature that manages robots.txt or AI crawler directives prepends or replaces content.
- An edge worker or proxy serves its own file for the path.
- A cached copy of an old version is still served.
- A different environment's file was deployed.

## Confirm

- Fetch with a cache-busting parameter and compare: a difference means cache.
- Fetch the origin directly if possible: origin correct and edge different means a CDN setting.
- Markers or comments in the served file often name the feature that added them.

## Handling

1. Edge setting: turn off the managed file, or agree which rules it should add and record them
   in the project.
2. Edge setting: purge the single robots.txt URL.
3. Template: add the served-versus-repository comparison to the live check.

## Do not

- Edit only the repository file: it is not what crawlers read.
- Purge the whole cache for one file: it adds load for no benefit.

## Verdict

The number to move is differences between served and intended rules, to zero (evidence level:
check). Engines cache robots.txt for up to about a day, so crawl behaviour follows later.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/robots/robots_txt
- https://www.rfc-editor.org/rfc/rfc9309
