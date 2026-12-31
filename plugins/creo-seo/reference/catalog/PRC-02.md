---
id: PRC-02
title: Several daily jobs make overlapping small changes
class: process
modules: []
stages: [launch, growth, recovery]
needs: []
check_kind: script
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Many small changes land each week on the same pages. Nobody can say which one moved a
number, and some undo others.

## Check

1. Read the changes ledger and version history for the last 8 weeks.
2. Count changes per page family and per week.
3. Flag a second change on a family inside its hold period.
4. Flag more changes per run than `changes_per_run`, or two changes on one family.
5. List scheduled jobs that can each change the site.

## Causes

1. Separate daily tasks, each with its own queue.
2. No hold period, so a flat number is "fixed" again the next day.
3. Fixes proposed from audit findings rather than from one diagnosis.

## Confirm

- Overlap: two changes touch the same family within the hold period.
- Separate owners: the changes come from different jobs.

## Handling

1. Replace the daily jobs with one weekly run. (owner action)
2. Ship one change per run by default, stated with the number it should move and the grading
   date. (tracking change)
3. Hold each family for `hold_weeks` after a change. (tracking change)
4. Keep other findings in one ranked queue. (tracking change)
5. An emergency rollback is allowed and is recorded as such. (owner action)

## Do not

The seed list records none. In line with the engine's rules:
- Do not stack a fix on a change that has not been judged: the result cannot be attributed.

## Verdict

Changes per family per hold period is at most one, and judged changes carry a verdict.
Check evidence level. Hold: the contract's `hold_weeks`.
Confounders: releases by others that touch the same templates.

## Evidence

- Seen on 1 of the reviewed sites.
- No public source recorded.
