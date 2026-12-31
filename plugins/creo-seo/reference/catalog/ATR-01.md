---
id: ATR-01
title: Sign-ups are not linked to a first touch in product data
class: attribution
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [outcomes]
check_kind: port
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

Sign-ups by channel exist only in a client-side analytics tool, totals there are lower than
the database, or most accounts show no source.

## Check

1. Through the statistics endpoint, read `health.coverage`: sign-ups matched to a session,
   with a first-touch channel and with a landing path, each as numerator and denominator.
2. Without the endpoint, read the same counts through the `outcomes` port.
3. Compare the sign-up count from the database with the count from analytics.
4. Report coverage with its counts; an unavailable figure is not zero.
5. Read `tracking_since`; earlier accounts are outside the check.

## Causes

1. Nothing stores the first touch with the account.
2. The source is held only in the browser and lost before sign-up.
3. Blocked scripts and refused consent hide visitors from the client tool.
4. Redirects or sign-in flows strip referrer and campaign parameters.

## Confirm

- No storage: the account record has no channel, referrer or landing fields.
- Lost in flow: coverage differs sharply between sign-up methods or entry pages.
- Consent or blocking: database sign-ups exceed analytics sign-ups.

## Handling

1. Capture channel, source, referrer host, landing path and campaign fields on the first
   request, within the product's consent rules. (tracking change)
2. Store them with the account at sign-up, server side. (tracking change)
3. Keep the last non-direct touch as well. (tracking change)
4. Add an optional "how did you hear about us" question as a cross-check. (template)
5. Owner confirms the privacy notice covers what is stored. (owner action)

## Do not

- Do not rely on a client-side tool alone: blocked and non-consenting browsers are missing from it.

## Verdict

Coverage of sign-ups with a first-touch channel. Compare accounts created before and after
the change; no control pages. Hold: enough sign-ups to form a count worth reading.
Confounders: "direct / unattributed" is a real answer, not a tracking fault; consent changes.

## Evidence

- Seen on 2 of the reviewed sites.
- No public source recorded.
