---
id: LCH-02
title: A domain or URL move is documented in two ways
class: launch
modules: []
stages: [prelaunch, launch, recovery]
needs: []
check_kind: script
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Two documents, or a document and the code, give different targets for the same old address.
After a move, old URLs chain, loop, 404 or all land on the home page.

## Check

1. Find the redirect map in code and every document that describes the move.
2. Compare targets; any disagreement fails.
3. Fetch a sample of old addresses, per family and locale, without following redirects.
4. Each must answer one permanent redirect (301 or 308) to a 200 page that is its own canonical.
5. Fetch the old host's robots.txt: crawling must be allowed, or redirects are never seen.
6. Check the query string survives where it matters.

## Causes

1. URL structure changed again after the move was planned.
2. Redirect rules kept in two layers, such as application and edge, with different content.
3. A catch-all rule placed before the specific ones.
4. The redirect switch is off in the deployed build.

## Confirm

- Document drift: code is right and the text is old.
- Rule order: specific addresses get the catch-all target.
- Two layers: the response differs between local run and production.
- Switch off: old addresses answer 200.

## Handling

1. Keep one redirect map as the source; documents point to it. (content)
2. Send each old address to its new one in one hop. (index policy)
3. Keep the old host crawlable and the redirects in place for at least a year. (edge setting)
4. Do not redirect an API host with 301 while clients still send POST requests to it. (edge setting)
5. Owner updates console settings and external links. (owner action)

## Do not

The seed list records none. From engine documentation:
- Do not block the old host in robots.txt: search engines then cannot see the redirects.
- Do not send many old pages to the home page: the move of each page is lost.

## Verdict

All sampled old addresses pass; then indexed count and clicks move to the new addresses.
Control: none for a whole-site move. Hold: several weeks; change nothing else meanwhile.
Confounders: recrawl delay, core updates, seasonality.

## Evidence

- Seen on 1 of the reviewed sites.
- Google, site moves with URL changes: https://developers.google.com/search/docs/crawling-indexing/site-move-with-url-changes
- Google, redirects and Google Search: https://developers.google.com/search/docs/crawling-indexing/301-redirects
