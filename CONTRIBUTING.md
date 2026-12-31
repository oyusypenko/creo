# Contributing to Creo

Thank you for your interest in contributing to Creo.

## Reporting Bugs

Open a GitHub issue with:
- Operating system and version
- Python/Node.js version (if using extensions)
- The `/creo` command you ran
- Full error output
- Steps to reproduce

## Suggesting Features

Open a GitHub Discussion with your idea. Include:
- What problem it solves
- Which domain it belongs to (design, content, SEO, DevOps, testing, performance)
- Whether it should be a core skill or an extension

## Pull Requests

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/my-feature`
3. Make your changes
4. Test your changes (run the relevant `/creo` commands)
5. Submit a pull request

## Development Setup

```bash
git clone https://github.com/oyusypenko/creo.git
cd creo
# Core is pure markdown -- no build step needed
# For extensions, see their individual README.md files

# SEO engine (plugins/creo-seo): Python 3.11+, tests need pytest
python3 -m pytest plugins/creo-seo/tests -q
claude plugin validate plugins/creo-seo --strict
```

## Guidelines

- SKILL.md files must stay under 500 lines
- Reference files must stay under 200 lines
- Agent files must stay under 200 lines
- Use kebab-case for all directory and file names
- No emojis in skill or agent files
- Keep dependencies minimal -- extensions should be self-contained
- All shell scripts must use `set -euo pipefail`
- Python scripts should output JSON and accept CLI arguments

## SEO engine

- All SEO code lives under `plugins/creo-seo/`; see its [README](plugins/creo-seo/README.md).
- A change to behaviour updates the matching specification in `plugins/creo-seo/docs/` and, for a command, `plugins/creo-seo/COMMANDS.md`.
- Nothing product-specific enters the repository: fixtures use invented sites.
- The core uses the standard library only; API client packages are imported lazily.
- A rule the engine must hold is enforced by a script or a hook, not only written in a skill.
- Tests never call a live service.
