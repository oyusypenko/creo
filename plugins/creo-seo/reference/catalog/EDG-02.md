---
id: EDG-02
title: Edge challenge in front of public pages
class: crawl
modules: [edge]
stages: [launch, growth, recovery]
needs: [edge_config]
check_kind: script
seen_on: 0
status: active
last_verified: 2026-12-31
---

## Symptom

Pages that should be public show an interstitial to some requests. Crawlers report fetch errors
or index the challenge page's text in place of the content.

## Check

1. Read the challenge rules of the edge and the paths each covers.
2. Match the paths against the page families of the contract.
3. Read edge analytics for challenged requests on those paths, verified crawlers first.

## Causes

- A protection mode switched on during an attack and left on.
- A rule meant for sign-in or search endpoints written with too wide a path.
- A country or rate rule that challenges instead of logging.

## Confirm

- A challenged request from a verified crawler in the edge log.
- The rule id on that request matches the rule in the reading.

## Handling

1. Edge setting: the owner limits the challenge to the endpoints that need it.
2. Edge setting: exempt verified crawlers if the challenge has to stay, and record why.
3. Read the configuration again and rerun the check.

## Do not

- Solve or bypass a challenge with a script to make a check pass.
- Remove protection from forms or APIs to fix public pages.

## Verdict

The number to move is page families covered by a challenge, to zero (evidence level: check).

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/http-network-errors
