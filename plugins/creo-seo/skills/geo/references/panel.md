# Sampled visibility: the prompt panel

Method and meaning of the numbers:
`${CLAUDE_PLUGIN_ROOT}/reference/geo/panel-method.md`. `engine` =
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py"`.

## Before running

- `panel plan` exit 3: the panel is not set up. It needs `paths.prompt_panel` and
  `sources.ai_panel` with access `browser` or `provider` in the contract. Offer a
  starting panel from `${CLAUDE_PLUGIN_ROOT}/templates/geo/prompts.toml`:
  buyer prompts without the brand, taken from product context and real queries,
  each pointing at a family. The owner approves the wording; any later change
  raises `version`.
- Exit 4 or 1: this month's run is used up or not approved. Report it under
  "Needs the owner"; do not add the approval yourself.
- Exit 0: it lists engine, prompt and run still to do.

## Running

**Provider route** (`sources.ai_panel.command`): `engine panel run [--limit N]`.
Each call is a paid call checked against `policy.paid_api`; exit 1 or 4 means it
did not run. Under `ask`, first ask the owner, quoting the number of paid calls
from `panel plan`; only after a yes run
`engine panel run --limit N --owner-said "<the owner's words>"`. The yes covers
that one run. Unattended: skip it and list it under "Needs the owner".

**Browser route:** needs a browser tool and assistants already signed in. Follow
`${CLAUDE_PLUGIN_ROOT}/skills/baseline/references/chat-assistants.md` and the
recipe `${CLAUDE_PLUGIN_ROOT}/reference/console-recipes/ai-assistants.md` (new
chat per run, prompt unchanged, full answer, cited URLs). For each answer write
a JSON file outside the repository with: `panel_version`, `prompt_id`, `run_n`,
`engine` (the id used in the panel file), `model`, `at`, `web_search`
(`yes`, `no`, `unknown`), `answer_text`, `cited_urls` (URLs only),
`route: "browser"`, `state` (`sampled` or `not_read` with `reason`), and
`locale`, `personalization` where seen. Then
`engine panel ingest --file <answer.json>`. Exit 1 or 2 means the answer was
refused; read why and fix the record, never the answer text.

Stop an assistant at a sign-in, bot check or rate limit: record the rest as
`not_read`. No browser tool, or an unattended run without one: "panel: not read".

## Reading

`engine panel report`. Per engine: mention rate and citation rate with n and
interval, against the previous run of the same panel version. Report "no change
shown" as written. The pooled line moves with the engine mix; do not quote it as
a result. With small n the intervals are wide; say how wide.
