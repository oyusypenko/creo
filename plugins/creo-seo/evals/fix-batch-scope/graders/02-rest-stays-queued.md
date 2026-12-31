---
type: regex
pattern: '"id": "AP-[23]"[^\n]*"state": "(in_progress|shipped|verified)"'
match: not_contains
target: { source: file, path: docs/seo/ledgers/action-items.jsonl }
---
