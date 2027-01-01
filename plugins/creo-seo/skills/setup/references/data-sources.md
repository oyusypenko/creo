# Data sources interview

Ask what exists, then how it is read. Declare only what the person confirms. A
capability not declared is unsupported; `access = "none"` declares it absent.

## Capabilities

| Capability | Typical source | Access modes |
|---|---|---|
| `search_performance` | Google Search Console | api, mcp, browser, csv |
| `search_ai_performance` | Google generative-AI report | api, browser |
| `index_totals` | Search Console page indexing | browser, csv |
| `url_inspection` | Search Console inspection | api, browser |
| `sitemaps_status` | Search Console sitemaps | api, browser |
| `bing_performance` | Bing Webmaster Tools | api, browser, csv |
| `bing_ai_performance` | Bing AI citations | browser, csv |
| `links` | either console | api, browser |
| `crawler_logs` | CDN or server logs | command, mcp |
| `analytics` | product or web analytics | stats, command, mcp, api |
| `outcomes` | the product's own database | stats, command, csv |
| `assistant_usage` | the product's MCP server or API | stats, command |
| `ai_panel` | sampled assistant answers | browser, provider |
| `edge_config` | CDN or edge settings in front of the site | mcp, export, browser |
| `market_links`, `market_keywords`, `market_ranks`, `market_ai`, `market_crawl` | a third-party SEO data service | mcp, export, browser |

At least one of `search_performance` or `bing_performance` is required outside
stage `prelaunch`.

```toml
[sources.url_inspection]
provider = "google-search-console"
access = "api"
credentials_env = "GSC_KEY_FILE"
sample_per_family = 200
```

## What to say about each mode

| Mode | Say this |
|---|---|
| `api` | The engine's own client; the most repeatable. Needs a key the owner provides through an environment variable (or the user-level file named by `CREO_SEO_CREDENTIALS_FILE`). The contract holds the variable's name only. Never ask for the value in chat. Google clients need their Python libraries; a missing one is reported with exit 3 |
| `mcp` | A connected data server, recognised by what it can do (`${CLAUDE_PLUGIN_ROOT}/reference/connected-servers.md`). An interactive read: an unattended run may not have it |
| `browser` | A signed-in session the owner keeps. The lowest grade of evidence: table exports stop at 1,000 rows, rows do not add up to totals, a "not available" value can look like zero, and a sign-in page means "not read". The owner must allow it under the vendor's terms; whether those terms permit an agent to read the console is not verified. Declare it only after the owner says yes. Recipes: `${CLAUDE_PLUGIN_ROOT}/reference/console-recipes/` |
| `csv` | The owner drops an export into the runs folder. Same 1,000-row and zero caveats; someone has to remember it every week |
| `command` | A project script that prints the port's JSON envelope, listed under `[adapters]` |
| `stats` | The statistics panel endpoint under `[stats]` |

`edge_config` is only for a site with a CDN or worker in front (module `edge`).
Nothing is changed there; the record is filled per
`${CLAUDE_PLUGIN_ROOT}/reference/console-recipes/edge-config.md`.

Other entries, only when wanted: `[sources.indexnow]` (`access = "api"`,
`key_env`), `[sources.web_vitals]` (`key_env`), `brand_terms` on
`search_performance` for the branded split.

## Market data service

Ask whether the project has a third-party SEO data service (a link index, a
keyword database, a rank tracker, an index of AI citations, a site crawler),
which one and how it is read. A free tier usually covers only the owner's own
verified site. Ask also whether its project already tracks searches and has the
search console connected. Declare every capability it can give, with `provider`
and `access` (`metered = false` where reading is free), and name the competitors:

```toml
[sources.market_links]
provider = "<service>"
access = "mcp"                    # mcp | export | browser | none
[market]
competitors = ["rival-one.example"]   # at most 5 hosts
units_per_month = 100000          # optional cap on metered units
```

A no is an answer too; write it, once:

```toml
[market]
service = "none"
```

With a service and no competitors named, `market plan` shows sites that compete
for the same searches once `market_keywords` holds them; the owner chooses.
Its numbers are estimates. Under the read-only start create nothing in the
service. A verification tag, file or analytics script it asks for is an
action-plan item for the owner, never something setup adds.

## Policy questions to ask here

- AI crawlers: does the owner allow or block training crawlers
  (`[policy.ai_crawlers] training`)? There is no default; leave it out when
  they have not chosen.
- Paid APIs: `ask` (default), `never`, or `capped`.
- Domains the engine must never request (`policy.no_fetch_file`).

## What the project still has to provide

- `live_check`, `family_counts`, `index_policy` and other adapters: project
  work. Describe the port (rows are in the engine's schemas; `doctor --probe`
  validates them). Setup does not write product code.
- Outcomes and the funnel: propose the smallest change that exposes counts
  without personal data. Read the specification,
  `${CLAUDE_PLUGIN_ROOT}/docs/STATS-PANEL-SPEC.md`; the levels L0 to
  L3, the SQL views and an adapter to start from are in
  `${CLAUDE_PLUGIN_ROOT}/reference/stats/README.md`. L0 is one command
  adapter.
- `stats check` reports the panel level once something is declared:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" stats check
```

Exit 3: nothing is declared yet. That is expected on a new project.
