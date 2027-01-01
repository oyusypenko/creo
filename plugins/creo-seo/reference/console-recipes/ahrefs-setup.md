# Setting up the market data service: Ahrefs

From nothing to a configured service, in order. Facts read from the provider's
pages in December 2026; check in the account before relying on them. Reading:
`ahrefs.md`; tools: `ahrefs-connector.md`. "Owner" as approval means only the
owner does it.

## Before the audit (nothing is created in the service)

### Step 1. Connect the connector
- Who: owner. Where: connector. Stage: 1. Approval: owner.
- Add `https://api.ahrefs.com/mcp/mcp` as a server and approve the sign-in (the
  engine never signs in). Lite plan or higher.
- Check: a usage read answers.

### Step 2. Read usage
- Who: agent. Where: connector. Stage: 1. Approval: none needed, a free read.
- Store it with `data ingest market_usage`.
- Check: `market plan` shows units used "from the usage reading".

### Step 3. Declare it in the contract
- Who: agent, confirmed by the owner. Where: repository. Stage: 2. Approval: owner.
- All five `sources.market_*` (provider, access; `metered = false` on
  `market_ranks`, whose reads are free), `[market].competitors`,
  `units_per_month`, `ai_checks_per_month`, `rows_per_list`.
- Reports about a host need no project on a paid plan; the free tier covers
  only verified own sites.
- Check: `resolve` shows no warning; `market plan --routine baseline` lists
  the reads.

## In the audit

### Step 4. Read for the baseline
- Who: agent. Where: connector. Stage: 3. Approval: per `policy.paid_api`.
- Follow `market plan --routine baseline`. No project is needed; what needs one
  is "not read: no project in the service yet".
- Check: `market check` writes `checks/market.json`.

## After the action plan is confirmed

### Step 5. Create the project
- Who: owner or agent. Where: connector or browser. Stage: 4.
  Approval: `market.project.create`.
- By hand or through the connector. Never "import from a search console": that
  gives the service access to that account, which only the owner may do.
- Mode: subdomains, unless the site is one host. Protocol: both. Access:
  private unless the owner says shared. Never touch other projects.
- Check: `project_exists: true` in the next usage record.

### Step 6. Set the competitors
- Who: agent. Where: connector. Stage: 4. Approval: `market.competitors.set`.
- Only those of `[market].competitors`.
- Check: the project lists exactly them.

### Step 7. Add tracked searches
- Who: agent. Where: connector. Stage: 6. Approval: `market.keywords.track`.
- The plan's "Target searches" and the top of the keyword gap. One country and
  location each; tags by page family. A search in two locations counts twice.
  Stay inside the plan's allowance. Updates are weekly.
- Check: `market_ranks` shows a position for each.

### Step 8. Create the AI-visibility report
- Who: agent. Where: connector. Stage: 6.
  Approval: `market.ai_report.create`, then `market.ai_prompts.set`.
- Brand and competitors; prompts from the prompt panel file, each under 400
  characters; weekly. Checks a month = prompts x assistants x runs; some
  assistants count several times (one 8, one 15, one 28): check in the account.
  Compare with `ai_checks_per_month` before saving.
- Check: the report exists and `ai_checks_used` grows within the cap.

### Step 9. Configure the crawl
- Who: owner or agent. Where: browser (no connector tool). Stage: 5.
  Approval: `market.crawl.schedule` (target: `<host> max_pages=N speed=N`).
- First make sure the crawler reaches the site; a refusal is the owner's edge
  decision, never worked around.
- Seeds: the contract's sitemaps. Page cap within the month's credits (only
  pages answering 200 cost one). Speed within the unverified limit (30 a
  minute), never raised without the owner. Strip URL parameters and exclude
  what the contract marks as not indexable. Script rendering only when needed.
  Weekly, in the site's quiet hours, with the time zone stated. Never "ignore
  robots rules".
- Check: `market_crawl` shows pages crawled.

### Step 10. Verify ownership
- Who: owner. Where: browser, DNS or site. Stage: 4. Approval: owner.
- Unlocks a higher project count, crawl credits and speed, and more history.
- Methods: search console sign-in, or a DNS TXT record (both the owner's own
  acts); an HTML file at the root, or a meta tag on the home page (site
  changes: an action-plan item). The record, file or tag must stay.
- Check: `ownership_verified: true` in the next usage record.

### Step 10a. Connect the search console (optional, recommended)
- Who: owner. Where: browser, project settings. Stage: 4. Approval: owner.
- Gives the service read access to that console account. In return the audit gets
  every search query and daily figures, free of units.
- Check: `console_connected: true` in the next usage record.

### Step 11. Leave the provider's IndexNow submission off
- Who: owner. Where: browser. Stage: 4. Approval: owner.
- When the project pings IndexNow through the engine there is one sender and
  one ledger. It is in the project settings under crawl settings.
- Check: no key is entered there and auto-submit is off.

### Step 12. Analytics script (optional)
- Who: owner decides, agent changes the site. Where: site. Stage: 5.
  Approval: owner (a site change and a privacy decision).
- It sets no cookies; it collects URL with parameters, referrer, user agent,
  country and city, language and screen size. The owner stays responsible for
  consent law. Declare its data as in `ahrefs.md`, "The provider's analytics".
- Check: the provider confirms the installation; `analytics` is declared.

### Step 13. E-mail alerts and reports (optional)
- Who: owner. Where: browser. Stage: 7. Approval: owner.
- Useful to the owner; the engine never reads them.
- Check: the owner receives one.

## Summary

| Step | Approval or owner | Stage |
|---|---|---|
| 1 Connect | owner | 1 |
| 2 Read usage | free read | 1 |
| 3 Declare in the contract | owner | 2 |
| 4 Baseline reads | `paid.api_call` policy | 3 |
| 5 Project | `market.project.create` | 4 |
| 6 Competitors | `market.competitors.set` | 4 |
| 7 Tracked searches | `market.keywords.track` | 6 |
| 8 AI-visibility report | `market.ai_report.create`, `market.ai_prompts.set` | 6 |
| 9 Crawl | `market.crawl.schedule` | 5 |
| 10 Verification | owner | 4 |
| 10a Search console | owner | 4 |
| 11 IndexNow off | owner | 4 |
| 12 Analytics script | owner | 5 |
| 13 Alerts | owner | 7 |

The engine never does, whatever is asked: delete a project, report or tracked
data; connect the service to a search console or another account; import projects from one;
verify through DNS; invite or change members.
