"""Shared project setup of the analyze tests (no tests of its own)."""

from __future__ import annotations

import json
import shutil
from datetime import date, timedelta

import pytest

from conftest import PLUGIN_ROOT, fixture_path

from creo_seo import runstore
from creo_seo.resolver import resolve

RUN = "2026-12-28"
TODAY = "2026-12-30"
DATA = PLUGIN_ROOT / "tests" / "data" / "analyze"
BASE = "https://www.example.com"
SOURCES = """
[sources.search_ai_performance]
provider = "google-search-console"
access = "api"

[sources.bing_ai_performance]
provider = "bing-webmaster"
access = "csv"
"""


class Project:
    def __init__(self, root):
        self.root = root

    @property
    def resolved(self):
        return resolve(None, self.root)

    @property
    def contract(self):
        return self.resolved.contract

    def path(self, name: str):
        return runstore.run_dir(self.contract, RUN, create=True) / "readings" / f"{name}.json"

    def read(self, name: str) -> dict:
        return json.loads(self.path(name).read_text())

    def write(self, name: str, document: dict) -> None:
        self.path(name).parent.mkdir(parents=True, exist_ok=True)
        self.path(name).write_text(json.dumps(document))

    def drop_days(self, name: str, last_missing: str) -> None:
        """Keep only what follows ``last_missing``: the reading then starts later."""
        document = self.read(name)
        start = (date.fromisoformat(last_missing) + timedelta(days=1)).isoformat()
        document["window"]["from"] = start
        document["rows"] = [r for r in document["rows"] if r.get("date", start) >= start]
        self.write(name, document)

    def exclude(self, *dates: str) -> None:
        path = runstore.runs_dir(self.contract) / "excluded-days.json"
        path.write_text(json.dumps([{"date": d, "reason": "scraper"} for d in dates]))

    def edit_contract(self, old: str, new: str) -> None:
        path = self.root / ".creo" / "seo.toml"
        text = path.read_text()
        assert old in text
        path.write_text(text.replace(old, new, 1))


def make_project(tmp_path) -> Project:
    root = tmp_path / "site"
    shutil.copytree(fixture_path("programmatic-recovery"), root,
                    ignore=shutil.ignore_patterns("__pycache__"))
    found = Project(root)
    contract = root / ".creo" / "seo.toml"
    contract.write_text(contract.read_text().replace("[adapters]", SOURCES + "\n[adapters]")
                        .replace('  { id = "trial", event = "trial_started", source = "database" },',
                                 '  { id = "paid", event = "paid", source = "database" },'))
    for source in sorted(DATA.glob("*.json")):
        found.write(source.stem, json.loads(source.read_text()))
    return found


@pytest.fixture
def project(tmp_path) -> Project:
    return make_project(tmp_path)
