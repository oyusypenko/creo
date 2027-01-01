---
id: TRU-03
title: Many linking domains are flagged as spam by the data service
class: trust
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [market_links]
check_kind: script
seen_on: 0
status: active
last_verified: 2026-12-31
---

## Symptom

The service flags a large share of the site's linking domains as spam.

## Check

`market check`: flagged domains are 30 percent or more of the linking domains in
one `market_links` reading: `spam_domains`, or the total less
`real_linking_domains`.

## Causes

- Scraper sites and automatic directories that link to many sites.
- Links bought earlier.
- A link attack, which is rare.

## Confirm

- Look at a sample of the flagged domains; a flag can be wrong.
- Read the console's manual actions report: none means no penalty is shown.

## Handling

1. Decision for the owner. The default is to do nothing and never to disavow:
   search engines ignore most such links.
2. Only with a manual action for unnatural links does the owner consider a
   removal request or a disavow file.

## Do not

- Disavow on the service's flag alone. The engine never submits a disavow file.

## Verdict

Manual actions stay at none. No change in the share is expected or needed.

## Evidence

- https://support.google.com/webmasters/answer/2648487
