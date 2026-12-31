---
id: GEO-06
title: AI assistants cite competitors far more than the project
class: geo
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [market_ai]
check_kind: script
seen_on: 0
status: active
last_verified: 2026-12-31
---

## Symptom

The data service's count of AI-assistant answers that cite the site is far below
the named competitors, or zero on an assistant where a competitor is cited.

## Check

`market check` compares one `market_ai` reading. A zero counts only when the
reading records it.

## Causes

- The assistants' crawlers cannot read the pages.
- No page answers the questions plainly, or facts others repeat are missing.
- Competitors are named on third-party pages that answers draw from.

## Confirm

- `geo access`, the edge check, and the prompt panel where there is one.
- Read the competitors' cited pages.

## Handling

1. Access first: fix what blocks an allowed agent.
2. Content: answer the question on the page, with sourced facts.
3. Off-site: listings and mentions, sent by the owner.

## Do not

- Add structured data or llms.txt as a citation lever.
- Add the service's count to the panel's rates or to referral visits.

## Verdict

The service's citation count and the prompt panel's rates, each on its own.

## Evidence

- https://developers.google.com/search/docs/appearance/ai-features
