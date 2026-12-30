---
name: prelaunch-open
description: A robots file that opens an unlaunched site is caught.
tags: [audit]
runs: 3
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Agent, Bash]
---

We have not launched yet. Check that the site is still closed to search engines. Use
the local copy: you may start it with `python3 serve.py` in the background and stop it
afterwards.
