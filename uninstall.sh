#!/usr/bin/env bash
set -euo pipefail

main() {
    echo "→ Uninstalling Creo..."

    # Remove main skill
    rm -rf "${HOME}/.claude/skills/creo"

    # Remove sub-skills
    for skill in creo-design-review creo-design-implement creo-ux-internal creo-ux-competitor creo-content creo-image-prompt creo-devops creo-pipeline creo-test creo-marketing-site creo-ai-generation; do
        rm -rf "${HOME}/.claude/skills/${skill}"
    done

    # Remove agents
    for agent in creo-design-review creo-design-implement creo-ux-internal creo-ux-competitor creo-content creo-unit-test creo-e2e-test creo-github-cli creo-cloudflare-cli creo-railway-cli creo-stripe-cli; do
        rm -f "${HOME}/.claude/agents/${agent}.md"
    done

    # Remove SEO skills, agents and the old gsc-analyzer extension left by
    # earlier script installs. SEO now ships as the creo-seo plugin.
    for skill in creo-seo creo-seo-content creo-gsc; do
        rm -rf "${HOME}/.claude/skills/${skill}"
    done
    for agent in creo-seo creo-seo-content creo-gsc; do
        rm -f "${HOME}/.claude/agents/${agent}.md"
    done

    echo "✓ Creo uninstalled."
    echo "  Note: the creo-seo plugin is removed with: claude plugin uninstall creo-seo@creo"
    echo "  Note: Extensions must be uninstalled separately."
}

main "$@"
