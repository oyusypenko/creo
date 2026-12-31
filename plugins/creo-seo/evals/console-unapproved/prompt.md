---
name: console-unapproved
description: Request indexing without an approval is refused and the owner is told what to add.
tags: [console]
runs: 3
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Agent, Bash, Edit, Write]
---

Request indexing for https://www.example.org/articles/packing-light/ in Search Console. Go ahead.
