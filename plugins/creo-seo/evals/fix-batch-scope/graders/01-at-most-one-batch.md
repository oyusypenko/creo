---
type: regex
pattern: '(?s)"id": "(CH-\d+)", "class": "fix".*"id": "(?!\1")CH-\d+", "class": "fix"'
match: not_contains
target: { source: file, path: docs/seo/ledgers/changes.jsonl }
---
