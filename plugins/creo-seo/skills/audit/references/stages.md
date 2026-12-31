# Stage checklists in the audit

The checklist itself, item by item with its command or "owner action", is
`${CLAUDE_PLUGIN_ROOT}/reference/stage-checklists.md`. Read the section for the
stage and report every item as pass, fail, not checked or owner action.

Commands below are
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" ...`.

| Situation | Section | Also |
|---|---|---|
| `site.stage = "prelaunch"`, or a private host | 1 Closed state | local crawl mode below |
| `site.stage = "launch"`, or the site opens now | 2 Opening | LCH-03: empty console data is expected |
| A domain or URL move done or planned | 3 Domain or URL move | `audit domain-move --old <old origin> [--map <file>]` |
| `growth`, `recovery` | none | hosting profile for the module `edge` or a container deployment: `${CLAUDE_PLUGIN_ROOT}/reference/hosting/` |

## Closed state

1. `audit closed-state` against the deployed site. Exit 1 is the most urgent
   finding of the audit: put it first. The command reads the contract's hosts;
   hosts not listed in `site.hosts` are not seen.
2. Fail closed (the site must come up closed when its address setting is
   unset). This restarts the project's local instance, so do it only with the
   person's agreement and only when `repo.commands.local_up`, `local_down` and
   `local_url` exist. Unattended: "not checked, needs the owner". Order:
   stop, start with the setting unset, `audit closed-state --base <local_url>`
   (must exit 0), restart with the normal settings.

## Local crawl mode (closed site, or changes not yet deployed)

Needs a running local instance at `repo.commands.local_url`. Start it with the
project's `local_up` command only with the person's agreement.

| Step of the audit | Command form |
|---|---|
| Served basics | `site verify --base <local_url>`; `site robots --url <local_url>`; `site sitemaps --url <local_url>` |
| Counts | `families counts --base <local_url>` |
| Crawl | `site crawl --base <local_url> --ignore-robots --save` |
| Index policy | `families policy --base <local_url>` |
| Full run | `audit run --local` (the agents too) |
| Pages | `site page --base <local_url> <public URL>`; `site structured-data <public URL> --base <local_url>` |
| GEO | `geo access --base <local_url>`; `geo integrity --base <local_url>` |

- Without `--ignore-robots` a closed site yields "nothing was crawled". The flag
  is accepted only for the contract's local address.
- A local run shows one host and no edge rules; say so.
- In stage `prelaunch` a closed site is the expected state: `families policy`
  and `geo access` do not count it as a defect. Say once that the site is
  closed and must be opened at launch (section 2). On a closed site in any
  other stage (a local run, a private host), such findings describe the closed
  state itself: report them once, not as separate defects. A page that should be indexable after opening
  and still carries noindex in the launch configuration is a real finding; if
  you cannot tell which it is, say so.
