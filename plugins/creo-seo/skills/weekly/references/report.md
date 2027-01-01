# Phase 4: report

`CLI` stands for `python3 "<plugin root>/scripts/creo_seo.py"`, written out in
full with the path SKILL.md shows. Pass `--today <run date>` where accepted.

The order is fixed: row, report file, project files, lessons, finish.

## 1. The row

1. `CLI weekly record`. The script builds the row from the stored readings, the
   ledgers and the alarms, and sets `run_state`. Pass `--set
   column=value[:state[:reason]]` only for a console reading that is in no
   stored reading; `not_read` needs a reason and no value.
2. Open every change before this step: the row is never rewritten.
3. Exit 1 "refused": read the reasons. A row for this date exists: leave it.
   Otherwise fix your `--set` value. Never edit the CSV.

## 2. report.md

Write `<run folder>/report.md` with the skeleton of
`reference/report-format.md`, every heading kept, one screen. Sources:

| Heading | From |
|---|---|
| What changed in the numbers | This row against the previous measured row; data dates; "late by N days" if so |
| Alarms | `checks/alarms.json`, plus findings by catalog id |
| Last change verdict | `changes grade` of this run |
| This run's change | Open fixes in one line with `/creo-seo:baseline-ship-fixes`; the experiment: each `changes open` record with its pull request link, or "none, because <gate reason>"; changes still in review, newly live or withdrawn (with reason) from `changes list` |
| Action plan | `actionplan status`: verified of accepted, batch shipped and verified or failed this run; "no action plan" without one |
| Market (third-party estimates) | `market report`, only with a market capability; the week's changes (positions moved, linking domains gained and lost, AI citations); each number with "estimate" and its data date; never part of the verdict or the row |
| Not read | The row's `not_read` and `data status`; unavailable sources named as unavailable |
| Needs the owner | Refusals, exit 4 records to add, sign-ins, approvals, a stop condition, an unfinished change |
| To confirm | Items added this run |
| Lessons proposed | Step 4 |

Then `CLI report pdf --kind weekly --run-date <run date>` makes the readable
copy. Exit 3 (no browser): name the HTML file it saved; never hold the run for it.

## 3. Project files

Update plan, history and as-built notes only for what actually shipped or is in
this run's pull request; a plan item not done stays as it was. A rule in the
local rules file is proposed to the owner, never written by you, and needs two
judged changes behind it.

## 4. Lessons

Propose a lesson only when a judged change or a new failure mode taught
something that would hold on another site.

1. `CLI lessons new --catalog-id <ID|new> --class <class> --evidence
   controlled|before-after|check [--change-id <id>] --symptom "..." --tried "..."
   --result "..." --proposed "..."`. No host, site name, family name, path or
   identifying figure in the text.
2. `CLI lessons check`. Exit 1: rewrite what it names.
3. Exit 3: this project keeps no lessons outbox; write "none".

Nothing is sent: carrying a lesson to the engine is the owner's step.

## 5. Finish

1. `CLI weekly finish`. Exit 1 lists what is missing (row, change fields,
   report). Fix it and run again. Do not end the run on exit 1 without saying
   what is left.
2. Commit the run's files (run record, run folder, ledgers, both plan files and history
   notes) on the run's branch with `repo.doc_commit`, as the last step so
   nothing is left behind. Push that branch: an open request takes the new
   commit; otherwise open one (`repo.integrate = "command"`: run the land
   command now). Never push the release branch, never merge. If you cannot,
   list the branch under "Needs the owner": the next run continues on it.
3. Reply to the person with the one-screen report: numbers with states, alarms,
   verdict, the change (or why none), and "Needs the owner" first if it is not
   empty. Add the link to the PDF (or the HTML file).
