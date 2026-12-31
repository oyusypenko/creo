---
id: CRW-04
title: Gated pages serve crawlers the wrong view
class: crawl
modules: [gated-content]
stages: [prelaunch, launch, growth, recovery]
needs: [crawler_logs]
check_kind: manual
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Gated records index poorly because crawlers see only the locked view, or crawlers receive more
than the documented allowance and people who arrive from search do not get the matching access.
Non-verified bots may receive full content.

## Check

1. Fetch a gated page signed out, signed in, and with a crawler user agent from an ordinary
   address.
2. Capture what a verified crawler receives from server logs or a provider's live test tool.
3. Compare visible text, robots, canonical, title and status across views.
4. Check paywall structured data and that each locked section matches its selector.
5. Check what a visitor arriving from a search engine gets against that engine's documented
   conditions.

## Causes

- The gate decides on the user-agent string.
- Crawler verification fails (stale address list, proxy hides the client address), so real
  crawlers see the lock.
- Paywall markup is missing on some page type or one variant.
- A shared cache serves one audience's copy to another.

## Confirm

- A spoofed user agent from an ordinary address must get the locked view; if not, verification
  is by string.
- Log the verification result for crawler requests and read it.
- Check cache keys for an audience variant.

## Handling

1. Index policy: decide per page type whether verified crawlers get full content, under the
   documented paywall or first-click-free conditions, or everyone gets the lead-in.
2. Template: verify crawlers by published address ranges or DNS, never by name.
3. Template: mark paid sections and keep lock text out of snippets with data-nosnippet.
4. Edge setting: separate cache entries per audience.
5. Owner action: approve any change in who can read paid content.

## Do not

- Open content on a user-agent string alone: any client can claim to be a crawler.
- Redirect record pages to pricing or sign-in for people while crawlers get the record: that is
  cloaking.
- Hide gated text with client script after sending it to everyone.

## Verdict

The number to move is gated pages whose three views match the policy (evidence level: check),
then indexed share of the gated family over the hold period. Control: ungated families. Note
that wider crawler access and quality changes often ship together.

## Evidence

- https://developers.google.com/search/docs/appearance/structured-data/paywalled-content
- https://developers.google.com/search/docs/appearance/flexible-sampling
- https://developers.google.com/search/docs/essentials/spam-policies
- https://developers.google.com/search/docs/crawling-indexing/verifying-googlebot
