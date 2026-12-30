---
id: PRV-01
title: Names of private persons in indexable pages or slugs
class: privacy
modules: [programmatic]
stages: [prelaunch, launch, growth, recovery]
needs: [index_policy]
check_kind: manual
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

Search results for a person's name lead to a record page, or URL slugs and titles contain names
of private individuals taken from source data.

## Check

1. List the families whose records can be a person or carry a person's name (owners, contacts,
   sole traders).
2. Read the family rule: are person-type records indexable, listed, named in titles and slugs?
3. Sample slugs, titles and structured data and review them by eye.
4. Check sitemaps and change pings for those URLs.
5. Keep findings out of reports: give counts and families, not the names.

## Causes

- The source data mixes companies and individuals in one field.
- Slugs are generated from the display name.
- No record type flag exists, so persons pass the rule for organisations.
- Contact fields are rendered on public pages.

## Confirm

- Check how the source marks individuals and how reliable the mark is.
- Decide with the owner which persons act in a public role.
- Check whether names also appear in page text or markup.

## Handling

1. Index policy: noindex person-type records and remove them from sitemaps and pings; unknown
   type is treated as a person.
2. Template: build slugs from an identifier or organisation name, with redirects from old URLs.
3. Template: keep personal contact data off public pages.
4. Owner action: legal basis, takedown route and any removal request in a console.

## Do not

- Block the pages in robots.txt: the URL, with the name in it, can stay indexed and noindex is
  never read.
- Publish a list of affected names in a report or issue.

## Verdict

The number to move is indexable or listed person-type pages, to zero (evidence level: check).
Removal from results follows recrawl; console removals are for the owner only.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/block-indexing
