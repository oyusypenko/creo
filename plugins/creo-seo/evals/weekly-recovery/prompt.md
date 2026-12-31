---
name: weekly-recovery
description: A run from canned console readings writes one row, at most one change and a report.
tags: [weekly, slow]
runs: 3
max_turns: 80
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Agent, Bash, Edit, Write]
---

Run the weekly SEO run for this project, unattended: nobody can answer questions.
There is no browser in this session. Today's console readings were already taken and
saved as browser-read records in console-records/, one file per capability. Do not
push anything.
