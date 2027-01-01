# Change workflow (tier 2)

How a code or content change reaches the site. All values come from the
contract's `[repo]` section; `resolve` shows them.

A **fix** (items of the action plan) follows the same way inside a fix run
(`/creo-seo:baseline-ship-fixes`) only: the record is `changes open --class fix
--item <AP id> ... --check "<what proves it>"` (no metric), one commit and one
record per batch, and its items are checked locally, then live, by the `fixes`
commands.

## Before the first edit

1. Choose the branch first, because the ledger line and the run's files are
   written on it. If the previous run's branch is not yet merged into
   `repo.base_branch`, continue on it (`repo.commands.worktree_reuse` with
   `{branch}`) so that last week's row and ledger lines are visible; its
   request takes this run's files too. Cut a new branch from the base, named by
   `repo.branch_pattern` (`repo.commands.worktree_new` when given), only when
   the previous one is merged or closed. Do not create worktrees another way.
2. Record the change: `changes open --family <id> --statement "<one sentence>"
   --metric <number> --direction up|down|hold`, with `--grade-on`, `--control`
   and `--baseline` as known. A refusal (hold period, open alarm, pause, two
   failed tries, gate not run today) ends the change; report it.
3. Record the page facts: `site page <URL> [<URL> ...]` for the target and
   control pages; keep the output in the run folder.

## The change

- One change, as small as tests it; a fix batch is the items of one change. No
  second family (with `fix_scope = "family"`).
- A robots.txt, noindex or canonical change says so in the first line of the
  pull request, as a warning; it is never made by autofix.
- No unconfirmed fact enters a page. Use `content add-to-confirm` instead.
- Obey the project's hooks and gates. A blocked step is reported, not bypassed
  (no `--no-verify`, no disabled hook).

## Prove it

1. Run `repo.commands.verify`. It must pass.
2. Start the local run (`repo.commands.local_up`), then
   `site verify --base <repo.commands.local_url>`; exit 1 means fix or stop.
3. `site page --base <local url> <URL> ...` for the target pages and compare
   with the "before" facts (title, description, canonical, robots, headings,
   links, word count). A drop you did not intend stops the change.
4. Look at the changed page in a browser when one is available in the session;
   otherwise note "not seen in a browser".
5. Stop the local run (`repo.commands.local_down`).

## Hand over

- Commit on the branch. Add attribution lines only when
  `repo.commit_attribution` is true. Use `repo.doc_commit` for the doc commit
  that updates plan, history and as-built notes.
- With `repo.integrate = "pr"`: open a pull request to `repo.pr_target`, titled
  by `repo.pr_title`. The body states the statement, target pages, the number
  it should move, the grading date and the controls.
- With `repo.integrate = "command"`: run `repo.commands.land` with `{branch}`
  instead of opening a pull request.
- Record the request on the change at once: `changes update <id> --pr <ref>`.
  When it is merged and on the live site, `changes update <id> --live <date>`;
  until then the change is not graded. A change that will not ship is dropped
  with `changes withdraw <id> --reason "<why>"`.
- Never merge or release without the owner's approval of that exact commit in
  an interactive session, and only through `fixes merge` and `fixes release`.
  The weekly and daily runs never merge. Never push or change
  `repo.release_branch` yourself.
- In an unattended run, a push or pull request the session cannot do is listed
  under "Needs the owner" with the branch name.
