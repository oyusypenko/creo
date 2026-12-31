---
id: PRC-07
title: A role file holds only the empty template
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

`paths` names a rules, facts or approvals file and the file exists, but it says nothing
about the site. A plan treats it as written.

## Check

1. Run `doctor`: a `roles.` warning names each file that is only the engine's template.
2. `doctor --json` carries the state of every judged role: missing, template or written.
3. A file that could not be read is `unknown`, not written.

## Causes

1. Setup created the file from a template and nobody filled it.
2. The knowledge is in another document that the contract does not name.

## Confirm

- Never filled: the file equals the template apart from headings.
- Kept elsewhere: another document holds the rules or the claims.

## Handling

1. Write the dated local rules of the site. (content)
2. Add the confirmed claims with their sources to the facts file. (content)
3. Point `[paths]` at the document that already holds them. (tracking change)
4. Owner adds approval records for actions granted in advance. (owner action)

## Do not

- Do not count a role as written because its file exists.
- Do not invent rules, claims or approvals to fill a file.

## Verdict

`doctor` lists no `roles.` warning. Check evidence level; no number to move.
Confounders: none.

## Evidence

- Seen on 1 of the reviewed sites.
- No public source recorded.
