"""Helpers shared by the GEO tests (no tests of its own beyond the schema files)."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

from conftest import PLUGIN_ROOT, run_cli
from creo_seo import minischema

DATA = Path(__file__).parent / "data" / "geo"
TODAY = "2026-01-15"
BANNED = {"score", "total_score", "composite"}

PANEL = """version = 1
brand_terms = ["Partsbin"]
competitors = ["Widgetly"]
engines = ["chatgpt", "perplexity"]
runs_per_prompt = 5

[[prompts]]
id = "p01"
text = "Which catalogue lists spare parts?"
intent = "category"
family = "guides"

[[prompts]]
id = "p02"
text = "How do I find a part number?"
intent = "problem"
family = "guides"
"""


def project(copy_fixture, *, local_url: str | None = None, access: str = "browser",
            command: str | None = None, extra: str = "") -> Path:
    root = copy_fixture("programmatic-recovery")
    path = root / ".creo" / "seo.toml"
    text = path.read_text(encoding="utf-8")
    text = text.replace("[paths]\n", '[paths]\nprompt_panel = "docs/seo/geo/prompts.toml"\n'
                        'drafts_dir = "docs/seo/drafts"\n')
    if local_url:
        text = text.replace("http://localhost:3000", local_url)
    text += f'\n[sources.ai_panel]\naccess = "{access}"\n'
    if command:
        text += f"command = {json.dumps(command)}\n"
    path.write_text(text + extra, encoding="utf-8")
    panel = root / "docs" / "seo" / "geo" / "prompts.toml"
    panel.parent.mkdir(parents=True, exist_ok=True)
    panel.write_text(PANEL, encoding="utf-8")
    return root


def keys(node) -> set[str]:
    if isinstance(node, dict):
        return set(node) | {k for v in node.values() for k in keys(v)}
    if isinstance(node, list):
        return {k for v in node for k in keys(v)}
    return set()


def cli(root: Path, *args: str, code: int | None = 0, today: bool = True) -> dict:
    """Run a command with --json; assert the exit code and that no key is a composite."""
    extra = ["--today", TODAY] if today else []
    got, out, err = run_cli([*args, *extra, "--json"], cwd=root,
                            env={"CREO_SEO_HOME": str(root / "home")})
    if code is not None:
        assert got == code, (got, out, err)
    document = json.loads(out)
    assert not keys(document) & BANNED
    assert not {k for k in keys(document) if k.endswith("_score")}
    for item in document.get("findings", []):
        assert {"id", "catalog_id", "state", "evidence", "level", "message"} <= set(item)
    return document


def test_templates_match_their_schemas():
    for name, schema in (("prompts", "prompt-panel"), ("listings", "listings")):
        data = tomllib.loads((PLUGIN_ROOT / "templates" / "geo" / f"{name}.toml")
                             .read_text(encoding="utf-8"))
        for item in data.get("listing", []):
            item["date"] = item["date"].isoformat()
        assert not minischema.errors(minischema.validate(data, minischema.load_schema(schema)))


def test_sample_answer_matches_its_schema():
    record = json.loads((DATA / "answer.json").read_text(encoding="utf-8"))
    assert not minischema.validate(record, minischema.load_schema("panel-answer"))


def test_catalog_ids_used_by_the_code_exist():
    import re

    code = "".join(p.read_text(encoding="utf-8")
                   for p in (PLUGIN_ROOT / "scripts" / "creo_seo" / "geo").glob("*.py"))
    for found in set(re.findall(r'"((?:GEO|CRW|CNT|TRU)-\d\d)"', code)):
        assert (PLUGIN_ROOT / "reference" / "catalog" / f"{found}.md").is_file(), found
