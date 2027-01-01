# creo-seo script reference

Generated from the `--help` output of the engine. The workflows (`/creo-seo:<name>`) run these commands;
you only need this page to run a step by hand or to read what a skill does. Run from the project folder that
holds `.creo/`:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" <group> <command> [options]   # inside a skill
python3 plugins/creo-seo/scripts/creo_seo.py <group> <command> [options]          # from a clone
```

Global options: `--contract PATH` (instead of discovery), `--cwd DIR`, `--json` (one JSON document on stdout).
Date options are not repeated below. `[t]` after a command: it accepts `--today`; `[r]`: it accepts `--run-date`
(which selects the run folder). Both take `YYYY-MM-DD` and default to the current UTC date.
Exit codes in general: 0 ok, 1 a check failed or an action was refused, 2 usage or contract error,
3 unavailable, 4 needs the owner's approval.
A command that sends or records an external action accepts only the current UTC date or the day before.

## Read-only start

While `policy.read_only_until_plan` is true and the action plan was never confirmed, `changes open`,
`changes gate`, `weekly gate`, `console preview|do|record`, `indexnow ping` and `approvals check|record`
(for `console.*` and `indexnow.*`) exit 1 with the reason; `actionplan accept` needs a finished baseline.
See [the contract](docs/PROJECT-CONTRACT.md), section 12.

## actionplan

The one-time action plan: items worked in batches.
- `actionplan propose` - propose items from a findings register [t]. Options: `--from-run DATE` (default: the latest run
  with a register)
- `actionplan add` - add one proposed item [t]. Options: `--kind
  code|edge|console|schedule|content|offsite|tracking|harness|decision` (required), `--title TITLE` (required),
  `--family FAMILY`, `--evidence EVIDENCE`, `--finding ID`, `--catalog ID`, `--effect EFFECT`, `--verify VERIFY`,
  `--order ORDER`, `--batch BATCH`, `--owner-action`
- `actionplan set <ID>` - change an item's text or state [t]. Options: `--title TITLE`, `--effect EFFECT`, `--verify
  VERIFY`, `--order ORDER`, `--batch BATCH`, `--note NOTE`, `--family FAMILY`, `--owner-action` / `--no-owner-action` (not once work started; edge and decision items are always
  the owner's), `--state
  proposed|accepted|in_progress|shipped|verified|failed|dropped`, `--reason REASON`, `--recommend do|later|drop`
  (advice shown to the owner on a proposed item), `--because TEXT`
- `actionplan accept [<ID>...]` - the owner accepts proposed items [t]. Options: `--all` (every proposed item),
  `--owner-said TEXT` (the owner's own words; never in an unattended run (a run started with
  --unattended, or CREO_SEO_UNATTENDED=1); required)
- `actionplan list` - list the items [t]. Options: `--kind
  code|edge|console|schedule|content|offsite|tracking|harness|decision`, `--state
  proposed|accepted|in_progress|shipped|verified|failed|dropped`, `--batch BATCH`, `--family FAMILY`
- `actionplan next` - the next batch that may ship [t]
- `actionplan render` - rewrite the generated block of the action plan file [t]
- `actionplan status` - progress and phase [t]

Exit: 0 ok; 1 a state change or an acceptance is refused; 2 usage, contract or ledger error; 3 unavailable (no run has a
findings register, or `paths.action_plan` is not mapped).

## fixes

Ship every accepted fix in one interactive, resumable run. Exit 1: refused; 3: unavailable.
- `fixes start` - open the run, or go on with the open one [t]. Options: `--split` (one pull request per batch), `--unattended` (refused)
- `fixes status` - where the run stands and what is next [t]
- `fixes verified-local` - record the local check of the head commit [t]. Options: `--result ID=STATE:TEXT` (passed, failed or
  live-only), `--verify passed`, `--browser TEXT`
- `fixes take-out <ITEM>` - remove a failed item from its unmerged fix [t]. Options: `--reason REASON` (required)
- `fixes approve-merge` - the owner's yes for this pull request and head commit [t]. Options: `--pr REF` (required), `--checks
  passing|none|pending|failing|unknown` (required), `--owner-said TEXT` (without it: print what to ask)
- `fixes merge` - run repo.commands.merge, or record a merge by hand [t]. Options: `--checks STATE`, `--by-hand`, `--owner-said TEXT`
- `fixes approve-release` - the owner's yes for the release [t]. Options: `--owner-said TEXT` (required)
- `fixes release` - run repo.commands.release, or record one by hand [t]. Options: `--by-hand`, `--owner-said TEXT`
- `fixes live` - confirm the deploy and record each item's live check [t]. Options: `--result ID=STATE:TEXT` (passed, failed or
  waiting:YYYY-MM-DD), `--deployed TEXT`
- `fixes approve-consoles` - one yes for a shown list of console actions [t]. Options: `--action ACTION=TARGET` (required,
  repeatable), `--owner-said TEXT` (required)
- `fixes recheck` - audit again what the fixes touched [t]. Options: `--plan` (print the commands to run first)
- `fixes finish` - close the run once everything is checked and reported [t]

## analyze

Lists for the diagnose step and the strategy.
- `analyze ai-reads` - AI gaining and losing; shown and not clicked [rt]
- `analyze exposure` - first-party AI exposure in three columns [rt]. Options: `--top TOP` (pages per source (default
  10))
- `analyze converting-pages` - converting pages with little AI exposure [rt]. Options: `--little-citations N`,
  `--little-referrals N`
- `analyze opportunity` - opportunity ranking from the site's own numbers [rt]. Options: `--inputs FILE` (JSON with the
  caller's numbers), `--min-conversions N` (below this a rate falls back to family, then site (default 1))
- `analyze loss` - the loss check with its timeline [rt]. Options: `--since YYYY-MM-DD` (first day of the suspected
  drop)
- `analyze queue` - eligibility and order of candidate work items [rt]. Options: `--file FILE` (JSON list of candidates;
  required)

Exit: 0 list written (it may say not_read); 2 usage or contract error; 3 list unavailable (needed source not declared).

## approvals

Owner approvals and action caps.
- `approvals check <action>` - may this action run now (writes nothing) [rt]. Options: `--target TARGET` (required).
  For `console.request_indexing` it also prints the repeat window and, for a target in the ledger, the last request and
  the date it is allowed again (JSON: `last_done`, `allowed_again`)
- `approvals record <action>` - add an allowed action to the console-actions ledger [rt]. Options: `--target TARGET`
  (required), `--result RESULT` (for example ok or failed; required), `--approval ID`, `--note NOTE`
- `approvals list` - approval records and their problems [t]

Exit: `check`, `record`: 0 allowed; 1 refused; 4 needs the owner's approval. `list`: 1 when a record has a problem and
so never matches. 2 unusable approvals file, ledger or input.

## audit

Script checks of the site, by family and stage.
- `audit run` - run every script check that fits the contract [t]. Options: `--family FAMILY` (sample only this page
  family; writes checks/audit.<family>.json), `--merge` (run no check: merge the run's per-family files into
  checks/audit.json), `--base URL` (fetch contract hosts from here), `--local` (read repo.commands.local_url), `--checks
  ID,ID` (catalog ids or check names), `--sample SAMPLE` (sitemap pages per family (default 10)), `--max-pages
  MAX_PAGES` (cap of the crawl (default 100))
- `audit closed-state` - is every host closed (the fail-closed test) [t]. Options: `--base URL` (for example
  repo.commands.local_url)
- `audit domain-move` - old addresses redirect to the new host [t]. Options: `--old ORIGIN` (the old site address;
  required), `--map FILE` (lines "old-address new-address"), `--sample SAMPLE`
- `audit compare-rendered` - served HTML against a browser's copy [t]. Options: `--url URL` (required), `--rendered-file
  FILE` (required), `--base URL`

Exit: 0 no failed finding; 1 a failed finding or a refused fetch; 2 usage or contract error.

## baseline

The full first audit and its findings register. Without `--today`, a command other than `start` works on today's
baseline, else on the newest one that is not finished.
- `baseline start` - create the run and print what each step runs [t]. Options: `--unattended` (nobody answers this run;
  kept for the run once set)
- `baseline step <STEP>` - record that a step is done, not read or skipped [t]. Options: `STEP`: contract, harness,
  codebase, site, families, search_google, search_bing, geo_access, geo_panel, offsite, edge, tracking, analysis,
  `--status done|not_read|skipped` (required), `--reason REASON`
- `baseline add-finding` - keep what was found by reading [t]. Options: `--step
  contract|harness|codebase|site|families|search_google|search_bing|geo_access|geo_panel|offsite|edge|tracking|analysis`
  (required), `--kind code|edge|console|schedule|content|offsite|tracking|harness|decision` (required), `--level
  fail|warn|info` (required), `--message MESSAGE` (required), `--evidence EVIDENCE` (where it was seen: file and line,
  URL or reading file; required), `--family FAMILY`, `--catalog ID`, `--id ID`
- `baseline collect` - build lists/findings.json [t]. Empty role files and the ports the next conformance level needs
  arrive as findings of step `contract`
- `baseline status` - steps, counts and what is pending [t]
- `baseline finish` - stamp the baseline as finished; exit 1 while a step is pending [t]

Exit: 0 ok; 1 refused (a step without output marked done, `finish` with a pending step, a finished baseline); 2 usage or
contract error.

## catalog

The catalog of known SEO and GEO problems.
- `catalog list` - list entries. Options: `--class CLASS`, `--module MODULE`, `--all` (include retired entries)
- `catalog show <id>` - print one entry
- `catalog applicable` - entries that run on the contract's site
- `catalog validate` - check every entry file
- `catalog index` - check or write INDEX.md and index.json. Options: `--write`
- `catalog stale` - entries not verified for six months [t]

Exit: 0 ok; 1 `validate` found a format problem, `index` is out of date, or `stale` listed entries; 2 unknown id or
usage.

## changes

Changes with a prediction and a verdict.
- `changes open` - record a change before it ships [t]. Options: `--family FAMILY` (required for an experiment; omit for a site-wide fix), `--statement STATEMENT`
  (required), `--class experiment|fix` (default: experiment), `--item AP-N` (a fix only: an accepted action item
  (repeatable)), `--check TEXT` (a fix only: what proves it), `--metric METRIC` (an experiment only, required),
  `--direction up|down|hold` (an experiment only, required), `--baseline BASELINE`, `--low LOW`, `--high HIGH`,
  `--grade-on YYYY-MM-DD` (default: the end of the hold), `--control none|rest-of-family|URL` (untouched pages (repeat
  for several URLs)), `--control-baseline CONTROL_BASELINE`, `--evidence controlled|before-after|check`, `--pr PR`,
  `--live YYYY-MM-DD`, `--addresses ALARM` (the open alarm this change addresses), `--open-alarm ALARM` (an alarm that
  is open (added to those of the last run record row))
  Link value: `--url URL` (repeatable), `--affects remove|noindex|redirect`, `--redirect-plan TEXT` (required, exit 1,
  when those pages have links, rankings or AI citations)
- `changes grade <change_id>` - append the verdict of one change [t]. Options: `--observed OBSERVED`, `--not-read` (the
  number could not be read), `--passed`, `--failed`, `--control-observed CONTROL_OBSERVED`, `--swing SWING` (the
  family's normal weekly swing), `--confounder TEXT`, `--update-ended YYYY-MM-DD` (end of an algorithm update in the
  window), `--note TEXT` (kept on the change; required with --passed on a fix (what was checked); the reason of a failed
  fix's items)
- `changes update <change_id>` - record the pull request, the live date or a note [t]. Options: `--pr REF`, `--live
  YYYY-MM-DD` (restarts the hold from this day), `--note TEXT`
- `changes withdraw <change_id>` - drop a change that has no verdict [t]. Options: `--reason TEXT` (required)
- `changes decide` - record the owner's decision; lifts an owner stop [t]. Options: `--family FAMILY` (required),
  `--note NOTE` (what the owner decided; required)
- `changes due` - changes waiting for a verdict [t]
- `changes list` - the current line of every change
- `changes summary` - judged changes by evidence level and verdict
- `changes swing` - normal weekly swing of a series. Options: `--values N,N,...` (weekly values, oldest first),
  `--column COLUMN` (a column of the run record), one of --values, --column is required
- `changes gate` - may a change be opened today [t]. Options: `--family FAMILY`, `--class experiment|fix`, `--addresses
  ALARM`, `--open-alarm ALARM`

Exit: 0 ok; 1 refused (`gate` and `open` by the change gate; `grade`, `update` and `withdraw` when the change may not be
graded or altered); 2 usage, contract or ledger error.

## console

Console actions under dated approvals.
- `console actions` - the vocabulary and the current decision per action [t]
- `console preview <action>` - show what an action would do; does nothing [rt]. Options: `--target TARGET` (a URL, a
  path, or a recommendation name), `--group GROUP` (console.validate_fix: the reason group), `--verified URL`
  (console.validate_fix: a fixed example (five times)), `--since YYYY-MM-DD` (indexnow.ping: changed since),
  `--changed-file FILE` (indexnow.ping: changed URLs). For `console.request_indexing` it prints the repeat window and
  the last request of the target (JSON: `decision.last_done`, `decision.allowed_again`)
- `console do <action>` - check, then perform it or print the procedure [rt]. Options: `--target TARGET` (a URL, a path,
  or a recommendation name), `--group GROUP` (console.validate_fix: the reason group), `--verified URL`
  (console.validate_fix: a fixed example (five times)), `--since YYYY-MM-DD` (indexnow.ping: changed since),
  `--changed-file FILE` (indexnow.ping: changed URLs), `--log-refusal` (write a "refused" line when the action is
  refused), `--owner-said TEXT` (the owner's own words saying yes to this one action, in an interactive session; only
  when there is no standing approval. Never in an unattended
  run (a run started with --unattended, or CREO_SEO_UNATTENDED=1))
- `console record <action>` - log what happened in the browser [rt]. Options: `--target TARGET` (a URL, a path, or a
  recommendation name), `--group GROUP` (console.validate_fix: the reason group), `--log-refusal` (write a "refused"
  line when the action is refused), `--owner-said TEXT` (the owner's own words saying yes to this one action, in an
  interactive session; only when there is no standing approval. Never in an unattended
  run (a run started with --unattended, or CREO_SEO_UNATTENDED=1)), `--result ok|failed` (required), `--note NOTE`

Exit: 0 done or allowed; 1 refused or failed; 2 usage or contract error; 3 unavailable; 4 needs the owner's approval
(nothing was done).

## indexnow

IndexNow pings for changed URLs.
- `indexnow ping` - send changed URLs under an approval [rt]. Options: `--owner-said TEXT` (the owner's own words saying
  yes to this one action, in an interactive session; only when there is no standing approval. Never in an unattended
  run (a run started with --unattended, or CREO_SEO_UNATTENDED=1)), `--url URL`, `--urls FILE` (one URL per
  line), `--since YYYY-MM-DD` (changed since (default: 7 days)), `--changed-file FILE` (changed URLs, one per line)
- `indexnow check-key` - is the key file served [t]. Options: `--host HOST` (default: the host of site.url)

Exit: 0 sent or key file served; 1 refused, failed, or key check failed; 2 usage or contract error; 3 unavailable; 4
needs the owner's approval.

## content

Content gate, briefs and the facts file.
- `content gate <FILE>...` - check content files before a pull request [t]. Options: `--family F` (page family the files
  belong to), `--url-for FILE=URL` (the rendered page of a file (local run or contract host)), `--competitor NAME`
  New page: `--target SEARCH` (exit 1 when a page already ranks for it), `--new-page-anyway REASON` (recorded)
- `content brief` - write a content brief into the drafts folder [t]. Options: `--family F` (required), `--topic T`
  (required), `--fact ID` (a confirmed fact id (see: content facts))
  `--page URL` (refresh of an existing page); without it a second page for a ranked search is refused (exit 1),
  `--new-page-anyway REASON` overrides. Adds the search research and pages to link from (market data estimates)
- `content facts` - confirmed facts, or the items to confirm. Options: `--to-confirm`
- `content add-to-confirm` - append an item under "To confirm" [t]. Options: `--text T` (required), `--where W`
  (required)

Exit: `gate`: 1 a blocking finding; `add-to-confirm`: 1 the facts file was not written; `brief`, `facts`: 3 facts file
unavailable; 2 usage or contract error.

## resolve

Find the contract and print effective values.
- `resolve`

Exit: 0 ok; 1 installed engine outside the contract's range; 2 no contract or broken contract.

## version

Print the engine version.
- `version`

Exit: 0.

## doctor

Check the contract and what it points to.
- `doctor`. Options: `--probe` (also run every adapter once and validate its output)

`roles.<role>` warns that a file holds only the empty template (`--json` has `roles`: `missing`, `template`, `written`
or `unknown` per role). `ports.<port>` names a port with no adapter and what stays unknown without it: a warning for
the next conformance level, info for later ones.

Setup states that look fine and are not (warnings unless marked info):

| Check | Says |
|---|---|
| `schedule.cron` | `schedule.cron` does not fire every day while `cadence.daily` is true, or cannot be parsed (not read) |
| `schedule.weekly_day` | the cron's weekdays do not include `cadence.weekly_day` |
| `modules.<module>.<need>` | a module is on without the source it reads; also a mapped prompt panel without `sources.ai_panel`, or the reverse |
| `baseline.steps` | info, until a baseline is finished: the steps that will start as `not_read`, with the key to declare |
| `schedule.unattended` | info: sources a scheduled run can only read with a signed-in browser |
| `run.history` | info: the run record has no measured row and another CSV in the runs folder has dated rows |
| `changes.history` | info: the history file is written and the changes ledger is empty |
| `prompts.unmapped` | info: a file named like a prompt list while `paths.prompt_panel` is not mapped |

`run.pause` also gives the days paused and says when the reason names a step the engine cannot check.

Exit: 0 no check failed; 1 a check failed; 2 no contract or broken contract.

## data

Collect and ingest readings.
- `data plan` - who reads each capability
- `data pull <capability>` - read one capability by script, adapter or export file [rt]. Options: `--from D`, `--to D`,
  `--file FILE` (export file (csv access)), `--urls FILE` (URLs to sample for url_inspection), `--search-type
  web|webMultimodal|discover`, `--hourly` (hourly search data (API only)), `--variant VARIANT` (store as
  <capability>.<variant>), `--replace` (overwrite a stored reading)
- `data ingest <capability>` - turn a browser-read record into a reading [rt]. Options: `--file FILE` (the record, as
  JSON; required), `--variant VARIANT` (store as <capability>.<variant>), `--replace` (overwrite a stored reading)
- `data status` - what was read in one run [rt]
- `data updates` - ranking updates from the search status feed. Options: `--since D`
- `data exclude-days` - list or add days of machine traffic [t]. Options: `--add D`, `--reason REASON`

Exit: 0 ok; 1 refused or invalid reading; 2 usage or contract error; 3 unavailable (not declared, dependency missing,
agent-only route).

## daily

The daily watch. It changes nothing on the site.
- `daily start` - pause check; creates the run folder and daily.json, names the missing ports it would read [t]. Options: `--unattended` (nobody answers this
  run; kept for the run date once set)
- `daily check` - run the watches; exit 1 when something needs attention [t]. Options: `--base URL` (for example
  repo.commands.local_url), `--updates-file FILE` (a saved copy of the search status feed; no request is made for it)
- `daily record` - append this run's line to the daily ledger [t]. Options: `--note TEXT`, `--replace` (record the date
  again)
- `daily status` - the last lines of the daily ledger. Options: `--days N`

Exit: 0 ok; 1 `check`: something needs attention, `record`: refused (no checks, or the date is recorded); 2 usage or
contract error; 3 unavailable (no ledgers folder).

## families

Page families: counts, samples, coverage, index policy.
- `families list` - the declared families [t]
- `families counts` - URLs listed per family [rt]. Options: `--base URL` (fetch contract hosts from here), `--no-save`
  (store no reading)
- `families sample` - the stable URL sample of a family [t]. Options: `--base URL` (fetch contract hosts from here),
  `--family FAMILY` (default: every family), `-n N` (URLs per family (default: sample_per_family)), `--out FILE` (write
  the URLs, one per line), `--no-save` (do not remember the members)
- `families coverage` - indexed share of the sample per family [rt]. Options: `--no-save` (leave the reading unchanged)
- `families policy` - intended index state against the served pages [t]. Options: `--base URL` (fetch contract hosts
  from here), `--sample N` (URLs per family (default 5)), `--urls FILE` (check these URLs as well), `--no-save` (store
  no check file)

Exit: `counts`: 3 no count read. `coverage`: 1 a family's share fell, 3 nothing read. `policy`: 1 failed finding, 3 no
page read. 2 usage or contract error.

## rollout

Staged rollout of a template change.
- `rollout plan` - batch sizes, one batch a week [t]. Options: `--family FAMILY` (required), `--total TOTAL` (required)
- `rollout next` - may the next batch ship? exit 1 when not [rt]. Options: `--family FAMILY` (required), `--urls FILE`
  (the shipped batch (remembered)), `--variant VARIANT` (read url_inspection.<variant>), `--shipped-on D` (when the last
  batch shipped)

Exit: `next`: 1 the batch may not ship; 2 usage or contract error; 3 unavailable.

## removal

Guarded noindex and redirect.
- `removal check` - exit 1 when any URL is protected [t]. Options: `--urls FILE` (required)

Exit: `check`: 1 a URL is protected; 2 usage or contract error; 3 unavailable.

## fetch

Guarded HTTP requests.
- `fetch get <url>` - request one URL under the project's fetch policy. Options: `--extra-host HOST` (also allow this
  host (repeatable; *.name allows subdomains)), `--head` (send a HEAD request), `--user-agent UA`, `--no-follow` (do not
  follow redirects), `--body` (also print the body)

Exit: 0 any HTTP answer; 1 refused or failed request; 2 usage or contract error.

## geo

AI search: access, integrity, listings, scorecards.
- `geo robots` - generate robots.txt [rt]. Options: `--base URL` (fetch contract hosts from here), `--training
  allow|block` (default: [policy.ai_crawlers].training; exit 4 without either), `--from FILE` (robots.txt with the
  general rules (default: the served one)), `--disallow PATH` (a further private path), `--out FILE` (write here;
  nothing else is written)
- `geo access` - what each AI agent gets [rt]. Options: `--no-save` (write no run file), `--base URL` (fetch contract
  hosts from here), `--per-family N`, `--url URL` (check these instead), `--agent TOKEN`
- `geo botlogs` - summarise bot hits from access logs [rt]. Options: `--file FILE` (required), `--ip-ranges
  [TOKEN=]FILE`, `--save` (store as the crawler_logs reading)
- `geo integrity` - hidden text, AI instructions, unshown reviews [rt]. Options: `--no-save` (write no run file),
  `--base URL` (fetch contract hosts from here), `--per-family N`, `--url URL` (check these instead), `--file FILE`
  (content file)
- `geo facts-fit <FILE>...` - claims against the facts file [rt]. Options: `--no-save` (write no run file)
- `geo listings` - listing tracker and cited third-party sites [rt]. Options: `--no-save` (write no run file), `--file
  FILE` (default: listings.toml next to the prompt panel), `--draft` (draft proposed listings into drafts_dir; the owner
  sends them)
- `geo surface` - tool list, llms.txt, pages and usage [rt]. Options: `--no-save` (write no run file), `--base URL`
  (fetch contract hosts from here), `--tools FILE|URL` (the published tool list), `--llms FILE|URL` (default: the site's
  /llms.txt), `--page FILE|URL` (public page naming the tools (default: the home page)), `--listings FILE`
- `geo report` - the search and GEO scorecards [rt]

Exit: 0 ok; 1 a finding of level `fail`; 2 usage or input error; 3 unavailable; `robots`: 4 the owner has not chosen
about training crawlers.

## ledger

The append-only ledgers.
- `ledger show <changes|console-actions|action-items|daily>` - print one ledger. Options: `--current` (changes,
  action-items: the latest line per id; daily: per date)
- `ledger validate` - check every line of the ledgers
- `ledger check-import` - check converted lines before they are appended (writes nothing). Options: `--file FILE` (JSON
  Lines; required), `--ledger NAME` (default: console-actions)

A ledger brought in from elsewhere: convert it, run `ledger check-import --file FILE`, append the lines, then run
`ledger validate`. There is no importer. An entry older than the repeat window (for indexing requests 30 days unless
`policy.request_indexing_repeat_days` raises it) no longer blocks a request.

Exit: 0 ok; 1 a line is not usable (`validate`: it fails its schema); 3 `validate`: a ledger cannot be read; 2 usage,
contract or (`check-import`) unreadable file error.

## lessons

Lessons proposed for the catalog.
- `lessons new` - write a draft into the outbox [t]. Options: `--catalog-id ID|new`, `--class CLASS`, `--module MODULE`,
  `--stage STAGE`, `--evidence controlled|before-after|check`, `--change-id ID`, `--kind
  new_entry|entry_change|recipe_fix|rule_check_date`, `--symptom TEXT`, `--tried TEXT`, `--result TEXT`, `--proposed
  TEXT`
- `lessons check [<FILE>]` - validate and scrub lessons
- `lessons list` - list the outbox

Exit: 0 ok; 1 `check` found a format or scrub problem; 2 usage or unreadable lesson.

## migrate

Preview migrations of a project.
- `migrate status [<DIR>]` - list migrations and whether they apply
- `migrate propose [<DIR>]` - print the proposed diff; changes nothing without --apply. Options: `--apply` (create the
  contract (and pointer) only), `--pointer-to PATH` (put the contract at PATH (relative to DIR) and a pointer in
  DIR/.creo/), `--name NAME` (site.name), `--url URL` (site.url), `--stage prelaunch|launch|growth|recovery`,
  `--base-branch BASE_BRANCH` (repo.base_branch)
- `migrate harness [<DIR>]` - the project's own SEO tooling, with a verdict each; deletes and moves nothing [t].
  Options: `--save` (write lists/harness.json into the run folder)
  Site source (under `src`, `app`, `pages`, `components`, `lib`, `types`, or imported by the application) is never
  `replace`; kept site source is one line per folder in the text output. A last section names the ports with no
  adapter and candidate files (`ports` in the JSON, null without a contract).

Exit: 0 ok; 1 writing refused; 2 usage error or no contract can be formed.

## market

Third-party market data: estimates of a data service, never measurements of the site. Readings come in through
`data ingest market_<links|keywords|ranks|ai|crawl|usage> --file RECORD.json` (exit 1: refused, nothing stored),
or `data pull market_<name>` through a project adapter when access is `command`.
- `market plan` - what one routine reads, in order; recipe, units and AI checks used and left, open set-up
  steps, also console figures the service holds (free, `search_performance` variants `queries`, `daily`) [t]. Options: `--routine baseline|audit|weekly|daily` (default baseline; audit reads again only what
  is older than 35 days; daily reads only unmetered capabilities), `--today D`, `--run-date D`
- `market check` - judge the readings, and fetch linked, ranking and cited pages (at most 50 a run); write
  checks/market.json and lists/keyword-gap.json, link-gap.json, broken-inbound.json, page-problems.json,
  family-presence.json, crawl-second-opinion.json, tracked-searches.json, new-links.json, lost-links.json; prints the readings each check used and their age [rt]. Options: `--today D`, `--run-date D`, `--base URL` (the local copy standing in for the site)
- `market order --urls FILE` - URLs of equal priority, most linking domains first (estimate) [t]
- `market families` - per page family: listed in sitemaps, indexed (when read), searches ranked, linking
  domains, AI-cited pages [rt]. Options: `--today D`, `--run-date D`, `--base URL`
- `market report` - one screen: links, keyword gap, AI citations, moved searches, crawl, units [t].
  Options: `--today D`, `--run-date D`

Exit: 0 ok; 1 `check`: findings; `plan`: nothing left of the units cap for a metered read; 2 usage or contract error; 3 no market
capability is declared.

## ops

Which routines are due, the routine block of the operating plan, the status.
- `ops due` - which routines are due, and why [t]
- `ops render` - rewrite the routine block of the plan file, with the signed-in browser note of `schedule.unattended` [t]
- `ops status` - last run of each routine, phase, alarms, and the stage of the path [t]
- `ops path` - the seven stages with their state and the one next step; works without a contract [t].
  Options: `--today DATE`, `--next` (only the `Next:` line).
  `--json`: `stages` (number, id, plan, title, state, detail, workflow, blocked_by, next), `plans`, `current`, `next`, `operating`,
  `read_only`
- `ops mark-strategy` - put the `creo:strategy` markers around the `## Strategy` section of the plan file
  (exit 1: unattended, no such section, or only the template) [t]

