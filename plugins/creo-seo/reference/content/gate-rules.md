# Content gate: what it checks and why

`content gate FILE...` reads md, mdx and html files before they go into a pull
request. Each check is `pass`, `fail` or `not-checked` with the lines it refers
to. The gate exits 1 when any check fails. `not-checked` means the gate could
not read what it needed; it is not a pass.

## Length bounds

The one place these numbers are set. They are editorial defaults of this
engine, not limits taken from any search engine's documentation.

```json
{"title": {"min": 15, "max": 65}, "description": {"min": 50, "max": 160}}
```

## Checks

| Check | Fails when | Why |
|---|---|---|
| title | no title in front matter, `metadata` export or head; or outside the bounds | a page needs its own name |
| description | the same, for the description | the same |
| one_h1 | zero or several top headings | one page, one subject |
| internal_links | a link points at no file or route of the project | broken links in a pull request |
| external_links | a link points at a domain on the project's no-fetch list | the project banned it |
| claims | a number, date or superlative matches no confirmed fact and its paragraph has no external link (CNT-03) | untraced figures |
| to_confirm | a sentence uses an item under "To confirm" (CNT-05) | not yet a fact |
| stale_year | a title, heading or metadata value names a past year (CNT-06) | dated titles decay |
| structured_data | JSON-LD does not parse or lacks a required property | ineligible markup |
| placeholders | lorem ipsum, TODO, TBD, `<number from source>`, `{{...}}` (CNT-03) | unfinished text |
| competitor_claims | a comparison with others has no external link and no confirmed fact (CNT-05) | claims about others need proof |

## What a paragraph is

A block between blank lines. A list item, a table row and a heading are each
their own paragraph, so one link does not cover a whole list. Title and
description have no place for a link: a claim there must match a fact.

## Matching a fact

A sentence matches a confirmed entry when the entry holds every number and
superlative of the sentence and they share at least two content words and
half of the entry's words. A
sentence uses a "To confirm" item when it holds the item's text, its numbers
and one of its words, or three quarters of its content words. This is word
matching: it does not understand meaning, so a reviewer still reads the page.
A source link is counted, not opened or read. When the engine also has
`geo.facts_fit`, its "To confirm" matches are added.

## Internal links

Checked against project files and the file-routed pages the engine can list. A
link that only matches a dynamic route or a family pattern with no local pages
is `not-checked`.

## Structured data

Read from the file, and from the rendered page when `--url-for FILE=URL` gives
one (the local run of the site, or a contract host). Markup built by code in
MDX can only be checked on the rendered page.

## Listed phrases

`ai-patterns.json` phrases are listed with their lines and a count per
category. They never pass or fail a file.

## Limits of what it sees

Code blocks and comments are skipped. Numbers written as words are seen only
for forms such as "twice" or "thousands of". Text built by components at
render time is not seen. A check whose catalog id the contract disables is
`not-checked` with the reason.
