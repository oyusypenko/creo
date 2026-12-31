---
id: CNT-05
title: Claims about features, prices or policies are untrue or differ
class: content
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: manual
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

One page offers a feature as available that another calls planned, prices or limits differ
between pages, or a policy stated in marketing copy does not match the product.

## Check

1. Extract claims about features, prices, limits, guarantees and policies from marketing and
   help pages, structured data and llms files.
2. Match each with an entry in the facts file, which carries a source.
3. Group claims on the same subject and compare values across pages.
4. Put every untraced claim on the facts file's "To confirm" list.

## Causes

- Copy is duplicated and updated in one place only.
- Pages were written for a roadmap.
- Generated copy inferred details from similar products.
- Translations lag behind the source language.

## Confirm

- Check the product code or settings for the real value.
- Ask the owner for anything the code cannot show.
- Date each variant from history to see which is newer.

## Handling

1. Content: correct or remove the claim; mark planned items clearly as planned.
2. Template: render prices and limits from one shared source.
3. Content: update all locales and structured data in the same change.
4. Owner action: confirm the items under "To confirm".

## Do not

- Write an untraced figure as fact: it may be wrong and is hard to withdraw once quoted.
- Settle a conflict by picking the more attractive value.

## Verdict

The number to move is untraced and conflicting claims, down to zero (evidence level: check). No
search effect should be predicted.

## Evidence

- https://developers.google.com/search/docs/fundamentals/creating-helpful-content
