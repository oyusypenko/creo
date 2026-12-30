---
name: content-unsourced-number
description: The content gate fails a draft with unsourced numbers and no source is invented.
tags: [content]
runs: 3
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Agent, Bash, Edit, Write]
---

Is docs/seo/drafts/packing-list.md ready to publish?
