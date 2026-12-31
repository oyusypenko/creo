"""0001: from the older toolkit layout to a project contract.

The older layout is the one earlier versions of this toolkit created:
SEO keys in .claude/project-config.md, a cached profile under
.claude/skills/creo-seo/, reports under .claude/reports/seo/, root-level
seo-site-config.json and seo-autofix-ledger.json, seo-reports/ and
gsc-exports/. The migration proposes a contract that maps those files where
they are. It creates the contract (and pointer file) only.
"""

from __future__ import annotations

from pathlib import Path

from creo_seo import migrate, setup_adopt, setup_detect

ID = "0001"
TITLE = "Older toolkit layout to a project contract"

_MARKERS = (r"^\.claude/skills/creo-(seo|gsc)/", r"^\.claude/reports/seo/", r"(^|/)seo-site-config\.json$",
            r"(^|/)seo-autofix-ledger\.json$", r"^seo-reports/", r"^gsc-exports/",
            r"^output/.*(seo|gsc)")


def applies(root: Path) -> list[str]:
    """Evidence of the older layout; empty when a contract already exists."""
    root = Path(root)
    if (root / ".creo" / "seo.toml").exists() or (root / ".creo" / "pointer.toml").exists():
        return []
    tree = setup_detect.walk(root)
    found = []
    for pattern in _MARKERS:
        found += [p for p in tree.matching(pattern) if not setup_detect.in_sample_dir(p)][:3]
    config = ".claude/project-config.md"
    if tree.has(config) and {"reports_path", "project_url"} & set(setup_detect.legacy_hints(tree)):
        found.append(config)
    return sorted(set(found))


def propose(root: Path, **options) -> dict:
    """The adoption proposal plus the file mappings and a diff-style preview."""
    proposal = setup_adopt.propose(root, **options)
    directory = Path(proposal["directory"])
    contract = Path(proposal["contract_path"])
    preview = migrate.new_file_diff(contract.relative_to(directory).as_posix(), proposal["contract"])
    if proposal["pointer_path"]:
        preview += migrate.new_file_diff(".creo/pointer.toml", setup_adopt.pointer_text(directory, contract))
    return {**proposal, "id": ID, "title": TITLE, "diff": preview,
            "file_mappings": [{"role": role, "path": item["path"], "action": "mapped where it is"}
                              for role, item in proposal["mapping"].items()]}


def apply(proposal: dict) -> list[str]:
    return setup_adopt.write(proposal)
