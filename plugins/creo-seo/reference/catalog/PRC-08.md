---
id: PRC-08
title: A port the engine needs has no adapter
class: process
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: script
seen_on: 1
status: active
last_verified: 2026-12-31
---

## Symptom

Every run leaves the same number unread or the same alarm unknown, and no plan item
asks for the adapter that would answer it.

## Check

1. Run `doctor`: a `ports.` line names each missing port and what stays unknown without it.
2. Run `migrate harness`: it lists the missing ports with candidate files found by name.
3. Run `doctor --probe` after adding one: it validates the envelope.

## Causes

1. The port was overlooked when the contract was written.
2. The project has the data and no command that prints the port's envelope.
3. The project has no such data.

## Confirm

- Overlooked: a script or endpoint of the project already holds the answer.
- No data: nothing in the project or its services records it.

## Handling

1. Write a small wrapper that prints the port's JSON envelope and name it under
   `[adapters]`. (tracking change)
2. Declare the source that answers the same question, where one exists. (tracking change)
3. Where there is no data, the owner decides whether to start recording it. (owner action)

## Do not

- Do not let an adapter print zero for a number it could not read.
- Do not report an alarm as clear while its port is missing.

## Verdict

`doctor` no longer lists the port and a run reads it. Check evidence level; no hold.
Confounders: an adapter that resolves and always answers unavailable.

## Evidence

- Seen on 1 of the reviewed sites.
- No public source recorded.
