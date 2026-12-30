---
id: GEO-03
title: The assistant listing is pending or blocked, or usage is not linked to sign-ups
class: geo
modules: [assistant-surface]
stages: [prelaunch, launch, growth]
needs: [assistant_usage]
check_kind: port
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

The product has its own connector or API for assistants, but the directory listing is
missing, pending or rejected, or calls cannot be tied to accounts and sign-ups.

## Check

1. Read the listing tracker: state, date of last change and blocker per directory.
2. Flag a listing that has not changed state for longer than the project's review interval.
3. Through `assistant_usage`, read calls, errors, accounts and `signups_after_connect` by day.
4. Flag missing account ids or a missing sign-up linkage.
5. Compare the listed tool names and descriptions with the served tool list and public pages.

## Causes

1. A submission that needs an owner step: identity, business verification, attestation or
   test access for the reviewer.
2. A rejection that was not followed up.
3. No call log, or a log without an account id.
4. Sign-up does not record that the visitor came from a connection flow.

## Confirm

- Owner blocker: the tracker names a step only the owner can do.
- Rejection: the directory's review notes give a reason.
- Tracking gap: calls appear in server logs but not in the port's rows, or without accounts.

## Handling

1. Prepare the listing materials and a checklist of owner steps. (content)
2. Owner submits, attests and answers the reviewer. (owner action)
3. Log each call with account id, client, tool and status. (tracking change)
4. Record the connection source at sign-up, server side. (tracking change)
5. Fix tool errors that a reviewer or user would meet first. (template)

## Do not

- Do not submit a listing on the owner's behalf: it accepts terms and speaks for the business.

## Verdict

Listing state (pending to live), then distinct accounts calling and sign-ups after connect.
No control pages. Hold: the directory's review time; grade usage after `hold_weeks` live.
Confounders: directory placement changes, team test calls (see MSR-07).

## Evidence

- Seen on 2 of the reviewed sites.
- No public source recorded.
