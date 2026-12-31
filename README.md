<p align="center">
  <img src="screenshots/cover-image.svg" alt="Creo — Design & Development Toolkit" width="100%" />
</p>

<p align="center">
  AI-powered design, UX, content, SEO, DevOps, testing, and performance toolkit for <a href="https://claude.com/claude-code">Claude Code</a>.
  <br />
  12 skills and 12 subagents, 3 optional extensions, and the <code>creo-seo</code> SEO and GEO engine.
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="MIT License" /></a>
  <a href="https://github.com/oyusypenko/creo"><img src="https://img.shields.io/badge/Claude_Code-Skill-6366f1" alt="Claude Code Skill" /></a>
  <a href="https://github.com/oyusypenko/creo/stargazers"><img src="https://img.shields.io/github/stars/oyusypenko/creo?style=social" alt="GitHub Stars" /></a>
  <a href="https://github.com/oyusypenko/creo/releases"><img src="https://img.shields.io/github/v/release/oyusypenko/creo" alt="Latest Release" /></a>
</p>

---

## Why Creo?

**Without Creo:** You manually check responsive layouts, accessibility, SEO tags, write marketing copy, configure CI/CD, and set up tests -- each requiring different tools and expertise.

**With Creo:** One toolkit handles all of it. Run `/creo design-review` and get a full responsive + WCAG + heuristic audit. Run `/creo-seo:audit` for a technical SEO audit. Run `/creo marketing-site full` to orchestrate an entire marketing site build with content, SEO, design review, localization, and QA -- all in parallel.

- The core toolkit is pure markdown with no dependencies; the SEO engine needs Python 3.11 or newer
- Subagents run in parallel for speed
- Works with Claude Code, compatible with Codex, Cursor, and Gemini CLI

## Features

- **Design Review** -- Responsive testing (375-1920px), WCAG AA accessibility, Nielsen's 10 heuristics, visual polish
- **Design Implementation** -- Execute fixes from review reports with verified code changes
- **UX Analysis** -- Analyze your own app flows (internal) or competitor websites (external)
- **Marketing Content** -- JTBD framework, customer pain points, i18n-ready JSON output
- **Image Prompts** -- Generate optimized prompts for DALL-E 3, Midjourney, Stable Diffusion XL
- **SEO and GEO** -- The `creo-seo` plugin: a baseline audit and action plan, audits, AI search, strategy, weekly and daily runs, console actions under approvals
- **DevOps** -- GitHub, Cloudflare, Railway, Stripe CLI operations via specialized subagents
- **CI/CD Pipelines** -- GitHub Actions workflow creation, debugging, optimization
- **Testing** -- Unit (Vitest/Jest) and E2E (Playwright) test orchestration
- **Marketing Site** -- 7-stage orchestrated site creation (content, SEO, design, localization, QA)
- **AI Generation** -- LLM pipeline expertise (prompt engineering, validation, queues, SSE)
- **Performance** -- Six-layer audit (DB, API, edge, data layer, rendering, bundle), immutable baselines, deterministic before/after captures, one-concern-per-commit fix loop

## Quick Start

### Install as a Claude Code plugin (recommended)

Inside Claude Code:

```
/plugin marketplace add oyusypenko/creo
/plugin install creo@creo
```

Or from the terminal:

```bash
claude plugin marketplace add oyusypenko/creo
claude plugin install creo@creo
```

All skills and subagents install together, with the `creo-seo` plugin as a dependency, and stay updatable via `/plugin marketplace update creo`.

### SEO and GEO: the creo-seo plugin

The SEO engine is its own plugin in the same marketplace. Installing `creo`
brings it; to install it alone:

```bash
claude plugin marketplace add oyusypenko/creo
claude plugin install creo-seo@creo --scope user
```

It offers thirteen workflows, `/creo-seo:setup`, `next`, `doctor`, `baseline`, `audit`,
`geo`, `strategy`, `weekly`, `daily`, `console`, `content`, `portfolio` and `market`,
over one contract file per project. The script installers below do not carry it. See
[plugins/creo-seo/README.md](plugins/creo-seo/README.md) and the
[command reference](plugins/creo-seo/COMMANDS.md).

### Install in Codex (OpenAI)

Codex supports the same Agent Skills format. Either install the skills directly:

```bash
npx skills add oyusypenko/creo
```

