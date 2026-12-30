# Hosting profile: edge worker or CDN in front of the site

Read this when the contract has the module `edge`, or a CDN, proxy or edge function
answers requests before the application does. Commands are
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" ...`.

The rule behind every item: what the repository says and what a crawler receives are
two different things. Check the served answer.

## What an outside fetch cannot show

Bot and firewall rules that act on the sender's address, verified-bot lists, country
blocks and rate limits are invisible to a fetch from this machine. Read them in the
edge logs (`crawler_logs`) or ask the owner for the rule list.

## Where things usually break

| Area | Typical failure | Check |
|---|---|---|
| Bot rules | A rule for training bots or "bad bots" also blocks a search crawler | `audit run --checks parity`, then edge logs (CRW-01) |
| Challenge pages | A script challenge is served to clients without script support | `audit run --checks parity` |
| robots.txt | A managed file or a worker route replaces or extends the repository's file | `audit run --checks CRW-02` on the live host (CRW-02) |
| Validators | ETag or Last-Modified removed by a transform or a rebuilt response | `fetch get URL` twice, read the headers (CRW-07) |
| Cache | An error answer or a page for one audience is cached and served to all | `fetch get URL`, read the cache headers; CRW-04 for gated pages |
| Cache | Old robots.txt or sitemap stays after a release | compare the served file with the local build |
| Runtime gaps | A file system, API or locale feature missing at the edge; a fallback returns a default canonical | `site page URL` and `site page URL --base <local_url>`, compare (IDX-06) |
| Errors | A caught exception returns 200 with a default or empty page | `audit run --checks degraded,IDX-02` (IDX-03) |
| Redirects | Rules exist both in the application and at the edge and disagree | `audit domain-move`, `fetch get URL --no-follow` |
| Headers | A noindex header meant for preview hosts reaches production, or is lost on them | `audit run --checks LCH-01` or `audit closed-state` |
| Extra hosts | The platform's own preview or worker host is public | `audit closed-state`, and list it in `site.hosts` |
| Assets | A release removes files that cached HTML still loads | edge logs for 404 on assets |
| Limits | The worker runs out of time or memory on large sitemaps | `audit run --checks IDX-05` (IDX-05) |

## Order of checking after a release

1. `site verify` against the live host.
2. `audit run --checks CRW-02,CRW-03,IDX-05,IDX-02,IDX-03`.
3. `audit run --checks parity`.
4. When crawl logs exist: status by bot, challenged and blocked requests.
5. Compare the local build and the live host for a sample of pages with variants.

## Changes at the edge

Edge settings are not in the repository unless the project keeps them there. A change
to a bot rule, a managed robots file, a cache rule or a route is an owner action:
state the rule, the expected effect and how to verify it. Record the decision per bot
class (training, search, user-triggered) in the project.

Do not purge the whole cache to fix one file; purge that URL.
