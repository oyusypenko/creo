# Phase 1: measure

`CLI` stands for `python3 "<plugin root>/scripts/creo_seo.py"`, written out in
full with the path SKILL.md shows. Pass `--today <run date>` where accepted.

The goal: every capability in the plan ends as **read** or as **not read with a
reason**. A failed read is retried at most once and never blocks the run.

## 1. Readings, by the "how" of the plan line

| how | Do |
|---|---|
| `script` | `CLI data pull <capability>` |
| `adapter` (a capability) | `CLI data pull <capability>` |
| `adapter` (`live_check`, `family_counts`) | `CLI weekly adapters`, once |
| `owner_file` | If the export is in the run folder: `CLI data pull <capability> --file <export>`. If not, run `CLI data pull <capability>` so the gap is stored, and ask the owner under "Needs the owner" |
| `agent`, access `browser` | Section 2 |
| `agent`, access `mcp` | Follow `reference/connected-servers.md`, then `CLI data ingest <capability> --file <record>` |
| `agent`, a `market_*` capability | `CLI market plan --routine weekly --run-date <run date>`: read usage, then only what it marks due (links, tracked positions, AI citations, crawl state) and the free console figures it lists (`search_performance`, variants `queries` and `daily`) by the recipe, within the units cap, then `CLI data ingest <capability> --file <record>`, then `CLI market check --run-date <run date>`. Cap used up (exit 1): read nothing. Estimates, never part of the verdict |
| `provider` (`ai_panel`) | Not read here: the geo workflow runs the panel |

Exit 3 means unavailable now; the reading is stored with the reason, so go on.
Exit 1 "already exists" means it was read earlier in this run date: leave it.
Exit 1 "invalid" means the record or adapter output is wrong: fix your record
once; an adapter fault goes to the report. Exit 2: check the command.

## 2. Console readings in a signed-in browser

1. Read `reference/console-recipes/README.md`, `browser-read-record.md` and the
   recipe of the console (`google-search-console.md`, `bing-webmaster.md`).
   Read only: no Export, Submit, Request indexing or settings control.
2. Do all readings of one console together, then close the tabs you opened.
3. Write each record as JSON into `<run folder>/records/<capability>.json`,
   then `CLI data ingest <capability> --file <record>`.
4. For 28-day comparisons, ingest two page tables with `--variant last28` and
   `--variant prev28` (see the recipe).
5. No browser, signed out, or a bot check: still ingest a record, so the reason
   is stored. Minimum for a failed read:

```json
{"capability": "search_performance", "console": "google-search-console",
 "report": "Performance", "property": "<property>", "filters": "none",
 "date_range": null, "timezone": "unknown", "retrieved_at": "<UTC time>",
 "data_through": null, "method": "page text", "rows_seen": 0,
 "rows_reported": null, "truncated": false,
 "not_read": ["no signed-in browser in this run"], "state": "not_read",
 "status": "unavailable", "signed_in": true, "totals": {}, "rows": [],
 "second_reading": null}
```

Use `"signed_in": false` when the console asked to sign in, and list "sign in to
<console>" under "Needs the owner".

## 3. The live site

`CLI site verify` against the live site (no `--base`, so it sends requests to
the public site; a test walk uses `--base <local url>`). Exit 1 means findings,
not a failed run: keep them for the diagnose step, and check any "missing" item
a second time with `CLI site page <URL>` before reporting it.

## 4. Page families (only when the contract declares families)

1. `CLI families counts`.
2. Index coverage, when `url_inspection` is declared:
   - access `api`: `CLI families sample --out <run folder>/sample.txt`, then
     `CLI data pull url_inspection --urls <run folder>/sample.txt`, then
     `CLI families coverage`.
   - access `browser`: take a small sample (`families sample -n 3 --out ...`),
     inspect those URLs, ingest the record (state `sampled`), then
     `CLI families coverage`.
3. `families coverage` exits 3 where `url_inspection` is not declared: the
   coverage is unavailable, not zero.

## 5. Outcomes, deploys, updates

1. `outcomes` and `analytics` are covered by section 1. Where the contract has
   a `[stats]` section or an `outcomes` adapter, also store the reports later
   lists use: `CLI stats read funnel --save`, `CLI stats read families --save`,
   `CLI stats read annotations --save` (deploys for the timeline). A report the
   endpoint does not serve is unavailable; go on.
2. `CLI data pull algorithm_updates` (in the plan as `script`; it requests the
   public search status feed over the network). Its file,
   `<run folder>/readings/algorithm_updates.json`, is passed to the gate.
3. `CLI data exclude-days --add <date> --reason "<why>"` for days of machine
   traffic you identified (an impression spike with almost no clicks).

## 6. Close the phase

`CLI data status`: every declared capability has a line. For one that has none,
read it or ingest a failed record. Numbers not held in any stored reading (for
example a listing count the owner keeps) are passed later with
`weekly record --set column=value[:state[:reason]]`, never typed into the row.
