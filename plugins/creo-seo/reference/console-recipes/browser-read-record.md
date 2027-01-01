# Browser-read record

One record per report view read in a browser, including failed reads. Store it
with the week's evidence under the contract's `runs_dir`.

## Fields

| Field | Content |
|---|---|
| `capability` | Contract capability, for example `search_performance` |
| `console` | `google-search-console`, `bing-webmaster` or the assistant |
| `report` | Report name as the console shows it |
| `property` | Property or site exactly as selected |
| `filters` | Every filter, search type, breakdown and tab; `none` if none |
| `date_range` | First and last date the report shows, not only the preset name |
| `timezone` | As the console states it; `unknown` if not stated |
| `retrieved_at` | UTC time of the read |
| `data_through` | Last date with data (the data date) |
| `method` | `page text`, `embedded series`, `table cells`, `screenshot`, `export file`, `connector` (read through a connected server) |
| `rows_seen` | Rows you actually collected |
| `rows_reported` | The count the console states; empty if it states none |
| `truncated` | `true`, `false` or `unknown` |
| `not_read` | Sections, columns or tabs not read, each with a reason |
| `state` | `measured`, `sampled`, `estimated`, `not_read` or `unavailable` |
| `status` | `ok`, `partial` or `unavailable` |
| `signed_in` | `false` when the console asked to sign in; every value is then `not_read` |
| `totals` | Metric to number or null, from the chart or summary cards; names below |
| `rows` | List of row objects, shaped as in `reference/readings.md`; `[]` if none |
| `second_reading` | `null`, or `{"retrieved_at", "totals"}` of an independent second look |

| `explicit_none` | Optional. Metrics for which the console displayed an explicit no-issues statement: `manual_actions`, `security_issues` |

Every field above except `explicit_none` is required; write `null` where there
is nothing to put.

`totals` names per capability: `clicks`, `impressions` (search, AI and Bing
performance); `indexed`, `manual_actions`, `security_issues` (`index_totals`,
the last two as counts); `indexed` (`bing_performance`); `citations`
(`bing_ai_performance`); `linking_domains` (`links`); `sessions_ai`,
`sessions_organic` (`analytics`). A zero is kept only when `second_reading`
shows the same zero. The one exception: a console that shows a statement such
as "no issues detected" has said zero. Name those metrics in `explicit_none`;
they are stored as 0 without a second reading. An empty list, a blank page or a
page that did not load is never such a statement.

Hand the record to the engine with
`creo_seo.py data ingest <capability> --file record.json`.

The reading travels in the same envelope as any port (`access = browser`, or
`mcp` when the contract declares it; `source` names the console and report);
see PROJECT-CONTRACT.md section 5.

## Example

```json
{
  "capability": "search_performance",
  "console": "google-search-console",
  "report": "Performance, by page",
  "property": "<property>",
  "filters": "search type web",
  "date_range": { "from": "2027-01-01", "to": "2027-01-07" },
  "timezone": "unknown",
  "retrieved_at": "2027-01-11T08:00:00Z",
  "data_through": "2027-01-07",
  "method": "table cells",
  "rows_seen": 1000,
  "rows_reported": null,
  "truncated": true,
  "not_read": ["branded split: filter not available"],
  "state": "measured",
  "status": "partial",
  "signed_in": true,
  "totals": { "clicks": 41, "impressions": 2300 },
  "rows": [],
  "second_reading": null
}
```

## Rules

1. **Totals come from the chart or summary cards.** Never sum table rows: rows
   are a top selection, some queries are withheld, and aggregation differs
   between chart and table. If the summary cannot be read, the total is
   `not_read`.
2. **Exactly 1,000 rows means truncated.** Set `truncated = true`, also when
   the console states no total. Fewer rows than `rows_reported` is also
   truncated. A truncated list is a list of examples: never conclude that an
   absent item has no data.
3. **An exported zero is ambiguous.** A value a console shows as not available
   (`~` or `-`) becomes 0 in an export. Record a zero that came from an export
   as `not_read` unless a second reading (the on-screen report or another
   route) confirms it. On screen, `~` or `-` is `not_read`, never 0.
4. **Data date is not run date.** Consoles lag by days, and lag differs by
   report. Write the last date the data covers in `data_through`, and use it
   for `google_data_date` and `bing_data_date`. Never call a seven-day sum
   "last week" without its two dates.
5. **A window must be full.** A "7 days" figure covering fewer days is
   `partial`; recompute it from the daily series or leave the cell empty.
6. **Newest days may be preliminary** (often a dotted line). Note it, or end
   the window before them. Compare equal windows only.
7. **A failed read is recorded**, with the reason: `signed_out`, `no_access`,
   `quota`, `timeout`, `layout_changed`, `bot_check`, `truncated_result`.
   Leave the run-record cell empty and add `column:reason` to `not_read`.
8. **Nothing falls back silently.** If the number came from a different route
   than declared, name both routes and why.
9. **A surprising value needs a second reading** (screenshot or a fresh load)
   before it raises an alarm or enters the run record.
10. Keep no personal data: no account address, no user names from the console.
