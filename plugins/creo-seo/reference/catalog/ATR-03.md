---
id: ATR-03
title: Social sign-in creates accounts without a sign-up event
class: attribution
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [outcomes, analytics]
check_kind: port
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

The database has more new accounts than the analytics tool has sign-up events, and the gap
grows with the share of social or single sign-on sign-ups.

## Check

1. Through `outcomes`, count new accounts by sign-up method for a period.
2. Through `analytics`, count sign-up events by method for the same period.
3. Compare per method; a method with accounts and no events fails.
4. Check `health.tracking` for the sign-up event's last-seen time.
5. Exclude `test` accounts from both sides.

## Causes

1. The event is fired by the sign-up form, which social sign-in never shows.
2. The account is created in a server callback that records nothing.
3. A returning social user and a new one take the same path, so no event is sent.
4. The browser redirect leaves before a client event is sent.

## Confirm

- One method only: the gap is concentrated on social methods.
- All methods: a general client-side loss (consent, blockers), see ATR-01.

## Handling

1. Emit the sign-up event server side where the account is created, for every method. (tracking change)
2. Include the method and keep the first touch across the provider redirect. (tracking change)
3. Send it once per account, not on every sign-in. (tracking change)
4. Annotate the release date; earlier funnels are incomplete. (tracking change)

## Do not

The seed list records none. In line with the engine's rules:
- Do not compare funnels across the fix date without the annotation: the step itself changed.
- Do not backfill analytics events as if they had been observed; report from the database.

## Verdict

Events per account by method close to one. Compare periods after release with the database
count. No control pages, no hold period beyond enough sign-ups.
Confounders: provider changes, duplicate events.

## Evidence

- Seen on 2 of the reviewed sites.
- No public source recorded.