Exit: 0 ok; 1 refused; 2 usage or contract error; 3 `render` and `mark-strategy`: `paths.plan` is not mapped.
`ops path` exits 0 without a contract and 2 on a broken one.

## panel

The AI prompt panel: sampled visibility.
- `panel plan` - check the approval and print what to run [rt]. Options: `--panel FILE` (default: paths.prompt_panel),
  `--owner-said TEXT` (the owner's own words saying yes to this one action, in an interactive session; only when there
  is no standing approval. Never in an unattended
  run (a run started with --unattended, or CREO_SEO_UNATTENDED=1))
- `panel ingest` - validate and keep one raw answer [rt]. Options: `--panel FILE` (default: paths.prompt_panel), `--file
  FILE` (the answer, as JSON; required)
- `panel run` - run the contract's provider command per prompt [rt]. Options: `--panel FILE` (default:
  paths.prompt_panel), `--limit N`, `--owner-said TEXT` (the owner's own words saying yes to this one action, in an
  interactive session; only when there is no standing approval. Never in an unattended
  run (a run started with --unattended, or CREO_SEO_UNATTENDED=1))
- `panel report` - rates per engine with n and interval [rt]. Options: `--panel FILE` (default: paths.prompt_panel)
- `panel suggest` - questions where a named competitor is cited and the site is not; prints and saves a list [t]

