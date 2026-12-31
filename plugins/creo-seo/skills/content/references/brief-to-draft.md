# From brief to draft

## What to give the seo-writer agent

- The project folder, the brief path, and the draft path inside the drafts
  folder (same format as the site's content files: md, mdx or html).
- The confirmed facts to use (ids and text) and the "To confirm" items to avoid.
- The local rules and voice notes from product context that apply.
- One existing page of the family as the model for front matter, structure and
  link style.
- The locale. One file per locale; a translated page is not left with source
  language parts (CNT-07).
- The command to run until it passes:
  `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" content gate <draft> --family <id>`,
  and what to report when it cannot fix a failure.

## Fill the brief first

Before handing over, you write the brief's author sections (reader and question,
outline, sources) from what is known about the site; the writer agent has no
network. Each source is a page actually read, with the statement
it supports. No invented persona.

## Editorial checks the gate cannot make

1. **Intent.** The page answers the one question early and completely. A visitor
   looking for a tool, a price or a comparison gets that, not an essay.
2. **Specifics.** Prices, limits and dates the reader needs are visible text and
   match the facts file, not only markup.
3. **Internal links.** Link from the page to the conversion page and related
   pages that exist, and name the pages that should link to it (IDX-04).
4. **Scaled content.** One page with its own information. No set of near copies
   for query variants; a template family change follows the staged rollout in
   the catalog (`catalog show IDX-09`, `catalog show CNT-01`).
5. **Truth.** No ranking that puts the product first without saying who wrote
   it; comparisons with rivals carry their sources (CNT-05).
6. **Dates.** No year in a title, and no new "updated" date without a real
   content change (CNT-06).
7. **Markup.** Structured data describes what the page shows (CNT-04).

## Refreshing a page

Record `site page <URL>` first and compare after: an unintended drop in words,
headings or links stops the change. Keep the URL. Say what changed and why.
