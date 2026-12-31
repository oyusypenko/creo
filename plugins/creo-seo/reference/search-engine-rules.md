# Search engine rules the engine relies on

Checked on 2026-12-30. Re-read the linked page before building on a rule.
"Engine does" states the intended engine behaviour. A rule that is not listed
here or in "Not verified" is not a rule.

## Crawling and indexing

| Rule | Engine does | Source | Checked on |
|---|---|---|---|
| `noindex` only works if the page is not blocked by robots.txt and is reachable by the crawler. | Flags a URL that is both disallowed and marked `noindex`. | https://developers.google.com/search/docs/crawling-indexing/block-indexing | 2026-12-30 |
| A crawler obeys the group matching its token and falls back to `*` only when no group matches, so a named group replaces `*` for that agent (RFC 9309, 2.2.1). | Requires every needed `Disallow` to be repeated inside each named group. | https://www.rfc-editor.org/rfc/rfc9309.html | 2026-12-30 |
| One sitemap holds at most 50,000 URLs or 50 MB uncompressed; a sitemap index lists at most 50,000 sitemaps and may not list other indexes. | Fails sitemaps over a limit and nested indexes. | https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap and https://developers.google.com/search/docs/crawling-indexing/sitemaps/large-sitemaps | 2026-12-30 |
| A sitemap should list the canonical URLs you want to appear in search results. | Flags non-canonical, redirected or noindex URLs in sitemaps (the last two follow from the rule). | https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap | 2026-12-30 |
| Google uses `lastmod` only when it is consistently and verifiably accurate; it should mark the last significant change. | Flags a `lastmod` shared by all URLs or moved without a content change. | https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap | 2026-12-30 |
| The Indexing API may only be used for pages with `JobPosting`, or `BroadcastEvent` inside a `VideoObject`. | Refuses Indexing API submission for any other page. | https://developers.google.com/search/apis/indexing-api/v3/quickstart | 2026-12-30 |

## Search Console data

| Rule | Engine does | Source | Checked on |
|---|---|---|---|
| URL Inspection API allows 2,000 queries per site per day and 600 per minute. | Budgets inspections per day and samples when a site is larger. | https://developers.google.com/webmaster-tools/limits | 2026-12-30 |
| Data is typically available after 2 to 3 days; the newest data can be preliminary. | Ends reporting windows at the last final date and marks recent days incomplete, never zero. | https://developers.google.com/webmaster-tools/v1/how-tos/all-your-data | 2026-12-30 |
| The API exposes at most 50,000 rows per day per search type, top rows first, and does not guarantee all rows. | Pulls day by day and labels totals built from rows as partial. | https://developers.google.com/webmaster-tools/v1/how-tos/all-your-data | 2026-12-30 |
| An API request returns 1 to 25,000 rows (default 1,000), paged with `startRow`. | Pages with `rowLimit=25000` until an empty response. | https://developers.google.com/webmaster-tools/v1/searchanalytics/query | 2026-12-30 |
| The web interface exports at most 1,000 rows. | Prefers the API and treats a 1,000-row CSV as truncated. | https://developers.google.com/search/blog/2022/10/performance-data-deep-dive | 2026-12-30 |
| The Performance report holds 16 months of data. | Stores pulled history locally before it ages out. | https://developers.google.com/search/blog/2018/01/introducing-new-search-console | 2026-12-30 |
| Generative AI data gives clicks, impressions and CTR for AI Overviews, AI Mode and Discover AI features by page, country, date and device, with no query breakdown and no position; API `scope: "generativeAi"` works for web, webMultimodal and discover, from 2026-05-18. | Stores it as a separate scope and never derives query or position figures from it. | https://developers.google.com/search/blog/2026/12/search-console-api-ai-platforms and https://support.google.com/webmasters/answer/16984139 | 2026-12-30 |

## Search results and ranking

