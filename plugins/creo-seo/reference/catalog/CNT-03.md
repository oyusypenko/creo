---
id: CNT-03
title: Unsourced figures, invented people or placeholders in production
class: content
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: script
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Published pages carry statistics with no source, reviewers or authors who cannot be identified,
ratings nobody gave, or placeholder markers left from drafting.

## Check

1. Lint built pages and content files for placeholder tokens (TODO, TBD, bracketed fill-ins, raw
   translation keys, sample domains).
2. Find percentages, multipliers and large figures with no source link or facts entry near them.
3. List author and reviewer names and check each has a profile page.
4. Find ratings and review counts and trace them to real review data.
5. Flag for review; a script cannot decide that a source supports a claim.

## Causes

- Drafting tools filled gaps with plausible figures and names.
- A template ships example values as defaults.
- A source existed and was not linked.
- A translation or content build failed to substitute a value.

## Confirm

- Ask for the source of each flagged figure; none means unsupported.
- Ask the owner whether each named person exists and agreed to be named.
- Check git history for when the text appeared.

## Handling

1. Content: remove the claim or cite a source that states it.
2. Template: show author and reviewer blocks only for real people with profiles.
3. Template: fail the build on placeholder tokens.
4. Owner action: confirm identities and add untraced business facts to the facts file's "To
   confirm" list.

## Do not

- Replace an invented figure with a vaguer invented one: it is still unsupported.
- Create a profile page for a made-up person: it deceives readers and breaks trust.

## Verdict

The number to move is lint findings, to zero (evidence level: check). No ranking gain should be
promised.

## Evidence

- https://developers.google.com/search/docs/fundamentals/creating-helpful-content
- https://developers.google.com/search/docs/essentials/spam-policies
