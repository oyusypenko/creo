---
id: LCH-01
title: A closed site is open, or opens when its address setting is missing
class: launch
modules: []
stages: [prelaunch, launch]
needs: []
check_kind: script
seen_on: 1
status: active
last_verified: 2026-12-30
---

## Symptom

A staging, pre-launch or private host answers as an ordinary public site: it can be crawled
and indexed, or it becomes open after a deploy that lost an environment setting.

## Check

1. List every host that should be closed, from `[site]` and the local rules file.
2. Fetch robots.txt, a page and a sitemap on each host.
3. Record status, `X-Robots-Tag`, robots meta tag and robots rules for named crawlers.
4. Run the site locally with the address or environment setting unset and repeat: it must
   come up closed. This part needs the project's local run command.
5. For an open host, confirm the opposite: nothing closed by mistake.

## Causes

1. The closed state is applied only when a setting says "not production", so a missing
   setting means open.
2. A new host or preview domain was added without the closing rules.
3. A proxy or CDN serves a different robots.txt or strips the header.
4. Protection covers pages but not the API, assets or application subdomain.

## Confirm

- Fail-open default: the unset-setting run is open.
- Missing host: the rule is correct on one host and absent on another.
- Edge change: the local response is closed and the served one is not.

## Handling

1. Make closed the default; open only on an explicit production setting. (template)
2. Send a noindex header on private hosts, or require authentication. (edge setting)
3. Do not rely on robots disallow to keep a page out of the index; a disallowed page is not
   crawled, so its noindex is never read. (index policy)
4. If closed content was indexed, ask the owner to request removal. (owner action)
5. Add the check to `live_check` so each release runs it. (tracking change)

## Do not

The seed list records none. In line with the engine's rules:
- Do not test only the configured state: the fault shows when the setting is missing.
- Do not treat one host's result as proof for the others.

## Verdict

Every closed host passes, with the setting set and unset. Check evidence level; no number
to move and no hold period.
Confounders: cached responses at the edge.

## Evidence

- Seen on 1 of the reviewed sites.
- Google, block indexing with noindex: https://developers.google.com/search/docs/crawling-indexing/block-indexing
- Google, robots.txt introduction: https://developers.google.com/search/docs/crawling-indexing/robots/intro
