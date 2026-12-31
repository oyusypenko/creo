# Alarms: default thresholds, meaning, and what to do

The values are those of `reference/defaults.toml`. A contract's `[alarms]`
section may override them; `resolve` prints the effective values, and those are
the ones the scripts use. They are starting proposals, not a published
standard: tune them after some weeks of the site's own data.

An alarm is `open`, `clear` or `unknown`. `unknown` means a value was missing or
not read; it neither clears nor opens, and an alarm that was open last run stays
open while it cannot be judged. Drops compare this run with the last run record
row that was not paused.

While an alarm is open, the only change allowed is one that addresses it
(`weekly gate --addresses <id>`). Measuring continues.

## Weekly alarms (`weekly alarms`)

| Id | Opens when | Default |
|---|---|---|
| `indexed_drop_week` | Google indexed pages fell by more than the share | 0.15 |
| `sitemap_move` | A family's listed URL count moved, either way, by more than the share | 0.10 |
| `ai_sessions_drop` | AI-assistant sessions fell by more than the share | 0.30 |
| `conversions_drop` | The funnel's primary step (`conversions_7d`) fell by more than the share; `unknown` without an outcomes source | 0.30 |
| `crawler_5xx_share` | The share of bot hits answered 5xx is above the value | 0.01 |
| `manual_action` | Any manual action is shown | any |
| `security_issue` | Any security issue is shown | any |
| `live_check_failed` | A check of the project's `live_check` adapter did not pass | any |

## What to do when one opens

First confirm the number (a second reading for a console value), then look for a
measurement cause (MSR-02, MSR-03, MSR-04, MSR-05) before a site cause.

| Id | Do |
|---|---|
| `indexed_drop_week` | Check the history for a deliberate noindex or removal. Read the index reasons; `analyze loss`; IDX-01, IDX-02, IDX-06 |
| `sitemap_move` | `site sitemaps`, `families counts`; a deploy or data change that dropped or added URLs; IDX-05, IDX-04, IDX-08 |
| `ai_sessions_drop` | Attribution first (GEO-01), then access for AI agents (CRW-01, CRW-03); seasonal or channel-rule change |
| `conversions_drop` | Tracking first (`stats watch`), then the pages and channels that fell; a release that touched the funnel |
| `crawler_5xx_share` | Which bots and paths; a deploy, rate limit or edge rule; CRW-05, IDX-03 |
| `manual_action` | Quote the console's text to the owner. The owner decides and files any reconsideration request |
| `security_issue` | Tell the owner at once; the engine does not clean or submit |
| `live_check_failed` | Name the failed check; `site verify`; compare with the last deploy |

An open alarm with no cause found goes to "Needs the owner" with what was
checked. It does not justify an unrelated change.

## Related settings that are not weekly alarms

| Key | Default | Used by |
|---|---|---|
| `ai_zero_click_min_impressions` | 500 | The "shown and not clicked" list of `analyze ai-reads`; a list, never an alarm |

`stats watch` also flags broken tracking and empty attribution; it lists what it
does not check. It is run on its own schedule, or inside a run when the
contract has a `[stats]` section or an outcomes source.
