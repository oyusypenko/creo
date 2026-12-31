---
id: CNT-07
title: Translation leftovers on localised pages
class: content
modules: [locales]
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: script
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Localised pages show model chat messages or refusals, untranslated keys, translated product or
brand names, mixed languages, or links that lead to missing pages.

## Check

1. Build the site and take pages of every locale.
2. Lint for model message phrases, raw keys, unfilled variables and markup artefacts.
3. Check a protected list of product names appears unchanged.
4. Check internal links resolve for the same locale.
5. Compare structure (headings, lists, links) with the source language page.

## Causes

- Machine translation output was saved without validation.
- The glossary of protected terms was missing.
- Link paths were translated along with the text.
- Source changed and translations were not regenerated.

## Confirm

- Search the translation files for the same strings to see whether the fault is in data or
  template.
- Check whether the broken link exists in the source language.
- Sample by a reader of the language for meaning; lint cannot judge it.

## Handling

1. Content: fix or regenerate the affected strings.
2. Template: add the lint to the build so it fails on findings.
3. Index policy: noindex a locale page whose translation is not acceptable, and remove it from
   hreflang.
4. Owner action: choose who reviews each language.

## Do not

- Publish more locales while the lint fails: faults multiply.
- Fix only the built output: the next build restores it.

## Verdict

The number to move is lint findings per locale, to zero (evidence level: check). Search numbers
per locale follow slowly, if at all.

## Evidence

-
  https://developers.google.com/search/docs/specialty/international/managing-multi-regional-sites
- https://developers.google.com/search/docs/essentials/spam-policies
