# creo-seo-guard

Optional Claude Code plugin. A `PreToolUse` hook on connector (MCP) tools, for
projects that use the Creo SEO contract. It needs `python3` 3.11 or later and
does not need any other plugin.

```
/plugin install creo-seo-guard --marketplace oyusypenko/creo
```

## What it does

Only in a session whose working directory holds `.creo/seo.toml` or
`.creo/pointer.toml`. Anywhere else it exits at once with no output. Parent
directories are not searched.

| Call | Decision |
|---|---|
| Read (list, get, query, inspect) | none |
| URL removal or blocking; users, roles, verification, properties, site move; crawl settings | deny |
| Sitemap removal without a `console.sitemap.delete_stale` approval | deny |
| Sitemap removal with one | ask: the hook cannot see whether the sitemap is live |
| Grantable write (sitemap submit, indexing request, URL submission, IndexNow, Validate Fix, re-check) without a valid approval | ask |
| The same with a valid approval | none (the engine scripts still check caps) |
| Any other write on a console-type server | ask |
| Market data writes (create or change a project, tracked keywords, competitors, AI-visibility reports or prompts; start a crawl) without a valid `market.*` approval | ask |
| Deleting a project, report, keywords, competitors or prompts of a market data service | deny |

A valid approval is a record in the contract's `paths.approvals` file whose
`action` matches, that is not expired, future-dated or superseded.

## Limits

- It does not apply the read-only start of a contract: the engine commands
  enforce that rule, and this hook runs without the engine.
- It recognises calls by generic words in the server and tool names
  (`reference/patterns.json`). A server registered under an opaque id is
  recognised only when the tool name itself says what it does.
- It does not cover the browser or the shell.
- On any internal error it gives no decision, so it is a second line of
  defence, not the only one. The engine's own checks and the project's hooks
  stay in force; the stricter rule wins.