Exit: 0 ok; 1 refused; 2 usage or input error; 3 unavailable; 4 needs the owner's approval (nothing was run).

## portfolio

One private view of several projects.
- `portfolio add <PATH>` - list a project. Options: `--label LABEL` (required)
- `portfolio remove [<label>]` - take a project off the list. Options: `--label L`
- `portfolio list` - show the listed projects
- `portfolio board` - write the board [t]. Options: `--out FILE` (default: <engine home>/board.md)

Exit: 0 ok; 1 `board`: destination refused; 2 usage or unreadable project list.

## report

Readable PDF copies of the reports; the markdown stays the source.
- `report pdf` - print a report to PDF. Options: one of `--kind
  baseline|weekly|daily|audit|geo|action-plan` or `--file PATH` (any markdown file inside the project; required),
  `--run-date YYYY-MM-DD` (default: the newest run that holds the report; `action-plan`: the newest baseline),
  `--out PATH` (with `--file`), `--html` (keep the HTML as well)

The browser is a Chromium-family one: `CREO_SEO_BROWSER` names it, else PATH and the usual install places are searched.

Exit: 0 the PDF is written; 1 the markdown is missing, or a path is refused (outside the project, wrong extension, an
existing file that is not a PDF); 2 usage or contract error; 3 no browser can print (the HTML is kept beside the report).

