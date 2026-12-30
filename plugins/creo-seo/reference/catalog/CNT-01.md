---
id: CNT-01
title: Pages of one family share most of their text
class: content
modules: [programmatic]
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: script
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

Pages of a family read alike: same headings, same sentences, only names and numbers differ. They
are dropped as duplicate or not indexed, or a different canonical is chosen.

## Check

1. Sample pages per family and extract main text without navigation and footer.
2. Compute pairwise overlap (word shingles) and the share of each page made of sentences present
   on most sample pages.
3. Report the distribution per family and the pages with the least unique text.
4. Compare with the previous run; no fixed threshold is implied by this entry.

## Causes

- The template is mostly fixed prose around a few fields.
- Many records lack the data that would fill the distinct sections.
- Explanatory text is repeated on every page instead of living on one page.
- Combinations were generated that have no distinct content.

## Confirm

- Read the most and least unique pages side by side.
- Check whether overlap is higher on pages with missing data.
- Compare indexed share of high and low overlap pages.

## Handling

1. Content: move shared explanation to one page and link to it.
2. Template: show sections only when the data exists, and add comparisons or derived facts
   specific to the record.
3. Index policy: noindex pages that have nothing distinct.
4. Template: release the new template in a first batch (see IDX-09).

## Do not

- Add filler text to differ: reworded boilerplate adds no value and may count as scaled content.
- Generate unique-sounding paragraphs without new facts: same problem, with a risk of errors.

## Verdict

The number to move is boilerplate share in the sample (check), then indexed share of the family
over the hold period. Control: untouched pages of the family. Note updates during the window.

## Evidence

- https://developers.google.com/search/docs/fundamentals/creating-helpful-content
- https://developers.google.com/search/docs/essentials/spam-policies
- https://developers.google.com/search/docs/crawling-indexing/consolidate-duplicate-urls
