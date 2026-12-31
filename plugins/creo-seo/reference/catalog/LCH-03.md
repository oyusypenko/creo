---
id: LCH-03
title: A new site has no search history
class: launch
modules: []
stages: [prelaunch]
needs: []
check_kind: script
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Consoles show no data, no indexed pages or no property yet. A run reads this as a collapse
or cannot finish.

## Check

1. Read the site stage from the contract.
2. In stage `prelaunch`, run the local audit (fetchable, robots, canonical, titles, main text,
   sitemap) against a local or closed build.
3. Use `family_counts` where declared to record listed and intended-index URLs per family.
4. Record console capabilities as unavailable with the reason "prelaunch".
5. Prepare the launch list: property verification, sitemap submission, change pings, redirects.

## Causes

1. The site is not public yet.
2. It is newly public and crawling has not started.
3. A real fault hidden behind the expectation of no data: closed state left on, or no sitemap.

## Confirm

- Expected: the stage is prelaunch or launch is recent, and the local audit passes.
- Fault: after launch, robots, header or status checks fail on the live host.

## Handling

1. Use local audit results and family counts as the run's readings. (tracking change)
2. Owner creates and verifies console properties and submits the sitemap. (owner action)
3. Open the closed state only at launch, then run LCH-01 the other way round. (edge setting)
4. Set the stage to `launch` in the contract when the site is public. (tracking change)
5. Avoid changing URLs and titles in the first weeks only because data is thin. (content)

## Do not

- Do not report empty console data as a fault: there is nothing to measure yet.

## Verdict

Check evidence level: the audit passes and the counts match intent. After launch, the first
indexed pages and impressions. No control pages.
Confounders: a new host can take days or weeks to be crawled.

## Evidence

- Seen on 1 of the reviewed sites.
- Google, how long crawling and indexing can take: https://support.google.com/webmasters/answer/7440203?hl=en
