# How the prompt panel is sampled and read

The panel measures how often assistants name the product and cite its pages for
a fixed set of buyer prompts. It is a sample, never a census.

## The panel file

`prompt_panel` (template: `templates/geo/prompts.toml`): a version, brand terms,
engines, prompts (id, text, intent, target family) and runs per prompt. Prompts
are written as a buyer asks them and never contain the brand. Change anything
and raise the version.

## Running it

1. `panel plan` checks `panel.run` (allowed once a month unless an approval says
   otherwise) and lists what is still to run.
2. Browser route: follow `reference/console-recipes/ai-assistants.md`, then
   `panel ingest --file answer.json` for each answer. The first stored answer
   writes `panel.run` to the console-actions ledger.
3. Provider route (`sources.ai_panel` access `provider` with a `command`):
   `panel run` calls the command once per pending prompt and run, each call
   behind `paid.api_call`. The command gets `--engine`, `--prompt-id`, `--run-n`,
   `--panel-version` and `--prompt`, and prints one answer as JSON
   (`schemas/panel-answer.schema.json`).

Raw answers stay under `<run folder>/panel/`. A second answer for the same
prompt and run gets its own file. A refused answer is kept under
`panel/rejected/`.

## What is computed

- n: answers actually read, one per engine, prompt and run. A `not_read` answer
  is not a "no mention": it is left out of n and counted apart.
- Mention rate: share of those answers whose text contains a brand term.
- Citation rate: share that cite a URL on one of the contract's hosts.
- Both carry n and a Wilson 95 percent interval.

The intervals treat every answer as independent. Answers to one prompt are
alike, so the real uncertainty is probably wider than shown.

## Reading a change

A change is reported only when the two intervals do not overlap; otherwise "no
change shown". That is a strict rule: small real changes will not show. Runs are
compared only with the same panel version, set of prompts read, route and
web-search mode; anything else is "not comparable".

## Engines

Read each engine on its own. Rates are never averaged across engines. `panel
report` also prints a pooled rate over all answers, because the run record has
one `panel_mention_rate` column; it moves with the mix of engines and is not a
measure of any one of them.

Signed-in web answers and provider answers differ and are never compared.

## Off-site reading

For answers that do not name the brand, the third-party domains cited are counted
(`geo listings`). This is inference from samples: it shows where engines looked,
not why.
