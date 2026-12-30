# Google Search Console readings

Follow `README.md` first. Every reading gets a record (`browser-read-record.md`).
Base: `https://search.google.com/search-console`. `<property>` is
`sources.<capability>.property` from the contract, URL-encoded in
`resource_id` (a domain property looks like `sc-domain%3A<host>`, a URL-prefix
property like `https%3A%2F%2F<host>%2F`).

## Getting in

1. Add `&authuser=0` to every URL: several accounts can be signed in, and the
   index of the one with access changes after a new sign-in.
2. On "you don't have access to this property", try `authuser=1`, `2`, `3`.
   Keep the one that works for the whole run.
3. None works, or a sign-in page appears: record `not_read` (`no_access` or
   `signed_out`) and stop reading Google. Do not add or verify a property.

## Performance (`search_performance`)

- URL: `/performance/search-analytics?resource_id=<property>&breakdown=page&metrics=CLICKS,IMPRESSIONS,CTR,POSITION`
  plus `num_of_days=7` or `num_of_months=3`. Change `breakdown` (query, date,
  country, device) as needed.
- Take: total clicks and impressions from the summary cards; daily values from
  `breakdown=date`; top pages and queries from the table. Note the exact first
  and last date shown.
- Columns: `google_clicks_7d`, `google_impressions_7d`, `google_data_date`.
- Traps: data lags about 3 to 5 days. An impression spike with almost no clicks
  on odd or `site:` queries is machine traffic: name it, do not count it as
  growth, and list the excluded days.
- Comparison tables: also read the page table (`breakdown=page`) for the last 28
  days and for the previous 28 days (custom dates), one record each with its
  stated `date_range`; save with `data ingest search_performance --variant last28`
  and `--variant prev28`.

## Generative AI features (`search_ai_performance`)

- URL: `/performance/search-analytics/ai?resource_id=<property>&start_date=<YYYYMMDD>&end_date=<YYYYMMDD>&breakdown=date`
  (`breakdown=page` for pages). Use the same 7 days as above.
- Take totals from a **screenshot**: page text can show the previous range.
- Columns: `google_ai_clicks_7d`, `google_ai_impressions_7d`.
- Comparison tables: read the page table (`breakdown=page`, `start_date` and
  `end_date`) for the last 28 days ending at the data date and for the previous
  28 days, one record each; save with `data ingest search_ai_performance
  --variant last28` and `--variant prev28`.
- Limits: no query and no position; Google's AI features only. If the report
  is not offered for the property, the value is `unavailable`.

## Page indexing totals (`index_totals`)

- URL: `/index?resource_id=<property>`. Column: `google_indexed`.
- The chart is rendered; do not read its pixels. The daily series is embedded
  in an inline script as a data block (seen under key `ds:11`; keys and column
  order are internal and can change):

```js
const rows = /\[(\d{13}),\[(\d+),(\d+),(\d+)\]/g;
let out = 'no series';
for (const s of document.scripts) {
  const t = s.textContent;
  const key = (t.match(/key: '(ds:\d+)'/) || [])[1];
  const found = [...t.matchAll(rows)];
  if (!key || found.length < 14) continue;
  out = key + ' ' + found.slice(-10).map(m =>
    new Date(+m[1]).toISOString().slice(0, 10) + ':' + m[2] + '/' + m[3] + '/' + m[4]
  ).join(' ');
  break;
}
out; // day:notIndexed/indexed/impressions
```

- **Check the columns every run**: the last day's not-indexed and indexed
  values must equal the two totals on screen. If not, or `no series`, read the
  on-screen totals and record the trend as `not_read` (`layout_changed`).
- The series is from the last full page load: reload after switching reports.

## Indexing per sitemap (`index_totals`)

- On the Page indexing report, the sitemap selector gives the same view per
  sitemap: URL `&pages=SITEMAP&sitemap=<encoded sitemap URL>`.
