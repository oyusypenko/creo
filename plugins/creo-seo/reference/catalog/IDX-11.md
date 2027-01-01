---
id: IDX-11
title: Pages shown as ranking or cited cannot be used
class: indexation
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [market_keywords]
check_kind: script
seen_on: 0
status: active
last_verified: 2027-01-01
---

## Symptom

A page the data service shows as ranking, or as cited by AI assistants, is dead,
behind a gate, noindex, blocked or canonical elsewhere.

## Check

`market check` fetches those pages itself (at most 50 a run). `geo report` lists
the cited ones under its integrity part.

## Causes

- A page removed or gated after it gained visibility.
- A robots or noindex rule wider than intended.

## Confirm

- Fetch the page twice with `site page <url>`.

## Handling

1. Code: restore the page or redirect it to the closest live page.
2. A gate is the owner's decision: say what is cited and what a visitor gets.

## Do not

- Serve crawlers a different page than visitors.
- Remove a gate without the owner.

## Verdict

The page answers 200, indexable, on a second fetch.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/http-network-errors
- https://developers.google.com/search/docs/crawling-indexing/block-indexing