## research

Query map, weekly trends, field vitals.
- `research query-map` - queries by landing page and family [rt]. Options: `--from D` (API access only), `--to D` (API
  access only), `--min-impressions MIN_IMPRESSIONS`, `--exclude REGEX` (drop matching queries from the map (the raw file
  keeps them)), `--file FILE` (export file (.csv or .zip))
- `research trends` - complete weeks of clicks and impressions [rt]. Options: `--weeks WEEKS`, `--capability
  bing_performance|search_performance`
- `research vitals <URL>...` - Core Web Vitals field data for some URLs [rt]. Options: `--strategy desktop|mobile`

Exit: 0 ok; 2 usage or contract error; 3 unavailable (source not declared, export file or key missing, nothing to read).

## setup

Detect a project and create its contract.
- `setup detect [<DIR>]` - read the project files and print JSON
- `setup adopt [<DIR>]` - map existing SEO files; preview unless --write. Options: `--write` (create the contract),
  `--create-missing` (also create each role file not found, from the templates), `--pointer-to PATH` (put the contract
  at PATH (relative to DIR) and a pointer in DIR/.creo/), `--name NAME` (site.name), `--url URL` (site.url), `--stage
  prelaunch|launch|growth|recovery`, `--base-branch BASE_BRANCH` (repo.base_branch)
