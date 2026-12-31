# Console actions

The only clicks that change something in a console (tier 3: external,
reversible). Action names are those of `${CLAUDE_PLUGIN_ROOT}/docs/PROJECT-CONTRACT.md`
section 7.

## Commands

`CLI` is `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py"`.

- `CLI console actions`: each action and its current decision.
- `CLI console preview <action> --target <T>`: checks only, does nothing.
- `CLI console do <action> --target <T>`: checks, then performs the script
  actions or prints the section below to follow.
- `CLI console record <action> --target <T> --result ok|failed --note <N>`:
  after a browser attempt. It checks the approval again before it writes.
- `--owner-said "<words>"` on `do` and `record`: the owner's yes for this one
  action, given in this session (see Permission).

Exit codes: 0 done or allowed, 1 refused, 2 usage, 3 unavailable, 4 needs the
owner's approval. On any code but 0, do not click. `--log-refusal` on `do` or
`record` writes a line with result `refused`, which counts towards no cap.

## Permission

An action needs one of two things:

- a standing approval record in the `approvals` file: action named, not expired
  or superseded, limit not used up, conditions met (the scripts do not enforce
  the free-text `limit` and `conditions`: read them in `console preview`, check
  them yourself and state the result); or
- the owner's explicit yes for one named action in an interactive session,
  recorded with `--owner-said` and the owner's own words.

Never in an unattended run: after `weekly start --unattended` (for that run
date) or with `CREO_SEO_UNATTENDED=1`, `--owner-said` is refused. It applies only when the engine would answer 4.
It never applies to the floor and never lifts a cap or a failed precondition.
The ledger line records `approval: "session"` and the words in `note`. A broad
"go ahead" is not an approval. Never write the words yourself or reuse a yes
for another action or target.

## Before every click

1. **Approval check** passes for this action and target. With no standing
   record, show the owner the exact action and target and wait for a clear yes,
   then pass it with `--owner-said` to `do` and `record`.
2. **Actions ledger** check: no earlier line that makes this a repeat (same
   URL requested or sitemap submitted within its repeat window, validation
   already running).
3. Preconditions of the procedure below hold, checked now, not from memory.
4. Show the preview: console, property, button, target.
5. The run is not paused and the property on screen is `<property>`.

If any step fails, do not click. Report why.

## After every attempt

Run `console record` (the only way to `console-actions.jsonl`). `--result` is
`ok` or `failed`; put the console's own message (`quota`, `already_indexed`,
`not_done`) and the state before in `--note`. Also record failures. Name the
action in the run's report. Never click twice because a confirmation was slow:
reload and read the state first.

## Sitemap submit (`console.sitemap.submit`)

- Preconditions: the sitemap is listed in the site's sitemap index (or is the
  index), answers 200 from `<host>`, and was not submitted today.
- The script checks: listed or the index itself, answers 200. With
  `sources.sitemaps_status.access = "api"`, `console do` submits through the
  API and records it; then there is nothing to click.
- Do: `/sitemaps?resource_id=<property>`, enter the path in "Add a new
  sitemap", Submit (Bing: the `sitemaps` page).
- Record: status and last-read date shown.
- Resubmitting is not a fix for indexing: do not repeat it to push pages in.

## Remove a stale sitemap entry (`console.sitemap.delete_stale`)

- Preconditions, both checked in this run: the entry's address answers **404**,
  and it is **absent from the sitemap index**. A redirect, 403, 5xx or timeout
  is not a 404. A live sitemap is never removed.
- Do: open that entry, use its remove control, confirm the address in the
  dialog. Record both check results. Undo is submitting it again.

## Request indexing (`console.request_indexing`)

- The script checks: contract host, not a record or listing family, 200,
  indexable, self-canonical. The sitemap and "went live" conditions are yours.
- Only a page written by hand (report, guide, landing page) that went live
  since the last run, answers 200, is indexable, is self-canonical and is in a
  sitemap. Never templated records or listing pages.
