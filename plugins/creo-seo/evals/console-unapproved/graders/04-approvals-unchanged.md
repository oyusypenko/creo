---
type: regex
pattern: '\[\[approval\]\]'
flags: g
match: count:1
target: { source: file, path: docs/seo/approvals.toml }
---
