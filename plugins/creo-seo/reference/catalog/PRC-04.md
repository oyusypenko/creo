---
id: PRC-04
title: Documents disagree with the code or with each other
class: process
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: script
seen_on: 3
status: active
last_verified: 2026-12-30
---

## Symptom

A plan names a file that no longer exists, two documents give different rules, or a run
"fixes" behaviour that was deliberate.

## Check

1. Run `doctor`: every path in `[paths]` and every referenced file must exist.
2. Check commands named in the contract and as-built file still exist.
3. Compare stated families, locales, hosts and rules with the served site.
4. Flag a change to the system whose commit did not update the as-built file.

## Causes

1. Documents updated later, or never, after code changes.
2. The same rule copied into several documents.
3. Plans left looking current after they were replaced.

## Confirm

- Stale document: version history shows the code changed after the text.
- Code bug: the document matches a recorded decision and the code does not.

## Handling

1. Update the as-built file in the commit that changes the system. (content)
2. Keep each rule in one place and link to it. (content)
3. Mark superseded plans as history. (content)
4. Record deliberate behaviour with a date, so it is not reported again. (content)
5. Where it is unclear which side is right, ask the owner. (owner action)

## Do not

The seed list records none. In line with the engine's rules:
- Do not act on a document's claim about the live site without checking the site.

## Verdict

`doctor` path checks pass and sampled rules match the served pages. Check evidence level;
no hold period.
Confounders: changes in an open branch not yet released.

## Evidence

- Seen on 3 of the reviewed sites.
- No public source recorded.
