# Bing Webmaster Tools readings

Follow `README.md` first. Every reading gets a record (`browser-read-record.md`).
URL pattern: `https://www.bing.com/webmasters/<page>?siteUrl=<property>`, where
`<property>` is `sources.<capability>.property` from the contract (the site URL
as Bing lists it, for example `https://<host>/`).

## Getting in

1. Open the URL and confirm the site selector shows `<property>`.
2. Sign-in page or site not listed: record `not_read` (`signed_out` or
   `no_access`). Do not add, import or verify a site.
3. Navigation entries are tree items, not plain links: click them through a
   found element reference, or open the URL directly.

## Pages

| `<page>` | Capability | Read |
|---|---|---|
| `searchperf` | `bing_performance` | clicks, impressions, then the Pages tab |
| `siteexplorer` | `bing_performance` | indexed count |
| `aiperformance` | `bing_ai_performance` | citations, cited pages, grounding queries |
| `seoreports` | `bing_performance` | site scan and recommendations |
| `sitemaps`, `indexnow`, `crawlcontrol` | `sitemaps_status` | status only, change nothing |
| `backlinks` | `links` | referring domains |
| `submiturl` | `console.bing.submit_url` | quota view |
| `urlinspection` | `url_inspection` | one URL's state |

Page names and labels vary between accounts and over time. If a URL lands
elsewhere, use the navigation tree and record the report name you saw.

## Performance

- Choose the 3 month range. The daily series is in the page text.
- **Sum the last seven days of the 3 month series yourself.** The "7 D" preset
  has been seen to drop the oldest day and show six.
- Take clicks and impressions for the 7 days, then the same 30 days if the
  diagnose step needs it, then the Pages tab (top pages, rows seen).
- Columns: `bing_clicks_7d`, `bing_impressions_7d`, `bing_data_date` (the last
  day in the series). Fewer than 7 days present: state `partial`, cells empty.

## Indexed pages

- On `siteexplorer` (Site Explorer), read the indexed total for the whole site,
  not for one folder. Column: `bing_indexed`.
- It is a snapshot without a data date: record `retrieved_at` and leave
  `data_through` empty unless the page states one.

## AI Performance

- Choose the range; if the preset is short a day, sum the daily series.
- Take: total citations, average cited pages, the grounding queries, the Pages
  tab (top cited pages), and citation share if shown.
- Column: `bing_ai_citations_7d`. Top pages and queries go to the evidence
  file.
- Grounding queries are a sample of what the engine searched, not what users
  typed. Do not add Bing citations to Google AI figures.
- **Export**: clicking Export downloads a file, so do it only with the owner's
  yes, or ask the owner to drop the CSV into `runs_dir` (`access = csv`). An
  export stops at a row cap and turns unavailable values into zero; apply the
  rules in `browser-read-record.md`.

## Site scan and recommendations

- On `seoreports` (and Site Scan, where offered) read the existing results:
  issue name, severity, count of affected pages, scan date.
- Do not start a new scan while reading. A recommendation can be stale: check
  one affected URL live before reporting it as a current fault.

## Backlinks

- On `backlinks`, read the referring domains total and the top domains with the
  stated count. Where this is the declared `links` source, it fills
  `linking_domains`; otherwise it goes to the evidence file. Do not mix Google
  and Bing counts in one column.

## URL submission quota view

- On `submiturl`, read the remaining and daily quota and the recent
  submissions. Never assume a quota number: record what is shown. Submitting is
  an action: see `console-actions.md`.

## URL inspection

- Enter one URL and read the indexed state, crawl date and reported issues.
- The live URL test is reported to fetch as the real Bing crawler, unlike
  Google's live test. Confirm in your own logs before relying on it.

## Traps

- The data grid draws only the rows on screen: scroll and collect as you go,
  de-duplicate, and compare with the stated total.
- Click a column header twice for a descending sort, and confirm the order.
- A click or text read right after navigation can hit the previous view: wait
  and confirm the heading and range.
- A read of exactly 1,000 rows is truncated.
