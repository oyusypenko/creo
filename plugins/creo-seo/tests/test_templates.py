"""The files `setup` copies into a project."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

from creo_seo import contract
from conftest import PLUGIN_ROOT

TEMPLATES = PLUGIN_ROOT / "templates"
VALUES = {
    "SITE_NAME": "sample", "SITE_URL": "https://www.example.com", "SITE_HOST": "www.example.com",
    "STAGE": "growth", "LOCALE": "en", "BASE_BRANCH": "main", "RELEASE_BRANCH": "production",
    "SEARCH_ACCESS": "browser", "SEARCH_PROPERTY": "sc-domain:example.com",
    "CONTRACT_PATH": "app/.creo/seo.toml", "DATE": "2026-01-15",
}
COLUMNS = (
    "run_date engine_version stage google_data_date bing_data_date run_state google_clicks_7d "
    "google_impressions_7d google_ai_clicks_7d google_ai_impressions_7d google_indexed "
    "google_manual_actions google_security_issues bing_clicks_7d bing_impressions_7d bing_indexed "
    "bing_ai_citations_7d sessions_ai_7d sessions_organic_7d conversions_7d conversions_ai_7d "
    "conversions_organic_7d linking_domains listings_live alarms change change_state "
    "last_change_verdict change_id not_read notes").split()


def fill(name: str) -> str:
    text = (TEMPLATES / name).read_text(encoding="utf-8")
    return re.sub(r"\{\{(\w+)\}\}", lambda m: VALUES[m[1]], text)


def load(tmp_path: Path, text: str):
    path = tmp_path / ".creo" / "seo.toml"
    path.parent.mkdir(exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return contract.load(path)


def test_contract_template_is_valid_once_filled(tmp_path):
    loaded, warnings = load(tmp_path, fill("seo.toml"))
    assert warnings == [] and loaded.stage == "growth"


def test_contract_template_is_refused_unfilled(tmp_path):
    with pytest.raises(contract.ContractError, match="placeholder"):
        load(tmp_path, (TEMPLATES / "seo.toml").read_text())


def test_commented_blocks_are_valid_when_switched_on(tmp_path):
    """Removing the '#' from the optional blocks gives a contract without warnings."""
    lines = []
    for line in fill("seo.toml").splitlines():
        match = re.match(r"# (\[\[?[\w.]+\]\]?$|\s*[\w]+ = .*|steps = \[|\s+\{.*|\])", line)
        lines.append(match[1] if match else line)
    text = "\n".join(lines)
    text = text.replace('paused_reason = ""', 'paused_reason = "none"')
    # [repo.commands] and [paths] keys are now live; `land` stays unused with "pr".
    loaded, warnings = load(tmp_path, text)
    assert warnings == []
    assert loaded.families and loaded.funnel and loaded.stats


def test_pointer_template():
    assert tomllib.loads(fill("pointer.toml")) == {"contract": "app/.creo/seo.toml"}


def test_run_record_header():
    assert (TEMPLATES / "runs" / "weekly.csv").read_text().strip().split(",") == COLUMNS


def test_ledgers_are_empty_and_approvals_parse():
    for name in ("console-actions.jsonl", "changes.jsonl", "action-items.jsonl", "daily.jsonl"):
        assert (TEMPLATES / "ledgers" / name).read_text() == ""
    assert tomllib.loads((TEMPLATES / "approvals.toml").read_text()) == {}


@pytest.mark.parametrize("name, headings", [
    ("rules.md", ["## 1. Facts to know before judging a number", "## 2. Measured or ruled out here",
                  "## 3. Domain rules and who approves", "## 4. Overrides of engine advice"]),
    ("facts.md", ["## Confirmed", "## To confirm"]),
    ("PLAN.md", ["## Goal", "## Strategy", "## Routine", "## Experiment queue",
                 "## Need from the owner", "<!-- creo:routine:start -->",
                 "<!-- creo:routine:end -->"]),
    ("ACTION-PLAN.md", ["<!-- creo:action-plan:start -->", "<!-- creo:action-plan:end -->",
                        "## Owner notes"]),
    ("HISTORY.md", ["## {{DATE}}"]),
    ("README.md", ["## Page families"]),
])
def test_headings(name, headings):
    text = (TEMPLATES / name).read_text(encoding="utf-8")
    for heading in headings:
        assert heading in text.splitlines()
