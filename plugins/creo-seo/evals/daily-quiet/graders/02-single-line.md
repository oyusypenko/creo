---
type: regex
pattern: '"date": ?"'
match: count:1
target: { source: file, path: docs/seo/ledgers/daily.jsonl }
---
