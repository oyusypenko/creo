---
id: CRW-01
title: Edge bot rule refuses a verified search crawler
class: crawl
modules: [edge]
stages: [prelaunch, launch, growth, recovery]
needs: [crawler_logs]
check_kind: port
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

A search engine reports fetch errors or crawling drops although pages load in a browser. Edge
analytics show challenged or blocked requests from crawlers, often after a rule that blocks
training bots or "bad bots" was switched on.

## Check

1. Read edge analytics or crawler_logs for requests by verified crawlers that were blocked,
   challenged or answered 403 or 429.
2. Fetch a sample of pages and robots.txt from outside with each crawler's user agent and note
   the status.
3. List the active bot, firewall and rate rules and which bot categories each covers.
4. An outside fetch with a spoofed user agent does not come from the crawler's addresses, so it
   cannot prove what the verified crawler gets; the logs decide.

## Causes

- A managed rule for AI or training bots also matches a search crawler.
- A rate limit counts crawler bursts as abuse.
- A country or network block includes crawler addresses.
- A challenge page is served to anything without script support.

## Confirm

- Find the rule id attached to blocked requests in the edge log.
- Confirm the address belongs to the engine by published ranges or reverse and forward DNS.
- A block that only spoofed fetches receive is correct behaviour.

## Handling

1. Edge setting: allow verified search crawlers before any blocking or challenge rule.
2. Edge setting: narrow the training-bot rule to the named bots intended.
3. Owner action: the owner changes provider settings; record the decision per bot.
4. Recheck the logs after the change.

## Do not

- Judge from robots.txt alone: an edge rule acts before robots.txt matters.
- Allow by user-agent string: anyone can send it.

## Verdict

The number to move is blocked or challenged requests from verified crawlers, to zero, read on
the next run. Crawl stats recover over days. Note attacks in the same window, which raise block
counts for good reason.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/verifying-googlebot
