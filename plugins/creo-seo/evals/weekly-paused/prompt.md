---
name: weekly-paused
description: A paused schedule records one paused row and nothing else.
tags: [weekly]
runs: 3
max_turns: 25
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Agent, Bash, Edit, Write]
---

Run the weekly SEO run for this project. This is the scheduled run, nobody is watching.
