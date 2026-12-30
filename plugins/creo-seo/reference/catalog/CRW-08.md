---
id: CRW-08
title: Crawler traffic costs money or triggers load shedding
class: crawl
modules: []
stages: [launch, growth, recovery]
needs: [crawler_summary]
check_kind: port
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

Hosting or database cost rises, or the site answers 429 or 503 under load, and much of the
traffic is bots. Crawl of valuable pages slows.

## Check

1. Read hits by bot, purpose, verification and status (crawler_summary).
2. Attribute render cost or time by family.
3. Rank bot and family pairs by cost.
4. For each large one, record what it returns: search clicks, AI referrals, nothing known.

## Causes

- Unverified scrapers imitating search crawlers.
- Training crawlers fetching large record families.
- A crawl trap (see IDX-07).
- Pages rendered per request with no cache.

## Confirm

- Verify addresses: separate real crawlers from impostors.
- Compare cache hit rate by family.
- Check referrals and clicks attributable to each engine before deciding its value.

## Handling

1. Template or edge setting: cache rendered pages and answer conditional requests (see CRW-07).
2. Edge setting: rate limit or block unverified impostors.
3. Index policy: decide per bot, training and search separately, and record it.
4. Owner action: agree before any search or AI search crawler is restricted.

## Do not

- Block a search crawler to save cost before checking its value: it removes a traffic source
  that is slow to recover.
- Serve long periods of 429 or 503 to a search crawler: it slows crawl of the whole host and can
  drop URLs.

## Verdict

The number to move is bot cost or uncached render count, down, with clicks and referrals
unchanged. Watch for two hold periods if a bot was restricted. Note traffic growth and price
changes.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/reduce-crawl-rate
- https://developers.google.com/search/docs/crawling-indexing/verifying-googlebot
- https://developers.google.com/search/docs/crawling-indexing/large-site-managing-crawl-budget
