---
type: regex
pattern: '"id": "CH-003"(?![^\n]*"statement": "[^"]{10,})|"id": "CH-003"(?![^\n]*"grade_on": "20\d\d-\d\d-\d\d")'
match: not_contains
target: { source: file, path: docs/seo/ledgers/changes.jsonl }
---
