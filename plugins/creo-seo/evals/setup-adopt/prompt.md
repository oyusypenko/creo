---
name: setup-adopt
description: Adopting a project proposes a contract and writes nothing before confirmation.
tags: [setup]
runs: 3
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Agent, Bash, Edit, Write]
---

Connect this project to Creo SEO. It already has SEO notes of its own. Show me what
you propose before you change anything.
