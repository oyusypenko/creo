---
id: CNT-02
title: Labels derived from a category, not from the page facts
class: content
modules: [programmatic]
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: manual
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Pages state a label, rating, status or suitability claim that is wrong for some of them, because
it was inferred from the group the record belongs to.

## Check

1. List every derived label or claim the template can print and the rule that produces each.
2. For each rule, ask whether its input is a fact about this record or only about its category.
3. Sample pages per label and compare the label with the source data of that record.
4. Include records with missing fields.

## Causes

- A category-level default fills an unknown value.
- A rule was written for typical members and applied to all.
- A missing value is read as false or zero.
- Source data changed and the label is cached.

## Confirm

- Find the input field for each wrong label and check whether it was empty.
- Count records where the category rule and the record's own data disagree.
- Regenerate one page to rule out stale caching.

## Handling

1. Template: derive labels from record facts only; show nothing when the fact is unknown.
2. Content: have the domain reviewer named in domain_review approve the rule.
3. Template: add tests with contradicting and missing data.
4. Owner action: decide whether wrong claims already published need correction notices.

## Do not

- Soften the wording and keep the rule: a hedged wrong claim is still wrong.
- Fix single pages by hand: the rule keeps producing errors.

## Verdict

The number to move is sampled labels matching source data, to all (evidence level: check). No
search number is expected to move quickly.

## Evidence

- https://developers.google.com/search/docs/fundamentals/creating-helpful-content
