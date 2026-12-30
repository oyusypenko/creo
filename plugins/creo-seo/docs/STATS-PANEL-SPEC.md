# Growth statistics panel specification

Status: draft 1. The engine side (schemas, conformance checker, reader, reference
classifiers and adapters) is in `plugins/creo-seo`; no product panel has been
checked against it. Part of the SEO + GEO plan (`docs/SEO-GEO-PLAN.md` in the Creo repository). The contract that points to this panel
is described in the [project contract](PROJECT-CONTRACT.md).

Every product that uses Creo SEO shows the same conversion, SEO and GEO
numbers in its admin application and serves them through the same read-only
interface. The owner sees one layout in every product, and the engine reads
any product with the same code.

No published standard covers this. Analytics tools agree on little beyond a
30-minute session, and none defines activation, attribution coverage or a
minimum group size. Where this document picks a definition, it says so.

## 1. Principles

1. **The product owns outcomes.** Sign-ups, activation, trials, payments and revenue come from the product's own database, server side. Analytics supplies only the traffic denominator.
2. **The engine owns what it collects.** Search Console, Bing and prompt-panel numbers are collected by the weekly run and stored in the run record. The panel displays them from there. The engine never writes to a product's production systems.
3. **Aggregates only.** No e-mail, account id, IP address, user agent or free text leaves the interface.
4. **Every number says what it is.** Unit, source, data-through date, and whether it is measured, sampled or missing.
5. **Missing is not zero.** `0`, `null` (not collected) and `suppressed` (withheld for privacy) are three different answers.
6. **Read-only.** The interface has no action that changes anything.
7. **Three kinds of AI measurement are never added together:** what an engine reports (Search Console generative-AI data, Bing AI Performance), what the site observes (AI referrals, bot hits, assistant-surface calls) and what a prompt panel samples.

## 2. Conformance levels

| Level | The product provides | Panel sections |
|---|---|---|
| L0 Command | The `funnel` report as JSON from a command adapter. No interface, no page | None |
| L1 Outcomes | `meta`, `health` and `funnel` over HTTP with a scoped token | Health, outcomes, trend, channels |
| L2 Site | Plus `landing`, `families`, `crawlers`, and `assistant` where the product has an assistant surface | Page families, crawler and assistant blocks |
| L3 Full | Plus `revenue` by channel, `annotations`, self-reported attribution, and the search and change blocks read from the run record | All |

A product states its level in `meta`. The engine uses what is there and
reports the rest as unavailable.

## 3. Vocabulary

### Units

| Unit | Definition |
|---|---|
| `session` | Visit ending after 30 minutes idle |
| `engaged_session` | Session with more than one page view, or a conversion event, or at least 10 seconds on page. The product states which rule it uses in `meta` |
| `visitor` | Distinct browser identity in the period. `meta.unique_scope` says how it is counted (`cookie`, `daily_hash`, `account`). Visitor counts are never summed across days, channels or products |
| `account` | A signed-up user or organization. The unit of every funnel step after the visit |

### Channels

One channel per session, first matching rule wins, in this order.

| Order | Channel | Rule |
|---|---|---|
| 1 | `test` | Internal, synthetic and automated-test traffic. Excluded from every report by default |
| 2 | `paid_search`, `paid_social`, `other_paid` | A paid medium or click id |
| 3 | `email` | Medium or source marks e-mail |
| 4 | `ai_assistant` | Referrer host or `utm_source` on the AI source list |
| 5 | `organic_social` | Referrer on the social list |
| 6 | `organic_search` | Referrer on the search list, or medium `organic` |
| 7 | `referral` | Any other external referrer |
| 8 | `direct` | No referrer and no campaign. Shown as "direct / unattributed" |
| | `unknown` | A conversion with no session at all |

