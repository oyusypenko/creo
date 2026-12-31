---
id: IDX-09
title: A template family goes out in full at once
class: indexation
modules: [programmatic]
stages: [launch, growth, recovery]
needs: [url_inspection]
check_kind: script
seen_on: 3
status: active
last_verified: 2026-12-30
---

## Symptom

A new family, or a large addition to one, appears in the sitemap in one release. Most of it
stays "discovered" or "crawled, not indexed", and the site's other families may be crawled less.

## Check

1. Compare listed URLs per family (family_counts or sitemap counts) with the previous run.
2. Flag a new family or an increase larger than the contract's template_batch_first.
3. For each batch already live, read the indexed share from a sampled inspection
   (url_inspection).
4. After the hold period, flag a batch whose indexed share is below template_stop_below_indexed
   (default one half).

## Causes

- The generator publishes every row of the data at once.
- There is no batch switch or allow list in the listing rule.
- Thin combinations were generated to cover queries.
- A data import multiplied the record count without a change of code.

## Confirm

- Check the change history: was the growth a release or a data import?
- Sample the new pages for unique content and demand (see CNT-01).
- Compare their indexed share with older pages of the site.

## Handling

1. Index policy: add a batch limit or allow list so only the first batch (template_batch_first)
   is listed and indexable.
2. Template: hold the rest as noindex until the first batch is judged.
3. Content: if under half the batch is indexed after the hold period, stop and improve the
   template or drop the family.
4. Owner action: agree the next batch size.

## Do not

- Continue a family that is under half indexed after the hold period: more of the same pages
  will not be kept either.
- Push the batch with bulk indexing requests: that hides the signal the batch exists to give.

## Verdict

The number to move is the indexed share of the released batch, read by sampled inspection.
Control: established families. Hold at least hold_weeks before the stop rule applies. Note
updates, seasonal demand and slow crawl on a new site.

## Evidence

- https://developers.google.com/search/docs/essentials/spam-policies
- https://developers.google.com/search/docs/fundamentals/creating-helpful-content
