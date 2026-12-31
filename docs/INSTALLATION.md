# Installation Guide

## Prerequisites

- [Claude Code](https://claude.com/claude-code) CLI installed
- Git

## Plugin Installation (recommended)

Creo is distributed as a Claude Code plugin through its own marketplace
(`.claude-plugin/marketplace.json` in this repository).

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

This installs the orchestrator, all sub-skills, all subagents and, as a
dependency, the `creo-seo` plugin.
Update later with `/plugin marketplace update creo`. Uninstall with
`claude plugin uninstall creo`
(and `claude plugin uninstall creo-seo` if you want the SEO engine gone too).

Do not combine the plugin install with the script install below -- pick one,
otherwise skills appear twice.

### SEO and GEO plugin

`creo-seo` is installed with `creo`, or on its own:

```bash
claude plugin marketplace add oyusypenko/creo
claude plugin install creo-seo@creo --scope user
```

- One user-scope install serves every project; each project has its own
  contract, `.creo/seo.toml`.
- Skills are invoked as `/creo-seo:<workflow>`; start with `/creo-seo:setup`,
  then `doctor` and `baseline`. The one scheduled job is `/creo-seo:daily`.
- It needs Python 3.11 or newer. API clients are optional, for sources
  declared with `access = "api"`: `pip install -r plugins/creo-seo/scripts/requirements.txt`.
- The script install below does not carry it.
- Optional guard hook: `claude plugin install creo-seo-guard@creo`.

Details: [plugins/creo-seo/README.md](../plugins/creo-seo/README.md).

## Codex Installation

Codex (OpenAI) supports the same [Agent Skills](https://agentskills.io) format.
Either install the skills directly:

```bash
npx skills add oyusypenko/creo
```

or add this repository as a Codex plugin marketplace (Codex reads
`.claude-plugin/marketplace.json`):

```bash
codex plugin marketplace add oyusypenko/creo
```

Subagents (`agents/*.md`) are Claude Code-specific and are not installed in
Codex; the skills cover the same workflows. The `creo-seo` skills call scripts
through the Claude Code plugin root; their use in Codex has not been tested.

## Script Installation (alternative)

The script install copies skills and agents into `~/.claude/` directly. It is
zero-dependency (pure markdown skills and agents).

### Unix/macOS (one-liner)

```bash
curl -fsSL https://raw.githubusercontent.com/oyusypenko/creo/main/install.sh | bash
```

### Windows (one-liner)

```powershell
irm https://raw.githubusercontent.com/oyusypenko/creo/main/install.ps1 | iex
```

### From source

```bash
git clone https://github.com/oyusypenko/creo.git
cd creo
./install.sh    # Unix/macOS
# or
.\install.ps1   # Windows
```

### What gets installed

```
~/.claude/skills/creo/              # Main skill + references
~/.claude/skills/creo-*/            # 12 sub-skills
~/.claude/agents/creo-*.md          # 12 subagents
```

## Extension Installation

Extensions are optional. Install only what you need.

### Image Generation

Adds DALL-E 3 and ComfyUI image generation.

**Requirements:** Node.js 18+, OPENAI_API_KEY (for DALL-E 3)

```bash
cd creo
./extensions/image-generation/install.sh
```

### i18n Translator

Adds batch JSON translation via local LLM.

**Requirements:** Python 3, [LM Studio](https://lmstudio.ai/) running on port 1234

```bash
cd creo
./extensions/i18n-translator/install.sh
```

### Perf Harness

Requires bash, curl, python3, node; Chrome for Lighthouse; Docker when the database is containerised. Playwright (in the frontend project) is optional for browser interaction probes.

```bash
./extensions/perf-harness/install.sh
```

Then, inside a project: `/creo perf init`.

## Uninstallation

### Core

```bash
curl -fsSL https://raw.githubusercontent.com/oyusypenko/creo/main/uninstall.sh | bash
```

### Extensions (uninstall separately)

```bash
cd creo
./extensions/image-generation/uninstall.sh
./extensions/i18n-translator/uninstall.sh
./extensions/perf-harness/uninstall.sh
```

## Troubleshooting

### Skills not appearing after install

Restart Claude Code after installation. Skills are loaded at startup.

### Extension install fails

Check that prerequisites are met (Node.js, Python, etc.). The image-generation, i18n-translator, and perf-harness install scripts check for Creo core at `~/.claude/skills/creo` first -- run the script install of core before them.

### Permission denied on install scripts

```bash
chmod +x install.sh
./install.sh
```
