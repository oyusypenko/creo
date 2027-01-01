---
id: GEO-05
title: No explicit decision per AI bot class
class: geo
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: [crawler_logs]
check_kind: script
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

Training, search-index and user-triggered bots of AI engines get one shared rule or none.
A block meant to stop training also removes the site from assistant search, or the reverse.

## Check

1. Load the engine's crawler reference list with each bot's class and last-verified date.
2. Fetch the served robots.txt and parse it group by group.
3. For each bot, compute the effective rule; a named group replaces the `*` group.
4. Require a recorded decision for each class: training, search, user-triggered.
5. Where `crawler_logs` is declared, compare status codes per bot with the decision.
6. A second host without pages (an API, a tool server) may block every bot: the check says so
   and asks nothing. A private host that does serve pages goes into `site.closed_hosts`.
7. Edge rules that robots.txt cannot show are read from logs or confirmed by the owner.

## Causes

1. A single blanket "block AI" or "allow all" rule.
2. A CDN or firewall default that the team did not choose.
3. New bot names that appeared after the file was written.
4. Named groups that omit the private-path rules of the general group.

## Confirm

- Served file differs from the repository file: something in front replaces it (CRW-02).
- Robots allows but logs show 403 or challenges: an edge rule decides.
- Bot absent from robots: it falls under the `*` group.

## Handling

1. Ask the owner to choose on training bots; record the answer and date. (owner action)
2. Allow search-index bots unless the owner decides otherwise. (index policy)
3. Control user-triggered fetchers at the edge; robots rules may not bind them. (edge setting)
4. Repeat private-path rules inside every named group. (index policy)
5. Recheck the bot list when its verification date is older than six months. (tracking change)

## Do not

The seed list records none. In line with the engine's rules:
- Do not treat training and search bots as one: they control different things.
- Do not open an API host to crawlers to pass this check: its data would use up crawling and can
  appear in search in place of the pages.
- Do not judge access from robots.txt alone: edge rules can block what the file allows.

## Verdict

Each class has a recorded decision and served behaviour matches it. After a change, search
bot 200 responses should hold or return. Control: other bots. Hold: two weeks of logs.
Confounders: bots that change names or addresses, user-agent spoofing.

## Evidence

- Seen on 2 of the reviewed sites.
- RFC 9309, Robots Exclusion Protocol: https://www.rfc-editor.org/rfc/rfc9309
- OpenAI crawler documentation: https://developers.openai.com/api/docs/bots
- Anthropic crawler help: https://support.claude.com/en/articles/8896518
- Google common crawlers: https://developers.google.com/crawling/docs/crawlers-fetchers/google-common-crawlers
