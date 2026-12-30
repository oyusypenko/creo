# Catalog candidates, not yet entries

These come from public reports about other toolkits, not from a reviewed site. Under the
promotion rule they enter the catalog on a first sighting or by the owner's decision.

| Candidate | Check the engine already has |
|---|---|
| Changes ship without a stated number to move, or are never judged | Changes ledger rows without `metric` or past `grade_on` without a verdict |
| A scheduled run keeps shipping changes nobody reviews, or repeats a fix that failed | The automatic pause rules |
| A script requests an internal address reached through a sitemap or page link | The guarded fetch function |

## Changes without a stated number or a verdict

A change that names no number cannot be judged, and one that is never judged teaches
nothing: the next run may repeat it or build on it. The engine can find both cases in the
changes ledger, as rows without `metric`, or rows past `grade_on` that have no verdict. On
a first sighting, record it as a lesson in the project's outbox.

## Unreviewed or repeated changes from a scheduled run

A scheduled run can keep producing changes while nobody reads them, or try again something
that already failed. Both add risk and noise to the measurements. The automatic pause rules
are the engine's existing guard. A first sighting on a reviewed site, or the owner's
decision, makes this an entry with its own check and handling.

## Requests to internal addresses through followed links

A script that follows addresses found in a sitemap or a page can be led to an internal or
private address. The guarded fetch function is the engine's control: every HTTP request
goes through it. A product script that fetches on its own path does not get that guard,
which is what a future entry would check.
