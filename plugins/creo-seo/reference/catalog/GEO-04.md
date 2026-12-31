---
id: GEO-04
title: Extra structured data or llms.txt treated as an AI visibility lever
class: geo
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: manual
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

A plan, queue row or report proposes more markup, a longer `llms.txt` or similar files to
get cited by assistants, or counts their presence as an improvement.

## Check

1. Search the queue, plan and reports for changes whose stated effect is AI visibility from
   markup or `llms.txt` alone.
2. For each, ask which measured number it should move and what evidence supports that.
3. Flag any score or checklist that rewards the file or markup by itself.
4. Keep the separate check that markup matches visible content (CNT-04).

## Causes

1. Vendor advice and audit tools that score these items.
2. They are cheap to build, so they fill a queue.
3. Confusing eligibility for a rich result with being chosen as a source.

## Confirm

- Unsupported lever: no engine documentation says it is used for that purpose, and the
  site has no measured before-and-after result.
- Legitimate use: a documented rich result type, or a docs site that serves files to
  agents on purpose, judged on that purpose.

## Handling

1. Remove the item from the queue, or restate it with its real purpose. (content)
2. Keep markup that describes visible content and is documented for a result type. (template)
3. Spend the change on fetchability, answer content or third-party presence. (content)
4. Record the decision in the local rules file so it is not proposed again. (tracking change)

## Do not

- Do not count markup or `llms.txt` as an improvement: presence is not a result.

## Verdict

Check evidence level only. The queue holds no item justified by markup or files alone.
No control pages, no hold period.
Confounders: none.

## Evidence

- Seen on 2 of the reviewed sites.
- Google guide to AI features and your site: https://developers.google.com/search/docs/appearance/ai-features
- Google AI optimization guide: https://developers.google.com/search/docs/fundamentals/ai-optimization-guide
