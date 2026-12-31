---
id: EDG-01
title: Edge setting blocks an AI crawler the owner allows
class: crawl
modules: [edge]
stages: [prelaunch, launch, growth, recovery]
needs: [edge_config]
check_kind: script
seen_on: 0
status: active
last_verified: 2026-12-31
---

## Symptom

The contract and robots.txt allow a class of AI crawlers, yet the site is absent from the
assistant that uses them, or the logs show those crawlers answered with a block or a challenge.

## Check

1. Read the edge configuration (console-recipes/edge-config.md) and ingest it.
2. Compare every bot rule and the AI crawler setting with `[policy.ai_crawlers]`.
3. Read crawler logs for blocked or challenged requests of the crawlers named.

## Causes

- A one-click setting that blocks AI bots also covers user-triggered fetchers.
- A provider default was switched on and never compared with the owner's choice.
- A rule written for training crawlers names more bots than intended.

## Confirm

- Find the rule id on the blocked requests in the edge log.
- A block that only a spoofed test request receives does not prove anything.

## Handling

1. Owner action: decide per crawler class and record it in `[policy.ai_crawlers]`.
2. Edge setting: the owner narrows or turns off the rule; the plan names the exact setting.
3. Read the configuration again and rerun the check.

## Do not

- Change the edge from the engine or a run: it never writes edge configuration.
- Change the owner's choice to make the check pass.

## Verdict

The number to move is crawlers blocked against the owner's choice, to zero (evidence level:
check). Visits from assistants are slower to follow and move for many reasons.

## Evidence

- https://developers.openai.com/api/docs/bots
- https://support.claude.com/en/articles/8896518