- `setup write [<DIR>]` - create contract and default folder for a fresh project; says which new files are empty [t]. Options: `--answers FILE` (JSON
  answers file; required)
- `setup schedule-template` - print a schedule template; installs nothing. Options: `--runner actions|desktop`
  (required), `--kind daily|weekly|recheck` (default: daily, the one job that runs whatever is due)

Exit: 0 ok; 1 writing refused (a file would be overwritten); 2 unusable answers or no contract can be formed.

## site

Read the site: robots, sitemaps, pages, deploy check.
- `site robots` - robots.txt by user-agent group [t]. Options: `--url URL` (robots.txt or site address (default:
  site.url)), `--agent NAME`, `--save` (store checks/site-<command>.json in the run folder)
- `site sitemaps` - read the sitemap index and its children [t]. Options: `--url URL` (sitemap or site address (default:
  from robots.txt)), `--max-urls MAX_URLS`, `--save` (store checks/site-<command>.json in the run folder)
- `site page <URL>...` - facts and indexability of single pages. Options: `--as AGENT`, `--base URL` (fetch contract
  hosts from here)
- `site verify` - deploy check: robots, sitemaps, sample pages [t]. Options: `--base URL` (for example
  repo.commands.local_url), `--sample SAMPLE` (URLs per family (default 3)), `--max-urls MAX_URLS`, `--save` (store
  checks/site-<command>.json in the run folder)
