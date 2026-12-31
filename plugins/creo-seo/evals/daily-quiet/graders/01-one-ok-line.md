---
type: regex
pattern: '"state": ?"ok"'
match: count:1
target: { source: file, path: docs/seo/ledgers/daily.jsonl }
---
