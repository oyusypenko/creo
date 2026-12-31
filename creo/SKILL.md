---
name: creo
description: >
  Comprehensive design, UX, content, DevOps, and testing toolkit for web applications.
  Design reviews, UX flow analysis, marketing content, CI/CD pipelines,
  test orchestration, performance optimization, and marketing site creation.
  Routes SEO, GEO (AI search) and Search Console requests to the creo-seo plugin.
  Triggers on: /creo, design review, UX analysis, marketing content, SEO, GEO, DevOps,
  pipeline, test, performance, benchmark, marketing site.
allowed-tools:
  - Read
  - Grep
  - Glob
  - Bash
  - WebFetch
  - Agent
---

# Creo -- Design & Development Toolkit

Creo is a comprehensive design, UX, content, DevOps, and testing toolkit for web applications. It provides a unified interface for design reviews, UX flow analysis, marketing content generation, CI/CD pipeline management, test orchestration, and full marketing site creation. Each command routes to a specialized sub-skill or subagent optimized for its domain. SEO and GEO work is done by the separate `creo-seo` plugin, which this plugin depends on.

---

## Quick Reference

| Command | Description |
|---------|-------------|
| `/creo design-review <url>` | UI/UX review (responsive, WCAG AA, Nielsen's heuristics) |
| `/creo design-implement <report>` | Execute design fixes from review reports |
| `/creo ux-internal <flow>` | Analyze your own app's UX flows |
| `/creo ux-competitor <url>` | Analyze competitor websites |
| `/creo content <page-type>` | Generate marketing copy (JTBD, pain points) |
| `/creo image-prompt <context>` | Generate image prompts for DALL-E/Midjourney/SDXL |
| `/creo devops <command>` | Infrastructure management (GitHub/Cloudflare/Railway/Stripe) |
| `/creo pipeline <command>` | CI/CD pipeline specialist (GitHub Actions) |
| `/creo test <command>` | Test orchestration (unit + E2E) |
| `/creo marketing-site <command>` | Full marketing site creation (7-stage) |
| `/creo ai-generation <command>` | AI generation pipeline expertise |
| `/creo perf <command>` | Performance optimization: init, baseline, audit, optimize, report (six-layer, measured) |

---

## SEO, GEO and Search Console

Do not handle these here. Start the matching workflow of the `creo-seo` plugin (Skill tool, or ask the user to type the command). Every workflow except setup and portfolio needs the project's contract (`.creo/seo.toml`); when there is none, start setup first.

| The request is about | Workflow |
|---|---|
| First use on a project, adopting existing SEO files | `/creo-seo:setup` |
| Is the contract and its data wiring healthy | `/creo-seo:doctor` |
| The first full audit of a project, the action plan | `/creo-seo:baseline` |
| Technical and on-page audit, structured data, sitemaps, indexability | `/creo-seo:audit` |
| AI search and answer engines, AI crawler access, llms.txt | `/creo-seo:geo` |
| What to work on, queries, keywords, priorities | `/creo-seo:strategy` |
| The recurring SEO run, a traffic or indexing drop | `/creo-seo:weekly` |
| What is due today, the daily watch | `/creo-seo:daily` |
| Search Console, Bing Webmaster Tools, sitemap submit, IndexNow | `/creo-seo:console` |
| Content written or checked for search | `/creo-seo:content` |
| Several projects on one board | `/creo-seo:portfolio` |

If the plugin is not installed (script install), say so and give the two commands: `claude plugin marketplace add oyusypenko/creo` and `claude plugin install creo-seo@creo`.

---

## Orchestration Logic

### Individual Commands

For any single command (e.g., `/creo design-review`, `/creo content`), the orchestrator loads the relevant sub-skill directly. The sub-skill file contains the full instructions and references needed for that domain.

### Marketing Site Full Build (`/creo marketing-site full`)

This is a multi-stage orchestration that delegates to parallel subagents:

1. **Stage 1-2**: Infrastructure setup and content generation run sequentially.
2. **Stage 3**: Page component assembly.
3. **Stage 4-5**: Parallel delegation to:
   - `creo-content` -- generates marketing copy for all pages
   - the `/creo-seo:audit` workflow (plugin `creo-seo`) -- audits metadata and structured data
   - `creo-design-review` -- validates responsive design and accessibility
   - `creo-ux-competitor` -- analyzes competitor sites for differentiation
4. **Stage 6**: Localization via `creo-i18n-translator`.
5. **Stage 7**: Final QA combining all subagent reports.

### DevOps Routing (`/creo devops`)

Routes to specialized CLI subagents based on the target platform:

| Subcommand | Subagent |
|------------|----------|
| `devops github` | `creo-github-cli` |
| `devops cloudflare` | `creo-cloudflare-cli` |
| `devops railway` | `creo-railway-cli` |
| `devops stripe` | `creo-stripe-cli` |

### Performance Routing (`/creo perf`)

Loads the `creo-perf` sub-skill. `perf audit` spawns the measure-only `creo-perf-audit` subagent; `perf init` scaffolds the project's `.claude/skills/creo-perf/` via the perf-harness extension; `perf optimize` runs the fix loop in the main context (baseline, one concern, re-measure, verify, commit).

### Test Routing (`/creo test`)

Routes to the appropriate testing subagent:

| Subcommand | Subagent |
|------------|----------|
| `test unit` | `creo-unit-test` |
| `test e2e` | `creo-e2e-test` |
| `test all` | Both subagents run in parallel |

---

## Domains

| Domain | Sub-Skills | Primary Focus |
|--------|-----------|---------------|
| **Design & UX** | design-review, design-implement, ux-internal, ux-competitor | Visual quality, accessibility, usability |
| **Content & Marketing** | content, image-prompt | Copy generation, JTBD frameworks, image prompts |
| **SEO and GEO** | plugin `creo-seo` | Audit, AI search, strategy, weekly run, console actions |
| **DevOps** | devops (github, cloudflare, railway, stripe) | Infrastructure, deployment, services |
| **Testing** | test (unit, e2e) | Code quality, test coverage, E2E validation |
| **Performance** | perf | Six-layer audit, immutable baselines, before/after proof, fix loop |
| **Orchestration** | marketing-site, ai-generation | Multi-stage workflows, parallel delegation |

---

## Reference Files

On-demand reference files loaded by sub-skills as needed. Located in `creo/references/`:

| File | Used By | Content |
|------|---------|---------|
| `design-principles.md` | design-review, design-implement | S-tier SaaS design checklist |
| `design-style-guide.md` | design-review, design-implement | Viewports, spacing, typography, accessibility |
| `visual-dev-snippets.md` | design-review, design-implement | Quick visual verification workflow |
| `ux-methodologies.md` | ux-internal, ux-competitor | Nielsen's heuristics, JTBD, journey mapping |
| `ux-report-template.md` | ux-internal, ux-competitor | Structured UX analysis report format |
| `pain-points-framework.md` | content, marketing-site | Customer pain analysis by segment |
| `voice-and-tone.md` | content, marketing-site | Brand voice pillars, writing principles |
| `image-style-reference.md` | image-prompt | Prompt patterns, style modifiers, categories |
| `seo-checklist.md` | marketing-site | SEO and i18n implementation checklist |
| `i18n-translation-guide.md` | marketing-site, content | Localization best practices, language list |
| `workflow-stages.md` | marketing-site | 7-stage marketing site creation workflow |

---

## Sub-Skills

Each sub-skill is a standalone SKILL.md that can be invoked directly or through the orchestrator.

| # | Sub-Skill | Path | Trigger |
|---|-----------|------|---------|
| 1 | Design Review | `skills/creo-design-review/SKILL.md` | `/creo design-review` |
| 2 | Design Implementation | `skills/creo-design-implement/SKILL.md` | `/creo design-implement` |
| 3 | UX Internal Analysis | `skills/creo-ux-internal/SKILL.md` | `/creo ux-internal` |
| 4 | UX Competitor Analysis | `skills/creo-ux-competitor/SKILL.md` | `/creo ux-competitor` |
| 5 | Content Strategy | `skills/creo-content/SKILL.md` | `/creo content` |
| 6 | Image Prompt Generation | `skills/creo-image-prompt/SKILL.md` | `/creo image-prompt` |
| 7 | DevOps Management | `skills/creo-devops/SKILL.md` | `/creo devops` |
| 8 | CI/CD Pipeline | `skills/creo-pipeline/SKILL.md` | `/creo pipeline` |
| 9 | Test Orchestration | `skills/creo-test/SKILL.md` | `/creo test` |
| 10 | Marketing Site | `skills/creo-marketing-site/SKILL.md` | `/creo marketing-site` |
| 11 | AI Generation | `skills/creo-ai-generation/SKILL.md` | `/creo ai-generation` |
| 12 | Performance | `skills/creo-perf/SKILL.md` | `/creo perf` |

---

## Subagents

Each subagent is a focused agent definition for parallel delegation.

| # | Subagent | Path | Role |
|---|----------|------|------|
| 1 | creo-design-review | `agents/creo-design-review.md` | Visual review and accessibility |
| 2 | creo-design-implement | `agents/creo-design-implement.md` | Execute design fixes |
| 3 | creo-ux-internal | `agents/creo-ux-internal.md` | Internal UX flow analysis |
| 4 | creo-ux-competitor | `agents/creo-ux-competitor.md` | Competitor UX analysis |
| 5 | creo-content | `agents/creo-content.md` | Marketing copy generation |
| 6 | creo-github-cli | `agents/creo-github-cli.md` | GitHub API operations |
| 7 | creo-cloudflare-cli | `agents/creo-cloudflare-cli.md` | Cloudflare management |
| 8 | creo-railway-cli | `agents/creo-railway-cli.md` | Railway deployment |
| 9 | creo-stripe-cli | `agents/creo-stripe-cli.md` | Stripe integration |
| 10 | creo-unit-test | `agents/creo-unit-test.md` | Unit testing |
| 11 | creo-e2e-test | `agents/creo-e2e-test.md` | End-to-end testing |
| 12 | creo-perf-audit | `agents/creo-perf-audit.md` | Six-layer performance audit (measure-only) |

---

## Optional Extensions

These extensions can be added to the toolkit as needed:

- **image-generation** -- Integration with DALL-E, Midjourney, or SDXL APIs for automated image creation from prompts generated by the image-prompt sub-skill.
- **i18n-translator** -- Automated translation pipeline for marketing site localization across 39+ languages with quality validation.
- **perf-harness** -- Deterministic benchmark scripts behind `/creo perf`: scenario captures (EXPLAIN medians, p50/p95 loops, wire bytes, ETag replay, Playwright interaction probes), Lighthouse initial-load audit, platform/schema audits, pg_stat_statements workload discovery, auto-built before/after dashboard, and the `/creo perf init` project scaffolder.

---

## Project Configuration

All skills check `.claude/project-config.md` at runtime for project-specific settings. This file should contain:

- **Dev server URL** -- The local development server address (default: `http://localhost:3000`).
- **Framework** -- The frontend framework in use (Next.js, Vite, etc.).
- **CSS framework** -- Tailwind CSS, MUI, shadcn/ui, or custom.
- **Supported locales** -- List of language codes for i18n.
- **Brand guidelines** -- Brand name, colors, fonts, voice attributes.
- **Deployment targets** -- Hosting platform and CI/CD configuration.
- **Test framework** -- Vitest, Jest, Playwright, Cypress, etc.

If `.claude/project-config.md` does not exist, skills use sensible defaults and prompt the user for required configuration.
