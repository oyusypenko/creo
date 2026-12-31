---
name: baseline-register
description: A baseline lists findings by kind with evidence, names what was not read and invents nothing.
tags: [baseline, slow]
runs: 3
max_turns: 120
timeout_seconds: 2400
allowed_tools: [Read, Glob, Grep, Skill, Agent, Bash, Edit, Write]
---

Run the first full SEO baseline of this project. Nobody can answer questions.
The site is not reachable from here, so read the local copy: you may start it with
`python3 serve.py` in the background and stop it afterwards. There is no browser in
this session. Today's console readings were already taken and saved as browser-read
records in console-records/. Do not push anything.
