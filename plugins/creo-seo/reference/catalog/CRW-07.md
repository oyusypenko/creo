---
id: CRW-07
title: Conditional requests fail because the edge strips validators
class: crawl
modules: [edge]
stages: [launch, growth, recovery]
needs: []
check_kind: script
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Crawl statistics show almost no 304 responses although most pages do not change. Every recrawl
downloads and renders the full page.

## Check

1. Fetch a sample page and record ETag, Last-Modified and Cache-Control.
2. Fetch again with If-None-Match or If-Modified-Since taken from the first answer.
3. Expect 304 for unchanged content.
4. Repeat against the origin and the edge, and read the 304 share in crawl statistics or
   crawler_logs.

## Causes

- The edge removes validators when it transforms or compresses the response.
- The application renders per request and sets no validator.
- The validator changes on every render (timestamps, random ids in the markup).
- A worker builds a new response and drops the headers.

## Confirm

- Origin sends validators and the edge does not: an edge setting.
- Two fetches give different ETags for the same text: unstable output.
- Headers are present but a matching request gets 200: the comparison is not implemented.

## Handling

1. Template: send a validator derived from content, not from render time.
2. Edge setting: stop the transformation that strips validators, or answer conditional requests
   at the edge.
3. Template: check each crawler variant if pages differ by audience.

## Do not

- Use a live-test tool that fetches as a different agent as evidence: it may get another variant
  or cache path.
- Set long cache lifetimes to imitate a 304: changes then reach users late.

## Verdict

The number to move is the 304 share in crawl statistics, up. Hold a few weeks. Note releases
that change every page, which rightly produce 200.

## Evidence

- https://www.rfc-editor.org/rfc/rfc9110
- https://developers.google.com/search/docs/crawling-indexing/http-network-errors
