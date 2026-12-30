---
id: IDX-02
title: Index signals disagree about one URL
class: indexation
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [index_policy]
check_kind: port
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

URLs listed in the sitemap carry noindex, redirect or name another canonical. Internal links and
change pings point at URLs the robots tag excludes. Coverage reports show sitemap URLs as
excluded, redirected or duplicate.

## Check

1. Take a sample of URLs per family, including some that should be indexed and some that should
   not.
2. Ask the index_policy port for the intended state, canonical and sitemap membership of each.
3. Fetch each URL and read status, robots meta, the robots header, and the canonical link.
4. Check membership in the sitemap files, internal links from sampled pages, and the list sent
   by change pings (changed_urls where declared).
5. Report every URL where any surface differs from the intended state.

## Causes

- Each surface computes the rule on its own (page template, sitemap query, ping job) and they
  drift.
- A rule was changed in one place only.
- Cached pages or a cached sitemap still carry the old rule after a release.
- A data field is read differently by two code paths, for example an unknown value treated as
  false by one.

## Confirm

- Find where each surface gets its decision. More than one implementation is the cause.
- Fetch a URL that was never requested before and compare with an old one: a difference only on
  old URLs points to caching.
- Compare the sitemap generation time with the release time.

## Handling

1. Index policy: define one pure rule that returns state, canonical and sitemap membership.
2. Template: make the robots tag and canonical read it.
3. Index policy: make the sitemap query and the change-ping job read it in the same commit, with
   tests.
4. Edge setting: after release, refresh or purge cached copies of the affected pages and sitemap
   files.
5. Owner action: approve any change that removes indexed pages.

## Do not

- Fix one surface only: the others keep sending the contradicting signal.
- Rely on the sitemap to remove a page: leaving it does not take a page out of the index.
- Block the URL in robots.txt to enforce noindex: a blocked page is never read.

## Verdict

The number to move is the count of sampled URLs where all surfaces agree with the intended
state; it should reach all of them on the next run after release (evidence level: check). Search
numbers follow only after recrawl. No control pages are needed. Note cache lifetimes as a
confounder.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/consolidate-duplicate-urls
- https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap
- https://developers.google.com/search/docs/crawling-indexing/block-indexing
