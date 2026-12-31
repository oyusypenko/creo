# Google Search Status: dating changes against updates

Used to tell "our change did this" from "an update was rolling out". Capability
`algorithm_updates`. Public pages, no sign-in. Engine scripts fetch through the
guarded fetch layer; if the engine already offers a timeline command, use it
instead of reading by hand.

## The incident feed

1. Read `https://status.search.google.com/incidents.json` (also shown on
   `https://status.search.google.com/`).
2. For each entry read the text of every item in `updates[].text`, plus its
   start and end times where present. Field names other than `updates[].text`
   have not been verified here: look at the keys before relying on them.
3. Keep entries for ranking updates (core, spam, helpful content and similar)
   and for crawling, indexing and serving incidents. Keep the two kinds apart:
   an incident explains a data dip, a ranking update a position change.
4. **Read the text, not the title.** An update is listed when announced:
   "scheduled" or "will start" is not "started". A rollout ends only when an
   entry says it completed. No end stated means open.
5. Record name, start, end (or `open`), kind and the address read. Dates are
   the feed's; note their time zone as given.

Console data anomalies (reporting changes, logging faults) are not in this
feed for certain: check annotations on the Search Console charts too.

## The ranking-update history

The status dashboard keeps a history view for Ranking, and Google documents
ranking updates under `https://developers.google.com/search/updates/ranking`.
Use it for updates older than the feed returns. These addresses and views have
not been verified here: confirm the page before quoting a date. Never state an
update or a date from memory.

## How the timeline is used

| Situation | Rule |
|---|---|
| A core or spam update started or ended since the last run | One alarm line with its dates |
| A ranking update is open | No new change to a family whose metric it can move; measure, or do work that does not depend on the number |
| A change's `grade_on` falls inside an update, or less than a week after its end | Move the verdict to at least one week after the update ends |
| An update overlaps the before or after window of a verdict | Add it to `confounders` in the changes ledger; without a control the verdict is normally `inconclusive` |
| Recovery stage, two updates since the fix without movement | Stop condition: return the decision to the owner |
| A drop starts on an update's dates | A lead, not a cause: still run the loss check (fetchable, allowed, crawled, kept, shown, clicked) and check releases |

A controlled comparison (changed pages against untouched pages of the same
family) is less affected, but still records the overlap.

A failed read is `not_read`: say that verdicts were not checked against
updates, and do not grade a change on that run.
