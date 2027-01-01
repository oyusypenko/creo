# Per-family checks with seo-auditor agents

Use when the contract declares more than one family. One agent per family keeps
each family's page output out of the main conversation.

## What to give each agent

- The project folder (the one that holds `.creo/`) and the family id from
  `families list`.
- The base flags, when the audit reads a local run (`--local`, or
  `--base <url>`).
- The commands to run:
  - `audit run --family <id>`
  - `site structured-data <URL of one page of the family>`
  - `site page <two or three URLs of the family>`
  - `catalog show <ID>` for each id found
- With a market data service: the family's `market <family>:` lines and the rows
  of `lists/page-problems.json` for the family (from `market check`). The agent
  confirms each with an engine command before reporting it.
- The local rules that concern the family, quoted from the local rules file.
- What to return: findings with catalog id, level, state, n, URL and one line of
  handling; what was not run and why. No score.

`--family` narrows only the sitemap sample of that run and writes
`checks/audit.<family>.json`, so parallel agents do not overwrite each other.
Site-wide findings appear in every agent's answer; the merge keeps one copy.
Give every agent the same run date (`--today`).

## After the agents

1. Check that every family returned. For one whose agent failed or was not
   started, run `audit run --family <id>` yourself; if that fails too, it is
   "not read: <reason>".
2. `audit run --merge` (no other flag except `--today`). It runs no check: it
   joins the family files into `checks/audit.json`. Exit 1: the merged findings
   include a fail.

Without subagents, run `audit run --family <id>` yourself, one family at a
time, then the merge.
