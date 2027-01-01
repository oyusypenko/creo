# Access: what AI agents can fetch

`engine` = `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py"`.

## Fetch as each agent

1. `engine geo access`. It fetches sampled pages with each agent's user agent and
   reports robots decisions, answers (ok, blocked, challenge, error) and
   snippet controls, per class: training, search, user-triggered.
2. Exit 1: read each finding. A search crawler refused comes first: a page must
   be fetchable and snippet-eligible before anything else matters.
3. Limits to state: rules that decide by source address or signature cannot be
   seen from outside, and `user_agent_only` results are not proof a real bot
   passed. Confirm with edge or crawler logs.
4. With a log export from the project or CDN: `engine geo botlogs --file <log>`
   (`--save` stores it as the run's reading, `--ip-ranges` verifies addresses).
   Without logs: "bot traffic: not read".

For a closed or undeployed site add `--base <local_url>`; a closed site reports
its own closed state as blocked crawlers.

## The edge in front of the site

When `sources.edge_config` is declared, the CDN may refuse or challenge an agent
that robots.txt allows. Record what it is set to do with
`${CLAUDE_PLUGIN_ROOT}/reference/console-recipes/edge-config.md` (change
nothing), then `engine data ingest edge_config --file <record.json>` and
`engine audit run --checks edge`. Findings are `EDG` entries; the owner applies
the fix. Not readable: "edge: not read".

## The three classes and the owner's choice

| Class | What it is | Who decides |
|---|---|---|
| Training | Crawlers collecting content for model training | The owner. Never chosen for them |
| Search | Crawlers that build an assistant's or engine's search index | Allowed by default; blocking removes the site from that surface |
| User-triggered | Fetches made for one person's request | robots.txt may not bind them; control is at the edge (`${CLAUDE_PLUGIN_ROOT}/reference/hosting/`) |

Token list, what each honors and when it was last verified:
`${CLAUDE_PLUGIN_ROOT}/reference/crawler-matrix.json`.

The recorded choice is `[policy.ai_crawlers]` in the contract, and
`geo robots` takes it from there. Exit 4: the owner has not chosen (GEO-05).
Ask the person once, in plain words: allow or block training crawlers, and pass
only their answer with `--training`. Record nothing yourself; tell them the
contract line to add. Unattended: put it under "Needs the owner" and generate
no file. Never choose for them.

The choice is about hosts with pages. An API or tool server that blocks every
crawler is correct and no question for the owner.

## Proposing a robots file

In stage `prelaunch` a closed site is the expected state, not an access defect.

1. `engine geo robots --out <temporary file outside the repo>` (add
   `--training allow|block` only with the owner's answer).
   It takes the general rules from the served robots.txt (`--from FILE` to use
   another, `--disallow PATH` for more private paths) and repeats them in every
   named group, because a named group replaces the general one (CRW-03).
2. Compare it with the served file and the repository's source of robots.txt.
   Check that no private rule is lost and nothing is opened that the project
   meant to close. A closed site's `Disallow: /` is carried into the result.
3. Show the difference. It reaches the site only as a pull request that warns in
   its first line that robots rules change, per
   `${CLAUDE_PLUGIN_ROOT}/reference/change-workflow.md`, and only when the owner
   asks. Relay the command's notes (for example a CDN adding its own
   content-signal line).

## Also in this part

The Search Console generative-AI setting is an owner action: ask whether it was
left included. Never toggle it.
