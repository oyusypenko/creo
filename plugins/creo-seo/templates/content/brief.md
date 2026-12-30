# Content brief: {{TOPIC}}

Site: {{SITE}}
Family: {{FAMILY}} ({{KIND}})
Locales: {{LOCALES}}
Written: {{DATE}}

## Reader and question

Who asks, in what situation, and the one question the page answers. Written by
the author from what is known about the site; no invented person or figure.

## Facts

Filled by the engine from the confirmed part of the facts file. Do not add to
this list by hand: run `content brief` with more `--fact` ids, or record a
business fact you cannot trace with `content add-to-confirm`.

{{FACTS}}

## Conversion page

Funnel step the page serves: {{PRIMARY_STEP}}

{{CONVERSION}}

## Internal link targets

Link only to pages that exist.

{{LINKS}}

## Outline

One top heading, then the sections that answer the question.

## Sources to read

Pages to read before writing, each with the statement it supports.

## Before the pull request

Run `content gate` on the draft. It must pass, or each failed check is
explained in the pull request.
