---
id: LOC-02
title: Translated chrome wraps single-language data
class: locales
modules: [locales]
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: script
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

Locale versions of a record or listing page have translated menus and labels but the main
text is the same single language. Locale copies are crawled and not indexed, or reported
as duplicates.

## Check

1. Sample one item per family in every locale.
2. Extract the main content, leaving out navigation, header and footer.
3. Measure the share of main-text blocks identical across locales.
4. A locale page whose main text is mostly identical to the source-language page is not a
   translation. Set the threshold in the local rules file.
5. Cross-check the `lang` attribute and hreflang against the language of the main text.

## Causes

1. The data source exists in one language and only the interface is translated.
2. Missing translations fall back silently to the default language.
3. A translation job did not run for some records.

## Confirm

- Source data: the field is single-language in the data model or feed.
- Fallback: some locales have translated text for other records of the same family.
- Failed job: the untranslated records share a creation window or a job error.

## Handling

1. Index only the source-language version of single-language records; keep the others
   usable for visitors but noindex and out of sitemaps and hreflang. (index policy)
2. Never noindex a version that has clicks in the lookback period without the owner's yes. (owner action)
3. Where translation adds real value, translate the data itself, with review. (content)
4. Mark untranslated passages with their own `lang` attribute. (template)

## Do not

- Do not index every locale copy of single-language data: it multiplies near-duplicate pages
  that compete for crawling and add nothing for the searcher.

## Verdict

Indexed share of the source-language pages and clicks on them; crawl hits on the removed
copies should fall. Control: a family or locale left unchanged. Hold: `hold_weeks`, and
often longer for recrawl.
Confounders: core updates, seasonal listings, the noindex itself lowering total indexed count.

## Evidence

- Seen on 2 of the reviewed sites.
- Google, managing multi-regional and multilingual sites: https://developers.google.com/search/docs/specialty/international/managing-multi-regional-sites
