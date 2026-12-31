---
id: GEO-02
title: The brand is rarely or never named for the prompt panel
class: geo
modules: []
stages: [launch, growth, recovery]
needs: [ai_panel]
check_kind: script
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

Assistants answering the project's buyer prompts name competitors and not the product, or
name it only in a small share of runs.

## Check

1. Load the versioned prompt panel from `prompt_panel`.
2. Through `ai_panel`, run each prompt several times per engine, on one date.
3. Store raw answer, engine, model, location and panel version.
4. Compute mention rate and citation rate per engine with the number of runs and an interval.
5. Compare only panel runs with the same panel version, engine and method.
6. An engine that could not be read is `not_read`, not a zero mention rate.

## Causes

1. The pages that would answer the prompt are not fetchable or indexed by the engine's search.
2. No page on the site answers the question the prompt asks.
3. Little third-party presence: lists, reviews and discussions name others.
4. A new or little-known product, or a name shared with something else.
5. Prompts that do not match what buyers ask.

## Confirm

- Access: crawler checks fail (see GEO-05) or the pages are not indexed.
- Content gap: no page covers the sub-question; competitor pages do.
- Off-site gap: the cited URLs are third-party pages that omit the product.
- Panel fault: the owner or sales records show buyers ask other questions.

## Handling

1. Fix access and indexation first. (edge setting)
2. Write or improve the page that answers the prompt, with facts from the facts file. (content)
3. Draft listing and outreach texts for the cited third-party pages; the owner sends. (owner action)
4. Change the panel only with a new version number, so old and new rates are not mixed. (tracking change)

## Do not

- Do not read a single answer as a result: answers vary between runs and users.
- Do not compare or average rates across engines or methods: they are not the same measure.

## Verdict

Mention rate per engine, with sample size and interval; moved only if the intervals of the
two runs separate. Control: prompts not targeted by the change. Hold: at least the
contract's `hold_weeks`.
Confounders: model updates, location, personalization, API results differing from the app.

## Evidence

- Seen on 2 of the reviewed sites.
- No public source recorded.
