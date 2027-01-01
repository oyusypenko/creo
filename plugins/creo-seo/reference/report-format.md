# Report format

One screen. The weekly, audit, geo and baseline workflows fill this skeleton. Keep the
order and the headings; write "nothing" or "not read: <reason>" rather than
dropping a heading. The weekly run saves it as `<runs_dir>/<run date>/report.md`; the baseline as
`baseline-report.md` in its run folder; the daily run uses its own shape
(below).

```
# SEO report: <site name>, <run date> (<run state: full | measure only | paused>)
Engine <version>, stage <stage>. Data dates: Google <date>, Bing <date>.

## What changed in the numbers
- <metric>: <now> vs <before> (<state>, n where sampled)
  (excluded days left out on both sides; with them: <now> vs <before>)

## Market data (third-party estimates)
- <reading>: <what changed or what `market check` found>, estimate, data <date>
  | not read: <reason> | undecided | the project has no such service

## Alarms
- <alarm id or catalog id>: <what, with the number> | none

## Last change verdict
- <change id> (<family>): <worked | no effect | worse | inconclusive>,
  evidence <controlled | before-after | check>; observed <value> vs baseline
  <value> | no change due

## Action plan
- <phase>: <verified> of <accepted> accepted items verified; <n> waiting for the
  owner | no action plan

## This run's change
- Fix batch: <change id>, items <ids>, family <id>, pull request <link> | none,
  because <reason>. Verified this run: <id> passed | failed: <what>
- Experiment: <one-sentence statement>. Number: <metric>, direction <up|down|hold>.
  Graded on <date>. Family <id>. Controls: <URLs | rest of family | none>.
  Pull request: <link> | none, because <reason>
- Earlier changes: <id>: <in review | went live <date> | withdrawn: <reason>>

## Not read
- <source or column>: <reason>

## Needs the owner
- <action, why, and the exact record or step needed>

## To confirm
- <claim>: met at <where>

## Lessons proposed
- <draft file in the upstream outbox> | none

Next: <the sentence of `ops path --next`>
```

## The daily shape

Saved as `<run folder>/daily-report.md`. Short; only what has something to say
under each heading, and "nothing" otherwise.

```
# SEO daily: <site name>, <date> (<ok | attention | paused>)

## Needs attention
- <finding id or catalog id>: <what> | nothing
## Watches
- conversions, deploy, search updates, changes due, fixes unverified: <state each, with reason when not read>
## Due
- <routine>: <reason> (ran | not run: <why>) | nothing
## Phase
- <phase>; open fixes: <n> items, shipped by /creo-seo:baseline-ship-fixes
## Needs the owner
- <action and exact step> | nothing

Next: <the sentence of `ops path --next`>
```

## The PDF copy

`report pdf --kind baseline|recheck|ship-fixes|action-plan|weekly|daily|audit|geo` (or `--file` for
any markdown file of the project) makes a readable copy. The engine makes it,
never you: same content (the baseline copy also sets out the findings register;
the action plan is a separate PDF and is not repeated in it), never edited by hand. The markdown stays
the source. Save the audit report as `audit-report.md` and the geo report as
`geo-report.md` in their run folder. The copy holds the same private data as the
report: share it with the same care. Exit 3: no browser can print; the HTML file
is kept instead.

## Rules for filling it

- Market numbers are estimates of a third-party service: they stay in their own
  section, take part in no verdict, and are never shown as the site's traffic.

- Numbers come from the readings and the run record, never from memory or from
  adding up rows.
- Each number carries its state. Not read and unavailable are words, not zero.
- No composite score and no ranking of the site as a whole.
- Findings carry their catalog id.
- A verdict states its evidence level. On low traffic "inconclusive" is normal;
  say so instead of claiming an effect.
- Anything inferred is labelled "inferred".
- For an audit or geo report without a change, the change and verdict sections
  read "not part of this run".
- A "Needs the owner" line for a refused action (exit 4) names the action, the
  target and the approval record the owner would add. Do not add it yourself.
