---
id: IDX-12
title: The index policy excludes pages that hold links, rankings or citations
class: indexation
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [market_links]
check_kind: script
seen_on: 0
status: active
last_verified: 2027-01-01
---

## Symptom

Pages the service shows ranking, linked or cited are marked noindex or gone by
the contract's index policy.

## Check

`market check` asks the `index_policy` adapter about every page the service
shows and counts those it excludes, by family. Without the adapter it is not read.

## Causes

- A policy written before anyone knew which pages had value.

## Confirm

- Open the sample URLs and read the policy rule that excludes them.

## Handling

1. Decision for the owner: keep the policy and redirect the value, or change
   the policy. Then the change is a normal pull request.

## Do not

- Change the policy without the owner.
- Add noindex pages to the sitemaps.

## Verdict

The owner's decision is recorded and the pages are served as decided.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/block-indexing
