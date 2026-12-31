---
id: MSR-05
title: A console or tool is signed out or uses another account
class: measurement
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: script
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

A sign-in page where a report was expected, "you do not have access to this property",
an empty project list, or numbers that belong to another site or account.

## Check

1. Before reading, confirm that the property, site or project on screen or in the API
   response matches the one in the contract.
2. Treat a sign-in page, a permission error or a mismatch as `not_read` with that reason.
3. Never copy a value from an earlier run into the current row.
4. Add one owner item: "sign in to X".
5. If another account index or profile holds access, record which one worked, without credentials.

## Causes

1. An expired browser session or token.
2. A different account became the default in the browser or CLI.
3. Access was removed or never granted to this account or service account.
4. A CLI or connector configured for another project.

## Confirm

- Expired session: the same account works after the owner signs in again.
- Wrong account: the account shown differs from the recorded one.
- Missing access: the property list of the right account does not include the site.

## Handling

1. Record `not_read` and the reason, and carry on with the other sources. (tracking change)
2. Ask the owner to sign in or grant access. (owner action)
3. Where possible, move the reading to API access with a key named in the contract. (owner action)
4. If a reading could not be made for several runs, say so at the top of the report. (tracking change)

## Do not

- Do not reuse last week's number: it hides the fault and fakes stability.
- Do not enter a password or code: signing in belongs to the owner.

## Verdict

The check passes when every declared source is either read from the expected property
or marked `not_read` with a reason. No control pages, no hold period.
Confounders: a source outage that looks like a sign-out.

## Evidence

- Seen on 2 of the reviewed sites.
- No public source recorded.