- Either navigate to it, or from the loaded report `fetch()` that URL with
  `{credentials: 'same-origin'}` and parse the returned HTML as above (replace
  the loop over `document.scripts` by one over the text split on `<script`).
- Take indexed and not-indexed per sitemap in the sitemap index. The view
  counts only URLs still listed in current sitemaps, so it will not add up to
  the property total. Module columns, where enabled, are by page family.

## Indexing per reason (`index_totals`)

- The reason table on `/index` can have two pages: read both.
- Direct URL: `/index/drilldown?resource_id=<property>&item_key=<KEY>`.
  Keys observed (confirm the heading after loading):

| Reason | item_key | Reason | item_key |
|---|---|---|---|
| Crawled, not indexed | `CAMYFyAC` | Discovered, not indexed | `CAMYFiAC` |
| Excluded by noindex | `CAMYCCAC` | Page with redirect | `CAMYCyAC` |
| Not found (404) | `CAMYDSAC` | Server error (5xx) | `CAMYEyAC` |
| Duplicate, no user canonical | `CAMYDyAC` | Duplicate, Google chose another | `CAMYECAC` |
| Alternate with canonical | `CAMYGCAC` | Blocked by robots.txt | `CAMYByAC` |

- Key unknown or wrong: click the row, read `location.href`, `history.back()`.
- The drilldown's series has one count per day, shaped `[epochMs,[count]]`.
- Report any reason that moved more than the contract's threshold.
- Traps: example URLs stop at 1,000, newest crawl first. Check a few live
  before calling an old group a problem. After `history.back()` the page text
  can still be the drilldown.

## Sitemaps (`sitemaps_status`)

- URL: `/sitemaps?resource_id=<property>`. Take each entry's address, status,
  last read date and discovered count. Note entries that are not in the site's
  sitemap index and entries that fail.

## URL Inspection (`url_inspection`)

- Click the top search box, type the full URL, press Enter, wait about 10
  seconds. Take: on Google or not, coverage reason, last crawl, user-declared
  and Google-selected canonical. State `sampled` with `n`.
- "Test live URL" fetches as Google-InspectionTool, not Googlebot. It is not
  evidence of what Googlebot or another crawler is served (access rules, 304).
- Prefer the API route for samples: the browser is for a handful of URLs.

## Crawl stats (evidence only, no run-record column)

- URL: `/settings/crawl-stats?resource_id=<property>`; on a domain property add
  `&hostname=<host>` for one host.
- Take: total requests, average response time, share by response code
  (including 304 and 5xx), by host status. Lags about 3 days.
- Record under `index_totals` with report name "Crawl stats".

## Manual actions and Security issues (`index_totals`)

- URLs: `/manual-actions?resource_id=<property>` and
  `/security-issues?resource_id=<property>`. Read both **every run**.
- Columns `google_manual_actions`, `google_security_issues` are counts. When
  the page says no issues were detected, put 0 in `totals` and name the metric
  (`manual_actions`, `security_issues`) in `explicit_none`; no second reading
  is needed. Otherwise count the items and give each as a row with
  `breakdown: issue` and `name`. A page that did not load is `not_read`, never
  zero. Any item is an alarm.

## Links (`links`)

- URL: `/links?resource_id=<property>`. Take the external links total and the
  top linking sites with the stated count. Column: `linking_domains` (keep one
  source for this column across runs and name it).
- Put the console's linking-domain total in `totals.linking_domains`, never a
  count of rows: the table is capped. If no total is shown, leave it out.
- Give each row of the top linking sites table as `site`, `linking_pages`,
  `target_pages` (numbers).
- Export-only detail is not read without the owner's yes.

## Traps in all reports

- Long tables: read `cells[].textContent`, not `innerText`; rows off screen
  return empty `innerText`. Raise "rows per page" only if it changes nothing
  stored, and page through.
- Page text can return the previous report after navigation or after a URL
  inspection: confirm with a screenshot.
- Truncated tool results: return ten rows per call and count them.
