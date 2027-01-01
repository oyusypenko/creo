# Creo -- Design & Development Toolkit

## Project Overview

Creo is a Claude Code toolkit providing 12 sub-skills, 12 parallel subagents, and 3 optional
extensions covering design review, UX analysis, marketing content, DevOps, CI/CD,
testing, performance optimization, and marketing site orchestration. SEO and GEO work is a
separate plugin in the same repository, `creo-seo`: a script engine with fifteen workflows.

## Architecture

```
creo/
  CLAUDE.md                            # Project instructions (this file)
  .claude-plugin/plugin.json           # Plugin manifest (v2.0.0; depends on creo-seo)
  .claude-plugin/marketplace.json      # Marketplace: creo, creo-seo, creo-seo-guard
  plugins/creo-seo/                    # SEO and GEO engine (v2.6.1), the canonical home of all SEO code
    skills/                            # 15 workflows: setup next doctor baseline baseline-ship-fixes baseline-recheck audit geo market strategy weekly daily console content portfolio
    agents/                            # seo-explorer, seo-auditor, geo-analyst, seo-writer
    scripts/creo_seo.py                # entry point of the engine (package scripts/creo_seo/)
    reference/ schemas/ templates/     # rules and catalog, JSON Schemas, files setup copies
    docs/                              # project contract, statistics panel and issue catalog specifications
    fixtures/ tests/ evals/ migrations/  # sample projects, pytest suite, eval cases, layout migrations
  plugins/creo-seo-guard/              # Optional pre-tool hook for connector writes
  creo/                                # Main orchestrator skill
    SKILL.md                           # Entry point, routing table, core rules
    references/                        # On-demand knowledge files (11 files)
  skills/                              # 12 specialized sub-skills
    creo-design-review/SKILL.md        # UI/UX review (responsive, WCAG, heuristics)
    creo-design-implement/SKILL.md     # Execute design fixes from reports
    creo-ux-internal/SKILL.md          # Analyze own app UX flows
    creo-ux-competitor/SKILL.md        # Analyze competitor UX
    creo-content/SKILL.md              # Marketing content (JTBD, pain points)
    creo-image-prompt/SKILL.md         # Image prompt generation
    creo-devops/SKILL.md               # Infrastructure (GitHub/Cloudflare/Railway/Stripe)
    creo-pipeline/SKILL.md             # CI/CD pipeline specialist
    creo-test/SKILL.md                 # Test orchestration (unit + E2E)
    creo-marketing-site/SKILL.md       # Marketing site creation (7-stage)
    creo-ai-generation/SKILL.md        # AI generation pipelines
    creo-perf/SKILL.md                 # Performance optimization with measured proof
  agents/                              # 12 parallel subagents
    creo-design-review.md
    creo-design-implement.md
    creo-ux-internal.md
    creo-ux-competitor.md
    creo-content.md
    creo-unit-test.md
    creo-e2e-test.md
    creo-github-cli.md
    creo-cloudflare-cli.md
    creo-railway-cli.md
    creo-stripe-cli.md
    creo-perf-audit.md
  extensions/                          # Optional extensions
    image-generation/                  # DALL-E 3 & ComfyUI (Node.js)
    i18n-translator/                   # Batch translation via LM Studio (Python)
    perf-harness/                      # Deterministic benchmark harness (bash/python/node)
  docs/                                # Extended documentation
    ARCHITECTURE.md
    COMMANDS.md
    INSTALLATION.md
    SEO-GEO-PLAN.md                    # SEO engine design
    seo-geo/                           # SEO engine implementation plan and status
```

## Commands

| Command | Purpose |
|---------|---------|
| `/creo design-review <url>` | UI/UX review (responsive, WCAG AA, heuristics) |
| `/creo design-implement <report>` | Execute design fixes from review reports |
| `/creo ux-internal <flow>` | Analyze own app UX flows |
| `/creo ux-competitor <url>` | Analyze competitor websites |
| `/creo content <page-type>` | Marketing content generation |
| `/creo image-prompt <context>` | Generate image prompts |
| `/creo devops <command>` | Infrastructure management |
| `/creo pipeline <command>` | CI/CD pipeline specialist |
| `/creo test <command>` | Test orchestration |
| `/creo marketing-site <command>` | Marketing site creation |
| `/creo ai-generation <command>` | AI generation pipelines |
| `/creo perf <command>` | Performance optimization (init, baseline, audit, optimize, report) |
| `/creo-seo:<workflow>` | SEO and GEO (plugin `creo-seo`, see plugins/creo-seo/README.md) |

## Development Rules

- Keep SKILL.md files under 500 lines / 5000 tokens
- Reference files should be focused and under 200 lines
- Follow kebab-case naming for all skill directories
- Agents invoked via Task tool with `context: fork`, never via Bash
- No emojis in skill or agent files
- Replace project-specific references with generic patterns
- Extensions are self-contained with own install/uninstall scripts
- The SEO engine is project-agnostic: no real product, host or figure in the repository
- SEO tests: `python3 -m pytest plugins/creo-seo/tests -q`

## Key Principles

1. **Progressive Disclosure**: Metadata always loaded, instructions on activation, references on demand
2. **Zero-Dependency Core**: Core install is pure markdown -- no Python/Node.js required (the
   creo-seo plugin needs Python 3.11 or newer, standard library only for its core)
3. **Parallel Execution**: Orchestrator skills spawn subagents simultaneously
4. **Extension System**: Tools (image-gen, i18n, perf-harness) are optional extensions with own lifecycle
5. **Project Configuration**: Skills check `.claude/project-config.md` at runtime for customization
6. **Project Extensions**: Each skill auto-loads `.claude/skills/creo-{skill}/creo-{skill}-{project_id}.md` if it exists, letting projects inject domain knowledge without modifying Creo
7. **SEO contract**: the creo-seo plugin reads `.creo/seo.toml` instead of project extensions;
   a rule it must hold is enforced by a script, not only written in a skill