| Rule | Engine does | Source | Checked on |
|---|---|---|---|
| FAQ rich results are no longer shown in Google Search (from 2026-05-07). | Reports FAQ markup as earning no Google rich result; never recommends it for one. | https://developers.google.com/search/updates | 2026-12-30 |
| HowTo rich results are deprecated on desktop and mobile. | Same treatment for HowTo markup. | https://developers.google.com/search/blog/2023/08/howto-faq-changes | 2026-12-30 |
| Core Web Vitals are LCP (2.5 s), INP (200 ms) and CLS (0.1), judged at the 75th percentile, mobile and desktop separately. | Uses INP, not FID, and these thresholds. | https://web.dev/articles/vitals | 2026-12-30 |
| Google's AI features are rooted in core Search ranking and quality systems; a page must be indexed and snippet-eligible and the site included in Search generative AI features. | Treats indexability and snippet eligibility as the precondition for GEO work. | https://developers.google.com/search/docs/appearance/ai-features | 2026-12-30 |
| AI features need no special files, markup or Markdown; Google Search ignores `llms.txt`, and there is no requirement to chunk content. | Does not score `llms.txt`, special markup or chunking for Google. | https://developers.google.com/search/docs/fundamentals/ai-optimization-guide | 2026-12-30 |
| `Google-Extended` limits training and grounding in some Google AI products and does not affect Search; the Search Console generative AI control governs AI features in Search. | Reports the two controls separately. | https://developers.google.com/search/docs/fundamentals/gen-ai-controls | 2026-12-30 |

## Bing and IndexNow

| Rule | Engine does | Source | Checked on |
|---|---|---|---|
| IndexNow 200 means the URLs were received (202: received, key validation pending), not verified or indexed. Other codes: 400, 403, 422, 429. | Records "submitted", never "indexed". | https://www.indexnow.org/documentation | 2026-12-30 |
| One IndexNow request takes up to 10,000 URLs. | Batches at that size. | https://www.indexnow.org/documentation | 2026-12-30 |
| Bing states up to 10,000 submitted URLs per domain per day, reset at midnight UTC, but a site's quota may be lower and can change; API batches hold up to 500 URLs. | Reads the site's quota (`GetUrlSubmissionQuota`) before submitting; never assumes 10,000. | https://www.bing.com/webmasters/help/URL-Submission-62f2860b | 2026-12-30 |
| Bing recommends IndexNow and says URL and Content Submission may be deprecated in future. | Uses IndexNow first. | https://www.bing.com/webmasters/help/URL-Submission-62f2860b | 2026-12-30 |
| Bing AI Performance shows citations, cited pages and grounding queries (plus preview Intents, Topics, Citation Share, Compare) for Copilot, Bing AI summaries and select partners; data is sampled; citations are not clicks. | Treats figures as sampled citation counts, not traffic. | https://www.bing.com/webmasters/help/ai-performance-9f8e7d6c | 2026-12-30 |
| AI Performance data can be exported as CSV or Excel; the help page and launch post mention no API. | Imports manual exports; reports the source as unavailable without one. | https://www.bing.com/webmasters/help/ai-performance-9f8e7d6c and https://blogs.bing.com/webmaster/February-2026/Introducing-AI-Performance-in-Bing-Webmaster-Tools-Public-Preview | 2026-12-30 |
| From 2027-02-01 Bing honors `ai-training` and `ai-grounding` page preferences and the robots token `__usage_ai-training`; after 2027-03-01 `noarchive`/`nocache` are no longer read as such preferences. | Warns a site that relies on `noarchive` or `nocache`. | https://blogs.bing.com/webmaster/October-2026/Your-content-your-choice-clearer-preferences-for-training-and-grounding | 2026-12-30 |

## Not verified on 2026-12-30

- ByteDance `Bytespider`: searched for a vendor crawler page; only third-party reports found.
- That no Bing AI Performance API exists anywhere: the Bing help page and launch post mention none; the full Webmaster API reference was not read.
- A separate Copilot crawler: the Bing crawler page lists none, but does not state that none exists.
- `utm_source=chatgpt.com` on ChatGPT links: the OpenAI publisher FAQ text returned did not contain it. The AI source list takes it from PostHog's definitions.
- A row limit specific to the generative AI report export: the help page describes an export button and states no limit.
