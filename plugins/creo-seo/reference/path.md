# The path

Seven stages lead from a new project to a running routine. `ops path` computes
them from the project's files; nobody keeps the list by hand. A stage is `done`,
`current` (the first that is not done) or `later`. A later stage may be done
already. A paused contract blocks stage 7;
stage 5 is started by the owner and goes on.

| Stage | What it is for | The owner | The engine | Done when |
|---|---|---|---|---|
| 1 Connect the project | A contract that says what the site is and where its files are | Confirms what setup detected | Detects, writes the contract and default files | The contract resolves and `doctor` has no failure |
| 2 Fill in what setup left empty | The knowledge and switches no script can invent | Writes the local rules and facts, decides each data source | Says which file or key is missing | Rules and facts are written, C1 ports declared, no module gap undecided |
| 3 Audit everything once | One register of what is wrong | Answers questions, signs in where a browser is needed | Reads code, site, consoles, AI search, market data when declared, edge and tracking | A finished baseline exists |
| 4 Confirm the action plan | Agree on what gets fixed | Accepts or drops each proposed item | Proposes items; accepts none | A finished baseline, no item `proposed`, and `actionplan propose` would add nothing |
| 5 Ship the fixes | Repair what is broken | Approves each merge, and does the owner items | Ships every accepted item in one fix run (`/creo-seo:baseline-ship-fixes`) and verifies it | Every accepted item is verified or dropped, and stage 4 is done |
| 6 Write the operating plan | Decide what to grow | Confirms the strategy | Ranks from the site's own numbers | The plan file holds a confirmed strategy |
| 7 Switch on the daily job | Keep it running without being asked | Creates the schedule | Watches, then runs what is due; the re-audit in that job or its own | Not paused, a schedule fires as the cadence needs, and a run left a line in the last 8 days |

## The three plans

| | Adoption plan | Action plan | Operating plan |
|---|---|---|---|
| Question | How do we move to the engine? | What is broken, and how do we fix it? | How do we grow from here? |
| Stages | 1 and 2 | 3, 4 and 5 | 6 and 7 |
| What it does | Connects the project and prepares everything the audit needs | Audits everything once, lists the problems, fixes the accepted ones | Sets the goal, strategy, experiments and the routine |
| What it changes | Only preparation files in the repository: contract, rules, facts, adapters, ledgers, the project's own SEO tooling. Nothing on the site, in a console or at the edge | The site (and settings the owner changes), verified batches in one fix run | The site, one measured experiment at a time, and the routine |
| When it ends | When stage 2 is done and the audit can start | When every accepted item is verified or dropped; a re-audit about every 28 days can add items | It does not end |

The adoption plan prepares the audit; the action plan fixes what the audit
found; the operating plan keeps improving the site.
With all seven stages done the project is operating; the path then gives the
next date of each routine.

## What re-verifies each audit step

The first baseline happens once. Afterwards the re-audit
(`/creo-seo:baseline-recheck`, every `cadence.audit_days`, default 28) runs every
step again and compares with the last register. "part" means the routine reads
some of what the step reads.

| Audit step | Daily watch | Weekly run | Re-audit |
|---|---|---|---|
| `contract` | no | no | yes |
| `harness` | no | no | yes |
| `codebase` | no | no | yes |
| `site` | part: deploy check | part: `site verify` | yes |
| `families` | no | yes: counts, coverage, `audit run` | yes |
| `search_google` | no | yes | yes |
| `search_bing` | no | yes | yes |
| `geo_access` | no | no | yes |
| `geo_panel` | no | no | yes: a panel younger than `panel_days` is reused |
| `offsite` | no | no | yes |
| `market` | part: unmetered readings | yes: what is due | yes: metered readings only when old |
| `edge` | no | no | yes |
| `tracking` | part: conversions | yes | yes |
| `analysis` | no | part: what the week needs | yes |

The prompt panel also has its own routine every `cadence.panel_days`. Shipping
fixes is none of these: `/creo-seo:baseline-ship-fixes` is a one-time run the
owner starts.

## Two rules that surprise people

- Nothing is accepted without the owner's words. A proposed item stays proposed,
  an unattended run cannot accept one, and stage 4 waits.
- Experiments wait for fixes: a family with unfinished action items gets no
  experiment. The strategy can still be written meanwhile.

## Where it shows

`ops path` prints the whole path, `ops path --next` only the next step. `ops
status`, `doctor`, `baseline start`, `weekly start` and the portfolio board show
the stage. `/creo-seo:next` shows it on request.
