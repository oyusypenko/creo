---
id: ATR-02
title: Identity does not carry from the public site to the application subdomain
class: attribution
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [outcomes, analytics]
check_kind: port
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Sign-ups on the application host appear as direct or with the public site as referrer.
Visits on the public site and the account that follows are two different people in the data.

## Check

1. Through `outcomes` or the statistics `health.coverage`, read the share of sign-ups matched
   to a prior session.
2. Split the share by entry: started on the public site, or directly on the application.
3. Walk the flow in a browser: arrive with a campaign parameter, sign up with a test account
   in a local or test environment, read the stored first touch.
4. Check cookie domain, identifier hand-off and redirects between the hosts.

## Causes

1. The cookie is scoped to one host.
2. The hand-off parameter is dropped by a redirect or a sign-in page.
3. The application starts a new session and overwrites the first touch.
4. The two hosts use different analytics projects or identifiers.

## Confirm

- Code path: the identifier is missing on arrival at the application.
- Data: hand-off code exists but the stored match share stays low.
- Overwrite: the first touch holds the public host as referrer.

## Handling

1. Carry the first touch across hosts, by a parent-domain cookie or a signed parameter. (tracking change)
2. Treat the site's own hosts as internal referrers, never as a new source. (tracking change)
3. Keep the first value; do not overwrite it on arrival. (tracking change)
4. Verify in data after release, not only in code. (tracking change)

## Do not

- Do not trust the hand-off code without checking the data: it can run and still lose the value.

## Verdict

Share of sign-ups matched to a prior session. Compare before and after release; control:
sign-ups that start on the application. Hold: enough sign-ups for a readable count.
Confounders: consent choices, browser tracking limits, campaign mix.

## Evidence

- Seen on 1 of the reviewed sites.
- No public source recorded.
