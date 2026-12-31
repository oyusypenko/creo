# Statistics panel: how a product reaches levels L0 to L3

The specification is `${CLAUDE_PLUGIN_ROOT}/docs/STATS-PANEL-SPEC.md` in the plugin's
repository. The schemas are in `schemas/stats/`. All commands below are
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" stats ...`.

## Files here

| File | Use |
|---|---|
| `classifier.sql` | Generated. Channel and AI source from stored touch fields |
| `classifier.js` | Generated ES module, `classify({referrer, utm_source, utm_medium, click_id})` |
| `aggregate-views.sql` | Views, suppression and a dedicated read-only role |
| `funnel-adapter.py` | Command adapter for level L0 |
| `saved-query.md` | Backing a report with a product-analytics saved query |

The two classifiers are generated from `reference/channel-ruleset.json`; do not
edit them. Regenerate with `python3 scripts/creo_seo/stats/channels.py`.
`click_id` is the name of a click-id parameter (`gclid`), never its value.

## L0: one command

1. Write an adapter that prints the `funnel` report for `--from` and `--to`
   (start from `funnel-adapter.py`).
2. Declare `adapters.outcomes` and `sources.outcomes.access = "command"`.
3. `stats check`, then `stats read funnel`.

## L1: three routes and a token

1. Record first touch per account at sign-up, server side.
2. Serve `GET <endpoint>/meta`, `/health` and `/reports/funnel` (by channel).
3. Require a bearer token scoped to these GET routes only; not an admin
   session token. Rate limit with 429 and `Retry-After`.
4. Declare `[stats]` with `spec`, `endpoint` and `token_env`. Put the token in
   the environment or the engine's credentials file, never in the repository.
5. `stats check`.

## L2: the site

Add `landing`, `families` and `crawlers`, and `assistant` when the product has
an assistant surface (then `meta.mcp_semconv_version` is required).

## L3: full

Add `revenue` by channel with `meta.currency`, `annotations`, and
`health.coverage.signups_with_self_reported`. The panel's search, AI and
change blocks read the run record and ledgers that the weekly run commits.

## Rules the checker enforces

- Counts, never rates.
- A breakdown cell from 1 to `min_group - 1` is `"suppressed"`. `0` (nothing),
  `null` (not collected) and `"suppressed"` stay three different answers.
- Channels come from the ordered list; `test` is excluded.
- Engine-reported, site-observed and panel-sampled AI numbers are never summed.
- Windows are inclusive dates in UTC, weeks start on Monday.
- Steps after sign-up are cohort counts and cannot exceed sign-ups.
- No e-mail, account id, IP address, user agent or names.

## Daily check

`stats watch` reads the reports, prints each alert rule as open, clear,
unknown or not checked, and exits 1 when one is open. It changes nothing and
schedules nothing; run it from whatever scheduler you already use.