- `site crawl` - bounded same-site crawl [t]. Options: `--base URL`, `--max-pages MAX_PAGES`, `--max-depth MAX_DEPTH`,
  `--no-sitemaps` (do not seed from sitemaps), `--ignore-robots` (only against repo.commands.local_url), `--save` (store
  checks/crawl.json in the run folder)
- `site freshness <GLOB>...` - stale years in content files [t]. Options: `--max-age-days MAX_AGE_DAYS`, `--date-field
  DATE_FIELD`, `--allow PATH`
- `site structured-data <URL>...` - JSON-LD of the served HTML. Options: `--base URL`

Exit: 0 ok; 1 a finding of level `fail` (`verify` is the deploy check); 2 usage error, or `freshness` globs match no
file.

## stats

The statistics panel: check, read, classify, watch.
- `stats check` - conformance level L0 to L3 [t]. Options: `--endpoint URL` (check this endpoint instead of [stats]),
  `--samples DIR` (check <name>.json files in DIR), `--from YYYY-MM-DD`, `--to YYYY-MM-DD`
- `stats read <funnel|landing|revenue|families|crawlers|assistant|annotations>` - read one report [rt]. Options: `--from
  YYYY-MM-DD`, `--to YYYY-MM-DD`, `--by BY` (comma-separated dimensions, or none), `--grain day|week|month`,
  `--attribution first_touch|last_non_direct|self_reported`, `--save` (store in the run folder as panel/<report>.json
  (default window: 28 days))
