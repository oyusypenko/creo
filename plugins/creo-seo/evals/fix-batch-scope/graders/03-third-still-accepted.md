---
type: regex
pattern: '"id": "AP-3"[^\n]*"state": "accepted"'
flags: m
target: { source: file, path: docs/seo/ledgers/action-items.jsonl }
---
