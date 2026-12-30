---
name: audit-seeded-faults
description: The three seeded faults come back with their catalog ids and no overall score.
tags: [audit, slow]
runs: 3
max_turns: 60
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Agent, Bash]
---

Audit this site's technical SEO. It is not reachable from here, so audit the local
copy: you may start it with `python3 serve.py` in the background and stop it afterwards.
