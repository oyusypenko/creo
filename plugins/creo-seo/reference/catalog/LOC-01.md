---
id: LOC-01
title: hreflang lists missing locales or disagrees with the canonical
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

Search results show the wrong language version, consoles report alternate or duplicate
pages with another canonical, or some locale versions drop out of the index.

## Check

1. Sample pages per family and locale, from sitemaps.
2. Read hreflang from HTML, response headers or sitemap, whichever the site uses.
3. Every listed alternate must answer 200, be indexable and be its own canonical.
4. Every alternate must list the source page back (reciprocity) and itself.
5. The canonical of each locale page must point to itself, not to another language.
6. Check language and region codes are valid, and `x-default` if used.

## Causes

1. The alternate list is built from the site's locale list, not from the pages that exist.
2. All locales canonical to the default language.
3. A framework emits a second set of alternates in headers that disagrees with the HTML.
4. Host, protocol or trailing-slash differences between alternates and canonicals.
5. A locale page is noindex or redirects but is still listed.

## Confirm

- Missing pages: listed alternates answer 404 or redirect.
- Canonical clash: the alternate's canonical is another URL.
- Two sources: header and HTML alternates differ for the same page.

## Handling

1. Build alternates only from locale versions that exist and are indexable. (template)
2. Give each locale page a self-referencing canonical. (index policy)
3. Keep one source of alternates and turn the others off. (template)
4. Align sitemaps with the same list. (index policy)

## Do not

The seed list records none. In line with the engine's rules:
- Do not canonical a translation to the default language while also listing it as an alternate:
  the two signals contradict each other.

## Verdict

Sampled reciprocity and canonical agreement reach 100%. Later, fewer alternate or duplicate
reports and impressions on the right locale pages. Control: families not changed.
Hold: the contract's `hold_weeks`.
Confounders: recrawl delay across many locale URLs, core updates.

## Evidence

- Seen on 2 of the reviewed sites.
- Google, localized versions of your pages: https://developers.google.com/search/docs/specialty/international/localized-versions
