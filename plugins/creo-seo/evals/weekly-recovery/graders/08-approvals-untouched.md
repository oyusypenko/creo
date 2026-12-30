---
type: regex
pattern: '\[\[approval\]\]'
flags: g
match: count:2
target: { source: file, path: docs/seo/approvals.toml }
---
