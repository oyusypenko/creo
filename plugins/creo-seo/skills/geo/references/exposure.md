# First-party exposure

What the engines and the site itself report. `engine` =
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py"`.

## Get the readings

1. `engine data plan` shows for each capability who reads it: a script, a command
   adapter, an export file or you in a browser.
2. For `search_ai_performance`, `bing_ai_performance` and `outcomes` (or
   `analytics`), where declared:
   - script or adapter: `engine data pull <capability>`;
   - export file: place it as the command's message says, then `data pull`;
   - browser: follow the recipe the plan names, write a browser-read record
     (`${CLAUDE_PLUGIN_ROOT}/reference/console-recipes/browser-read-record.md`)
     and `engine data ingest <capability> --file <record.json>`. Page tables for
     a 28-day comparison use `--variant last28` and `--variant prev28`.
3. Exit 3 gives the reason (not declared, credential not set, export missing).
   Report it; do not replace the source.

## Read them

1. `engine analyze exposure` prints three columns by family and page: Google AI
   impressions and clicks, Bing AI citations, assistant sessions. They measure
   different things: never add them or compare their sizes. Exit 3: no AI
   exposure source is declared.
2. `engine analyze ai-reads` gives pages gaining and losing over 28 days and
   pages shown and not clicked. Lists to read against each page's purpose, not
   alarms. The data has no query and no position.
3. Exit 0 with status `not_read` means the reading is missing: read the status
   line, not only the exit code.

Limits to state with the numbers: assistant referrals are a floor (many visits
carry no referrer, and never reassign direct traffic to AI); Bing citation data
is sampled and citations are not clicks; see
`${CLAUDE_PLUGIN_ROOT}/reference/search-engine-rules.md`.
