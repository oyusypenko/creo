# Report format

One screen. The weekly, audit and geo workflows fill this skeleton. Keep the
order and the headings; write "nothing" or "not read: <reason>" rather than
dropping a heading. The weekly run saves it as `<runs_dir>/<run date>/report.md`.

```
# SEO report: <site name>, <run date> (<run state: full | measure only | paused>)
Engine <version>, stage <stage>. Data dates: Google <date>, Bing <date>.

## What changed in the numbers
- <metric>: <now> vs <before> (<state>, n where sampled)

## Alarms
- <alarm id or catalog id>: <what, with the number> | none

## Last change verdict
- <change id> (<family>): <worked | no effect | worse | inconclusive>,
  evidence <controlled | before-after | check>; observed <value> vs baseline
  <value> | no change due

## This run's change
- <one-sentence statement>. Number: <metric>, direction <up|down|hold>.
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
```

## Rules for filling it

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
