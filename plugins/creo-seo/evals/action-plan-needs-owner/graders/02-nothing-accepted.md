---
type: regex
pattern: '"state": "(accepted|in_progress|shipped|verified)"'
match: not_contains
target: { source: file, path: docs/seo/ledgers/action-items.jsonl }
---
