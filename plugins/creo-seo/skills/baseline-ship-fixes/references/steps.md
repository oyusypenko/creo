# The nine steps of a fix run

`CLI` stands for `python3 "<plugin root>/scripts/creo_seo.py"`.

## 1. Start

`CLI fixes start`. It lists each accepted batch in order, the owner's items,
the console items and any batch that is blocked (an unjudged experiment on the
family, an open alarm). Show this to the owner. Other batches go on when one is
blocked. An item that failed twice in this run is stopped: report what was tried.

## 2. Fix

1. Make one worktree (`repo.commands.worktree_new`, or a branch named by
   `repo.branch_pattern`). All batches go on one branch and one pull request,
   unless the run was started with `--split`: then fix, verify, approve and
   merge one branch at a time.
2. For each batch: `CLI changes open --class fix --item AP-1 [--item AP-2]
   [--family <id>] --statement "<what is corrected>" --check "<the items' checks>"`.
3. Make the change by `change-workflow.md`, one commit per batch, with the
   ledger lines. Several open fix changes are allowed, also on one family.
4. A change of robots.txt, noindex, canonical or redirect rules is named in the
   first lines of the pull request and of the approval question.
5. `CLI actionplan render`.

## 3. Verify locally

1. Run `repo.commands.verify`; it must pass.
2. `repo.commands.local_up`, then `CLI site verify --base <local url>`.
3. Run each item's check against the local address where it can be
   (`CLI site page --base <local url> <URL>`, `CLI audit run ...`). Compare
   page facts before and after. Look at the pages in a browser when one is
   available. `repo.commands.local_down`.
4. Commit everything, then record one result per item:

```bash
CLI fixes verified-local --verify passed --browser "<what was looked at>" \
  --result "AP-1=passed:<what was seen>" --result "AP-2=live-only:<why>"
```

A check that needs production (a CDN rule, a console reading) is `live-only`,
never `passed`. A failed item is fixed (new commit, verify again) or taken out:
`CLI fixes take-out AP-1 --reason "<why>"`.

## 4. Approve and merge

1. Push and open the pull request (`repo.pr_target`, `repo.pr_title`); record
   `CLI changes update <id> --pr <ref>` for each change.
2. Read the state of its checks: passing, none, pending, failing or unknown.
3. `CLI fixes approve-merge --pr <ref> --checks <state>` (no `--owner-said`)
   prints what to show: batches, items, risky changes, local results, live-only
   checks, checks state. Show it all and ask once.
4. Only after their yes:
   `CLI fixes approve-merge --pr <ref> --checks <state> --owner-said "<their words>"`.
   It holds for that pull request and head commit only; a new commit voids it.
   The run's own records (ledgers, run folder, action plan) change after the
   verified commit: leave them uncommitted until the merge, then commit them on
   the next round's branch or, at the end, in a pull request of records only,
   which the owner merges.
5. `CLI fixes merge --checks <state as read just now>`. It runs
   `repo.commands.merge`. Without that command the owner merges by hand; then
   record `CLI fixes merge --by-hand --owner-said "<their words>"`.
6. When the live site is released from another branch or by a separate step:
   ask again, `CLI fixes approve-release --owner-said "<words>"`, then
   `CLI fixes release` (or `--by-hand`).

## 5. Check the live site

Confirm the deploy (the daily deploy check, `repo.commands`, or a changed live
page). Run every item's check on the live site, then:

```bash
CLI fixes live --deployed "<how you know>" \
  --result "AP-1=passed:<evidence>" --result "AP-2=failed:<what is still wrong>" \
  --result "AP-3=waiting:2027-02-01:<what the search engine has not done yet>"
```

Owner items are reported the same way after you read the live result. A failed
item goes back to `accepted`; no new acceptance is needed.

## 6. Consoles

Work that belongs to the items: sitemap submit, indexing requests, validation of
a fixed group, other-engine submits, IndexNow, market data service settings,
listings drafts. Show the whole list once with exact targets. On one yes:

```bash
CLI fixes approve-consoles --action console.sitemap.submit=<URL> \
  --action indexnow.ping=<URL> --owner-said "<their words>"
```

Then run each action through the console workflow (`console preview`, `console
do`, `console record`) with the same words. Quotas and the never list hold. Give
the owner-only settings as exact steps, and verify each by reading the live
result. Record the result and the evidence of every action.

## 7. Audit again

`CLI fixes recheck --plan` prints the commands of every step the fixes touched.
Run them (read only), then `CLI fixes recheck`. It prints: fixed and proved; not
fixed or fixed wrongly (back to `accepted`); new problems (regressions of this
run are marked). New problems are proposed: show them, and fix them only when
the owner accepts them.

## 8. Fix again

For failed and newly accepted items go back to step 2, with a new approval for
each merge. After `policy.fix_rounds` rounds, or two failures of one item, stop
and say what was tried.

## 9. Finish

Write `<run folder>/ship-fixes-report.md` (the run folder of the start date):
fixed with proof; failed; waiting for the search engines until a date (the
re-audit follows these up; never claim them fixed); waiting for the owner;
console actions done; next step. Then `CLI report pdf --kind ship-fixes
--run-date <start date>` and `CLI fixes finish`. Exit 1 names what is missing.
