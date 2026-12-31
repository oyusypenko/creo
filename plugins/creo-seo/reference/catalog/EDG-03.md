---
id: EDG-03
title: Edge redirect the project does not expect
class: crawl
modules: [edge]
stages: [prelaunch, launch, growth, recovery]
needs: [edge_config]
check_kind: script
seen_on: 0
status: active
last_verified: 2026-12-31
---

## Symptom

Pages of the canonical host answer with a redirect that is in no file of the repository, or an
address in the sitemap ends somewhere else.

## Check

1. Read the redirect rules of the edge.
2. Compare each rule that touches the canonical host or a page family with `site.url` and
   `expected-redirects.txt`.
3. Request a sample of the affected addresses and follow the hops.

## Causes

- A rule left from a domain or path move.
- A rule added in a dashboard during an incident and not recorded.
- The same move handled both at the edge and in the application.

## Confirm

- The response of a sample address carries the rule's target and status.
- The application run locally does not redirect the same path.

## Handling

1. Decide which place owns the redirect and record it in `expected-redirects.txt`.
2. Edge setting: the owner removes or corrects a rule that is not wanted.
3. Rerun the check and `site verify`.

## Do not

- Add a second redirect in the application to undo an edge rule.
- List a rule as expected only to silence the finding.

## Verdict

The number to move is unexplained edge redirects, to zero (evidence level: check).

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/301-redirects
