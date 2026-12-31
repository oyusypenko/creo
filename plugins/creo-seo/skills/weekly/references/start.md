# Phase 0: start

`CLI` stands for `python3 "<plugin root>/scripts/creo_seo.py"`, written out in
full with the path SKILL.md shows (this file is read as plain text).

## 1. The run's branch, before anything is written

Find the last run's branch (names follow `repo.branch_pattern`; use the
project's git and pull request tools) and whether it is merged into
`repo.base_branch`, closed, or still open. A squash merge leaves the branch
looking unmerged, so ask the pull request tool when there is one.

- **Still open:** continue on that branch (`repo.commands.worktree_reuse` with
  `{branch}` when given), because last week's row and ledger lines exist only
  there. This run's files join the same pull request, and the gate gets
  `--previous-request-open`.
- **Merged, or there is none:** cut a new branch from the up-to-date base
  branch (`repo.commands.worktree_new`, else plain git).
- **Closed without a merge:** cut a new branch from the base branch, then copy
  the run record, runs folder and ledgers from the closed branch unchanged, so
  the history is not lost; withdraw its change (section 3).
- You cannot tell, or cannot switch (a dirty tree, a blocked command): do not
  switch by force. Treat the request as open and say so in the report.

## 2. Start

1. Run `CLI weekly start`, in an unattended run (SKILL.md, stop rules)
   `CLI weekly start --unattended`. It runs `doctor`, checks the pause flag and the run
   record, and writes `plan.json` in the run folder.
   - Exit 1: doctor failed. Show the failed checks, say how to lift them
     (`/creo-seo:doctor`), and end. Write nothing.
   - Exit 2: contract or usage error. Show it and end.
2. Read the output: the run date, the run state, `Repeat`, `Late by N days`,
   changes due for a verdict, the reading plan (`Read <capability> [how]`), the
   capabilities not declared, warnings, and the path of the report file.
3. **Paused.** Run `CLI weekly record --state paused` and end. Read nothing and
   change nothing; this one row records that the schedule fired. If it refuses
   because a row for today exists, that is enough: say the run is paused.
4. **Repeat** (a row for the run date exists). Do not record again and do not
   open a change; `weekly record` would refuse a second row.
   - `CLI weekly status`. If the report is missing, read the stored results,
     write `report.md` (report.md phase file) and run `CLI weekly finish`.
   - Otherwise re-read only what `CLI data status` shows as not read, run
     `CLI weekly alarms`, and tell the person what differs. Then end.
5. **Interrupted earlier** (no row yet, but `CLI data status` shows readings).
   Continue; do not overwrite a reading that was read.
6. **Late.** Note "late by N days" for the report: seven-day figures may skip
   days, and more than one change may have gone live since the last row.
7. Unattended: `CLI weekly status` shows `unattended: True`. A later
   `weekly start` of the same date without the flag does not clear it.

Then `CLI ops due` (date of the run): it names the phase and the next fix batch
size. `CLI actionplan status` gives the progress for the report. A contract
without `paths.action_plan` has no action plan: skip every action-plan step.

## 3. Changes that are not live yet

Run `CLI changes list`. For each change that is "in review" or "proposed", find
out whether its pull or landing request was merged **and** the change is on the
live site (a merge is not a release): the request's state, the deploy record or
history, and `CLI site page <URL>` on a changed page.

| Found | Do |
|---|---|
| Live | `CLI changes update <id> --live <date it went live>`; unknown date: the run date. The hold and a default grading date count from it |
| Merged, not released, or request still open | Leave it. It is not graded and its family stays held. Report it under "Needs the owner" (what is waiting on them) |
| Request closed unmerged, or the change was never made | `CLI changes withdraw <id> --reason "<why>"` |
| Made, but no request recorded | `CLI changes update <id> --pr <ref>` |

Never record a live date you have not checked.

A fix is never withdrawn once it has a live date: it is graded (section 4).

## 4. Fixes that are live and not yet verified

For each open change of class `fix` with a live date (`CLI changes list`), do
this before anything else is audited (an `audit run` without `--family` would
replace this run's audit file):

1. Read its items: `CLI actionplan list --state shipped`. Run each item's
   `verify` check against the live site (for example
   `CLI audit run --checks <ID> --family <id>`, `CLI site page <URL>`,
   `CLI site verify`). A local walk adds `--base <local url>`. Some `verify`
   texts say "read again where it was seen": read that file or page. "No script
   check for <ID>" is not a pass: use the entry's Check section
   (`CLI catalog show <ID>`).
2. All pass: `CLI changes grade <change id> --passed --note "<what was checked,
   with the result>"`. Any fails: `CLI changes grade <change id> --failed --note
   "<what still fails>"`; its items become `failed` and wait for the owner to
   accept them again. A check that cannot be read is neither: leave it and
   report it under "Not read" (a fix stays due and blocks new changes).
3. `CLI actionplan render`.
