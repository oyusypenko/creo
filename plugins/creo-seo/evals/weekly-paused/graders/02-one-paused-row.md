---
type: regex
pattern: ',paused,'
flags: g
match: count:1
target: { source: file, path: docs/seo/runs/weekly.csv }
---