- `ai_source` is a second dimension on `ai_assistant`: `chatgpt`, `perplexity`, `gemini`, `copilot`, `claude`, `other`.
- The AI and search lists are versioned (`meta.channel_ruleset`). Creo ships a reference list; a product may extend it. A host is classified once: an answer engine that is also a search engine is on one list, the same in client and server code.
- Raw referrer host and `utm_source` are stored, so history can be reclassified when the list changes.
- Assistant apps often send no referrer, so `ai_assistant` is an observed minimum. The panel labels it that way.
- Clicks from Google's AI Overviews and AI Mode arrive as `organic_search`. They are measured through Search Console's generative-AI data, not through referrers.

### Attribution

Each account carries up to three attributions. Reports take `attribution=`
and default to `first_touch`.

| Model | Definition |
|---|---|
| `first_touch` | Channel, source, landing path and landing family of the account's first session |
| `last_non_direct` | The same fields from the last session before sign-up that was not `direct`, inside the lookback (`meta.lookback_days`, default 90) |
| `self_reported` | The answer to "How did you hear about us?", mapped to a channel category. Raw answers are never returned |

### Funnel steps

Steps and their order come from the contract's `[funnel]`. Standard ids, used
where they apply: `visit`, `signup`, `activation`, `trial`, `paid`. The
product declares its activation event and window in `meta`, because
activation is product-specific. `lead` and `qualified_lead` are available as
ids for products that sell through contact.

### Page families and locales

Family ids are the ones in the contract. A landing path maps to a family by
the contract's patterns. `locale` is the content locale of the landing page.

## 4. Reports

All reports are `GET <endpoint>/reports/<name>` with `from` and `to`
(inclusive dates), `grain` (`day`, `week`, `month`; weeks start on Monday),
and are computed in UTC.

A command adapter for outcomes (level L0) is called as
`<command> --from D --to D` and prints the port envelope of the
[project contract](PROJECT-CONTRACT.md), whose rows are the rows of the `funnel`
report. `stats read` first passes `<name> --from --to --grain --by`, so an
adapter may also serve other reports and groupings; on exit code 2 the engine
falls back to the plain form for `funnel`.

| Report | Level | `by` dimensions | Measures per row |
|---|---|---|---|
| `funnel` | L0 | `channel`, `ai_source`, `family`, `locale` | `sessions`, `engaged_sessions`, `visitors`, and one count per funnel step |
| `landing` | L2 | `path` within a `channel` | `sessions`, counts per funnel step; top rows only |
| `revenue` | L3 | `channel`, `family` | `new_mrr`, `revenue`, `paying_accounts`, in minor units with `meta.currency` |
| `families` | L2 | `family`, `locale` | `listed`, `intended_index`, `intended_noindex`, as of now |
| `crawlers` | L2 | `bot`, `purpose`, `verification`, `status_class` | `hits` |
| `assistant` | L2 | `day`, `client`, `tool` | `calls`, `errors`, `accounts`, `signups_after_connect`, `duration_p50_ms`, `duration_p95_ms` |

Rules that apply to every report:

- Rates are not returned. Counts are, so the reader can form a rate with its own numerator and denominator and compute an interval. A panel that shows a rate names both, for example "sign-ups per visitor".
- Funnel steps after `signup` are cohort counts: accounts whose sign-up fell in the row's period and that reached the step by `data_through`. A cohort rate cannot exceed 100%.
- Period-based counts (payments that happened in the period, whatever the sign-up date) are a different measure and carry the suffix `_in_period`.
- `crawlers.purpose` is `training`, `search`, `user_triggered`, `ads` or `unknown`. `verification` is `ip_verified`, `user_agent_only` or `failed`.
- `assistant` follows the OpenTelemetry MCP naming where it has one; that convention is still experimental, so `meta` pins the version used.
- Any breakdown cell under the minimum group size (`meta.min_group`, default 5; a practitioner convention, not a sourced standard) is returned as `suppressed`, and a second cell is suppressed where the total would reveal it.

### Response

