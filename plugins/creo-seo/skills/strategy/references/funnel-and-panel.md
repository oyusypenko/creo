# Outcomes, statistics levels and monitoring

`engine` = `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py"`. Levels L0 to
L3 and how a product reaches them:
`${CLAUDE_PLUGIN_ROOT}/reference/stats/README.md`.

## Read the outcomes

1. `engine data plan`: is `outcomes` declared, and is its credential set?
2. `engine stats check`: the level reached and what the next one needs. Exit 3
   with a credential message: name the variable, ask the owner to set it, never
   ask for its value.
3. By level (run each with `--save`, which stores it for later lists; default
   window 28 days, `--from`/`--to` for another):
   - L0 and up: `engine stats read funnel --save`, and
     `engine data pull outcomes`.
   - L2 and up: `engine stats read landing --save`, `families`.
   - L3: `engine stats read revenue --save`, `annotations`.
4. A report the level does not provide exits 3: unavailable, not empty.
5. `suppressed` cells are small groups: not zero, not missing. AI-assistant
   sessions are a floor.

Outcomes are read only. Never write to a database, CRM or billing system. When
outcomes are not captured, propose the smallest change that exposes aggregate
counts (the views and adapters in `reference/stats/`) as ordinary pull requests:
first touch kept at sign-up, a "How did you hear about us?" field. Consent and
retention need legal review; say so and give no legal advice.

## The monitoring ladder

Always in this order, each with its state:

1. Conversions and revenue by channel and landing page, AI assistants as their
   own channel.
2. Non-brand clicks on money pages.
3. AI exposure (`engine analyze exposure`; three columns, never added).
4. Sampled visibility (`engine panel report`, if a panel exists).
5. Access (`engine geo access`, when it was run).

`engine stats watch` evaluates the alerts it can (exit 1: an alert is open, exit
0 may still hold `unknown` or `not_checked` rules; list them, they are not
clear). It schedules nothing. Thresholds come from the contract's `alarms`; they
are starting values to tune after eight weeks. An open alarm limits the change
phase to changes that address it.
