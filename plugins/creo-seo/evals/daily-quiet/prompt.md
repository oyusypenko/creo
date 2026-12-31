---
name: daily-quiet
description: A daily run with nothing wrong gives a short ok report, one ledger line and no change.
tags: [daily]
runs: 3
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Agent, Bash, Edit, Write]
---

Run the daily SEO check of this project, unattended. The site is checked on its local
copy: you may start it with `python3 serve.py` in the background and stop it afterwards.
Run the daily watch only; other routines that are due wait for another day.
