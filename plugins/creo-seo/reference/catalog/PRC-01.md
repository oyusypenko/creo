---
id: PRC-01
title: An autonomous loop exceeds the engine floor
class: process
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: script
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

A scheduled or unattended job pushes to a release branch, calls the Indexing API for
ordinary pages, or presses buttons in a search console.

## Check

1. List scheduled tasks, CI workflows and scripts that act without a person watching.
2. Search them for pushes or merges to protected or release branches and for deploy commands.
3. Search for Indexing API calls and the page types they send.
4. Search for console actions: submit, validate, request indexing, remove.
5. Compare each with the engine floor and the contract's policy and approvals.
6. Any hit fails the check.

## Causes

1. An older fix loop that was never retired.
2. A script with broad credentials written for a one-off task.
3. A scheduled prompt that carries old permissions (see MSR-06).

## Confirm

- Live loop: run records, commit history or console logs show recent actions.
- Dead code: it exists but nothing schedules it; still remove or disarm it.

## Handling

1. Stop the job and set the schedule to paused. (owner action)
2. Route every change through one pull request that a person approves. (tracking change)
3. Remove push and deploy rights from the job's credentials. (owner action)
4. Delete or disable Indexing API calls for page types it does not cover. (tracking change)

## Do not

The seed list records none. In line with the engine floor:
- Do not let a run merge, push a protected branch, release or write to production.
- Do not submit, send, post or sign in from a run.

## Verdict

No unattended job crosses the floor. Check evidence level; no number to move.
Confounders: none.

## Evidence

- Seen on 1 of the reviewed sites.
- Indexing API quickstart (supported page types): https://developers.google.com/search/apis/indexing-api/v3/quickstart