or add this repository as a Codex plugin marketplace (Codex reads `.claude-plugin/marketplace.json`):

```bash
codex plugin marketplace add oyusypenko/creo
```

Note: subagents (`agents/*.md`) are Claude Code-specific; Codex users get the skills only.

### Install via script (Unix/macOS)

```bash
curl -fsSL https://raw.githubusercontent.com/oyusypenko/creo/main/install.sh | bash
```

### Install via script (Windows)

```powershell
irm https://raw.githubusercontent.com/oyusypenko/creo/main/install.ps1 | iex
```

### Install via script (Git Clone)

```bash
git clone https://github.com/oyusypenko/creo.git
cd creo
./install.sh
```

<!-- TODO: Add terminal demo GIF here once recorded with asciinema/vhs -->

### Usage

```
claude                                          # Start Claude Code
/creo design-review http://localhost:3000       # Review a page
/creo content landing                           # Generate landing page copy
/creo-seo:setup                                 # SEO: create the project contract first
/creo-seo:audit                                 # SEO audit
/creo test unit                                 # Run unit tests
/creo marketing-site full                       # Build full marketing site
```

### SEO: the first ten minutes

1. `/creo-seo:setup` -- detects the project and creates `.creo/seo.toml`; existing SEO files are mapped where they are.
2. `/creo-seo:doctor` -- checks the contract and prints what the project can and cannot do yet.
3. `/creo-seo:baseline` -- reads everything once into a findings register and proposes an action plan for you to confirm.