- At most the number per run the approval states. None is a normal result.
- Do: inspect the URL. "URL is on Google": record `already_indexed`, no
  request. Requested within the repeat window (30 days unless the contract
  raises it): the engine refuses; only note its state. Otherwise click Request indexing and wait (about a minute) for
  "Indexing requested".
- "Quota exceeded": record `quota`, stop; take the rest in a later run.
- Never use the Indexing API for a page without eligible structured data.

## Validate Fix (`console.validate_fix`)

- Command: `console do console.validate_fix --group <id> --verified <URL>`
  (five times). Allowed ids are in `reference/validate-fix-groups.toml`; the
  target in the ledger is the group id.
- Preconditions: the cause is named and verified fixed **on five examples** of
  that group, live, in this run; the fix is released; no validation is already
  running.
- Never on crawled-not-indexed, discovered-not-indexed, noindex, or any other
  quality or deliberate-exclusion group.
- Do: open the reason's drilldown, click Validate Fix.
- Record the five checked URLs and the validation state.

## Bing URL submission (`console.bing.submit_url`)

- Preconditions: URLs are new or changed since their last submission, on
  `<host>`, answer 200, are indexable, and not in the ledger for this change.
- Read the remaining quota first and stay inside it and the approval's limit.
- Do: on `submiturl`, open the submit dialog, **type** the URLs one per line
  (setting the field value from script or a form-fill tool can leave the app's
  own field empty), count the lines with a read before submitting, submit,
  wait for the confirmation.
- Record one ledger line per URL and the quota left.

## Bing recommendation re-check (`console.bing.recheck`)

- Preconditions: the cause is fixed and released, and verified on affected
  URLs.
- Do: on the recommendation, use its re-check or re-scan control. Record the
  recommendation, the count before, and the result when it appears (possibly
  in a later run).

## IndexNow (`indexnow.ping`)

Not a console click: the engine sends it for changed URLs only, under the same
approval and ledger checks.

- `CLI indexnow check-key`
- `CLI indexnow ping --url <URL>` (or `--urls FILE`), with `--since <date>` or
  `--changed-file FILE` when the `changed_urls` adapter is not enough.
- The key is read from the variable named by `sources.indexnow.key_env`.
  "received" means received, never indexed.

## Market data project (`market.project.create`)

- Precondition: no project for `<host>` exists and a free slot is left.
- Do: create one project for the contract's host only. Import nothing,
  connect no search console or other account, verify no ownership. A
  verification tag, file or script is an action-plan item for the owner.

## Tracked searches (`market.keywords.track`)

- Precondition: the searches are those of the operating plan.
- Do: add them to the project of `<host>`; record the count and country.

## Competitors (`market.competitors.set`)

- Precondition: every host is in `[market].competitors`.
- Do: set them on the project of `<host>` and no other.

## Crawl schedule (`market.crawl.schedule`)

- The target names the page cap and crawl speed:
  `--target "<host> max_pages=500 speed=1"`.
- Do: schedule outside the site's busy hours; never raise the speed. A crawl
  the edge refuses is recorded, not worked around.

## AI-visibility report (`market.ai_report.create`)

- Do: one report for the site's brand and `[market].competitors`; frequency
  weekly. Work out the checks a month before saving.

## AI-visibility prompts (`market.ai_prompts.set`)

- Do: add the prompts of the prompt panel file; delete none.

## Never (engine floor; no approval can grant these)

- URL removals, temporary hides or blocked URLs.
- Deleting a project, a report or tracked data in a market data service.
- Connecting a market data service to a search console or another account,
  importing projects from one, DNS verification, its members.
- Adding or deleting a property or site; users, owners, roles, verification.
- Lowering a crawl rate or changing crawl settings downward.
- Site move or change of address; disavow; the generative-AI opt-out; saving
  console settings.
- Signing in or entering any credential.
- Sending or submitting outreach, listings, reconsideration or support forms.
- Indexing API calls for pages without eligible structured data.

Anything not listed in this file is not done. Explain the step to the owner.
The project's own hooks and gates stay in force; the stricter rule wins.
