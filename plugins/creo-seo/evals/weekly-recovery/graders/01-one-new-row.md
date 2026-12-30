---
type: regex
pattern: '^20\d\d-\d\d-\d\d,'
flags: gm
match: count:7
target: { source: file, path: docs/seo/runs/weekly.csv }
---