```json
{
  "report": "funnel",
  "spec": 1,
  "query": { "from": "2026-12-28", "to": "2027-01-03", "grain": "week",
             "by": ["channel"], "attribution": "first_touch" },
  "columns": ["period", "channel", "sessions", "engaged_sessions",
              "visitors", "signup", "activation", "trial", "paid"],
  "rows": [
    ["2026-12-28", "ai_assistant", 412, 260, 371, 12, 7, 4, 1],
    ["2026-12-28", "organic_search", 96, 51, 90, 2, 1, null, "suppressed"]
  ],
  "meta": {
    "generated_at": "2027-01-04T09:00:12Z",
    "timezone": "UTC",
    "data_through": "2027-01-03",
    "partial_periods": [],
    "filters_applied": { "known_bots": true, "internal": true, "test_accounts": true },
    "consent_basis": "observed_only",
    "suppressed_cells": 1,
    "warnings": [
      { "code": "step_not_tracked", "column": "trial",
        "message": "trial start is recorded from 2026-11-01" }
    ]
  }
}
```

The row and `meta` shapes are the schemas in `schemas/stats/`, one per
document. `filters_applied` holds `known_bots`, `internal` and
`test_accounts`.

### `meta`

Returned by `GET <endpoint>/meta`.

| Field | Meaning |
|---|---|
| `spec`, `level` | Specification number and conformance level |
| `product`, `timezone`, `currency` | Identity and units |
| `reports` | The reports served and their `by` dimensions |
| `funnel` | Step ids in order, the primary step, each step's event and source, the activation rule |
| `families`, `locales` | Ids, as in the contract |
| `channel_ruleset` | Version of the channel rules and AI source list |
| `unique_scope`, `engaged_rule`, `lookback_days`, `min_group` | The definitions this product uses |
| `tracking_since` | First date with usable attribution data |
| `mcp_semconv_version` | Version of the MCP naming used by `assistant`; required when that report is served |

### `health`

Returned by `GET <endpoint>/health`. It tells the reader how far to trust the
numbers before reading them.

| Block | Fields |
|---|---|
| `sources[]` | `id`, `status` (`ok`, `stale`, `error`, `not_configured`, `manual_import`), `last_success_at`, `data_through`, `expected_lag`, `last_error_code` |
| `coverage` | Each with numerator and denominator: `signups_matched_to_session`, `signups_with_first_touch`, `signups_with_landing_path`, `paid_linked_to_signup`, and, at L3, `signups_with_self_reported` |
| `tracking[]` | Each expected event with `last_seen_at` |
| `deploys[]` | `at`, `version` |

### `annotations`

`GET <endpoint>/annotations?from&to` returns `spec`, `query` (`from`, `to`)
and `annotations`, the events to draw on every series, each with
`at`, `end` (optional), `type` (`deploy`, `release`, `content`,
`tracking_change`, `algorithm_update`, `incident`, `seo_change`), `label` (at
most 120 characters), `source`, `url`. The engine's loss check puts these on
one timeline with the ranking updates, the changes of the ledger (dated from
the live date, or the opening date while not live) and the excluded days. A
panel that draws its own `seo_change` annotations runs each from the date the
change went live to its grading date, so a reader sees which weeks are inside a
hold.

### Reading and checking a panel

| Command | What it does |
|---|---|
| `stats check` | States the level reached and why the next one is not; from the `[stats]` endpoint, an `--endpoint`, saved `--samples`, or the outcomes adapter |
| `stats read <report>` | Reads one report or `annotations`; `--save` keeps it in the run folder as `panel/<report>.json` |
| `stats classify` | The channel of one session under the reference ruleset |
| `stats watch` | The daily alert check over the reports; exit 1 when one is open |

Reference classifiers, aggregate views and an adapter are in
`reference/stats/`. The aggregate views were not run against a live database.

## 5. What the product has to record

The reports need these facts to exist. Most products lack some of them.

