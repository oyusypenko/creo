# Backing a report with a product-analytics saved query

Use this when the traffic and the funnel events already live in a
product-analytics tool. The saved query answers one panel report; a small
server route or command adapter wraps its result in the panel's response.

## What must exist first

- Server-side events for every funnel step after the visit, for every sign-up
  method. Client-only events miss blocked browsers and social sign-in.
- First-touch referrer host and UTM fields on the person or account, set once.
- A property or cohort that marks internal and test accounts.

## The query

1. One saved query per report, with `from` and `to` as its only variables. The
   adapter never passes query text.
2. Sessions, engaged sessions and visitors come from sessions started in the
   window, grouped by week (Monday, UTC) and channel.
3. Funnel steps after sign-up are cohort counts: group by the sign-up week, not
   by the week the step happened.
4. Channel: either apply the CASE expression of `classifier.sql` to the stored
   referrer host and UTM fields, or configure the tool's channel rules so that
   the AI assistant rule sits above referral. Built-in channel types differ
   from the panel's enumeration, so map every value; `python3
   "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" stats classify` shows the
   expected answer for a given referrer.
5. Exclude known bots, internal traffic and test accounts, and say so in
   `filters_applied`.

## After the query, before the response

- Suppress every breakdown cell from 1 to `min_group - 1`, then a second cell
  where a total would reveal a single hidden one, and count them in
  `suppressed_cells`.
- A step that was not recorded for the whole window is `null` with a
  `step_not_tracked` warning. It is not 0.
- Do not return rates. Return the counts.
- State `consent_basis`: analytics counts under strict consent are a floor.

## Access

Use a key that can only run saved queries or read aggregates, held by the
server route, never by the reader. The reader gets the panel's own token.

## Check the result

Save the responses as `funnel.json`, `meta.json` and `health.json` in one
folder and run `stats check --samples <folder>`.
