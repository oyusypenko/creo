# Hosting profile: container deployment

Read this when the site runs as one or more containers (an application server behind
a reverse proxy or load balancer). Commands are
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" ...`.

The rule behind every item: an image built without the data or the settings it needs
can still start, answer 200 and look healthy to the platform.

## Where things usually break

| Area | Typical failure | Check |
|---|---|---|
| Build-time settings | The site address is baked in at build; canonicals and sitemaps name localhost or a preview host | `audit run --checks IDX-02,IDX-05` |
| Missing settings | With the address or environment variable unset the site opens to crawlers | `audit closed-state --base <local_url>` with the setting unset (LCH-01) |
| Build-time data | The build cannot reach the API or database and ships empty or 404 pages | `audit run --checks IDX-08,IDX-03` after each deploy (IDX-08) |
| Backend outage | A failed lookup is treated as "not found" or renders noindex with status 200 | stop the backend locally, then `audit run --local --checks degraded,IDX-02` (IDX-03) |
| Health check | The check asks a static path and passes while pages fail | point it at a data-backed page; owner action |
| Proxy headers | The application does not trust the forwarded host and protocol and redirects to http or an internal name | `fetch get URL --no-follow`; `audit run --checks LCH-01` in stage launch |
| Trailing slash and host | Proxy and application both redirect, producing chains or loops | `site crawl`, `audit domain-move` |
| Static files | robots.txt or sitemap files are not copied into the image, or the proxy serves its own | `audit run --checks CRW-02,IDX-05` |
| Local files | Generated sitemaps written to the container disk vanish on restart or differ between replicas | read the file count twice; `audit run --checks IDX-05` |
| Replicas | Old and new versions run together; assets of one are asked of the other | edge or proxy logs for 404 on assets |
| Cold start and load | Slow or 503 answers to crawlers when instances start or are too few | proxy logs by user agent; crawl statistics |
| Errors | Proxy error pages answer for the application with the wrong status | stop the application locally and read the status |
| Previews | Staging and review deployments are public | `audit closed-state` on each; authentication preferred |

## Order of checking after a release

1. `site verify` against the live host.
2. `audit run --checks IDX-02,IDX-03,IDX-05,IDX-08`.
3. A sample of pages with many records per family: `audit run --family <id>`.
4. When logs exist: 5xx share per host and bot (CRW-05).

## Fail-closed test

Start the container locally on the port of `repo.commands.local_url` with the
production-address setting left out, then run `audit closed-state --base <local_url>`.
It must exit 0. Open the site only on an explicit production setting.

## Changes

Platform settings (health check, replicas, variables, domains) are owner actions
unless the project keeps them in the repository. Say which variable must be set at
build time and which at run time; a change of a build-time value needs a rebuild.
