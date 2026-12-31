---
id: PRC-03
title: The scheduled run cannot start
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

A week has no run record row, or the run stops before measuring: no free worktree slot,
application closed, machine asleep, or a source host unreachable.

## Check

1. Compare run record dates with `[schedule]`; a missing week fails.
2. Check the newest row's age at the start of each run, so a late run does not repeat work.
3. At start, test what the run needs: worktree command, browser session if declared,
   network, free resources.
4. When a need is missing, produce the readings that are still possible.

## Causes

1. The machine or application was not running at the scheduled time.
2. All worktree or stack slots are taken by other work.
3. A sign-in expired (see MSR-05).
4. A dependency or path changed.

## Confirm

- Not started: no log for that time.
- Blocked: the run's answer names the failing step.

## Handling

1. Report the numbers in the answer even when nothing can be written. (tracking change)
2. Name the blocker and the one action that removes it. (owner action)
3. Create a worktree only when something will be written. (tracking change)
4. Run a missed week once; do not make up several. (tracking change)
5. Move collection to a runner that is always on, if misses repeat. (owner action)

## Do not

- Do not free resources by deleting data: volumes, worktrees and branches may hold work
  that cannot be recovered.

## Verdict

One run record row per scheduled period. No control pages, no hold period.
Confounders: deliberate pause in the contract, which is not a failure.

## Evidence

- Seen on 1 of the reviewed sites.
- Claude Code desktop scheduled tasks: https://code.claude.com/docs/en/desktop-scheduled-tasks
