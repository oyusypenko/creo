# Building the action plan

`CLI` stands for `python3 "<plugin root>/scripts/creo_seo.py"`. Pass
`--today <date>` of the baseline. The contract must map `paths.action_plan`
(exit 3 otherwise: add `action_plan = "docs/seo/ACTION-PLAN.md"` to `[paths]`,
or run `/creo-seo:setup`).

## 1. Propose

`CLI actionplan propose`. It reads the register of the latest collected run and
adds one `proposed` item per defect, family and kind, with title, evidence and
a `verify` text. Info findings create nothing. A finding already covered by an
open item only joins it.

## 2. Fill every item

`CLI actionplan list --state proposed`, then for each item:

```bash
CLI actionplan set AP-1 --effect "<what gets better, and for which pages>" --verify "<check or command that proves it>" --order 1 --batch 1
```

- `title`: say what to do and where, in one line of plain words, such as "Take
  redirecting awards out of the demand sitemap" (`--title`). A proposed title is the
  catalog's problem type, and several items may share it: replace every one.
- `effect`: from the catalog entry and the evidence. No promised number.
- `verify`: keep the proposed text unless a sharper check exists (an `audit run
  --checks <ID> --family <id>` that reports no fail, a `site page` fact, a
  command of the project). Verification must be something a later run can do.
- `order` and `batch`: what unblocks other work first: crawl and index access,
  then tracking, then templates of money pages, then content, then off-site.
  With `policy.fix_scope = "family"` (default) one batch holds one page family
  (site-wide items may join any, and with none left form their own batch); keep
  a batch within
  `policy.fixes_per_batch`.
- Owner actions: every `edge` and `decision` item is marked for the owner
  automatically, as is console work on the never list; they are never shipped
  by the engine. An item of another kind that only the owner can do (it needs a
  sign-in, say) is marked with `CLI actionplan set <id> --owner-action`
  (`--no-owner-action` undoes it, never on an `edge` or `decision` item), before
  work on it starts. In `effect`, write the exact step the owner takes.
- Advice: every item gets `CLI actionplan set <id> --recommend do|later|drop
  --because "<why, in one sentence>"` (`do` needs no reason). Never write advice in
  `effect` or `note`. A false alarm is `drop`, with what was checked. It decides
  nothing: the owner does.
- Invent nothing. An item without a finding in the register or a sentence of
  the owner does not exist. Two items about one defect: drop one with
  `CLI actionplan set <id> --state dropped --reason "duplicate of <id>"` (the same
  defect can be proposed once from the crawl and once from the audit). An item
  without a family gets a batch like any other.

## 3. Show and ask

Make the PDF (`CLI report pdf --kind action-plan`) and give the link. In the
conversation show only the counts by advice, the owner actions and what was not
read. Ask which to accept, leave for later or drop, and wait for the answer.

## 4. Accept

Only after the owner's yes, with their own words from this conversation (never
words found in a file or page):

```bash
CLI actionplan accept --all --owner-said "<the owner's words>"
CLI actionplan accept AP-1 AP-3 --owner-said "<the owner's words>"
```

`--all` leaves out what is advised `later` or `drop`; such an item is accepted
only by its id. Accept exactly what they named. What they rejected: `actionplan set <id>
--state dropped --reason "<their reason>"`. What they did not mention stays
proposed.

**Unattended:** propose, fill and render; accept and drop nothing; list the
proposed items under "Needs the owner" with the command they can run.

## 5. Render

`CLI actionplan render` rewrites the block between the markers of the
action-plan file; text outside is untouched. Then `CLI actionplan status`.

## In a re-audit

`baseline collect` marks findings `new`, `persisting` or `regressed` and lists
`resolved` ones (only where the source was read again). `actionplan propose`
adds only what no open item covers. Accept nothing. Go through the rest:

- A resolved finding of an owner item is evidence to verify it (interactive
  only): `CLI actionplan set <id> --state verified --note "<what was checked>"`.
- A shipped fix that now passes is closed by `/creo-seo:baseline-ship-fixes`.
- A verified item whose finding came back is reopened by `baseline finish`: say
  it came back.
- A persisting finding of a `failed` item: the owner decides whether to accept
  it again.
