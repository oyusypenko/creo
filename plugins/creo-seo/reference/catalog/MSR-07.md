---
id: MSR-07
title: Scripted team runs skew usage numbers
class: measurement
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [analytics, outcomes]
check_kind: port
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Sessions, sign-ups, searches or assistant calls rise on days of testing, demos or
automation. Activation or conversion rates swing with no marketing reason.

## Check

1. Through `analytics`, `outcomes` or `assistant_usage`, read activity by day and by traffic channel.
2. Look for a `test` channel or flag. If none exists, the check fails.
3. Find activity from known automation: test runners, monitoring, scripted browsers,
   internal accounts.
4. Verify the reports exclude it by default and say so in `filters_applied`.

## Causes

1. End-to-end or smoke tests running against production.
2. Scripts and agents the team runs against the live product.
3. Uptime monitors that execute page scripts.
4. Internal accounts not marked as such.

## Confirm

- Team automation: activity matches job schedules, fixed accounts or one client.
- Real users: activity is spread across sources, accounts and hours.

## Handling

1. Mark automated and internal traffic as `test` where it is created, for example with a
   header, flag or account attribute the product records. (tracking change)
2. Exclude `test` from every report by default. (tracking change)
3. Annotate the date tagging started; earlier periods stay marked as mixed. (tracking change)
4. Ask the team to use the tagged path for demos and manual checks. (owner action)

## Do not

The seed list records none. In line with the engine's rules:
- Do not rely on guessing automation from the user agent afterwards when the source can tag it.
- Do not delete historic rows to clean the series: filter and annotate instead.

## Verdict

Usage and conversion counts with `test` excluded; a known scripted run should leave them
unchanged. No control pages, no hold period.
Confounders: a tagging change itself moves the series on the day it ships.

## Evidence

- Seen on 1 of the reviewed sites.
- No public source recorded.
