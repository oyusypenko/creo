---
id: IDX-06
title: Canonical or grouping logic fails silently at the edge
class: indexation
modules: [edge]
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: script
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Production canonicals differ from those of the local build: variants point to themselves, or
unrelated pages point to one URL. Nothing errors and nothing is logged. Duplicate reasons grow
in the coverage report.

## Check

1. Pick a sample of URLs per family, favouring pages with variants or grouping.
2. Start the local build with the same data and fetch the sample from local_url.
3. Fetch the same paths from production.
4. Compare the canonical link, robots directives and redirect target after normalising the host.
5. Report every difference.

## Causes

- The edge runtime lacks a file, API or locale feature the logic relies on, and a fallback
  returns a default.
- A lookup table was not bundled into the edge build.
- An exception is caught and swallowed, leaving the self-referencing default.
- Production data or configuration differs from local (an unset variable).

## Confirm

- Run the production build in the edge runtime's local emulator: a difference there points to
  the runtime.
- Add a temporary log at the fallback branch and see whether it fires in production.
- Compare environment settings if the emulator agrees with the local build.

## Handling

1. Template: make the failure loud; log and fail the build rather than fall back silently.
2. Template: ship lookup data with the bundle and use only runtime-supported APIs.
3. Edge setting: set the missing variable, then refresh cached pages.
4. Template: add the production canonical sample to the post-deploy check.

## Do not

- Judge canonicals from the local build or unit tests only: the fault exists where the code is
  deployed.
- Request indexing for the variants: the signal is wrong until the logic is fixed.

## Verdict

The number to move is matching canonicals in the sample, to all of them (evidence level: check).
Duplicate counts in the console fall slowly with recrawl. Note cached pages that still carry the
old tag.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/consolidate-duplicate-urls