After that, one daily scheduled job (`/creo-seo:daily`) runs whatever is due; see [the three plans](plugins/creo-seo/README.md#the-path).

The work goes in three plans: the adoption plan connects the project and prepares the audit without changing anything outside the repository, the action plan audits once and fixes what you accept, and the operating plan keeps improving the site. `/creo-seo:next` shows where a project stands.

A project that used the old `creo-seo` skill runs `/creo-seo:setup` too; see the [changelog](CHANGELOG.md).

## Updating

Creo stamps the installed commit SHA to `~/.claude/skills/creo/.version` and ships both an updater and a non-blocking update check.

### Update to latest

**Unix/macOS:**

```bash
curl -fsSL https://raw.githubusercontent.com/oyusypenko/creo/main/update.sh | bash
# or, if already installed:
~/.claude/skills/creo/update.sh
```

**Windows:**

```powershell
irm https://raw.githubusercontent.com/oyusypenko/creo/main/update.ps1 | iex
```

The updater runs `uninstall.sh` first so removed files are actually cleaned up, then reinstalls from `main`.

### Auto-notify on Claude Code startup

Add a `SessionStart` hook in `.claude/settings.json` (project or user level) to check for updates when Claude Code starts. Silent on success, prints a one-line warning when an update is available. Never blocks or fails the session.

```json
{
  "hooks": {
    "SessionStart": [{
      "hooks": [{
        "type": "command",
        "command": "bash ~/.claude/skills/creo/update-check.sh"
      }]
    }]
  }
}
```

Windows:

```json
{
  "hooks": {
    "SessionStart": [{
      "hooks": [{
        "type": "command",
        "command": "powershell -ExecutionPolicy Bypass -File %USERPROFILE%/.claude/skills/creo/update-check.ps1"
      }]
    }]
  }
}
```

The check fetches the latest commit on `main` from the GitHub API (3s timeout, falls back to `git ls-remote`) and compares against the installed `.version`. Offline and rate-limited cases exit silently.

**Environment overrides** (rarely needed):

- `CREO_REPO` — repo slug (default: `oyusypenko/creo`)
- `CREO_SKILL_DIR` — install location (default: `~/.claude/skills/creo`)
- `CREO_TIMEOUT` — curl timeout in seconds (default: `3`)

## Project Extensions

Teach any Creo skill about your project's domain, conventions, and file paths without modifying Creo itself. Extensions live inside your project repo at `.claude/skills/creo-{skill}/creo-{skill}-{project_id}.md` and are loaded automatically at the start of every skill run.

**How it works:**

1. Set `project_id: "my-project"` in `.claude/project-config.md`
2. Create `.claude/skills/creo-{skill}/creo-{skill}-{project_id}.md` for any skill you want to customize
3. Creo skills auto-load the matching extension before doing work

**Example layout in your project:**

```
.claude/
├── project-config.md                                     # project_id, URLs, locales, etc.
└── skills/
    ├── creo-design-review/
    │   └── creo-design-review-my-project.md              # Design tokens, component rules
    ├── creo-pipeline/
    │   └── creo-pipeline-my-project.md                   # CI/CD ports, services, deploy targets
    ├── creo-ai-generation/
    │   └── creo-ai-generation-my-project.md              # Zod schemas, prompts, queue names
    ├── creo-perf/                                        # scaffolded by /creo perf init
    │   ├── creo-perf-my-project.md                       # Stack, targets, scenarios, hot path, hazards, ledger
    │   ├── perf.config.sh, scenarios/, sql-src/ ...      # Machine config the harness reads
    │   └── results/dashboard.md                          # Before/after dashboard (committed)
    └── creo-unit-test/
        └── creo-unit-test-my-project.md                  # Test utilities, factories, mocks
```

**What extensions can contain:**

- Domain terminology and glossary (entity names, business concepts)
- File path conventions specific to your monorepo
- Tech stack specifics (Zod schemas, database tables, queue names)
- Design tokens and component standards
- CI/CD infrastructure (services, ports, secrets, deploy targets)
- Test utilities, factories, mock patterns, page objects
- Brand voice, tone, target audience, JTBD framing
- Competitor lists and positioning notes

**Why it matters:**

Upstream Creo skills stay generic and reusable across any codebase. Your project-specific knowledge lives in your repo, survives Creo updates, and stays version-controlled alongside the code it describes. The same pattern works for every Creo skill plus the DevOps subagents (GitHub/Cloudflare/Railway/Stripe CLI). The `creo-seo` plugin does not use it: it reads the project contract.

## Compatibility

Creo skills use the standard SKILL.md format, making them compatible with:
- **Claude Code** (primary, fully tested)
- **Codex CLI** (OpenAI)
- **Cursor** (via agent skills)
- **Gemini CLI** (Google)

## Commands

| Command | Purpose |
|---------|---------|
| `/creo design-review <url>` | UI/UX review (responsive, WCAG AA, heuristics) |
| `/creo design-implement <report>` | Execute design fixes from review reports |
| `/creo ux-internal <flow>` | Analyze your own app's UX flows |
| `/creo ux-competitor <url>` | Analyze competitor websites |
| `/creo content <page-type>` | Generate marketing copy (JTBD, pain points) |
| `/creo image-prompt <context>` | Generate image prompts for AI models |
| `/creo devops <command>` | Infrastructure (GitHub/Cloudflare/Railway/Stripe) |
| `/creo pipeline <command>` | CI/CD pipeline specialist (GitHub Actions) |
| `/creo test <command>` | Test orchestration (unit + E2E) |
| `/creo marketing-site <command>` | Full marketing site creation (7-stage) |
| `/creo ai-generation <command>` | AI generation pipeline expertise |
| `/creo perf <command>` | Performance optimization with measured proof |
| `/creo-seo:<workflow>` | SEO and GEO (plugin `creo-seo`) |

## Standalone Skills

Need just one skill? Each is available as a standalone install under [creo-kit](https://github.com/creo-kit):

| Skill | Repository | Install |
|-------|------------|---------|
| **SEO and GEO** | `creo-seo` plugin in this repository ([plugins/creo-seo](plugins/creo-seo)) | `claude plugin install creo-seo@creo` (after `claude plugin marketplace add oyusypenko/creo`) |
| **Design Review** | [claude-design-review](https://github.com/creo-kit/claude-design-review) | `curl -fsSL https://raw.githubusercontent.com/creo-kit/claude-design-review/main/install.sh \| bash` |
| **Design Implement** | [claude-design-implement](https://github.com/creo-kit/claude-design-implement) | `curl -fsSL https://raw.githubusercontent.com/creo-kit/claude-design-implement/main/install.sh \| bash` |
| **UX Audit** | [claude-ux-audit](https://github.com/creo-kit/claude-ux-audit) | `curl -fsSL https://raw.githubusercontent.com/creo-kit/claude-ux-audit/main/install.sh \| bash` |
| **Competitor Analysis** | [claude-competitor-analysis](https://github.com/creo-kit/claude-competitor-analysis) | `curl -fsSL https://raw.githubusercontent.com/creo-kit/claude-competitor-analysis/main/install.sh \| bash` |
| **Marketing Content** | [claude-marketing-content](https://github.com/creo-kit/claude-marketing-content) | `curl -fsSL https://raw.githubusercontent.com/creo-kit/claude-marketing-content/main/install.sh \| bash` |
| **Image Prompt** | [claude-image-prompt](https://github.com/creo-kit/claude-image-prompt) | `curl -fsSL https://raw.githubusercontent.com/creo-kit/claude-image-prompt/main/install.sh \| bash` |
| **DevOps Toolkit** | [claude-devops-toolkit](https://github.com/creo-kit/claude-devops-toolkit) | `curl -fsSL https://raw.githubusercontent.com/creo-kit/claude-devops-toolkit/main/install.sh \| bash` |
| **CI/CD Pipeline** | [claude-ci-pipeline](https://github.com/creo-kit/claude-ci-pipeline) | `curl -fsSL https://raw.githubusercontent.com/creo-kit/claude-ci-pipeline/main/install.sh \| bash` |
| **Test Orchestrator** | [claude-test-orchestrator](https://github.com/creo-kit/claude-test-orchestrator) | `curl -fsSL https://raw.githubusercontent.com/creo-kit/claude-test-orchestrator/main/install.sh \| bash` |
| **Marketing Site** | [claude-marketing-site](https://github.com/creo-kit/claude-marketing-site) | `curl -fsSL https://raw.githubusercontent.com/creo-kit/claude-marketing-site/main/install.sh \| bash` |
| **AI Generation** | [claude-ai-generation](https://github.com/creo-kit/claude-ai-generation) | `curl -fsSL https://raw.githubusercontent.com/creo-kit/claude-ai-generation/main/install.sh \| bash` |

> Install the full Creo toolkit to get all the skills at once, or pick individual ones above.

## Optional Extensions

Extensions add tool-backed capabilities. Each is self-contained with its own install/uninstall.

| Extension | What it adds | Requirements |
|-----------|-------------|--------------|
| **image-generation** | DALL-E 3 & ComfyUI image generation | Node.js 18+, OPENAI_API_KEY |
| **i18n-translator** | Batch JSON translation (39+ languages) | Python 3, LM Studio |
| **perf-harness** | Deterministic performance benchmark harness for `/creo perf` (scenario captures, Lighthouse, schema/platform audits, workload discovery, dashboard) | bash, curl, python3, node; Chrome for Lighthouse; Docker for containerised DBs; Playwright optional |

### Install an extension

```bash
# After cloning the repo:
./extensions/image-generation/install.sh
./extensions/i18n-translator/install.sh
./extensions/perf-harness/install.sh
```

Extension commands become available after install:
- `/creo image-generation generate` -- Generate marketing images
- `/creo i18n translate en uk,pl,de` -- Batch translate locales
- `/creo perf init` then `/creo perf baseline` -- Scaffold the project harness and capture an immutable baseline

## Architecture

```
creo/
├── creo/SKILL.md                  # Main orchestrator (entry point)
├── creo/references/               # 11 on-demand knowledge files
├── skills/                        # 12 sub-skills
├── agents/                        # 12 parallel subagents
├── plugins/creo-seo/              # SEO and GEO engine: skills, agents, scripts, tests
├── plugins/creo-seo-guard/        # Optional guard hook for connector writes
├── extensions/                    # 3 optional extensions
│   ├── image-generation/          # Node.js (DALL-E 3, ComfyUI)
│   ├── i18n-translator/           # Python (LM Studio)
│   └── perf-harness/              # bash/python/node (benchmark harness)
├── install.sh / install.ps1       # One-liner installers
└── uninstall.sh / uninstall.ps1   # Clean removal
```

## Requirements

- [Claude Code](https://claude.com/claude-code) CLI
- Git (for installation)
- Python 3.11 or newer for the `creo-seo` plugin
- Extensions have additional requirements (see extension READMEs)

## Uninstall

```bash
curl -fsSL https://raw.githubusercontent.com/oyusypenko/creo/main/uninstall.sh | bash
```

Extensions must be uninstalled separately via their own uninstall scripts.

## Documentation

- [Architecture](docs/ARCHITECTURE.md) -- System design overview
- [Commands](docs/COMMANDS.md) -- Full command reference
- [Installation](docs/INSTALLATION.md) -- Detailed install guide
- [SEO engine](plugins/creo-seo/README.md) -- Plugin overview and its [specifications](plugins/creo-seo/docs/)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## License

[MIT](LICENSE)
