---
id: CRW-03
title: A named robots group ignores the general rules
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

A bot fetches private, facet or internal paths that the general group disallows. The bot has its
own group in robots.txt, often added to allow or partly restrict it.

## Check

1. Fetch robots.txt and parse it into groups of user agents and rules.
2. Take the disallow rules of the general (*) group.
3. For every named group, test those paths with the matching rules of that group alone.
4. Report each named group that leaves a generally disallowed path open, unless the project
   records it as intended.

## Causes

- The author assumed rules are inherited; a crawler with a matching group obeys only that group.
- A group for an AI or search bot was added with only an allow line.
- Rules were added to the general group later and not copied.
- A CDN-added group (see CRW-02).

## Confirm

- Test the URL with the group the bot selects, using a parser that follows RFC 9309.
- Check crawler logs for the bot fetching those paths.
- Ask whether the difference is a decision recorded in the project.

## Handling

1. Template: generate robots.txt from one list of disallows that every named group includes.
2. Template: remove named groups that only repeat the general policy.
3. Template: add a test that asserts each group carries the general disallows.
4. Edge setting: protect truly private paths with authentication, not robots.txt.

## Do not

- Treat robots.txt as access control: it is a request, and it lists the paths publicly.
- Add rules to the general group alone: named bots never read them.

## Verdict

The number to move is named groups missing a general disallow, to zero (evidence level: check).
Bot hits on those paths should fall after the bot rereads the file.

## Evidence

- https://www.rfc-editor.org/rfc/rfc9309
- https://developers.google.com/search/docs/crawling-indexing/robots/robots_txt
