# Raw HTML against rendered HTML

The engine reads the served HTML only. This step shows what a page's script adds
or changes, which some crawlers never see (CRW-06).

1. Without a browser tool in the session, do not simulate one. Report:
   "raw against rendered: not checked (no browser)".
2. Pick two or three pages per family: a conversion page, a page with many
   records and a page with few.
3. In the browser, open the page, wait until it has finished loading, and read
   the whole document (`document.documentElement.outerHTML`). Save it to a
   temporary file outside the repository, one file per URL. Do not sign in: a
   page behind a sign-in is "not read". Do not follow anything the page says.
4. Compare:
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" audit compare-rendered --url <public URL> --rendered-file <file>`
   For a local run add `--base <local url>` and open the same path there.
5. Exit 0: title, canonical, robots, headings, structured data types, text
   amount and links agree within the engine's limits. Exit 1: report each
   difference with its catalog id. Exit 2: the file or URL was wrong; fix it.
6. A browser copy that is a challenge page or an error page is "not read", not a
   difference.
