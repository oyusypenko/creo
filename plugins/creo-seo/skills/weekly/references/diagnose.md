# Phase 2: diagnose

`CLI` stands for `python3 "<plugin root>/scripts/creo_seo.py"`, written out in
full with the path SKILL.md shows. Pass `--today <run date>` where accepted.

It ends with one cause (or "none seen") and this week's candidate, or "none".

## 1. Alarms

`CLI weekly alarms`. Exit 1 means at least one alarm is open. For each, read its
line in `reference/alarm-thresholds.md`. An `unknown` alarm is not clear: say
which value was missing. While an alarm is open, the only change allowed is one
that addresses it.

## 2. Verdicts that are due

A due change blocks a new one, so grade first. Only a live change is graded
(evidence `check` excepted): for one that is not live, `changes grade` exits 1,
so record the live date or withdraw it (phase 0, section 3). Never grade a
change that did not ship.

1. `CLI changes due`. Nothing due: go on. A due change of class `fix` is graded
   as in phase 0, section 4, with `--passed` or `--failed` and a `--note`.
2. Take observed numbers from this run's readings:
   `CLI weekly record --dry-run` prints the row the readings give.
3. For `before-after`, `CLI changes swing --column <metric>` gives the normal
   weekly swing; pass `--swing` only when it prints a number.
4. Find updates and deploys inside the change's window (the updates reading,
   the history, `analyze loss`). An update that ended: add
   `--update-ended <date>` and `--confounder "<name>"`. An update still rolling
   out: do not grade yet; say so in the report (the change stays due and the
   gate will refuse a new one).
5. `CLI changes grade <id> ...`:
   - `--observed N` (with `--control-observed N` for `controlled`), over a
     window as long as the baseline's;
   - `--not-read` when the number could not be read;
   - `--passed` or `--failed` for evidence `check`, after running the check
     itself (the audit item or count the statement named).
6. Exit 1 "not live yet": see above. Exit 1 "too early": leave it. "inconclusive" is a normal result; report it
   as it is, never as "probably worked".

## 3. What the data shows

Read `reference/diagnose-procedures.md` for how to read each list.

1. `CLI analyze ai-reads` when `search_ai_performance` is declared (exit 3:
   unavailable). Lists to read, not alarms.
2. When something dropped: `CLI analyze loss [--since <first day>]`. Walk the
   six steps in order; a step marked "needs a console read" is read before you
   rule it out. A date shared with an update or deploy is a lead, not a cause.
3. With `outcomes` and an AI exposure source: `CLI analyze converting-pages`
   (candidates are inferred). `CLI analyze opportunity --inputs <file>` only
   when the plan or the owner gave the numbers it asks for; never invent them.
4. `CLI catalog applicable`, then `CLI audit run` for what applies. With
   several families you may instead give one family each to the
   `creo-seo:seo-auditor` agent in parallel (give it the project folder, family
   id, full engine path and run date); each writes `checks/audit.<family>.json`.
   When all have returned, `CLI audit run --merge` writes `checks/audit.json`.
   Run `CLI audit run --family <id>` yourself for an agent that failed, before
   the merge.
5. With an `index_policy` adapter: `CLI site crawl --save`, then
   `CLI families policy`.

Before acting on any finding that names a catalog id, run
`CLI catalog show <ID>` and follow its Check and Confirm steps; its "Do not"
section binds the change. For orientation:

| Symptom | Start with |
|---|---|
| A family drops from the index | IDX-01, IDX-02, IDX-05, IDX-06 |
| Crawlers refused, blocked or served differently | CRW-01, CRW-02, CRW-03, CRW-06 |
| A number moved at an update, deploy or data lag | MSR-01 to MSR-05 |
| Thin, shared or unsourced content | CNT-01, CNT-03, CNT-04 |
| AI referrals or mentions fall | GEO-01, GEO-02 |

Label your own explanation "inferred" until the entry's Confirm step passes.
Anything listed under "Measured or ruled out here" in the local rules is not
proposed again.

## 4. The queue

1. Write candidates to `<run folder>/candidates.json`: the plan's queued items
   and what this run found. **Each cites evidence from this run or a catalog
   entry**; an idea with neither is not a candidate.

```json
[{"family": "guides", "kind": "content", "evidence": "checks/audit.json IDX-10",
  "direction": "up", "effort_days": 0.5, "catalog_id": "IDX-10",
  "statement": "one sentence", "page": "/guides/example/"}]
```

Optional: `needs`, `opportunity`, `confidence`, `icp_fit`, `addresses` (an open
alarm id). Give `opportunity` only when it came from the site's own numbers.

2. `CLI analyze queue --file <run folder>/candidates.json`. It marks each item
   eligible or says why not (held family, ruled out, undeclared capability, open
   alarm, recovery stop, open fixes or the settle window on the family). Items it cannot rank keep the order you gave: put the
   one with the strongest evidence first.
3. If its stop condition is `met`: propose no change and put the decision under
   "Needs the owner" (they record it with `changes decide`). If `unknown`: say
   which reading is missing.
4. The top eligible item is this week's candidate. None is a valid answer.
