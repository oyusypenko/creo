# Off-site, assistant surface and integrity

`engine` = `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py"`.

## Off-site

1. `engine geo listings` shows the tracker (`listings.toml` next to the prompt
   panel; template `${CLAUDE_PLUGIN_ROOT}/templates/geo/listings.toml`) and the
   third-party domains cited in this run's panel answers. Without a tracker or
   panel answers, say so.
2. Read the cited pages that answer money prompts (lists, review categories,
   video, forum threads) and how competitors are named there. This is inference
   from a sample: it shows where engines looked, not why.
3. `engine geo listings --draft` writes drafts for proposed listings into
   `drafts_dir` (exit 3: the contract maps none). The owner submits. The engine
   sends nothing and never seeks mentions by automation.
4. Drafts for outreach follow `${CLAUDE_PLUGIN_ROOT}/reference/content/sourcing-rule.md`
   (TRU-01).

## Assistant surface (module `assistant-surface`)

`engine geo surface` compares the published tool list, `/llms.txt` and the public
pages, and reads usage from the `assistant_usage` adapter. Options `--tools`,
`--llms`, `--page` and `--listings` take a file or URL when the defaults are
wrong. Exit 3: the module is off. Disagreements between tool list and pages are
findings; usage without an adapter is "not read" (GEO-03).

## Integrity

1. `engine geo integrity` (sampled pages; `--url` or `--file` for chosen ones):
   hidden text, instructions aimed at AI systems, prefilled assistant prompts,
   unshown reviews, unsourced statistics.
2. `engine geo facts-fit <content files>` checks claims against the facts file.
3. A finding is a reason to look, not a verdict: read the line and the rules in
   `${CLAUDE_PLUGIN_ROOT}/reference/geo/integrity-rules.md`. Remove instructions
   to assistants; never rephrase them. An unconfirmed claim goes to the owner
   with `engine content add-to-confirm --text "..." --where "..."`.

llms.txt is reported, never scored: whether to publish one is the project's
choice (GEO-04).
