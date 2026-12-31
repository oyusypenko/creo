# Sitemap templates

`index.xml` and `child.xml` show the shape to generate with whatever the project uses.

Rules:

- List only canonical, indexable URLs: status 200, no redirect, no noindex, canonical to itself,
  not disallowed in robots.txt.
- `lastmod` is the date of the last significant change of that page, taken from the data or the
  content history. Never the build or request time. Leave the element out when the date is unknown.
- One child per page family keeps counts readable. Set the same path as `sitemap` of the family
  in `.creo/seo.toml`.
- A child holds at most 50,000 URLs and 50 MB uncompressed; an index does not list another index.
- Name the index in robots.txt with a `Sitemap:` line.

Check the result with `creo_seo.py site sitemaps` and `creo_seo.py site verify`.
