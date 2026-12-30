---
id: PRC-05
title: SEO checks exist and no pipeline runs them
class: process
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [live_check]
check_kind: script
seen_on: 3
status: active
last_verified: 2026-12-30
---

## Symptom

A regression reaches production although a test or smoke script that would catch it is in
the repository.

## Check

1. List SEO tests and smoke scripts in the project.
2. Confirm the contract names them: `verify` under `[repo]` and `live_check` under `[adapters]`.
3. Search CI workflows and release scripts for calls to them.
4. Run both now and record the result; a missing port is unavailable, not a pass.
5. Fail if a check exists and nothing runs it.

## Causes

1. The script was written for one investigation and never wired in.
2. It needs a running site or credentials the pipeline lacks.
3. It was disabled after being flaky.

## Confirm

- Never wired: no reference in CI or release scripts.
- Disabled: history shows the step removed or skipped.

## Handling

1. Add local checks to the verify command. (tracking change)
2. Add live checks to `live_check` and have the weekly run call it. (tracking change)
3. Fix or delete flaky and obsolete checks. (tracking change)
4. Owner adds pipeline credentials if a check needs them. (owner action)

## Do not

The seed list records none. In line with the engine's rules:
- Do not report a check as passed when it was not run.
- Do not skip a failing check to finish a pull request.

## Verdict

The weekly run calls both commands and shows their result. Check evidence level; no hold.
Confounders: tests that pass locally and differ behind the edge.

## Evidence

- Seen on 3 of the reviewed sites.
- No public source recorded.
