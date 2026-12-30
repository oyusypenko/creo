# Stage checklists: closed state, opening, domain move

Used by the `audit` workflow. Every item names the command that checks it or says
"owner action". Run commands as `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" ...`.
Exit 1 means a finding of level "fail". A state of `not_read` is never a pass.

The stage comes from `site.stage` in the contract. The checks read HTTP only: rules
that act on the sender's address cannot be seen from outside.

## 1. Closed state (stage prelaunch, and any private host)

Closed means an authentication answer, a noindex response header, or robots rules
that disallow every agent. A noindex meta tag alone does not close a site.

| # | Item | Check |
|---|---|---|
| 1.1 | Every host in `site.hosts` is closed | `audit run --checks LCH-01` |
| 1.2 | Named robots groups do not open the site for one bot | `audit run --checks LCH-01` |
| 1.3 | No sitemap is served to the open web | `audit run --checks LCH-01` |
| 1.4 | The site comes up closed with the address setting unset (fail closed) | see below |
| 1.5 | Preview and branch hosts of the platform are listed in `site.hosts` or protected | owner action |
| 1.6 | API, asset and application hosts are protected too | `audit closed-state` per host, or owner action |
| 1.7 | Sitemaps, titles, canonicals and main text are ready on the local build | `audit run --local` |
| 1.8 | Listed and intended-index URL counts per family are recorded | `families counts` |
| 1.9 | Nothing closed has already been indexed; removal requests if it has | owner action |

Fail-closed test (1.4). The agent does this, in this order:

1. Stop the local instance (`repo.commands.local_down`).
2. Start it with the site-address or environment setting unset
   (`repo.commands.local_up`), on the port of `repo.commands.local_url`.
3. Run `audit closed-state --base <local_url>`. It must exit 0.
4. Restart the instance with its normal settings.

A local run shows one host. The other hosts are reported as not checked; check them
on the deployed site with `audit closed-state`.

## 2. Opening (stage launch)

Set `site.stage = "launch"` in the contract on the day the site opens. Then:

| # | Item | Check |
|---|---|---|
| 2.1 | robots.txt allows search crawlers on every host | `audit run --checks LCH-01` |
| 2.2 | No noindex header or meta remains | `audit run --checks LCH-01` |
| 2.3 | robots.txt names the sitemap | `audit run --checks LCH-01` |
| 2.4 | The http address answers one permanent redirect to https | `audit run --checks LCH-01` |
| 2.5 | Sitemap files answer 200 and are not empty | `audit run --checks IDX-05` |
| 2.6 | Listed pages are 200, indexable and their own canonical | `audit run --checks IDX-02`, `site verify` |
| 2.7 | Crawler agents get the same pages as a browser | `audit run --checks parity` |
| 2.8 | The robots.txt served is the one from the repository | `audit run --checks CRW-02` (module edge) |
| 2.9 | Crawler class choices (training, search, user-triggered) are recorded | owner action, then `audit run --checks GEO-05` |
| 2.10 | Search console and webmaster properties exist and are verified | owner action |
| 2.11 | Sitemaps are submitted in the consoles | owner action, or `console preview console.sitemap.submit` and `console do` with approval |
| 2.12 | Change pings work | `indexnow check-key`, then `indexnow ping` with approval |
| 2.13 | Analytics and conversion events record a test visit | owner action |
| 2.14 | Old addresses redirect to the new ones | section 3 |
| 2.15 | The stage moves to `growth` when the weekly run has data | owner action |

In the first two weeks run `audit run --checks LCH-01,IDX-02,IDX-05` daily or after
each release. Empty console data right after opening is expected (LCH-03).

## 3. Domain or URL move

Before the switch:

| # | Item | Check |
|---|---|---|
| 3.1 | One redirect map is the source; documents point to it | owner action |
| 3.2 | The map covers every family and locale, including query strings that matter | owner action |
| 3.3 | No catch-all rule sends many old pages to the home page | `audit domain-move --old ORIGIN --map FILE` on a sample |
| 3.4 | The contract has the new `site.url` and `site.hosts` | `doctor` |

After the switch:

| # | Item | Check |
|---|---|---|
| 3.5 | Old addresses answer one 301 or 308 to the expected page | `audit domain-move --old ORIGIN [--map FILE]` |
| 3.6 | Each target answers 200 and is its own canonical | same command |
| 3.7 | The old host's robots.txt allows crawling | same command |
| 3.8 | New sitemaps and canonicals use only the new host | same command |
| 3.9 | Query strings survive where they matter | `fetch get URL --no-follow --extra-host OLDHOST` per case |
| 3.10 | An API host still receiving POST requests is not redirected with 301 | owner action |
| 3.11 | Change of address and property settings in the consoles | owner action |
| 3.12 | Important external links point to the new addresses | owner action |
| 3.13 | Redirects stay in place for at least a year | owner action |

Without `--map` the command maps each sampled path of the new sitemap to the same
path on the old host. That is only right when paths did not change.

Change nothing else on titles, URLs or templates while the move is being read.