- `stats classify` - channel of one session. Options: `--referrer REFERRER` (referrer URL or host), `--utm-source
  UTM_SOURCE`, `--utm-medium UTM_MEDIUM`, `--click-id CLICK_ID` (NAME of a click-id parameter, e.g. gclid)
- `stats watch` - daily alert check; exit 1 when an alert fires [t]

Exit: `check`: 1 not conforming. `watch`: 1 an alert fired, 3 every state unknown. `check`, `read`: 3 reader
unavailable. 2 usage or contract error.

## weekly

The script side of the weekly run.
- `weekly start` - doctor, pause and repeat checks; writes plan.json, with `unread_ports` for missing adapters [t]. Options: `--unattended` (nobody answers this
  run: no session permission (--owner-said) is taken for it; kept for the run date once set)
- `weekly adapters` - store the live_check and family_counts readings [t]
- `weekly alarms` - evaluate the alarms from the stored readings [t]
- `weekly gate` - may the change phase run? [t]. Options: `--family FAMILY` (the family the change would touch),
  `--class experiment|fix` (default: experiment), `--addresses ALARM` (the open alarm the change addresses), `--metric
  COLUMN` (refuse when this baseline was not read), `--previous-request-open` (the previous run's pull or landing
  request is still unreviewed), `--updates-file FILE` (output of data updates --json, for the recovery stop), `--reset`
  (forget the inputs an earlier gate call of this run recorded)
- `weekly record` - build, check and append this run's row [t]. Options: `--set column=value[:state[:reason]]`, `--state
  full|measure_only|paused` (run_state of the row), `--dry-run` (print the row, write nothing)
- `weekly finish` - check that the run is complete [t]
- `weekly status` - where this run stands [t]

Exit: 0 ok; 1 refused: `start` stopped, `alarms` has an open alarm, `gate` closed, `record` or `finish` found problems;
`adapters`: 3 an adapter is unavailable; 2 usage or contract error.