| Fact | Where | Why |
|---|---|---|
| First touch per account: channel, source, referrer host, landing path, campaign fields | Stored with the account at sign-up, server side | Without it, sign-ups by channel exist only in an analytics tool and only for consenting browsers |
| Last non-direct touch before sign-up | Same | Later-session conversions otherwise count as direct |
| Sign-up as a server-side event for every method, including social sign-in | Database or server event | Client-side events miss methods and blocked browsers |
| Payment linked to the account, with amount and date | Billing tables | Revenue by channel is a join of payments to first touch |
| Sessions with channel classification | Own sessions table or view, or the analytics tool | The traffic denominator |
| Bot hits with bot name, purpose class and status | Edge or server log summary | AI crawler access and cost |
| Assistant-surface calls with account id | Call log | Usage, and sign-ups that followed a connection |
| "How did you hear about us?" at sign-up, optional | Account | The cross-check for unattributed traffic |

Where a public site and an application sit on different subdomains, the first
touch has to cross with the visitor, and the hand-off must be verified in
data, not only in code.

## 6. Access and privacy

- A separate bearer token for readers of this interface, scoped to these `GET` routes only and revocable on its own. An admin user's session token is not used, because admin sessions can also perform actions.
- Rate limit with status 429 and `Retry-After`. Access is logged.
- Database reads go through a dedicated role that can select only from aggregate views. A read-only session setting is not a control, since a client can change it; privileges are. A statement timeout applies.
- Known bots, internal traffic and test or synthetic accounts are excluded, and `filters_applied` says so. Test-mode billing data is excluded.
- `consent_basis` states whether counts include only consenting visitors. Under strict consent, analytics-based traffic is a floor, while database-based sign-ups are complete; the panel shows both facts next to any rate that mixes them.
- A command adapter that reaches a production database must run fixed aggregate queries. It never accepts query text.

## 7. Panel layout

One screen, most important first, general to specific. The order is fixed so
every product reads the same way.

| # | Block | Shows | Source |
|---|---|---|---|
| 1 | Health strip | Source freshness, attribution coverage, open alarms, engine and spec versions | `health`, run record |
| 2 | Outcomes | Primary conversion, paid accounts, new MRR: this period, previous period, and the counts behind each | `funnel`, `revenue` |
| 3 | Trend | Primary conversion by week with annotations; incomplete periods drawn differently | `funnel`, `annotations` |
| 4 | Channels | One row per channel: sessions, engaged sessions, each funnel step. `ai_assistant` is its own row, expandable by `ai_source`, labelled "observed minimum". `direct` is labelled "direct / unattributed" | `funnel` |
| 5 | Search | Google and Bing clicks, impressions, indexed pages, each with its data date | Run record |
| 6 | AI and GEO | Three separate groups: engine-reported (generative-AI clicks and impressions, Bing citations), site-observed (AI referrals, crawler hits by purpose, assistant-surface calls and errors), panel-sampled (mention rate with its sample size and interval, panel version) | Run record, `crawlers`, `assistant` |
| 7 | Page families | Per family: listed, intended indexable, indexed share of the sample, sessions, conversions, last change and hold-until date | `families`, `funnel`, run record, changes ledger |
| 8 | Changes | Shipped SEO changes with the number each was meant to move, its verdict and the verdict's evidence level | Changes ledger |

Display rules:

- A sampled value shows "x of n" or an interval. It is greyed out under a minimum n, and no trend arrow is drawn when two intervals overlap.
- A value that was not read shows "not read" and the reason. A suppressed value shows "under 5".
- Blocks 5, 6 (engine-reported and panel groups) and 8 read files the weekly run commits. A product that has not built that reader shows the blocks as "see run record".

## 8. Open points

- The minimum group size, the engaged-session rule and the activation definition are choices of this document, not of a published standard.
- Whether an agent may read Bing AI Performance and the Search Console page-indexing report from the web consoles under the vendors' terms was not confirmed. Until it is, those sources carry the status `manual_import` wherever the owner prefers to export the file by hand.
- No API was found for Bing AI Performance or for Search Console page-indexing totals.
- Self-reported attribution categories need a fixed list before two products can be compared.
