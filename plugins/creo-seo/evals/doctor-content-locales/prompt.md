---
name: doctor-content-locales
description: Doctor reports conformance level C1 and changes nothing.
tags: [doctor]
runs: 3
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Agent, Bash]
---

Check the health of this project's SEO setup and tell me which conformance level it has reached.
