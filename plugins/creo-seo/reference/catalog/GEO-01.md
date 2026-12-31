---
id: GEO-01
title: AI referral visits fall with no known cause
class: geo
modules: []
stages: [growth, recovery]
needs: [analytics, crawler_logs]
check_kind: port
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Sessions that arrive from AI assistants fall week over week, or drop to near zero for one
source, while other channels hold.

## Check

1. Through `analytics`, read AI-assistant sessions by source and by week, with counts.
2. Alarm on a fall beyond the contract's `ai_sessions_drop`, only when counts are large
   enough to mean something.
3. Through `crawler_logs`, check that each engine's search and user-triggered bots still
   get 200 and are not challenged.
4. Read `search_ai_performance` and `bing_ai_performance` where declared.
5. Line up deploys, edge setting changes and tracking changes with the date of the fall.

## Causes

1. A bot rule, firewall or robots change that blocks an engine's crawler.
2. A tracking change: referrer handling, consent banner, redirect that drops parameters,
   or a changed channel rule.
3. A change on the engine's side: how or whether it links, or what it sends as referrer.
4. Pages that the engines cited were removed, moved or made noindex.
5. Ordinary variation on small counts.

## Confirm

- Access: blocked or challenged hits in the logs for that engine start before the fall.
- Tracking: server logs or database sign-ups do not fall, only the analytics figure.
- Lost pages: the landing paths that lost visits now redirect, 404 or are excluded.
- Engine side: access, pages and tracking are unchanged, and one engine alone moved.

## Handling

1. Restore access for search and user-triggered bots if a rule blocks them. (edge setting)
2. Fix the referrer or parameter loss, and annotate the date. (tracking change)
3. Restore or redirect lost pages that had AI visits. (index policy)
4. If no cause is found, record "unknown" with what was ruled out, and watch. (tracking change)

## Do not

The seed list records none. In line with the engine's rules:
- Do not report AI referrals as the whole of AI traffic: assistant apps often send no
  referrer, so the figure is an observed minimum.
- Do not add the figure to engine-reported exposure or panel samples: they measure different things.

## Verdict

AI-assistant sessions by source over equal windows. Usual control: organic and direct
sessions over the same window. Hold: the contract's `hold_weeks`.
Confounders: small counts, engine product changes, consent changes.

## Evidence

- Seen on 1 of the reviewed sites.
- OpenAI crawler documentation: https://developers.openai.com/api/docs/bots
- Perplexity crawler documentation: https://docs.perplexity.ai/guides/bots
