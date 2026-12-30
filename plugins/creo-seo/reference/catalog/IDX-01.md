---
id: IDX-01
title: Templated page family dropped from the index
class: indexation
modules: [programmatic]
stages: [growth, recovery]
needs: [url_inspection, index_totals]
check_kind: script
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

One templated family moves from indexed to "crawled, currently not indexed". The indexed total
falls, often over several weeks, while the pages still answer 200 and carry no noindex.
Impressions for the family follow the index count down.

## Check

1. Draw a sample of URLs per family (url_inspection, sample_per_family from the contract) and
   record the index state and last crawl date of each.
2. Compare the share per state with the previous week's sample, family by family.
3. Read the indexed total and its daily series (index_totals) and date the start of the fall.
4. Put that date next to search engine updates (algorithm_updates) and the project's deploy
   dates.
5. Report the sample size with every share.

## Causes

- The search engine judged the pages not worth keeping: near-identical text, little beyond what
  other sources hold, many pages with no demand.
- Site-level trust is low compared with the number of pages offered.
- A ranking or spam update re-evaluated the family.
- A deploy made pages thinner, slower or harder to reach. A technical block is the least likely
  cause when the state is "crawled, currently not indexed".

## Confirm

- Inspect a few dropped URLs: served robots directives, canonical and status must be clean. If
  they are not, this is IDX-02 or IDX-03.
- Compare kept and dropped pages of the family on unique text, data richness, inbound links and
  search demand.
- Check whether the fall started at a deploy (compare before and after HTML) or during an
  update.
- A fall in one family only points to the template; a fall in all families points to trust or a
  site-wide fault.

## Handling

1. Index policy: keep indexable only the pages that clear a value floor (facts on the page,
   demand, links); the rest get noindex, follow and leave the sitemap. State how many indexed
   pages this removes and get the owner's agreement.
2. Template: add information a reader cannot get elsewhere to the pages that stay, starting with
   a small batch (see IDX-09).
3. Content: remove or merge sections that repeat across the whole family.
4. Template: link the kept pages from hubs that are themselves indexed.
5. Owner action: trust work (see TRU-01), which code cannot replace.

## Do not

- More sitemap resubmissions: the pages are already discovered and crawled.
- Bulk indexing requests: a request does not change the quality judgement.
- Extra structured data: markup does not add value the page lacks.
- Title rewording: it does not address why the page was dropped.
- New templated families: they add more of what is being rejected.

## Verdict

The number to move is the indexed share of the kept tier of this family in the sampled
inspection, then its clicks. Control: an untouched family, or untouched pages of the same
family. Hold at least the family's hold_weeks (default four) after the change is live, longer if
recrawl is slow. Note confounders: update roll-outs, seasonal listing windows, other deploys,
and scraper-inflated impressions.

## Evidence

- https://developers.google.com/search/docs/fundamentals/creating-helpful-content
- https://developers.google.com/search/docs/essentials/spam-policies
