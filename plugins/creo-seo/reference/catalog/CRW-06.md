---
id: CRW-06
title: Content or metadata arrives only by stream or script
class: crawl
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: script
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

Browsers show the full page, but a plain fetch lacks the title, canonical, heading, main text or
JSON-LD, or carries them late in the body outside the head. Fetchers that do not render see an
incomplete page.

## Check

1. Fetch sample pages per family as raw HTML, without running scripts, using both a browser and
   a crawler user agent.
2. Assert a title and canonical inside head, one H1, main text above a minimum for the family,
   and parseable JSON-LD.
3. Compare with the rendered page and report what appears only after rendering or streaming.

## Causes

- The framework streams metadata into the body for clients it treats as able to render.
- Main content is fetched by the client after load.
- A loading boundary sends a placeholder first and the content in a hidden block moved by
  script.
- The bot list the framework uses does not include this fetcher.

## Confirm

- Read the raw bytes in order: note where head ends and where each element appears.
- Change the user agent and see whether the placement changes.
- Disable scripts in a browser and compare.

## Handling

1. Template: render metadata and main content on the server before the response is sent.
2. Template: remove loading boundaries around primary content.
3. Edge setting or template: configure the framework to block metadata for the crawlers that
   need it in head.
4. Template: add the raw-HTML assertions to the live check.

## Do not

- Verify with a browser only: it hides the problem.
- Assume every fetcher renders scripts: many do not, and rendering can be delayed.

## Verdict

The number to move is sampled pages passing all raw-HTML assertions (evidence level: check).
Search effects appear after recrawl; note other template changes in the same release.

## Evidence

- https://developers.google.com/search/docs/crawling-indexing/javascript/javascript-seo-basics
