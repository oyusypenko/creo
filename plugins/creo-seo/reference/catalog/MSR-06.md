---
id: MSR-06
title: A stored scheduled prompt carries old rules
class: process
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: manual
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

A scheduled run does something the current workflow no longer allows: an old cadence,
a retired loop, an outdated limit or a path that has moved.

## Check

1. List the scheduled tasks that call the SEO workflow, in every runner in use.
2. Read the stored prompt of each.
3. Pass only if it names the workflow (and the contract path if needed) and nothing else.
4. Flag any stored rule, threshold, URL, step list or permission.
5. Compare the schedule with `[schedule]` in the contract.

## Causes

1. Rules were written into the prompt when the task was created and never updated.
2. An old task was left in place after the workflow was replaced.
3. A second runner holds its own copy.

## Confirm

- Stale copy: the prompt text disagrees with the current workflow or contract.
- Duplicate runner: two tasks exist with the same purpose.

## Handling

1. Replace the stored prompt with the workflow name only. (owner action)
2. Disable or delete superseded tasks. (owner action)
3. Move any rule worth keeping into the contract or the local rules file. (tracking change)

## Do not

The seed list records none. In line with the engine's rules:
- Do not copy workflow rules into a scheduled prompt: the copy does not update with the engine.
- Do not have the run create or edit its own schedule: that is standing configuration.

## Verdict

The check passes when each scheduled prompt holds only the workflow name and matches the
contract schedule. No number to move, no hold period.
Confounders: none.

## Evidence

- Seen on 1 of the reviewed sites.
- Claude Code desktop scheduled tasks: https://code.claude.com/docs/en/desktop-scheduled-tasks
