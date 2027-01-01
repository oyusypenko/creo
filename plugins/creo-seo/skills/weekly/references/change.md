# Phase 3: change

The experiment only. Fixes ship in `/creo-seo:baseline-ship-fixes`, never here.

`CLI` stands for `python3 "<plugin root>/scripts/creo_seo.py"`, written out in
full with the path SKILL.md shows. Pass `--today <run date>` where accepted.

Skip this phase (go to the report) when the arguments say "measure only".

## 0. When to skip

Skip when the queue has no eligible item or the gate refuses. Families with
open fixes, and families whose fix went live less than `policy.fix_settle_days`
ago, are held.

## 1. The gate

1. If phase 0 found the previous run's pull or landing request still open (or
   could not tell), add `--previous-request-open`.
2. Run

```bash
CLI weekly gate --updates-file <run folder>/readings/algorithm_updates.json
```

   Run it even when you expect no change: it sets the row's `run_state`.
   Leave `--updates-file` out when that file does not exist (the updates were
   not pulled); the output then says the recovery stop was not evaluated: put
   that under "Not read".
3. Exit 1: the change phase is stopped. Copy the reasons into the report and go
   to the report phase. A reason "grade first: ... not live" is settled in
   phase 0, section 3 (record the live date or withdraw), never by grading.
   One exception: the only reason is an open alarm and your
   candidate fixes that alarm's cause: run the gate again with
   `--addresses <alarm id>`.
4. Never use `--reset` to get past a stop. The gate keeps what an earlier call
   recorded on purpose.
5. With the item chosen, run it again with `--family <id>` and, when the metric
   is a run-record column, `--metric <column>` (it refuses a baseline that was
   not read). Exit 1: take the next eligible item, or none.

Take only as many items as the gate allows (one by default), each on a different
family and none on a family with open fixes.

## 2. Who must agree

Read "Domain rules and who approves" in the local rules. A change that needs
someone's approval, in an unattended run, is not made: list it under "Needs the
owner" and do not open it. A change to robots.txt, noindex or canonical rules is
proposed only as a pull request with a warning in its first line.

## 3. Guards by kind (one kind per change)

| Kind | Before it | The change |
|---|---|---|
| Index policy | `families policy`; `catalog show IDX-02`. For any URL that would leave the index: `CLI removal check --urls <file>`. Exit 1: protected URLs stay out of the change | One rule for robots tag, canonical, sitemap and pings |
| Template batch | `CLI rollout plan --family <id> --total <N>` for a new rollout; for a later batch `CLI rollout next --family <id> --urls <shipped batch file> --shipped-on <date>`. Exit 1: no next batch | Ship only the batch size given; the rest of the family is the control |
| Content | The facts file; `catalog show` of the finding | Draft, then `CLI content gate <files> --family <id>`; exit 1 means fix or drop |
| Trust draft | The facts file and local rules | A page or a draft text for the owner. Listings and outreach are written, never sent |

Removal and redirects always need the owner: propose them in the pull request.

## 4. State the prediction, then make the change

1. Get the baseline from this run's numbers (`weekly record --dry-run`), and a
   control baseline where untouched pages of the family exist.
2. ```bash
   CLI changes open --family <id> --statement "<one sentence: what changes and why it should move the number>" \
     --metric <number> --direction up|down|hold --baseline <N> \
     --control none|rest-of-family|<URL> [--control-baseline <N>] \
     [--evidence check] [--grade-on <date>] [--addresses <alarm id>]
   ```
   Use `--evidence check` when no search number exists yet (the statement then
   names the audit item or count that passes or fails). The default grading date
   is the end of the hold, counted again from the live date once it is
   recorded. On a site with no families pass the area as `--family`.
3. Exit 1: refused (hold, open alarm, pause, failed twice, no gate today). Do
   not rephrase and retry. Report it.
4. Now follow `reference/change-workflow.md` from "page facts" on (the branch
   already exists since phase 0): the change, `verify`, local run with
   `site verify --base`, page facts after, then pull request or land command.
   Never merge.
5. Right after the pull request is opened: `CLI changes update <id> --pr <URL
   or number>`; with a land command, record the branch name. This moves the
   change to "in review", and the next run looks for it there. Commit and push
   the ledger line with the report phase's files.
6. If the change cannot be finished (verify fails, a hook blocks it, the push
   is impossible and nothing is kept for the owner): do not bypass, then
   `CLI changes withdraw <id> --reason "<why>"` and report it. Keep the edits
   out of the run's commit. A finished branch that only waits for the owner to
   push or open the request is not withdrawn: list it under "Needs the owner".

## 5. Along the way

- A business fact you met that is not in the confirmed facts (a price, count,
  rating, name, date): `CLI content add-to-confirm --text "<claim>" --where "<file or URL>"`.
  Do not use it.
- Plan, history and as-built notes are edited in the same pull request as the
  change they describe, saying "proposed" until it is live.
- A change is live only when phase 0 of a later run (or the owner) confirms it;
  do not pass `--live` when opening a change that has not shipped.
- Console actions only through the console workflow's commands
  (`/creo-seo:console`), with `--run-date <run date>`, and only for what is
  already live: a page in an unmerged pull request is not submitted or pinged.
